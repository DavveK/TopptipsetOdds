# Databasmotor och session-factory för SQLAlchemy
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config import DATABASE_URL

# Skapa databasmotorn med connection pool
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"client_encoding": "utf8"})

# Session-fabrik för databasoperationer
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    """Basklass som alla SQLAlchemy-modeller ärver från."""
    pass


def init_db() -> None:
    """Skapar alla tabeller i databasen om de inte redan finns."""
    from models import Draw, DrawEvent  # noqa: F401 - importeras för sidoeffekt
    Base.metadata.create_all(bind=engine)


# Kolumner som lagts till efter att tabellerna skapades:
# (tabell, kolumn, typ, kolumn att kopiera startvärde från eller None)
NYA_KOLUMNER = [
    # updated_at har hittills bara ändrats av oddsinsamlingen och är därför oddstiden
    ("draws", "odds_fetched_at", "TIMESTAMP WITH TIME ZONE", "updated_at"),
    ("draw_events", "odds_fetched_at", "TIMESTAMP WITH TIME ZONE", "updated_at"),
    ("draws", "winners", "INTEGER", None),
    ("draws", "payout", "NUMERIC(12, 2)", None),
    ("draws", "result_fetched_at", "TIMESTAMP WITH TIME ZONE", None),
    ("draw_events", "outcome", "VARCHAR(8)", None),
    ("draw_events", "score_home", "INTEGER", None),
    ("draw_events", "score_away", "INTEGER", None),
]


def migrera_db() -> None:
    """Lägger till saknade kolumner och constraints utan att förstöra befintlig data."""
    with engine.connect() as conn:
        # Lägg till nya kolumner om de saknas. Startvärdet kopieras bara
        # när kolumnen skapas, så att befintliga värden aldrig skrivs över.
        for tabell, kolumn, typ, startvärde_från in NYA_KOLUMNER:
            finns = conn.execute(text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_name = :tabell AND column_name = :kolumn"
            ), {"tabell": tabell, "kolumn": kolumn}).scalar()
            if finns:
                continue
            conn.execute(text(f"ALTER TABLE {tabell} ADD COLUMN {kolumn} {typ}"))
            if startvärde_från:
                conn.execute(text(f"UPDATE {tabell} SET {kolumn} = {startvärde_från}"))

        # Lägg till uq_draw_event om den saknas
        finns = conn.execute(text(
            "SELECT 1 FROM pg_constraint WHERE conname = 'uq_draw_event'"
        )).scalar()
        if not finns:
            conn.execute(text(
                "ALTER TABLE draw_events ADD CONSTRAINT uq_draw_event UNIQUE (draw_id, event_number)"
            ))

        # Lägg till partiellt unikt index för match_id om det saknas
        finns = conn.execute(text(
            "SELECT 1 FROM pg_indexes WHERE indexname = 'uq_draw_match'"
        )).scalar()
        if not finns:
            conn.execute(text(
                "CREATE UNIQUE INDEX uq_draw_match ON draw_events (draw_id, match_id) WHERE match_id IS NOT NULL"
            ))

        conn.commit()
