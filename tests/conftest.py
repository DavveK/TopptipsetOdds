# Gemensam testkonfiguration - körs av pytest innan testfilerna importeras
import os

# config.py kräver miljövariablerna. Testerna använder SQLite i minnet och mockade
# API-anrop, så värdena används aldrig - de behöver bara finnas.
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("API_BASE_URL", "https://api.spela.svenskaspel.se/draw/1/topptipsetfamily/draws")
