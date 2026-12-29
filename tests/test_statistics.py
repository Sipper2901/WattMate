"""Forbruget læst fra Home Assistants rigtige statistik."""

from datetime import timedelta

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.wattmate.usage import Usage


@pytest.fixture(autouse=True)
def _custom():
    """Databasen skal være klar før Home Assistant."""


def meta(entity, unit, *, counter):
    return {
        "statistic_id": entity, "source": "recorder", "name": None,
        "unit_of_measurement": unit, "unit_class": "energy" if counter else "power",
        "has_sum": counter,
        "mean_type": StatisticMeanType.NONE if counter else StatisticMeanType.ARITHMETIC,
    }  # fmt: skip


async def test_fra_databasen(recorder_mock, hass) -> None:
    await async_setup_component(hass, "homeassistant", {})
    now = dt_util.now()
    first = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=10)
    times = [first + timedelta(hours=i) for i in range(10)]
    # En tæller i Wh og en måler i watt, begge 0,5 kWh i timen
    async_import_statistics(
        hass,
        meta("sensor.taeller", "Wh", counter=True),
        [{"start": t, "state": 500.0 * i, "sum": 500.0 * i} for i, t in enumerate(times)],
    )
    async_import_statistics(
        hass,
        meta("sensor.watt", "W", counter=False),
        [{"start": t, "mean": 500.0, "min": 0, "max": 900} for t in times],
    )
    await async_wait_recording_done(hass)
    reader = Usage(hass)
    for _ in range(2):  # anden gang er de gamle timer husket
        found = await reader.hours(["sensor.taeller", "sensor.watt", "sensor.findes_ikke"], now)
        assert sum(found["sensor.taeller"].values()) == pytest.approx(4.5)
        assert sum(found["sensor.watt"].values()) == pytest.approx(5)
        assert found["sensor.findes_ikke"] == {}
