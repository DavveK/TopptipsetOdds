# Hämtar matchresultat för avslutade omgångar och sparar dem till databasen
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from database import SessionLocal
from fetch_service import hamta_resultat
from ingest_service import _parse_odds
from models import Draw

logger = logging.getLogger(__name__)


def _omgångar_utan_resultat(session: Session) -> list[Draw]:
    """Returnerar omgångar vars spelstopp har passerat men som saknar komplett resultat."""
    nu = datetime.now(tz=timezone.utc)
    utan_resultat = (
        session.query(Draw)
        .filter(Draw.result_fetched_at.is_(None))
        .order_by(Draw.reg_close_time)
        .all()
    )
    # Jämförelsen görs i Python - SQLite (i testerna) sparar tider utan tidszon
    return [
        draw for draw in utan_resultat
        if draw.reg_close_time.replace(tzinfo=draw.reg_close_time.tzinfo or timezone.utc) < nu
    ]


def _spara_resultat(draw: Draw, resultat: dict) -> bool:
    """
    Sparar resultatet på omgången och dess matcher.
    Returnerar True om alla matcher fick ett resultat (omgången är komplett).
    """
    matcher = {event.event_number: event for event in draw.events}

    for händelse in resultat.get("events", []):
        event = matcher.get(händelse.get("eventNumber"))
        if event is None:
            logger.warning(
                "Omgång #%d: match %s finns inte i databasen, hoppar över.",
                draw.draw_number,
                händelse.get("eventNumber"),
            )
            continue

        event.outcome = händelse.get("outcome") or None
        ställning = händelse.get("outcomeScore") or {}
        event.score_home = ställning.get("home")
        event.score_away = ställning.get("away")

    # Högsta vinstgruppen (winDiv 0 = 8 rätt)
    for vinstgrupp in resultat.get("distribution", []):
        if vinstgrupp.get("winDiv") == 0:
            draw.winners = vinstgrupp.get("winners")
            draw.payout = _parse_odds(vinstgrupp.get("amount"))

    return bool(matcher) and all(event.outcome for event in matcher.values())


def hamta_och_spara_resultat() -> int:
    """
    Hämtar resultat för alla avslutade omgångar som saknar resultat.
    Omgångar vars resultat inte är publicerat än försöks igen vid nästa körning.
    Returnerar antalet omgångar som fick komplett resultat.
    """
    antal_klara = 0

    with SessionLocal() as session:
        omgångar = _omgångar_utan_resultat(session)
        if not omgångar:
            logger.info("Inga omgångar väntar på resultat.")
            return 0

        logger.info("Hämtar resultat för %d omgång(ar)...", len(omgångar))

        for draw in omgångar:
            try:
                resultat = hamta_resultat(draw.product_name, draw.draw_number)
            except Exception as fel:
                logger.error("Fel vid hämtning av resultat för omgång #%d: %s", draw.draw_number, fel)
                continue

            if resultat is None:
                logger.info("Resultat för %s #%d är inte publicerat än.", draw.product_name, draw.draw_number)
                continue

            try:
                with session.begin_nested():  # savepoint per omgång
                    if _spara_resultat(draw, resultat):
                        draw.result_fetched_at = datetime.now(tz=timezone.utc)
                        antal_klara += 1
                    else:
                        logger.info("Resultat för omgång #%d är inte komplett än.", draw.draw_number)
            except Exception as fel:
                logger.error("Fel vid sparning av resultat för omgång #%d: %s", draw.draw_number, fel)

        session.commit()

    logger.info("Resultathämtning klar. %d omgång(ar) fick komplett resultat.", antal_klara)
    return antal_klara
