"""Clima e posição de uma cidade (Open-Meteo, sem chave)."""
import json
from urllib.parse import urlencode
from urllib.request import urlopen


def _get(url, params):
    with urlopen(url + "?" + urlencode(params), timeout=10) as r:
        return json.load(r)


def consultar(cidade: str, lat: str = "", lon: str = "") -> dict:
    if lat and lon:
        c = {"latitude": float(lat), "longitude": float(lon), "name": "sua localização"}
    else:
        cidade = str(cidade or "").strip()[:80]
        achados = _get("https://geocoding-api.open-meteo.com/v1/search",
                       {"name": cidade, "count": 1, "language": "pt"}).get("results") if cidade else None
        if not achados:
            return {"erro": f"Não encontrei a cidade {cidade}."}
        c = achados[0]
    previsao = _get("https://api.open-meteo.com/v1/forecast",
                 {"latitude": c["latitude"], "longitude": c["longitude"],
                  "current": "temperature_2m,apparent_temperature", "timezone": "auto",
                  "daily": "precipitation_probability_max", "forecast_days": 1})
    agora = previsao["current"]
    return {"cidade": c["name"], "regiao": c.get("admin1", ""), "lat": c["latitude"], "lon": c["longitude"],
            "temp": agora["temperature_2m"], "sensacao": agora["apparent_temperature"],
            "chuva": previsao["daily"]["precipitation_probability_max"][0]}
