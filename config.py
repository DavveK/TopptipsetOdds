# Konfigurationsmodul - läser inställningar från .env-filen
import os
from dotenv import load_dotenv

load_dotenv()

# URL till Svenska Spel Topptipset API
API_BASE_URL: str = os.environ["API_BASE_URL"]

# Anslutningssträng till PostgreSQL-databasen
DATABASE_URL: str = os.environ["DATABASE_URL"]
