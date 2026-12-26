"""Previsão do tempo para cidades do Brasil pela Open-Meteo. Não exige chave."""

from typing import Any
from urllib.parse import urlencode

from pydantic import field_validator

from backend.integrations.connectors.places import STATES, parse_place, plain
from backend.integrations.contracts import (
    Arguments,
    Connector,
    Fetch,
    Limit,
    Reading,
    not_found,
    within,
)

_DAILY = {
    "temperature_2m_max": "max_c",
    "temperature_2m_min": "min_c",
    "precipitation_sum": "rain_mm",
    "precipitation_probability_max": "rain_chance_pct",
    "wind_speed_10m_max": "wind_kmh",
}


class WeatherArguments(Arguments):
    city: str
    days: int

    @field_validator("city")
    @classmethod
    def brazilian_city(cls, value: str) -> str:
        try:
            place = parse_place(value)
        except ValueError:
            place = None
        if place is None or place.city is None:
            raise ValueError("use Cidade/UF, como Campinas/SP")
        return " ".join(value.split())

    @field_validator("days")
    @classmethod
    def short_forecast(cls, value: int) -> int:
        return within(value, 1, 14)


def read(arguments: WeatherArguments, fetch: Fetch) -> Reading:
    place = parse_place(arguments.city)
    assert place.city and place.state  # noqa: S101 (garantido por WeatherArguments)
    search: Any = fetch.json(
        "https://geocoding-api.open-meteo.com/v1/search",
        {"name": place.city, "count": "20", "language": "pt", "countryCode": "BR"},
    )
    state = STATES[place.state][1]
    found = next(
        (
            item
            for item in search.get("results", [])
            if plain(item["name"]) == plain(place.city) and plain(item["admin1"]) == plain(state)
        ),
        None,
    )
    if found is None:
        raise not_found(f"A Open-Meteo não encontrou {place.city} em {state}.")
    query = {
        "latitude": str(found["latitude"]),
        "longitude": str(found["longitude"]),
        "daily": ",".join(_DAILY),
        "timezone": "auto",
        "forecast_days": str(arguments.days),
    }
    url = f"https://api.open-meteo.com/v1/forecast?{urlencode(query)}"
    raw: Any = fetch.json(url)
    daily = raw["daily"]
    return Reading(
        data={
            "city": f"{found['name']}/{place.state}",
            "timezone": raw["timezone"],
            "days": [
                {
                    "date": day,
                    **{name: daily[variable][index] for variable, name in _DAILY.items()},
                }
                for index, day in enumerate(daily["time"])
            ],
        },
        raw={"place": found, "forecast": raw},
        source_url=url,
        warnings=["É uma previsão de modelo; a incerteza cresce depois de alguns dias."],
    )


CONNECTOR = Connector(
    id="open_meteo",
    version=1,
    name="Open-Meteo",
    provides="Previsão do tempo para cidades do Brasil",
    tool="weather_forecast",
    tool_label="Consultar a previsão do tempo",
    tool_description="Previsão diária para `city` (Cidade/UF) nos próximos `days` dias (1 a 14).",
    arguments=WeatherArguments,
    read=read,
    probe=WeatherArguments(city="São Paulo/SP", days=1),
    hosts=("geocoding-api.open-meteo.com", "api.open-meteo.com"),
    cache_seconds=3600,
    # Cada leitura faz até dois acessos; a fonte aceita 600 por minuto e 10 mil por dia.
    limits=(Limit(60, 60), Limit(4000, 86_400)),
    attribution="Dados meteorológicos: Open-Meteo.com (CC BY 4.0)",
    terms="Gratuito só para uso não comercial, com crédito (CC BY 4.0).",
    terms_url="https://open-meteo.com/en/terms",
)
