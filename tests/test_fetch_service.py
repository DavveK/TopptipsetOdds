# Tester för fetch_service - använder mockad HTTP för att undvika riktiga API-anrop
import pytest
import httpx
from unittest.mock import patch, MagicMock

from fetch_service import hamta_omgangar


# Exempeldata som liknar ett riktigt API-svar
MOCK_SVAR = {
    "draws": [
        {
            "productName": "Topptipset",
            "drawNumber": 4052,
            "drawState": "Open",
            "regOpenTime": "2026-03-30T07:00:00+02:00",
            "regCloseTime": "2026-04-04T14:59:00+02:00",
            "currentNetSale": "533977,00",
            "drawEvents": [
                {
                    "eventNumber": 1,
                    "eventDescription": "Hammarby - Mjällby",
                    "cancelled": False,
                    "match": {
                        "matchId": 84624,
                        "matchStart": "2026-04-04T15:00:00+02:00",
                        "status": "Inte startat",
                        "participants": [
                            {"type": "home", "name": "Hammarby", "shortName": "HAM"},
                            {"type": "away", "name": "Mjällby", "shortName": "MJÄ"},
                        ],
                        "league": {"name": "Allsvenskan"},
                    },
                    "odds": {"one": "2,10", "x": "3,70", "two": "3,75"},
                    "startOdds": {"one": "2,10", "x": "3,40", "two": "3,40"},
                    "svenskaFolket": {"one": "38", "x": "31", "two": "31"},
                }
            ],
        }
    ]
}


def test_hamta_omgangar_returnerar_lista():
    """Verifierar att omgångslistan returneras korrekt vid lyckat API-anrop."""
    mock_response = MagicMock()
    mock_response.json.return_value = MOCK_SVAR
    mock_response.raise_for_status.return_value = None

    with patch("fetch_service.httpx.get", return_value=mock_response):
        resultat = hamta_omgangar()

    assert isinstance(resultat, list)
    assert len(resultat) == 1
    assert resultat[0]["drawNumber"] == 4052
    assert resultat[0]["productName"] == "Topptipset"


def test_hamta_omgangar_hanterar_lista_direkt():
    """Verifierar att API-svar som är en lista direkt (utan 'draws'-nyckel) fungerar."""
    mock_response = MagicMock()
    mock_response.json.return_value = MOCK_SVAR["draws"]  # Lista direkt
    mock_response.raise_for_status.return_value = None

    with patch("fetch_service.httpx.get", return_value=mock_response):
        resultat = hamta_omgangar()

    assert len(resultat) == 1


def test_hamta_omgangar_kastar_vid_http_fel():
    """Verifierar att ett undantag kastas vid HTTP-fel (t.ex. 500)."""
    with patch("fetch_service.httpx.get") as mock_get:
        mock_get.return_value.raise_for_status.side_effect = httpx.HTTPStatusError(
            "Server error", request=MagicMock(), response=MagicMock()
        )
        with pytest.raises(httpx.HTTPStatusError):
            hamta_omgangar()


def test_hamta_omgangar_returnerar_tom_lista_om_inga_omgangar():
    """Verifierar att en tom lista returneras om API:et inte har några omgångar."""
    mock_response = MagicMock()
    mock_response.json.return_value = {"draws": []}
    mock_response.raise_for_status.return_value = None

    with patch("fetch_service.httpx.get", return_value=mock_response):
        resultat = hamta_omgangar()

    assert resultat == []
