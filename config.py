# Konfigurationsmodul - läser inställningar från .env-filen
import os
from dotenv import load_dotenv

load_dotenv()

# URL till Svenska Spel Topptipset API
API_BASE_URL: str = os.environ["API_BASE_URL"]

# Bas-URL för resultat, t.ex. {RESULTAT_BAS_URL}/topptipset/draws/4363/result
RESULTAT_BAS_URL: str = os.environ.get("RESULTAT_BAS_URL", "https://api.spela.svenskaspel.se/draw/1")

# Anslutningssträng till PostgreSQL-databasen
DATABASE_URL: str = os.environ["DATABASE_URL"]
