# Topptipset Datainsamlare

Automatiserad datainsamlare för Svenska Spel Topptipset. Appen hämtar spelomgångar från Svenska Spels API och sparar matchdata, odds och speldistribution (Svenska folket) till en PostgreSQL-databas. Insamlingen sker automatiskt vid varje omgångs spelstopp via en inbyggd schemaläggare.

---

## Kom igång

### Förutsättningar
- Docker och Docker Compose
- Python 3.13
- VS Code med Dev Containers (valfritt)

### Installation

```bash
# 1. Starta databasen
docker compose up -d

# 2. Skapa och aktivera virtuell miljö
python -m venv venv
source venv/bin/activate

# 3. Installera beroenden
pip install -r requirements.txt
```

### Kör appen

```bash
# Starta appen med schemaläggning
python main.py

# Kör en manuell insamling direkt
python -c "from ingest_service import kör_insamling; kör_insamling()"

# Exportera databasen till CSV
python export.py

# Visa aktiva schemalagda jobb
python test.py
```

### Miljövariabler

Konfigureras i `.env`:

| Variabel | Beskrivning |
|----------|-------------|
| `API_BASE_URL` | URL till Svenska Spel Topptipset API |
| `DATABASE_URL` | PostgreSQL-anslutningssträng |

---

## Projektstruktur

```
Projekt1/
├── main.py               # Startpunkt — initierar DB och startar schemaläggaren
├── fetch_service.py      # Hämtar omgångar från Svenska Spel API
├── ingest_service.py     # Parsar API-svar och sparar till databasen
├── database.py           # Databasmotor och sessionfabrik (SQLAlchemy)
├── models.py             # ORM-modeller för draws och draw_events
├── config.py             # Läser miljövariabler från .env
├── export.py             # Exporterar databasen till CSV-filer
├── test.py               # Skript för att inspektera schemalagda jobb
├── requirements.txt      # Python-beroenden
├── docker-compose.yml    # PostgreSQL-databas via Docker
├── .env                  # Miljövariabler (ej versionshanterad)
├── tests/                # Enhetstester
├── .devcontainer/        # VS Code Dev Container-konfiguration
└── venv/                 # Virtuell Python-miljö (ej versionshanterad)
```

---

## Huvudfiler

### `main.py`
Applikationens startpunkt. Initierar databasen via `init_db()`, skapar en `BlockingScheduler` och anropar `schemalägg_omgångar()` för att lägga upp jobb per omgång. Lägger även till ett dagligt cron-jobb kl. 08:00 som söker efter nya omgångar. Håller processen igång tills den avbryts manuellt.

### `fetch_service.py`
Ansvarar för kommunikation med Svenska Spel API. Funktionen `hamta_omgangar()` gör ett HTTP GET-anrop och returnerar en lista med omgångs-dictionaries. Hanterar både API-svar på formaten `{"draws": [...]}` och `[...]` direkt.

### `ingest_service.py`
Tar emot rådata från `fetch_service` och sparar den till databasen. Huvudfunktionen `kör_insamling()` anropas av schemaläggaren. Internt används `_spara_omgang()` för att skapa eller uppdatera en omgång (upsert på `draw_number`) och `_spara_matchhandelse()` för varje match inom omgången. Vid fel på enskild omgång rullas den transaktionen tillbaka utan att stoppa övriga.

### `database.py`
Skapar SQLAlchemy-motorn (`engine`) med anslutning till PostgreSQL, inklusive `client_encoding=utf8` för korrekt hantering av specialtecken. Exponerar `SessionLocal` (sessionfabrik) och `Base` (basklass för modeller). Funktionen `init_db()` skapar alla tabeller om de inte redan finns.

### `models.py`
Definierar två databastabeller:

- **`draws`** — En rad per spelomgång. Innehåller omgångsnummer, produktnamn, status, öppnings- och stängningstid samt omsättning.
- **`draw_events`** — En rad per match inom en omgång. Innehåller lag, liga, matchstart, odds (1/X/2), startoddsen och Svenska folkets speldistribution i procent.

### `config.py`
Läser `API_BASE_URL` och `DATABASE_URL` från `.env` via `python-dotenv`. Används av övriga moduler för att undvika hårdkodade värden.

### `export.py`
Exporterar tabellerna `draws` och `draw_events` till UTF-8-kodade CSV-filer med pandas. Tar emot en valfri `--output`-katalog som argument, annars sparas filerna i aktuell katalog.

### `test.py`
Hjälpskript för att inspektera schemaläggaren utan att starta appen. Skapar en scheduler, anropar `schemalägg_omgångar()` och skriver ut alla inlagda jobb med sina triggers.

---

## Undermappar

### `tests/`
Enhetstester skrivna med `pytest`. Använder mockade HTTP-svar och databassessioner för att testa logiken isolerat utan beroende av nätverket eller en riktig databas.

| Fil | Testar |
|-----|--------|
| `test_fetch_service.py` | `hamta_omgangar()` — API-anrop, felhantering, svarsformat |
| `test_ingest_service.py` | `kör_insamling()` — sparning, upsert-logik, felhantering |

Kör testerna med:
```bash
pytest
```

### `.devcontainer/`
Konfiguration för VS Code Dev Containers. Innehåller `devcontainer.json` (miljöinställningar, extensions) och en `docker-compose.yml` som startar upp databasen automatiskt när containern öppnas.

### `venv/`
Projektets virtuella Python-miljö med alla installerade paket. Skapas lokalt och ska **inte** versionshanteras. Aktiveras med `source venv/bin/activate`.
