# Väljer ut relevanta fält ur API-svaret och sparar till databasen
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from database import SessionLocal
from fetch_service import hamta_omgangar
from models import Draw, DrawEvent

logger = logging.getLogger(__name__)


def _parse_odds(varde: str | None) -> float | None:
    """Konverterar odds-sträng med komma till float, t.ex. '2,10' -> 2.10."""
    if not varde:
        return None
    try:
        return float(varde.replace(",", "."))
    except ValueError:
        return None


def _spara_omgang(session: Session, omgang: dict) -> Draw:
    """
    Skapar eller uppdaterar en spelomgång i databasen.
    Använder draw_number som unik nyckel (upsert-logik).
    """
    draw_number = omgang["drawNumber"]

    # Hämta befintlig omgång eller skapa ny
    draw = session.query(Draw).filter_by(draw_number=draw_number).first()
    if draw is None:
        draw = Draw(draw_number=draw_number)
        session.add(draw)
        logger.info("Ny omgång skapad: %s #%d", omgang.get("productName"), draw_number)
    else:
        logger.debug("Uppdaterar befintlig omgång #%d", draw_number)

    # Uppdatera fält
    draw.product_name = omgang.get("productName", "")
    draw.draw_state = omgang.get("drawState", "")
    draw.reg_open_time = datetime.fromisoformat(omgang["regOpenTime"]).astimezone(timezone.utc)
    draw.reg_close_time = datetime.fromisoformat(omgang["regCloseTime"]).astimezone(timezone.utc)
    draw.current_net_sale = omgang.get("currentNetSale")
    draw.odds_fetched_at = datetime.now(tz=timezone.utc)

    return draw


def _spara_matchhandelse(session: Session, draw: Draw, handelse: dict) -> None:
    """
    Skapar eller uppdaterar en matchhändelse inom en spelomgång.
    Använder draw_id + event_number som unik nyckel.
    """
    event_number = handelse["eventNumber"]

    # Hämta befintlig händelse eller skapa ny
    event = (
        session.query(DrawEvent)
        .filter_by(draw_id=draw.id, event_number=event_number)
        .first()
    )
    if event is None:
        event = DrawEvent(draw=draw, event_number=event_number)
        session.add(event)

    # Grundläggande fält
    event.event_description = handelse.get("eventDescription", "")
    event.cancelled = handelse.get("cancelled", False)

    # Matchdetaljer
    match = handelse.get("match", {})
    event.match_id = match.get("matchId")
    event.match_status = match.get("status")

    if match_start := match.get("matchStart"):
        event.match_start = datetime.fromisoformat(match_start).astimezone(timezone.utc)

    # Lag från participants-listan
    for deltagare in match.get("participants", []):
        if deltagare.get("type") == "home":
            event.home_team = deltagare.get("name")
            event.home_team_short = deltagare.get("shortName")
        elif deltagare.get("type") == "away":
            event.away_team = deltagare.get("name")
            event.away_team_short = deltagare.get("shortName")

    # Liga
    if liga := match.get("league"):
        event.league_name = liga.get("name")

    # Aktuella odds
    odds = handelse.get("odds", {})
    event.odds_one = _parse_odds(odds.get("one"))
    event.odds_x = _parse_odds(odds.get("x"))
    event.odds_two = _parse_odds(odds.get("two"))

    # Startoddsen
    start_odds = handelse.get("startOdds", {})
    event.start_odds_one = _parse_odds(start_odds.get("one"))
    event.start_odds_x = _parse_odds(start_odds.get("x"))
    event.start_odds_two = _parse_odds(start_odds.get("two"))

    # Svenska folket - speldistribution i procent
    svenska_folket = handelse.get("svenskaFolket", {})
    if svenska_folket:
        try:
            event.svenska_folket_one = int(svenska_folket.get("one", 0))
            event.svenska_folket_x = int(svenska_folket.get("x", 0))
            event.svenska_folket_two = int(svenska_folket.get("two", 0))
        except (ValueError, TypeError):
            pass

    event.odds_fetched_at = datetime.now(tz=timezone.utc)


def kör_insamling() -> None:
    """
    Huvudfunktion som hämtar alla öppna omgångar och sparar till databasen.
    Anropas direkt av APScheduler vid spelstopp.
    """
    logger.info("Startar datainsamling från Svenska Spel API...")

    try:
        omgangar = hamta_omgangar()
    except Exception as fel:
        logger.error("Fel vid hämtning från API: %s", fel)
        return

    if not omgangar:
        logger.info("Inga öppna omgångar hittades.")
        return

    with SessionLocal() as session:
        for omgang in omgangar:
            try:
                with session.begin_nested():  # savepoint per omgång
                    draw = _spara_omgang(session, omgang)
                    session.flush()  # Genererar draw.id innan vi sparar händelserna

                    for handelse in omgang.get("drawEvents", []):
                        _spara_matchhandelse(session, draw, handelse)

            except Exception as fel:
                logger.error(
                    "Fel vid sparning av omgång #%s: %s",
                    omgang.get("drawNumber"),
                    fel,
                )
                continue  # begin_nested() rullar automatiskt tillbaka till savepoint

        session.commit()
        logger.info("Datainsamling klar. %d omgång(ar) bearbetade.", len(omgangar))
