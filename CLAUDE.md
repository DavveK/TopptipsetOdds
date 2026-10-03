# CLAUDE.md

## Projektbeskrivning
Datainsamlare för Svenska Spel Topptipset. Hämtar spelomgångar från Svenska Spel API och sparar odds, matchdata och speldistribution (Svenska folket) till PostgreSQL. Schemaläggning sker automatiskt baserat på respektive omgångs spelstopp.

## Arkitektur

| Fil | Ansvar |
|-----|--------|
| `main.py` | Startpunkt — initierar DB och startar APScheduler |
| `fetch_service.py` | Hämtar omgångar och resultat från Svenska Spel API (`hamta_omgangar()`, `hamta_resultat()`) |
| `ingest_service.py` | Parsar API-svar och sparar till DB (`kör_insamling()`) |
| `resultat_service.py` | Hämtar matchresultat för avslutade omgångar (`hamta_och_spara_resultat()`) |
| `database.py` | SQLAlchemy engine, SessionLocal, `init_db()`, `migrera_db()` |
| `models.py` | ORM-modeller: `draws` och `draw_events` |
| `export.py` | Exporterar matcher, draws och draw_events till CSV och Excel i `data/` (körs automatiskt efter varje insamling) |
| `analys/topptipset_analys.ipynb` | Jupyter-notebook som analyserar `data/matcher.csv` (odds mot Svenska folket) |
| `analys/rader.py` + `analys/formeltest.ipynb` | Bygger system av de N högst rankade tecknen enligt en formel (t.ex. `sannolikhet + värde`) och backtestar mot historiska resultat |
| `config.py` | Läser miljövariabler från `.env` |

## Databastabeller
- `draws` — en rad per spelomgång (omgångsnummer, spelstopp, omsättning, antal vinnare och utdelning m.m.). `result_fetched_at` är NULL tills komplett resultat hämtats. Unik constraint: `draw_number`.
- `draw_events` — en rad per match inom en omgång (lag, odds, Svenska folket, resultat `outcome`/`score_home`/`score_away` m.m.). Unika constraints: `(draw_id, event_number)` och `(draw_id, match_id)` (partiellt, WHERE match_id IS NOT NULL). Samma match kan förekomma i flera omgångar men aldrig två gånger i samma omgång.

`migrera_db()` körs automatiskt vid appstart och lägger till kolumner (`NYA_KOLUMNER`) och constraints om de saknas (idempotent). Nya kolumner i modellerna måste även läggas till i `NYA_KOLUMNER`.

**Tidsstämplar:** `odds_fetched_at` (i båda tabellerna) = när odds/Svenska folket hämtades, sätts *bara* av `ingest_service`. `result_fetched_at` = när resultatet hämtades. `updated_at` uppdateras automatiskt (`onupdate`) vid *varje* ändring och duger därför inte som oddstid.

## Schemaläggning
- Jobb 5 min före spelstopp per omgång
- Jobb vid spelstopp per omgång
- Daglig omsökning kl. 08:00 efter nya omgångar
- Resultathämtning varje timme (och direkt vid start) för omgångar efter spelstopp som saknar resultat. Resultat-API: `https://api.spela.svenskaspel.se/draw/1/{produkt}/draws/{nr}/result` (404 tills resultatet är publicerat)

## Körinstruktioner

```bash
# Starta databasen
# I dev-containern (Codespaces/VS Code) — PostgreSQL körs direkt i containern, inte via Docker:
service postgresql start

# Med Docker (lokal maskin eller server):
# docker compose up -d

# Aktivera venv (måste göras varje session)
source venv/bin/activate

# Installera beroenden (första gången)
pip install -r requirements.txt

# Kör appen
python main.py

# Manuell insamling
python -c "from ingest_service import kör_insamling; kör_insamling()"

# Exportera till CSV
python export.py

# Analys i JupyterLab (installera först: pip install -r requirements-analys.txt)
./starta_jupyter.sh

# Visa schemalagda jobb
python test.py
```

## Kodinstruktioner
- Använd alltid svenska kommentarer och variabelnamn
- Följ befintliga namnkonventioner (snake_case, svenska substantiv)
- Kör tester efter ändringar: `pytest`

## Kända fallgropar
- **Kör alltid via venv** — system-Python saknar paketen, ger ModuleNotFoundError
- **UTF-8** — `connect_args={"client_encoding": "utf8"}` krävs i `create_engine()` för att hantera specialtecken i lagnamn
- **APScheduler `next_run_time`** — är `None` innan schedulern startats, använd `jobb.trigger` istället

## Nästa steg
- Skapa `Dockerfile` och uppdatera `docker-compose.yml` med en `app`-tjänst så appen kan driftsättas på en server och köra kontinuerligt oavsett lokal dator
