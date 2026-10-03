# Topptipset Datainsamlare

Automatiserad datainsamlare och analysverktyg för Svenska Spel Topptipset (Topptipset, Topptipset Extra och Topptipset Stryk).

Appen hämtar odds och Svenska folkets streckning strax före varje spelstopp, hämtar matchresultat och utdelning när omgången är avgjord, sparar allt i PostgreSQL och exporterar det till CSV/Excel. Med JupyterLab-notebookarna kan datan analyseras och strategier för system backtestas.

---

## Så fungerar det

```
Svenska Spel API ──► app (Docker) ──► PostgreSQL (Docker) ──► data/*.csv, data/topptipset.xlsx ──► JupyterLab
                        │
                        └──► logs/app.log
```

| När | Vad händer |
|-----|-----------|
| 5 min och 1 min före varje spelstopp | Odds och Svenska folket hämtas och sparas (`odds_fetched_at` sätts) |
| Varje timme + vid start | Resultat hämtas för omgångar efter spelstopp som saknar resultat. Försöker igen tills resultatet är publicerat. |
| Efter varje insamling/resultathämtning | Databasen exporteras till `data/` |
| Kl. 08:00 varje dag | Söker efter nya omgångar och schemalägger dem |

Databasen sparar **senaste** värdet per match – insamlingen 1 min före spelstopp skriver över den från 5 min före. Oddsrörelser över tid sparas alltså inte (bara startodds och slutodds).

---

## Drift på Raspberry Pi

Appen och databasen körs i Docker på Raspberry Pi:n (`192.168.1.114`) och startar automatiskt efter omstart (`restart: unless-stopped`). Alla kommandon körs i `~/TopptipsetOdds`.

```bash
docker compose ps                      # status – ska stå "Up", inte "Restarting"
docker compose up -d                   # starta (om den stoppats)
docker compose up -d --build app       # bygg om efter kodändringar – undvik precis före spelstopp
```

**Kör inte `python main.py` samtidigt som Docker-appen** – då schemaläggs och sparas allt dubbelt.

### Kontrollera att insamlingen fungerar

```bash
tail -f logs/app.log                   # följ loggen live (Ctrl+C avslutar)
grep ERROR logs/app.log                # bara fel
grep "Datainsamling klar" logs/app.log # lyckade insamlingar
```

Tider i loggen är i **UTC** (svensk sommartid = UTC + 2). Loggfilen roteras vid 5 MB, de 10 senaste sparas.

Säkrast är att titta i databasen – en lyckad omgång har 8 matcher:

```bash
docker compose exec db psql -U sportuser -d sportdb -c "SELECT d.draw_number, d.product_name, d.reg_close_time, d.odds_fetched_at, d.result_fetched_at, count(e.id) AS matcher FROM draws d LEFT JOIN draw_events e ON e.draw_id=d.id GROUP BY d.id ORDER BY d.reg_close_time DESC LIMIT 10;"
```

### Exporterade filer (`data/`)

| Fil | Innehåll |
|-----|----------|
| `topptipset.xlsx` | Excel med flikarna `matcher`, `draws`, `draw_events` (tider i svensk tid) |
| `matcher.csv` | **Använd denna.** En rad per match med omgångsnummer, spelstopp, odds, Svenska folket och resultat |
| `draws.csv` | En rad per omgång, inkl. antal vinnare och utdelning |
| `draw_events.csv` | Matcherna utan omgångsinfo (rådata) |

Allt sorteras på spelstopp → omgång → matchnummer. Filerna skrivs om helt vid varje export. Manuell export: `docker compose exec app python export.py --output data`.

Hämta Excelfilen till en annan dator: `scp dk@192.168.1.114:TopptipsetOdds/data/topptipset.xlsx .`

`data/` och `logs/` skrivs av containern och ägs därför av `root` – läsbara, men kräver `sudo` för att raderas.

---

## Databas

**`draws`** – en rad per omgång

| Kolumn | Betyder |
|--------|---------|
| `draw_number` | Svenska Spels omgångsnummer. Varje spelform har egen nummerserie (Topptipset ~4xxx, Extra ~18xx, Stryk ~9xx) |
| `product_name` | `Topptipset`, `Topptipset Extra` eller `Topptipset Stryk` |
| `reg_close_time` | Spelstopp |
| `winners`, `payout` | Antal med 8 rätt och utdelning per rad (1 kr) |
| `odds_fetched_at` | När omgången senast hämtades av oddsinsamlingen |
| `result_fetched_at` | När komplett resultat hämtades – tom = resultat saknas |

**`draw_events`** – en rad per match (8 per omgång)

| Kolumn | Betyder |
|--------|---------|
| `draw_id` | Pekar på `draws.id` (inte omgångsnumret) |
| `event_number` | Matchnummer 1–8 |
| `odds_one/x/two` | Odds vid senaste insamlingen |
| `start_odds_one/x/two` | Odds när omgången öppnade |
| `svenska_folket_one/x/two` | Svenska folkets streckning i procent |
| `outcome`, `score_home`, `score_away` | Rätt tecken (1/X/2) och slutresultat |
| `odds_fetched_at` | **När oddsen och Svenska folket hämtades** |

### Tre tidsstämplar – använd rätt

| Kolumn | Betyder | Sätts av |
|--------|---------|----------|
| `odds_fetched_at` | När oddsen hämtades | Bara oddsinsamlingen |
| `result_fetched_at` | När resultatet hämtades | Bara resultathämtningen |
| `updated_at` | När raden senast ändrades – av vad som helst | Automatiskt |

`updated_at` duger **inte** som oddstid – den ändras när resultatet sparas.

Nya kolumner läggs till automatiskt vid appstart via `NYA_KOLUMNER` i `database.py` utan att befintlig data påverkas.

### Kända luckor
- Omgång 4347–4361 (ca 21 sep – 2 okt 2026) saknas helt – appen samlade inte in då. Odds kan inte återskapas i efterhand.

---

## Analys i JupyterLab

```bash
pip install -r requirements-analys.txt   # första gången (i venv)
./starta_jupyter.sh
```

Öppna länken som skrivs ut – från en annan dator, byt `127.0.0.1` mot `192.168.1.114`. Kör allt med *Run → Run All Cells*. Avsluta med Ctrl+C. JupyterLab finns bara i venv, inte i Docker-imagen.

### `analys/topptipset_analys.ipynb` – översikt
Odds omräknade till sannolikhet, Svenska folket jämfört med oddsen, spelvärde i senaste omgången, oddsrörelser och utfall (hur ofta favoriter vinner, avkastning per spelvärde, utdelningar).

### `analys/formeltest.ipynb` – backtesta system
Bygger ett system per omgång av de högst rankade tecknen och räknar hur ofta det hade gett 8 rätt.

För varje tecken (1/X/2) på varje match:

| Begrepp | Beräkning |
|---------|-----------|
| `sannolikhet` | `1 / odds`, normaliserat så att 1+X+2 = 100 % (spelbolagets marginal, ca 4,5 %, borträknad) |
| `folket` | Svenska folkets streckning i procent |
| `värde` | `sannolikhet − folket` (positivt = understreckat) |
| `poäng` | Formeln – standard `sannolikhet + VIKT * värde` |

- **`VIKT`**: 0 = bara oddsen, 1 = sannolikhet + värde, 5 = mycket hårt mot värde. `FORMEL` kan också skrivas helt fritt med kolumnerna ovan och `odds`.
- **`ANTAL_TECKEN`**: systemet består av så många tecken (8 = en rad, 24 = alla). Antal rader blir produkten av antal tecken per match – 15 tecken ger 54–128 rader.
- **`MINST_ETT_PER_MATCH`**: först väljs bästa tecknet på varje match, sedan fylls resten på efter poäng. Annars kan en match bli utan tecken.
- **Kostnad** = rader × radpris (1 kr). **Utdelning** = verklig utdelning för 8 rätt (Topptipset betalar bara för 8 rätt). Din egen vinst antas inte påverka utdelningen.
- Avsnittet *Jämför vikter* testar vikt 0–5 × 12–18 tecken på en gång (ca 10 s).

**Tolka med försiktighet:** med ~100 omgångar avgör några enstaka träffar nettot. Titta på *antal 8 rätt* och på om ett resultat håller över närliggande vikter/antal tecken – en enstaka grön ruta är troligen slump.

Beräkningen finns i `analys/rader.py` och kan användas direkt:

```python
from rader import läs_data, backtesta, sammanfatta, jämför_vikter
matcher, omgångar = läs_data("../data")
sammanfatta(backtesta(matcher, omgångar, antal_tecken=15, formel="sannolikhet + värde"))
```

Notebookar som sparats efter körning innehåller körresultat och syns då som ändrade i `git status` – det är normalt.

---

## Utveckling

```bash
source venv/bin/activate                 # alltid – system-Python saknar paketen
pip install -r requirements.txt
pytest                                   # alla tester (SQLite i minnet + mockat API)
python -c "from ingest_service import kör_insamling; kör_insamling()"   # manuell insamling
python test.py                           # visa schemalagda jobb utan att starta appen
```

Konfiguration i `.env` (se `.env.example`):

| Variabel | Beskrivning |
|----------|-------------|
| `API_BASE_URL` | Omgångar: `https://api.spela.svenskaspel.se/draw/1/topptipsetfamily/draws` |
| `RESULTAT_BAS_URL` | Valfri. Resultat hämtas från `{RESULTAT_BAS_URL}/{produkt}/draws/{nr}/result` (standard `https://api.spela.svenskaspel.se/draw/1`) |
| `DATABASE_URL` | Sätts av `docker-compose.yml` i containern |
| `POSTGRES_USER/PASSWORD/DB` | Databasens inloggning |

**Paketversioner måste vara låsta** i `requirements.txt`. När SQLAlchemy inte var låst installerade en ombyggnad version 2.1, som kräver en annan databasdrivrutin, och appen kraschade i en loop.

### Projektstruktur

```
TopptipsetOdds/
├── main.py                  # Startpunkt – schemaläggning av insamling, resultat och export
├── fetch_service.py         # API-anrop: hamta_omgangar(), hamta_resultat()
├── ingest_service.py        # Sparar odds och Svenska folket – kör_insamling()
├── resultat_service.py      # Sparar resultat och utdelning – hamta_och_spara_resultat()
├── export.py                # Exporterar till data/ (CSV + Excel)
├── database.py              # Databasanslutning, init_db(), migrera_db() med NYA_KOLUMNER
├── models.py                # Tabellerna draws och draw_events
├── config.py                # Läser .env
├── test.py                  # Visar schemalagda jobb
├── analys/
│   ├── topptipset_analys.ipynb
│   ├── formeltest.ipynb
│   └── rader.py             # Systembygge och backtest
├── tests/                   # pytest (conftest.py sätter miljövariabler)
├── starta_jupyter.sh
├── requirements.txt         # Appens paket (låsta versioner)
├── requirements-analys.txt  # JupyterLab + matplotlib (bara venv)
├── Dockerfile, docker-compose.yml
├── data/                    # Exporterad data (ej i git)
└── logs/                    # app.log (ej i git)
```
