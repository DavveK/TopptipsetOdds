# Hämtar rådata från Svenska Spel Topptipset API
import httpx

from config import API_BASE_URL


def hamta_omgangar() -> list[dict]:
    """
    Hämtar alla öppna spelomgångar från Svenska Spel API.
    Returnerar en lista med omgångs-dictionaries.
    Kastar ett undantag om anropet misslyckas.
    """
    svar = httpx.get(API_BASE_URL, timeout=10)
    svar.raise_for_status()

    data = svar.json()

    # API:et returnerar antingen {"draws": [...]} eller en lista direkt
    if isinstance(data, dict):
        return data.get("draws", [])
    return data
