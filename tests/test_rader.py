# Tester för analys/rader.py - bygger system per tecken och backtestar
import pandas as pd
import pytest

from analys.rader import backtesta, jämför, sammanfatta, systemtext, tecken_tabell, välj_tecken


def _omgång(draw_number: int, utfall: list[str]) -> pd.DataFrame:
    """Åtta matcher där 1 alltid är favorit och folket streckar X högt på match 1."""
    rader = []
    for nummer, rätt_tecken in enumerate(utfall, start=1):
        rader.append({
            "draw_number": draw_number,
            "event_number": nummer,
            "event_description": f"Match {nummer}",
            "odds_one": 2.0, "odds_x": 4.0, "odds_two": 4.0,
            "svenska_folket_one": 50, "svenska_folket_x": 25, "svenska_folket_two": 25,
            "outcome": rätt_tecken,
        })
    # Match 1: X är understreckat (oddsen 25 %, folket 10 %)
    rader[0].update(svenska_folket_one=65, svenska_folket_x=10, svenska_folket_two=25)
    return pd.DataFrame(rader)


OMGÅNGAR = pd.DataFrame({
    "draw_number": [1, 2],
    "product_name": ["Topptipset", "Topptipset"],
    "payout": [1000.0, 500.0],
})


def test_tecken_tabell_räknar_värde_och_poäng():
    tabell = tecken_tabell(_omgång(1, ["1"] * 8))
    assert len(tabell) == 24
    tecken = tabell[(tabell["event_number"] == 1) & (tabell["tecken"] == "X")].iloc[0]
    assert tecken["sannolikhet"] == pytest.approx(25.0)
    assert tecken["värde"] == pytest.approx(15.0)
    assert tecken["poäng"] == pytest.approx(40.0)  # sannolikhet + värde


def test_egen_formel():
    tabell = tecken_tabell(_omgång(1, ["1"] * 8), formel="sannolikhet")
    assert (tabell["poäng"] == tabell["sannolikhet"]).all()


def test_välj_tecken_tar_högst_rankade():
    tabell = tecken_tabell(_omgång(1, ["1"] * 8))
    valda = välj_tecken(tabell, 9)
    # Ettan på alla matcher plus det understreckade krysset på match 1
    assert systemtext(valda) == "1X 1 1 1 1 1 1 1"


def test_minst_ett_per_match():
    tabell = tecken_tabell(_omgång(1, ["1"] * 8))
    tabell.loc[tabell["event_number"] == 8, "poäng"] = -100  # match 8 rankas sist
    assert systemtext(välj_tecken(tabell, 8, minst_ett_per_match=True)).split()[-1] == "1"
    assert systemtext(välj_tecken(tabell, 8, minst_ett_per_match=False)).split()[-1] == "-"


def test_backtesta_räknar_8_rätt_kostnad_och_utdelning():
    matcher = pd.concat([_omgång(1, ["X"] + ["1"] * 7), _omgång(2, ["2"] + ["1"] * 7)])
    resultat = backtesta(matcher, OMGÅNGAR, antal_tecken=9).set_index("omgång")

    assert resultat.loc[1, "8_rätt"]
    assert resultat.loc[1, "rader"] == 2
    assert resultat.loc[1, "utdelning"] == 1000.0
    assert not resultat.loc[2, "8_rätt"]
    assert resultat.loc[2, "rätt"] == 7
    assert resultat.loc[2, "utdelning"] == 0.0

    s = sammanfatta(resultat)
    assert (s["8_rätt"], s["kostnad"], s["netto"]) == (1, 4.0, 996.0)


def test_omgång_utan_resultat_hoppas_över():
    matcher = _omgång(1, ["1"] * 7 + [None])
    assert backtesta(matcher, OMGÅNGAR, antal_tecken=8).empty


def test_jämför_flera_antal_tecken():
    # Med 8 tecken väljs krysset på match 1 (poäng 40 mot ettans 35) - ettan kommer med först vid 9
    matcher = _omgång(1, ["1"] * 8)
    jämförelse = jämför(matcher, OMGÅNGAR, [8, 9])
    assert list(jämförelse["8_rätt"]) == [0, 1]


def test_viktad_formel():
    from analys.rader import viktad_formel
    tabell = tecken_tabell(_omgång(1, ["1"] * 8), formel=viktad_formel(0))
    assert (tabell["poäng"] == tabell["sannolikhet"]).all()
    tabell = tecken_tabell(_omgång(1, ["1"] * 8), formel=viktad_formel(2.5))
    assert (tabell["poäng"] == tabell["sannolikhet"] + 2.5 * tabell["värde"]).all()


def test_jämför_vikter_ger_alla_kombinationer():
    from analys.rader import jämför_vikter
    # Vikt 0: ettan på match 1 vinner (bara sannolikhet). Vikt 1: krysset (understreckat) väljs.
    matcher = _omgång(1, ["X"] + ["1"] * 7)
    test = jämför_vikter(matcher, OMGÅNGAR, [0, 1], [8, 9]).set_index(["vikt", "antal_tecken"])
    assert len(test) == 4
    assert test.loc[(0, 8), "8_rätt"] == 0
    assert test.loc[(1, 8), "8_rätt"] == 1



def test_systemsannolikhet():
    # 9 tecken: 1X på match 1 (50 + 25 = 75 %), ettan (50 %) på övriga sju matcher
    matcher = _omgång(1, ["X"] + ["1"] * 7)
    resultat = backtesta(matcher, OMGÅNGAR, antal_tecken=9)
    assert resultat.loc[0, "systemsannolikhet"] == pytest.approx(0.75 * 0.5 ** 7)


def test_min_systemsannolikhet_hoppar_över_omgångar():
    # Omgång 1: 1X på match 1 -> 0.75 * 0.5^7 ≈ 0.0059. Omgång 2: samma system
    matcher = pd.concat([_omgång(1, ["X"] + ["1"] * 7), _omgång(2, ["1"] * 8)])
    resultat = backtesta(matcher, OMGÅNGAR, antal_tecken=9, min_systemsannolikhet=0.01).set_index("omgång")

    assert not resultat.loc[1, "spelad"]
    assert not resultat.loc[1, "8_rätt"]  # rätt system, men omgången spelades inte
    assert resultat.loc[1, "kostnad"] == 0
    assert resultat.loc[1, "netto"] == 0

    s = sammanfatta(resultat)
    assert (s["omgångar"], s["spelade"], s["8_rätt"]) == (2, 0, 0)

    resultat = backtesta(matcher, OMGÅNGAR, antal_tecken=9, min_systemsannolikhet=0.005)
    assert resultat["spelad"].all()
