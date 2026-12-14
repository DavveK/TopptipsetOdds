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
Jobben anropar `insamling_med_export()` / `resultat_med_export()` i `main.py`, som exporterar till `data/` efteråt.
- Jobb 5 min före spelstopp per omgång
- Jobb 1 min före spelstopp per omgång
- Daglig omsökning kl. 08:00 efter nya omgångar
- Resultathämtning varje timme (och direkt vid start) för omgångar efter spelstopp som saknar resultat. Resultat-API: `https://api.spela.svenskaspel.se/draw/1/{produkt}/draws/{nr}/result` (404 tills resultatet är publicerat)

## Drift
Produktion = Docker (`app` + `db`) på en Raspberry Pi (192.168.1.114, aarch64), användaren `dk`. Användaren är inte van vid terminalen – ge färdiga kommandon och förklara.
- Bygga om: `docker compose up -d --build app` – inte nära ett spelstopp. Kontrollera efteråt med `docker compose ps app` (ska vara `Up`, inte `Restarting`) och `tail logs/app.log`.
- **Kör aldrig `python main.py` lokalt samtidigt som Docker-appen** – dubbla jobb.
- Loggar: `logs/app.log` (UTC, roteras). `docker compose logs --since` fungerar inte på Pi:n – använd loggfilen.
- Testa migreringar/resultatlogik mot en **kopia** av databasen: `createdb sportdb_test` + `pg_dump sportdb | psql sportdb_test` i db-containern, `DATABASE_URL=postgresql+psycopg2://sportuser:<lösen>@localhost:5432/sportdb_test`, ta bort med `dropdb` efteråt.
- JupyterLab startas av användaren (`./starta_jupyter.sh`) – lyssnar på nätverket, starta inte själv.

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
- Kör tester efter ändringar: `pytest` (`tests/conftest.py` sätter miljövariablerna)
- Notebookar: kör dem med `jupyter nbconvert --to notebook --execute <fil> --output-dir <scratchpad>` för att verifiera. Användaren kör och sparar notebookarna i JupyterLab – de innehåller då körresultat och egna parametrar. Committa inte dem utan att fråga; committa en ren version (utan utdata, standardparametrar) via `git hash-object` + `git update-index --cacheinfo` så att användarens lokala fil lämnas orörd.

## Analysverktyg (`analys/`)
- Data läses från `data/matcher.csv` och `data/draws.csv` (exporten), inte från databasen.
- `rader.py`: per tecken `sannolikhet` (1/odds normaliserat till 100 %), `folket`, `värde = sannolikhet - folket`, `poäng = df.eval(formel)`, standard `sannolikhet + VIKT * värde`. System = de N högst rankade tecknen, med `minst_ett_per_match` först bästa tecknet per match. Beräkningen är vektoriserad över alla omgångar (`_markera_valda`) – en loop per omgång var för långsam på Pi:n.
- `systemsannolikhet` = systemets chans till 8 rätt enligt oddsen (produkten över matcherna av de valda tecknens summerade sannolikhet, 0–1). Med `min_systemsannolikhet` i `backtesta`/`jämför`/`jämför_vikter` hoppas omgångar under gränsen över (`spelad = False`, ingen kostnad/vinst). Det gäller hela systemet, inte enskilda rader.
- Utdelning = `draws.payout` (per 1-kronorsrad, 8 rätt). Topptipset har bara vinstgruppen 8 rätt.

## Kända fallgropar
- **Kör alltid via venv** — system-Python saknar paketen, ger ModuleNotFoundError
- **UTF-8** — `connect_args={"client_encoding": "utf8"}` krävs i `create_engine()` för att hantera specialtecken i lagnamn
- **APScheduler `next_run_time`** — är `None` innan schedulern startats, använd `jobb.trigger` istället
- **Låsta versioner** — alla paket i `requirements.txt` ska ha `==`. Olåst SQLAlchemy blev 2.1 vid ombygge, som kräver psycopg 3 för `postgresql://`, och appen kraschade i en loop.
- **`updated_at` är inte oddstiden** — använd `odds_fetched_at` (se Tidsstämplar).
- **`draw_number` är unikt över alla spelformer** — men Topptipset/Extra/Stryk har egna nummerserier (4xxx/18xx/9xx). Krockar inte i dag, men sparningen misslyckas om två spelformer får samma nummer. Resultat-API:t kräver produkt + nummer (`produktnamn_till_url()`).
- **Bara senaste värdet sparas** — insamlingen 1 min före spelstopp skriver över den från 5 min före. Ingen oddshistorik.
- **Lucka i datan** — omgång 4347–4361 (ca 21 sep – 2 okt 2026) saknas helt.
- **`data/` och `logs/` ägs av root** (skrivs av containern).

## Möjliga nästa steg
- Spara varje insamling som egen rad för att kunna följa oddsrörelser (i dag skrivs värdena över)
- `draw_number` unikt per (produkt, nummer) i stället för bara nummer
- nbstripout så att notebookarnas körresultat inte syns som ändringar i git
