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


def migrera_db() -> None:
    """Lägger till saknade constraints utan att förstöra befintlig data."""
    with engine.connect() as conn:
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
