# Hämtar rådata från Svenska Spel Topptipset API
import httpx

from config import API_BASE_URL, RESULTAT_BAS_URL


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


def produktnamn_till_url(produktnamn: str) -> str:
    """Översätter produktnamn till API:ets namn, t.ex. 'Topptipset Extra' -> 'topptipsetextra'."""
    return produktnamn.lower().replace(" ", "")


def hamta_resultat(produktnamn: str, draw_number: int) -> dict | None:
    """
    Hämtar resultatet för en omgång från Svenska Spel API.
    Returnerar None om resultatet inte är publicerat än (404).
    Kastar ett undantag vid andra fel.
    """
    url = f"{RESULTAT_BAS_URL}/{produktnamn_till_url(produktnamn)}/draws/{draw_number}/result"
    svar = httpx.get(url, timeout=10)
    if svar.status_code == 404:
        return None
    svar.raise_for_status()
    return svar.json().get("result")
