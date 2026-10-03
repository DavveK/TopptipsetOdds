# SQLAlchemy-modeller för spelomgångar och matchhändelser
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Boolean, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Draw(Base):
    """Representerar en spelomgång (t.ex. Topptipset v14)."""

    __tablename__ = "draws"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Omgångsnummer från Svenska Spel (unikt per omgång)
    draw_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)

    # Produktnamn, t.ex. "Topptipset" eller "Stryktipset"
    product_name: Mapped[str] = mapped_column(String(64), nullable=False)

    # Omgångens status, t.ex. "Open" eller "Closed"
    draw_state: Mapped[str] = mapped_column(String(32), nullable=False)

    # Tidpunkt då omgången öppnar för spel
    reg_open_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Spelstopp - styr när datainsamlingen schemalägges
    reg_close_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Omsättning för omgången
    current_net_sale: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Tidpunkt då omgången senast hämtades av oddsinsamlingen
    # (sätts bara av ingest_service, till skillnad från updated_at)
    odds_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Resultat: antal vinnare och utdelning för högsta vinstgruppen (8 rätt)
    winners: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payout: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)

    # Tidpunkt då komplett resultat hämtades - None betyder att resultat saknas
    result_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Tidpunkt då posten senast uppdaterades i databasen
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(tz=timezone.utc), onupdate=lambda: datetime.now(tz=timezone.utc)
    )

    # Relation till matchhändelser i omgången
    events: Mapped[list["DrawEvent"]] = relationship(
        "DrawEvent", back_populates="draw", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Draw {self.product_name} #{self.draw_number} [{self.draw_state}]>"


class DrawEvent(Base):
    """Representerar en match inom en spelomgång."""

    __tablename__ = "draw_events"
    __table_args__ = (
        UniqueConstraint("draw_id", "event_number", name="uq_draw_event"),
        UniqueConstraint("draw_id", "match_id", name="uq_draw_match"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Referens till spelomgången
    draw_id: Mapped[int] = mapped_column(Integer, ForeignKey("draws.id"), nullable=False)

    # Matchens löpnummer inom omgången (1-13 för Topptipset)
    event_number: Mapped[int] = mapped_column(Integer, nullable=False)

    # Beskrivning, t.ex. "Hammarby - Mjällby"
    event_description: Mapped[str] = mapped_column(String(256), nullable=False)

    # Unikt matchid från Svenska Spel
    match_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Matchstart
    match_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Matchstatus, t.ex. "Inte startat", "Pågående", "Avslutad"
    match_status: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Om matchen är inställd
    cancelled: Mapped[bool] = mapped_column(Boolean, default=False)

    # Hemmalag
    home_team: Mapped[str | None] = mapped_column(String(128), nullable=True)
    home_team_short: Mapped[str | None] = mapped_column(String(16), nullable=True)

    # Bortalag
    away_team: Mapped[str | None] = mapped_column(String(128), nullable=True)
    away_team_short: Mapped[str | None] = mapped_column(String(16), nullable=True)

    # Liga
    league_name: Mapped[str | None] = mapped_column(String(128), nullable=True)

    # Aktuella odds vid senaste hämtningen
    odds_one: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    odds_x: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    odds_two: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)

    # Startoddsen när omgången öppnade
    start_odds_one: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    start_odds_x: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    start_odds_two: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)

    # Svenska folket - speldistribution i procent
    svenska_folket_one: Mapped[int | None] = mapped_column(Integer, nullable=True)
    svenska_folket_x: Mapped[int | None] = mapped_column(Integer, nullable=True)
    svenska_folket_two: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Tidpunkt då odds och Svenska folket senast hämtades
    # (sätts bara av ingest_service, till skillnad från updated_at)
    odds_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Resultat: rätt tecken ("1", "X" eller "2") och slutresultat
    outcome: Mapped[str | None] = mapped_column(String(8), nullable=True)
    score_home: Mapped[int | None] = mapped_column(Integer, nullable=True)
    score_away: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Tidpunkt då posten senast uppdaterades
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(tz=timezone.utc), onupdate=lambda: datetime.now(tz=timezone.utc)
    )

    # Relation tillbaka till spelomgången
    draw: Mapped["Draw"] = relationship("Draw", back_populates="events")

    def __repr__(self) -> str:
        return f"<DrawEvent #{self.event_number}: {self.event_description}>"
