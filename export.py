# Exporterar databasens tabeller till CSV- och Excel-filer för vidare analys
import argparse
import logging
import os
from pathlib import Path

import pandas as pd

from database import engine

logger = logging.getLogger(__name__)

TABELLER = ["draws", "draw_events"]
EXCELFIL = "topptipset.xlsx"


def _skriv_atomiskt(sökväg: Path, skriv) -> None:
    """
    Skriver först till en temporär fil och byter sedan namn, så att en läsare
    aldrig ser en halvskriven fil om exporten avbryts.
    """
    temporär = sökväg.with_name(f".{sökväg.stem}.tmp{sökväg.suffix}")
    skriv(temporär)
    os.replace(temporär, sökväg)


def _utan_tidszon(df: pd.DataFrame) -> pd.DataFrame:
    """Excel klarar inte tidszoner - konvertera till svensk tid utan tidszon."""
    df = df.copy()
    for kolumn in df.columns:
        if isinstance(df[kolumn].dtype, pd.DatetimeTZDtype):
            df[kolumn] = df[kolumn].dt.tz_convert("Europe/Stockholm").dt.tz_localize(None)
    return df


def _sorterade_tabeller(draws: pd.DataFrame, draw_events: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """
    Sorterar tabellerna i tidsordning (spelstopp, omgång, matchnummer) och
    skapar tabellen 'matcher' där varje match står tillsammans med sin omgång.
    """
    draws = draws.sort_values(["reg_close_time", "draw_number"]).reset_index(drop=True)

    # Koppla varje match till sin omgång via draw_id -> draws.id
    omgångsfält = draws[["id", "draw_number", "product_name", "reg_close_time"]].rename(
        columns={"id": "draw_id"}
    )
    matcher = omgångsfält.merge(draw_events, on="draw_id", how="inner")
    matcher = matcher.sort_values(["reg_close_time", "draw_number", "event_number"])

    # draw_events i samma ordning som matcher
    draw_events = draw_events.set_index("id").loc[matcher["id"]].reset_index()

    # Omgångsfälten först, interna id-kolumner bort och updated_at sist
    matcher = matcher.drop(columns=["id", "draw_id"]).reset_index(drop=True)
    matcher = matcher[[k for k in matcher.columns if k != "updated_at"] + ["updated_at"]]

    return {"matcher": matcher, "draws": draws, "draw_events": draw_events}


def exportera(output_dir: Path) -> None:
    """
    Exporterar matcher, draws och draw_events till var sin CSV-fil
    samt till en Excelfil med en flik per tabell.
    """
    output_dir.mkdir(parents=True, exist_ok=True)

    tabelldata = _sorterade_tabeller(
        *(pd.read_sql_table(tabell, con=engine) for tabell in TABELLER)
    )

    # CSV - utf-8-sig gör att åäö visas rätt i Excel, pandas läser den som vanligt
    for tabell, df in tabelldata.items():
        sökväg = output_dir / f"{tabell}.csv"
        _skriv_atomiskt(
            sökväg, lambda fil, df=df: df.to_csv(fil, index=False, encoding="utf-8-sig")
        )
        logger.info("Exporterade %d rader → %s", len(df), sökväg)

    # Excel - en flik per tabell
    def skriv_excel(fil: Path) -> None:
        with pd.ExcelWriter(fil, engine="openpyxl") as excel:
            for tabell, df in tabelldata.items():
                _utan_tidszon(df).to_excel(excel, sheet_name=tabell, index=False)

    sökväg = output_dir / EXCELFIL
    _skriv_atomiskt(sökväg, skriv_excel)
    logger.info("Exporterade %d tabeller → %s", len(tabelldata), sökväg)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description="Exportera databasen till CSV och Excel")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("."),
        help="Katalog där filerna sparas (standard: nuvarande katalog)",
    )
    args = parser.parse_args()
    exportera(args.output)
