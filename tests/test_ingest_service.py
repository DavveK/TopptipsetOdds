# Tester för ingest_service - använder SQLite i minnet för att slippa PostgreSQL
import pytest
from unittest.mock import patch
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import database
from database import Base
from models import Draw, DrawEvent
from ingest_service import kör_insamling, _parse_odds, _spara_omgang, _spara_matchhandelse


# Exempeldata för tester
MOCK_OMGANG = {
    "productName": "Topptipset",
    "drawNumber": 9999,
    "drawState": "Open",
    "regOpenTime": "2026-03-30T07:00:00+02:00",
    "regCloseTime": "2026-04-04T14:59:00+02:00",
    "currentNetSale": "100000,00",
    "drawEvents": [
        {
            "eventNumber": 1,
            "eventDescription": "Hammarby - Mjällby",
            "cancelled": False,
            "match": {
                "matchId": 12345,
                "matchStart": "2026-04-04T15:00:00+02:00",
                "status": "Inte startat",
                "participants": [
                    {"type": "home", "name": "Hammarby", "shortName": "HAM"},
                    {"type": "away", "name": "Mjällby", "shortName": "MJÄ"},
                ],
                "league": {"name": "Allsvenskan"},
            },
            "odds": {"one": "2,10", "x": "3,70", "two": "3,75"},
            "startOdds": {"one": "2,10", "x": "3,40", "two": "3,40"},
            "svenskaFolket": {"one": "38", "x": "31", "two": "31"},
        }
    ],
}


@pytest.fixture()
def in_memory_session(monkeypatch):
    """Skapar en tillfällig SQLite-databas i minnet för varje test."""
    test_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(bind=test_engine)

    # Ersätt SessionLocal globalt med testsessionen
    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(database, "SessionLocal", TestSession)

    with TestSession() as session:
        yield session


# --- Tester för _parse_odds ---

def test_parse_odds_konverterar_komma():
    """Verifierar att odds med komma konverteras korrekt."""
    assert _parse_odds("2,10") == pytest.approx(2.10)


def test_parse_odds_hanterar_none():
    """Verifierar att None returneras för None-värden."""
    assert _parse_odds(None) is None


def test_parse_odds_hanterar_ogiltigt_varde():
    """Verifierar att None returneras för ogiltiga strängar."""
    assert _parse_odds("ej_ett_tal") is None


# --- Tester för _spara_omgang ---

def test_spara_omgang_skapar_ny_post(in_memory_session):
    """Verifierar att en ny omgång skapas i databasen."""
    draw = _spara_omgang(in_memory_session, MOCK_OMGANG)
    in_memory_session.flush()

    assert draw.draw_number == 9999
    assert draw.product_name == "Topptipset"
    assert draw.draw_state == "Open"


def test_spara_omgang_uppdaterar_befintlig(in_memory_session):
    """Verifierar att en befintlig omgång uppdateras istället för att dupliceras."""
    _spara_omgang(in_memory_session, MOCK_OMGANG)
    in_memory_session.flush()

    # Ändra state och spara igen
    modifierad = {**MOCK_OMGANG, "drawState": "Closed"}
    draw2 = _spara_omgang(in_memory_session, modifierad)
    in_memory_session.flush()

    # Ska fortfarande vara en post i databasen
    antal = in_memory_session.query(Draw).count()
    assert antal == 1
    assert draw2.draw_state == "Closed"


# --- Tester för _spara_matchhandelse ---

def test_spara_matchhandelse_sparar_korrekt(in_memory_session):
    """Verifierar att matchdata sparas korrekt."""
    draw = _spara_omgang(in_memory_session, MOCK_OMGANG)
    in_memory_session.flush()

    handelse = MOCK_OMGANG["drawEvents"][0]
    _spara_matchhandelse(in_memory_session, draw, handelse)
    in_memory_session.flush()

    event = in_memory_session.query(DrawEvent).first()
    assert event is not None
    assert event.event_description == "Hammarby - Mjällby"
    assert event.home_team == "Hammarby"
    assert event.away_team == "Mjällby"
    assert event.league_name == "Allsvenskan"
    assert float(event.odds_one) == pytest.approx(2.10)
    assert event.svenska_folket_one == 38


# --- Integrationstester för kör_insamling ---

def test_kör_insamling_sparar_till_databas(in_memory_session, monkeypatch):
    """Verifierar att kör_insamling sparar omgångar och matcher till databasen."""
    import ingest_service

    monkeypatch.setattr(ingest_service, "hamta_omgangar", lambda: [MOCK_OMGANG])
    monkeypatch.setattr(
        ingest_service,
        "SessionLocal",
        lambda: in_memory_session,
    )

    # Ersätt context manager-beteendet för sessionen
    class FakeContextSession:
        def __enter__(self_inner):
            return in_memory_session

        def __exit__(self_inner, *args):
            in_memory_session.commit()

    monkeypatch.setattr(ingest_service, "SessionLocal", FakeContextSession)

    kör_insamling()

    draws = in_memory_session.query(Draw).all()
    assert len(draws) == 1
    assert draws[0].draw_number == 9999

    events = in_memory_session.query(DrawEvent).all()
    assert len(events) == 1
    assert events[0].event_description == "Hammarby - Mjällby"

    # Oddsinsamlingen ska sätta tiden då oddsen hämtades
    assert draws[0].odds_fetched_at is not None
    assert events[0].odds_fetched_at is not None


def test_kör_insamling_hanterar_api_fel(monkeypatch, capsys):
    """Verifierar att kör_insamling hanterar API-fel utan att krascha."""
    import ingest_service

    def kasta_fel():
        raise ConnectionError("Nätverksfel")

    monkeypatch.setattr(ingest_service, "hamta_omgangar", kasta_fel)

    # Ska inte kasta undantag
    kör_insamling()
