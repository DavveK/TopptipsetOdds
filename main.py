# Startpunkt för applikationen - initierar databasen och startar APScheduler
import logging
import os
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.date import DateTrigger

from database import init_db, migrera_db
from export import exportera
from fetch_service import hamta_omgangar
from ingest_service import kör_insamling
from resultat_service import hamta_och_spara_resultat
from logging.handlers import RotatingFileHandler
from pathlib import Path

# Konfigurera loggning - till terminalen och till logs/app.log
# (roteras vid 5 MB, de 10 senaste filerna sparas)
loggmapp = "logs"
os.makedirs(loggmapp, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        RotatingFileHandler(
            os.path.join(loggmapp, "app.log"),
            maxBytes=5 * 1024 * 1024,
            backupCount=10,
            encoding="utf-8",
        ),
    ],
)
logger = logging.getLogger(__name__)

# Mapp dit insamlad data exporteras efter varje insamling
EXPORTMAPP = Path("data")


def exportera_säkert() -> None:
    """Exporterar databasen till CSV och Excel utan att kasta undantag."""
    try:
        exportera(EXPORTMAPP)
    except Exception as fel:
        # En misslyckad export får inte stoppa schemaläggningen
        logger.error("Fel vid export till fil: %s", fel)


def insamling_med_export() -> None:
    """Kör insamlingen och exporterar sedan databasen till CSV och Excel."""
    kör_insamling()
    exportera_säkert()


def resultat_med_export() -> None:
    """Hämtar resultat för avslutade omgångar och exporterar om något nytt sparades."""
    if hamta_och_spara_resultat() > 0:
        exportera_säkert()


def schemalägg_omgångar(scheduler: BlockingScheduler) -> None:
    """
    Hämtar alla öppna omgångar och schemalägger ett insamlingsjobb
    per omgång baserat på dess spelstopp (regCloseTime).
    """
    logger.info("Hämtar öppna omgångar för schemaläggning...")

    try:
        omgangar = hamta_omgangar()
    except Exception as fel:
        logger.error("Kunde inte hämta omgångar för schemaläggning: %s", fel)
        return

    nu = datetime.now(tz=timezone.utc)

    för_schemalagda = 0
    for omgang in omgangar:
        draw_number = omgang.get("drawNumber")
        spelstopp_str = omgang.get("regCloseTime")

        if not spelstopp_str:
            logger.warning("Omgång #%s saknar regCloseTime, hoppar över.", draw_number)
            continue

        spelstopp = datetime.fromisoformat(spelstopp_str).astimezone(timezone.utc)

        # Schelägg bara omgångar vars spelstopp är i framtiden
        if spelstopp <= nu:
            logger.info(
                "Omgång #%d har redan passerat spelstopp (%s), hämtar direkt.",
                draw_number,
                spelstopp.isoformat(),
            )
            insamling_med_export()
            continue

        jobb_id = f"insamling_omgang_{draw_number}"
        jobb_id_fore = f"insamling_omgang_{draw_number}_fore"

        # Undvik dubbletter om jobbet redan är schemalagt
        if scheduler.get_job(jobb_id):
            logger.debug("Jobb %s redan schemalagt, hoppar över.", jobb_id)
            continue

        # Körning 5 minuter före spelstopp
        fem_min_fore = spelstopp - timedelta(minutes=5)
        if fem_min_fore > nu:
            scheduler.add_job(
                func=insamling_med_export,
                trigger=DateTrigger(run_date=fem_min_fore),
                id=jobb_id_fore,
                name=f"Insamling omgång #{draw_number} 5 min före spelstopp",
                misfire_grace_time=60,
            )

        # Körning 1 minut före spelstopp
        en_min_fore = spelstopp - timedelta(minutes=1)
        if en_min_fore > nu:
            scheduler.add_job(
                func=insamling_med_export,
                trigger=DateTrigger(run_date=en_min_fore),
                id=jobb_id,
                name=f"Insamling omgång #{draw_number} 1 min före spelstopp",
                misfire_grace_time=60,
            )
        logger.info(
            "Schemalagt insamlingsjobb för omgång #%d vid %s (5 min och 1 min före)",
            draw_number,
            spelstopp.isoformat(),
        )
        för_schemalagda += 1

    logger.info("%d nya omgång(ar) schemalagda.", för_schemalagda)


def main() -> None:
    """Initierar databasen, kör en initial insamling och startar schedulern."""
    logger.info("Startar applikationen...")

    # Skapa databastabeller och kör migreringar om de saknas
    init_db()
    migrera_db()
    logger.info("Databasen initierad.")

    scheduler = BlockingScheduler(timezone="Europe/Stockholm")

    # Schemalägg omgångar baserat på deras spelstopp
    schemalägg_omgångar(scheduler)

    # Daglig omsökning efter nya omgångar (kl. 08:00)
    scheduler.add_job(
        func=lambda: schemalägg_omgångar(scheduler),
        trigger="cron",
        hour=8,
        minute=0,
        id="daglig_omsökning",
        name="Daglig omsökning efter nya omgångar",
    )

    # Resultathämtning varje timme, första gången direkt vid start
    scheduler.add_job(
        func=resultat_med_export,
        trigger="interval",
        hours=1,
        next_run_time=datetime.now(tz=timezone.utc),
        id="resultathämtning",
        name="Hämtning av resultat för avslutade omgångar",
    )

    logger.info("Scheduler startad. Väntar på schemalagda jobb...")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Applikationen avslutad.")


if __name__ == "__main__":
    main()
