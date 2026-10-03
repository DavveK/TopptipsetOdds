# Tester för resultat_service - använder SQLite i minnet och mockade API-svar
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import resultat_service
from database import Base
from fetch_service import hamta_resultat, produktnamn_till_url
from models import Draw, DrawEvent


# Exempel på ett resultatsvar från API:et
MOCK_RESULTAT = {
    "events": [
        {"eventNumber": 1, "outcome": "2", "outcomeScore": {"home": 0, "away": 1}},
        {"eventNumber": 2, "outcome": "X", "outcomeScore": {"home": 1, "away": 1}},
    ],
    "distribution": [{"winDiv": 0, "winners": 31, "amount": "3742,00", "name": "8 rätt"}],
}


@pytest.fixture()
def session(monkeypatch):
    """SQLite-databas i minnet som ersätter SessionLocal i resultat_service."""
    test_engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=test_engine)
    TestSession = sessionmaker(bind=test_engine)
    monkeypatch.setattr(resultat_service, "SessionLocal", TestSession)
    with TestSession() as s:
        yield s


def _skapa_omgång(session, draw_number: int, spelstopp: datetime, antal_matcher: int = 2) -> Draw:
    draw = Draw(
        draw_number=draw_number,
        product_name="Topptipset",
        draw_state="Closed",
        reg_open_time=spelstopp - timedelta(days=2),
        reg_close_time=spelstopp,
    )
    for nummer in range(1, antal_matcher + 1):
        draw.events.append(DrawEvent(event_number=nummer, event_description=f"Match {nummer}"))
    session.add(draw)
    session.commit()
    return draw


# --- fetch_service ---

def test_produktnamn_till_url():
    assert produktnamn_till_url("Topptipset") == "topptipset"
    assert produktnamn_till_url("Topptipset Extra") == "topptipsetextra"
    assert produktnamn_till_url("Topptipset Stryk") == "topptipsetstryk"


def test_hamta_resultat_returnerar_none_vid_404():
    svar = MagicMock(status_code=404)
    with patch("fetch_service.httpx.get", return_value=svar) as mock_get:
        assert hamta_resultat("Topptipset Extra", 1850) is None
    assert mock_get.call_args[0][0].endswith("/topptipsetextra/draws/1850/result")


def test_hamta_resultat_returnerar_resultat():
    svar = MagicMock(status_code=200)
    svar.json.return_value = {"result": MOCK_RESULTAT}
    with patch("fetch_service.httpx.get", return_value=svar):
        assert hamta_resultat("Topptipset", 4363) == MOCK_RESULTAT


# --- resultat_service ---

def test_sparar_komplett_resultat(session, monkeypatch):
    _skapa_omgång(session, 4363, datetime.now(tz=timezone.utc) - timedelta(days=1))
    monkeypatch.setattr(resultat_service, "hamta_resultat", lambda produkt, nummer: MOCK_RESULTAT)

    assert resultat_service.hamta_och_spara_resultat() == 1

    session.expire_all()
    draw = session.query(Draw).one()
    assert draw.result_fetched_at is not None
    assert draw.winners == 31
    assert float(draw.payout) == 3742.00
    matcher = sorted(draw.events, key=lambda e: e.event_number)
    assert [(m.outcome, m.score_home, m.score_away) for m in matcher] == [("2", 0, 1), ("X", 1, 1)]


def test_ej_publicerat_resultat_försöks_igen(session, monkeypatch):
    _skapa_omgång(session, 4364, datetime.now(tz=timezone.utc) - timedelta(hours=1))
    monkeypatch.setattr(resultat_service, "hamta_resultat", lambda produkt, nummer: None)

    assert resultat_service.hamta_och_spara_resultat() == 0
    session.expire_all()
    assert session.query(Draw).one().result_fetched_at is None


def test_ofullständigt_resultat_markeras_inte_klart(session, monkeypatch):
    # Tre matcher i databasen men bara två i resultatet
    _skapa_omgång(session, 4365, datetime.now(tz=timezone.utc) - timedelta(hours=1), antal_matcher=3)
    monkeypatch.setattr(resultat_service, "hamta_resultat", lambda produkt, nummer: MOCK_RESULTAT)

    assert resultat_service.hamta_och_spara_resultat() == 0
    session.expire_all()
    draw = session.query(Draw).one()
    assert draw.result_fetched_at is None
    assert sum(1 for e in draw.events if e.outcome) == 2


def test_hoppar_över_omgångar_före_spelstopp(session, monkeypatch):
    _skapa_omgång(session, 4366, datetime.now(tz=timezone.utc) + timedelta(days=1))
    anrop = []
    monkeypatch.setattr(resultat_service, "hamta_resultat", lambda produkt, nummer: anrop.append(nummer))

    assert resultat_service.hamta_och_spara_resultat() == 0
    assert anrop == []


def test_api_fel_stoppar_inte_övriga_omgångar(session, monkeypatch):
    igår = datetime.now(tz=timezone.utc) - timedelta(days=1)
    _skapa_omgång(session, 1, igår - timedelta(days=1))
    _skapa_omgång(session, 2, igår)

    def hämta(produkt, nummer):
        if nummer == 1:
            raise ConnectionError("Nätverksfel")
        return MOCK_RESULTAT

    monkeypatch.setattr(resultat_service, "hamta_resultat", hämta)
    assert resultat_service.hamta_och_spara_resultat() == 1


def test_resultat_skriver_inte_över_oddstiden(session, monkeypatch):
    """odds_fetched_at ska vara kvar som tiden då oddsen hämtades."""
    oddstid = datetime(2026, 10, 1, 12, 0, tzinfo=timezone.utc)
    draw = _skapa_omgång(session, 4363, datetime.now(tz=timezone.utc) - timedelta(days=1))
    draw.odds_fetched_at = oddstid
    for event in draw.events:
        event.odds_fetched_at = oddstid
    session.commit()

    monkeypatch.setattr(resultat_service, "hamta_resultat", lambda produkt, nummer: MOCK_RESULTAT)
    assert resultat_service.hamta_och_spara_resultat() == 1

    session.expire_all()
    draw = session.query(Draw).one()
    # SQLite sparar tider utan tidszon
    assert draw.odds_fetched_at.replace(tzinfo=timezone.utc) == oddstid
    assert all(e.odds_fetched_at.replace(tzinfo=timezone.utc) == oddstid for e in draw.events)
