"""Danske elpriser: svarene fra Strømligning og Adressevælgeren."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.wattmate import danish

DK = ZoneInfo("Europe/Copenhagen")


def cost(total):
    return {"value": total / 1.25, "vat": total / 5, "total": total, "unit": "kr/kWh"}


def record(date, resolution="15m", total=0.531695):
    """Som svaret så ud 28. december 2026."""
    return {
        "date": date,
        "resolution": resolution,
        "price": cost(total),
        "details": {
            "electricity": cost(0.229127),
            "surcharge": cost(0.039),
            "transmission": {"systemTariff": cost(0.09), "netTariff": cost(0.05375)},
            "electricityTax": cost(0.01),
            "distribution": cost(0.109818),
        },
    }


def test_priser_og_dele() -> None:
    rows = [record("2026-12-28T23:00:00.000Z"), record("2026-12-28T23:15:00.000Z")]
    slots, parts = danish.prices({"prices": rows})
    first = datetime(2026, 12, 28, 23, tzinfo=UTC)
    assert list(slots) == [first, first + timedelta(minutes=15)]
    assert sum(parts[first].values()) == pytest.approx(slots[first], abs=1e-4)
    assert parts[first]["state"] == pytest.approx(0.14375)
    slots, _ = danish.prices({"prices": [record("2026-12-28T23:00:00.000Z", "1h")]})
    assert len(slots) == 4


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        {"prices": 3},
        {"prices": [1, {}, {"date": "x"}]},
        {"prices": [record("2026-12-28T23:00:00")]},
        {"prices": [record("2026-12-28T23:00:00Z", total=float("nan"))]},
        {"prices": [{**record("2026-12-28T23:00:00Z"), "forecast": True}]},
    ],
)
def test_priser_der_ikke_dur(data) -> None:
    assert danish.prices(data) == ({}, {})


def test_elselskaber() -> None:
    def product(**x):
        base = {"id": "v_a", "name": "A", "productType": "variable"}
        return {**base, "consumptionSurcharge": 0.0312, "subscriptionMonthly": 23.2, **x}

    rows = [
        {"name": "Tom", "products": []},
        {
            "name": "Vind",
            "products": [
                product(),
                product(id="v_b", name="B", productType="fixed", fixedPriceKind="period"),
                product(id="v_c", name="C", productType="fixed", consumptionSurcharge=None),
                product(id="v_d", productType="production"),
                product(id="../x"),
            ],
        },
    ]
    (firm,) = danish.companies(rows)
    a, b, c = firm["products"]
    assert a["surcharge"] == 0.039 and a["monthly"] == 29 and not a["fixed"]
    assert b["fixed"] and not b["ask"] and c["ask"] and c["surcharge"] == 0
    assert danish.companies(None) == []


def test_netselskaber_og_adresser() -> None:
    rows = [
        {"id": "n1_c", "name": "N1 C", "priceArea": "DK1"},
        {"id": "tarm_elværk_net_as", "name": "Tarm", "priceArea": "DK1"},
        {"id": "x", "name": "X - Udgået", "priceArea": "DK1"},
        {"id": "y", "name": "Y", "priceArea": "SE4"},
    ]
    assert [r["id"] for r in danish.suppliers(rows)] == ["n1_c", "tarm_elværk_net_as"]
    number = "0a3f5000-0000-32b8-e044-000000000001"
    hits = [{"titel": "Vej 1", "type": "husnummer", "id": number}, {"titel": "Vej"}, 3]
    assert danish.addresses({"fund": hits}) == [
        {"id": number, "name": "Vej 1"},
        {"id": None, "name": "Vej"},
    ]
    at = {"husnummer": {"adgangspunkt": {"koordinater": {"x": 574000, "y": 6223000}}}}
    lat, lon = danish.point(at)
    assert lat == pytest.approx(56.146, abs=0.01) and lon == pytest.approx(10.19, abs=0.01)
    assert danish.point({}) is None and not danish.inside(52.37, 4.9)


def test_hvornaar_der_hentes_igen() -> None:
    now = datetime(2026, 12, 28, 9, tzinfo=DK)
    midnight = datetime(2026, 12, 29, tzinfo=DK)
    assert danish.next_try(now, midnight, 0).hour == 13
    late = now.replace(hour=14)
    assert danish.next_try(late, midnight, 0) == late + timedelta(minutes=10)
    evening = now.replace(hour=16)
    assert danish.next_try(evening, midnight, 0) == evening + timedelta(minutes=20)
    done = danish.next_try(late, midnight + timedelta(days=1), 1)
    assert (done.day, done.hour, done.minute) == (29, 13, 27)


def test_nye_tariffer() -> None:
    """Samme klokkeslæt holdes op mod hinanden, og strømmen selv er ikke med."""

    def days(day, new, hours=48):
        start = datetime(2026, 12, day, tzinfo=DK).astimezone(UTC)
        out = {}
        for i in range(hours * 4):
            at = start + timedelta(minutes=15 * i)
            peak = 0.3 if at.astimezone(DK).hour in range(17, 21) else 0.1
            part = {"spot": i, "supplier": 0.04, "grid": peak, "state": 0.14, "tax": 0.01}
            out[at] = {**part, **(new if at.astimezone(DK).year == 2027 else {})}
        return out

    first = datetime(2027, 1, 1).date()
    assert danish.changes(days(31, {}), first, DK) == {}
    assert danish.changes(days(31, {"state": 0.13}), first, DK) == {"state": (0.14, 0.13)}
    assert danish.changes(days(31, {"state": 0.1395}), first, DK) == {}  # afrunding
    assert danish.changes(days(31, {"state": 0.13}, 30), first, DK) == {}  # kun en halv dag
    assert danish.changes({}, first, DK) == {}


def test_sammenlign_aftaler() -> None:
    def product(key, surcharge, monthly, fixed=False):
        row = {"id": key, "name": key.upper(), "fixed": fixed, "ask": fixed}
        return {**row, "surcharge": surcharge, "monthly": monthly}

    firms = [
        {"name": "Vind", "products": [product("a", 0.10, 30), product("fast", 0, 0, True)]},
        {"name": "Sol", "products": [product("b", 0.0, 20), product("c", 0.2, 50)]},
    ]
    base = {"product": "a", "name": "Vind - A", "own": None, "extra": 0.0, "monthly": 30}
    found = danish.compare(firms, base, 300)
    assert found["mine"]["cost"] == 60 and not found["fixed"] and not found["near"]
    assert [(r["name"], r["cost"]) for r in found["best"]] == [("B", 20), ("C", 110)]
    # Ens eget tillæg, uden for listen
    found = danish.compare(firms, {**base, "product": "", "name": "", "extra": 0.5}, 100)
    assert found["mine"]["cost"] == 80 and len(found["best"]) == 3
    # Væk fra listen: den, der ligner, hos det samme selskab
    found = danish.compare(firms, {**base, "product": "vaek", "name": "Vind - A Plus"}, 100)
    assert found["mine"] is None and [r["name"] for r in found["near"]] == ["A"]
    assert [r["name"] for r in found["best"]] == ["B", "C"]
    found = danish.compare(firms, {**base, "product": "fast", "own": 0.8}, 100)
    assert found["fixed"] and found["mine"] is None and len(found["best"]) == 3
