"""Smoke tests for the initial project configuration."""

from pathlib import Path

import yaml

from airsense import __version__

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_package_version() -> None:
    """Verify that the AirSense package is installed."""
    assert __version__ == "0.1.0"


def test_city_configuration() -> None:
    """Verify the expected geographic coverage."""
    config_path = PROJECT_ROOT / "configs" / "cities.yaml"

    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)

    cities = config["cities"]

    assert config["country"]["code"] == "BA"
    assert len(cities) == 10

    city_ids = {city["id"] for city in cities}

    assert city_ids == {
        "sarajevo",
        "tuzla",
        "zenica",
        "banja_luka",
        "mostar",
        "vitez",
        "travnik",
        "bihac",
        "visoko",
        "kakanj",
    }


def test_city_coordinates() -> None:
    """Verify that all coordinates are within valid ranges."""
    config_path = PROJECT_ROOT / "configs" / "cities.yaml"

    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)

    for city in config["cities"]:
        assert -90 <= city["latitude"] <= 90
        assert -180 <= city["longitude"] <= 180


def test_source_configuration() -> None:
    """Verify the initial source configuration."""
    config_path = PROJECT_ROOT / "configs" / "sources.yaml"

    with config_path.open(encoding="utf-8") as file:
        config = yaml.safe_load(file)

    sources = config["sources"]

    assert sources["open_meteo_air_quality"]["enabled"] is True
    assert sources["open_meteo_air_quality"]["data_type"] == "modelled"
    assert len(sources["open_meteo_air_quality"]["hourly_variables"]) == 6

    assert sources["openaq"]["enabled"] is False
    assert sources["eea"]["enabled"] is False
