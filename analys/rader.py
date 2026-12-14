# Bygger system utifrån poäng per tecken och testar dem mot historiska omgångar
import pandas as pd

# Tecknen och deras kolumnsuffix i matcher.csv
TECKEN = {"1": "one", "X": "x", "2": "two"}

# Standardformel: poäng = sannolikhet + värde, där värde = sannolikhet - folket
STANDARDFORMEL = "sannolikhet + värde"


def läs_data(datamapp: str = "../data") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Läser matcher och omgångar från den exporterade datan."""
    matcher = pd.read_csv(f"{datamapp}/matcher.csv")
    omgångar = pd.read_csv(f"{datamapp}/draws.csv")
    return matcher, omgångar


def tecken_tabell(matcher: pd.DataFrame, formel: str = STANDARDFORMEL) -> pd.DataFrame:
    """
    Gör om matcherna till en rad per tecken (8 matcher x 3 tecken per omgång) med:
      sannolikhet - oddsens sannolikhet i procent (marginalen borträknad)
      folket      - Svenska folkets streckning i procent
      värde       - sannolikhet - folket
      odds        - tecknets odds
      poäng       - formeln beräknad för tecknet
    Formeln skrivs som text och kan använda kolumnerna ovan, t.ex. "sannolikhet + värde".
    """
    råa = pd.DataFrame({t: 1 / matcher[f"odds_{k}"] for t, k in TECKEN.items()})
    summa = råa.sum(axis=1)

    delar = []
    for t, k in TECKEN.items():
        delar.append(pd.DataFrame({
            "draw_number": matcher["draw_number"],
            "event_number": matcher["event_number"],
            "event_description": matcher["event_description"],
            "tecken": t,
            "odds": matcher[f"odds_{k}"],
            "sannolikhet": råa[t] / summa * 100,
            "folket": matcher[f"svenska_folket_{k}"],
            "rätt": matcher["outcome"] == t,
            "resultat_finns": matcher["outcome"].notna(),
        }))
    tabell = pd.concat(delar, ignore_index=True)
    tabell["värde"] = tabell["sannolikhet"] - tabell["folket"]
    tabell["poäng"] = tabell.eval(formel)
    return tabell


def _markera_valda(tabell: pd.DataFrame, antal_tecken: int, minst_ett_per_match: bool) -> pd.Series:
    """
    Markerar de valda tecknen i en tecken_tabell med en eller flera omgångar.
    Räknar alla omgångar på en gång (snabbt) - returnerar True/False per tecken.
    """
    # Rangordning inom omgången: högst poäng först, vid lika poäng lägst matchnummer och 1-X-2
    tecken_ordning = tabell["tecken"].map({t: i for i, t in enumerate(TECKEN)})
    rankade = (
        tabell.assign(_tecken_ordning=tecken_ordning)
        .sort_values(
            ["draw_number", "poäng", "event_number", "_tecken_ordning"],
            ascending=[True, False, True, True],
            kind="stable",
        )
    )

    if not minst_ett_per_match:
        valda = rankade.groupby("draw_number").cumcount() < antal_tecken
        return valda.reindex(tabell.index)

    # Först det bästa tecknet på varje match, sedan resten efter poäng
    bäst_på_matchen = ~rankade.duplicated(["draw_number", "event_number"])
    antal_matcher = rankade.groupby("draw_number")["event_number"].transform("nunique")
    plats_bland_övriga = rankade[~bäst_på_matchen].groupby("draw_number").cumcount()
    extra = plats_bland_övriga < (antal_tecken - antal_matcher[~bäst_på_matchen])
    valda = bäst_på_matchen | extra.reindex(rankade.index, fill_value=False)
    return valda.reindex(tabell.index)


def välj_tecken(omgång: pd.DataFrame, antal_tecken: int, minst_ett_per_match: bool = True) -> pd.DataFrame:
    """
    Väljer de antal_tecken högst rankade tecknen i en omgång (en tecken_tabell för en omgång).
    Med minst_ett_per_match väljs först det bästa tecknet på varje match,
    så att systemet alltid täcker alla matcher, och resten fylls på efter poäng.
    """
    valda = omgång[_markera_valda(omgång, antal_tecken, minst_ett_per_match)]
    return valda.sort_values("poäng", ascending=False, kind="stable")


def _systemtexter(valda: pd.DataFrame) -> pd.Series:
    """Systemet som text per omgång, t.ex. '1 1X 2 1X2 1 X 12 1'."""
    ordnade = valda.assign(
        _tecken_ordning=valda["tecken"].map({t: i for i, t in enumerate(TECKEN)})
    ).sort_values(["draw_number", "event_number", "_tecken_ordning"])
    per_match = (
        ordnade.groupby(["draw_number", "event_number"])["tecken"].agg("".join)
        .unstack(fill_value="-")
        .reindex(columns=range(1, 9), fill_value="-")
        .fillna("-")
    )
    return per_match.agg(" ".join, axis=1)


def systemtext(valda: pd.DataFrame) -> str:
    """Systemet som text för en omgång, t.ex. '1 1X 2 1X2 1 X 12 1'."""
    texter = _systemtexter(valda)
    return texter.iloc[0] if len(texter) else " ".join(["-"] * 8)


def backtesta(
    matcher: pd.DataFrame,
    omgångar: pd.DataFrame,
    antal_tecken: int,
    formel: str = STANDARDFORMEL,
    minst_ett_per_match: bool = True,
    radpris: float = 1.0,
    min_systemsannolikhet: float = 0.0,
) -> pd.DataFrame:
    """
    Bygger ett system per omgång och kontrollerar om det hade gett 8 rätt.
    Returnerar en rad per omgång med system, antal rader, kostnad, rätt och utdelning.
    Bara omgångar där alla matcher har resultat tas med.

    systemsannolikhet = sannolikheten (0-1) att systemet ger 8 rätt enligt oddsen, dvs.
    produkten över matcherna av summan av de valda tecknens sannolikheter.
    Omgångar där den är lägre än min_systemsannolikhet spelas inte (spelad = False):
    ingen kostnad och ingen utdelning.
    """
    kolumner = ["omgång", "produkt", "system", "rader", "systemsannolikhet", "spelad",
                "kostnad", "rätt", "8_rätt", "utdelning", "netto"]

    tabell = tecken_tabell(matcher, formel)
    komplett = tabell.groupby("draw_number")["resultat_finns"].transform("all")
    tabell = tabell[komplett]
    if tabell.empty:
        return pd.DataFrame(columns=kolumner)

    valda = tabell[_markera_valda(tabell, antal_tecken, minst_ett_per_match)]
    per_match = valda.groupby(["draw_number", "event_number"])

    # Antal rader = produkten av antal valda tecken per match (0 om en match saknar tecken)
    tecken_per_match = (
        per_match.size()
        .unstack(fill_value=0)
        .reindex(columns=range(1, 9), fill_value=0)
    )
    antal_rader = tecken_per_match.prod(axis=1)
    # Systemets sannolikhet = produkten av de valda tecknens summerade sannolikhet per match
    systemsannolikhet = (
        per_match["sannolikhet"].sum().div(100)
        .unstack(fill_value=0)
        .reindex(columns=range(1, 9), fill_value=0)
        .prod(axis=1)
    )
    antal_rätt = valda.groupby("draw_number")["rätt"].sum()  # matcher där rätt tecken är med

    omgångsdata = omgångar.set_index("draw_number")
    resultat = pd.DataFrame({
        "omgång": antal_rader.index,
        "produkt": omgångsdata["product_name"].reindex(antal_rader.index).values,
        "system": _systemtexter(valda).reindex(antal_rader.index).values,
        "rader": antal_rader.values,
        "systemsannolikhet": systemsannolikhet.reindex(antal_rader.index).values,
        "rätt": antal_rätt.reindex(antal_rader.index, fill_value=0).astype(int).values,
    })
    resultat["spelad"] = resultat["systemsannolikhet"] >= min_systemsannolikhet
    resultat["kostnad"] = resultat["rader"] * radpris * resultat["spelad"]
    resultat["8_rätt"] = (resultat["rätt"] == 8) & resultat["spelad"]
    utdelning = omgångsdata["payout"].reindex(resultat["omgång"]).fillna(0).values * radpris
    resultat["utdelning"] = utdelning * resultat["8_rätt"]
    resultat["netto"] = resultat["utdelning"] - resultat["kostnad"]
    return resultat[kolumner]


def sammanfatta(resultat: pd.DataFrame) -> dict:
    """Sammanfattar ett backtest: antal (spelade) omgångar, 8 rätt, kostnad, utdelning och netto."""
    spelade = resultat[resultat["spelad"]]
    return {
        "omgångar": len(resultat),
        "spelade": len(spelade),
        "8_rätt": int(resultat["8_rätt"].sum()),
        "rader_per_omgång": spelade["rader"].mean(),
        "kostnad": resultat["kostnad"].sum(),
        "utdelning": resultat["utdelning"].sum(),
        "netto": resultat["netto"].sum(),
    }


def viktad_formel(vikt: float) -> str:
    """Formel med valfri vikt på värdet: 0 = bara oddsens sannolikhet, 1 = sannolikhet + värde."""
    return f"sannolikhet + {vikt} * värde"


def jämför_vikter(
    matcher: pd.DataFrame,
    omgångar: pd.DataFrame,
    vikter: list[float],
    antal_tecken_lista: list[int],
    minst_ett_per_match: bool = True,
    min_systemsannolikhet: float = 0.0,
) -> pd.DataFrame:
    """
    Kör backtesta för alla kombinationer av vikt och antal tecken.
    Returnerar en rad per kombination med vikt, antal_tecken och sammanfattningen.
    """
    return pd.DataFrame([
        {
            "vikt": vikt,
            "antal_tecken": n,
            **sammanfatta(backtesta(matcher, omgångar, n, viktad_formel(vikt), minst_ett_per_match,
                                    min_systemsannolikhet=min_systemsannolikhet)),
        }
        for vikt in vikter
        for n in antal_tecken_lista
    ])


def jämför(
    matcher: pd.DataFrame,
    omgångar: pd.DataFrame,
    antal_tecken_lista: list[int],
    formel: str = STANDARDFORMEL,
    minst_ett_per_match: bool = True,
    min_systemsannolikhet: float = 0.0,
) -> pd.DataFrame:
    """Kör backtesta för flera antal tecken och ställer sammanfattningarna bredvid varandra."""
    return pd.DataFrame([
        {"antal_tecken": n, **sammanfatta(backtesta(matcher, omgångar, n, formel, minst_ett_per_match,
                                                   min_systemsannolikhet=min_systemsannolikhet))}
        for n in antal_tecken_lista
    ]).set_index("antal_tecken")
