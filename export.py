# Exporterar databasens tabeller till CSV-filer för vidare analys
import argparse
from pathlib import Path

import pandas as pd

from database import engine


def exportera(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    for tabell in ["draws", "draw_events"]:
        df = pd.read_sql_table(tabell, con=engine)
        sökväg = output_dir / f"{tabell}.csv"
        df.to_csv(sökväg, index=False, encoding="utf-8")
        print(f"Exporterade {len(df)} rader → {sökväg}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Exportera databasen till CSV")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("."),
        help="Katalog där CSV-filerna sparas (standard: nuvarande katalog)",
    )
    args = parser.parse_args()
    exportera(args.output)
