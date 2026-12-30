"""Maskinerne uden Home Assistant."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.wattmate.book import MAX_SHAPE, Book, BookError, _plain, flat
from custom_components.wattmate.prices import QUARTER, Prices

DK = ZoneInfo("Europe/Copenhagen")
DAY = datetime(2026, 12, 28, tzinfo=DK).astimezone(UTC)
PRICES = Prices({DAY + QUARTER * i: 1.0 if i < 48 else 3.0 for i in range(192)})
MINUTE = timedelta(minutes=1)


def run(book, key, values, total=False, start=DAY):
    """Mål hvert minut. Svarer med de færdige kørsler."""
    out = []
    for i, value in enumerate(values):
        now = start + MINUTE * i
        book.measure(key, value, total, PRICES, now)
        if row := book.finished(key, PRICES, now, DK):
            out.append(row)
    return out


def test_jaevnt_forbrug() -> None:
    assert flat(1, 2) == [0.5] * 4
    assert sum(flat(1.1, 2)) == pytest.approx(2) and len(flat(1.1, 2)) == 5


def test_maaler_i_watt_laerer_forbruget() -> None:
    book = Book()
    key = book.save_machine({"name": "Vask", "kind": "washer", "meter": "sensor.w"})
    # En time med 2000 W, en pause på 5 minutter midt i, og så standby på 1 W
    values = [1] * 5 + [2000] * 30 + [0] * 5 + [2000] * 30 + [1] * 15
    (row,) = run(book, key, values)
    assert row["kwh"] == pytest.approx(2, abs=0.05) and row["measured"]
    assert row["cost"] == pytest.approx(row["kwh"])
    assert row["usual"] == pytest.approx(2 * row["kwh"], abs=0.01)
    usual = book.usual(key)
    assert usual["measured"] == 1 and usual["hours"] == pytest.approx(65 / 60, abs=0.03)
    assert sum(usual["shape"]) == pytest.approx(row["kwh"], abs=0.01)
    assert not book.machines[key]["run"]


def test_taeller_i_kwh() -> None:
    book = Book()
    key = book.save_machine({"name": "Vask", "meter": "sensor.e"})
    values = [100.0] * 5 + [100 + i * 0.03 for i in range(1, 41)] + [101.2] * 20
    (row,) = run(book, key, values, total=True)
    assert row["kwh"] == pytest.approx(1.2, abs=0.05)
    # Måleren falder ud, begynder forfra og viser et vildt tal: intet af det er en kørsel
    assert run(book, key, [None, 0, 0, 500, 0, 500] + [500] * 30, True, DAY + 9 * QUARTER) == []


def test_korte_ryk_og_fejl_taeller_ikke() -> None:
    book = Book()
    key = book.save_machine({"name": "Vask", "meter": "sensor.w"})
    assert run(book, key, [0, 500, 0] + [0] * 20) == []
    assert run(book, key, [None, 9e9, None] + [0] * 20, start=DAY + timedelta(hours=1)) == []
    # Var HA slukket længe, bliver tiden imellem ikke gættet
    book.measure(key, 2000, False, PRICES, DAY + timedelta(hours=2))
    book.measure(key, 2000, False, PRICES, DAY + timedelta(hours=5))
    assert book.machines[key]["run"]["kwh"] == 0


def test_uden_maaler() -> None:
    book = Book()
    key = book.save_machine({"name": "Vask", "hours": "2", "kwh": "1,5"})
    book.started(key, PRICES, DAY, DK)
    (row,) = book.runs
    assert row["cost"] == pytest.approx(1.5) and row["usual"] == pytest.approx(3)
    assert not row["measured"]
    month = book.month(DAY, DK)
    assert month["guessed"] == 1.5 and month["measured"] == 0 and month["runs"] == 1
    assert book.month(DAY + timedelta(days=30), DK)["runs"] == 0
    book.remove_machine(key)
    assert book.runs and Book(book.dump()).runs == book.runs
    book.remove_run(row["id"])
    with pytest.raises(BookError, match="gone"):
        book.remove_run(row["id"])


def test_planer() -> None:
    book = Book()
    key = book.save_machine({"name": "Vask", "starter": "switch.vask"})
    book.plan(key, DAY + QUARTER, True, DAY)
    assert book.due(DAY) == [] and book.due(DAY + QUARTER) == [(key, True, False)]
    assert book.due(DAY + QUARTER) == []
    book.plan(key, DAY, True, DAY)
    assert book.due(DAY + timedelta(hours=1)) == [(key, True, True)]
    book.plan(key, DAY, True, DAY)
    book.save_machine({"id": key, "name": "Vask"})  # nu er der intet, der kan starte den
    assert book.machines[key]["plan"]["auto"] is False
    with pytest.raises(BookError, match="starter"):
        book.plan(key, DAY, True, DAY)
    with pytest.raises(BookError, match="time"):
        book.plan(key, DAY - timedelta(hours=1), False, DAY)


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ({"name": ""}, "name"),
        ({"name": "x", "hours": "nan"}, "number"),
        ({"name": "x", "kwh": 0}, "number"),
        ({"name": "x", "ready": "25:00"}, "time"),
        ({"name": "x", "quiet_from": "22:00"}, "quiet"),
        ({"name": "x", "quiet_from": "22:00", "quiet_to": "22:00"}, "quiet"),
        ({"name": "x", "starter": "lock.dør"}, "starter"),
        ({"name": "x", "id": "nej"}, "gone"),
    ],
)
def test_forkert_maskine(raw, code) -> None:
    book = Book()
    with pytest.raises(BookError, match=code):
        book.save_machine(raw)
    assert not book.machines


def test_moms_tillaeg_og_nettarif() -> None:
    book = Book()
    peak = {"from": "17:00", "to": "21:00", "price": "0,99", "season": "winter"}
    night = {"from": "21:00", "to": "06:00", "price": 0.11}
    book.set_settings({"vat": 25, "extra": "0,039", "tariffs": [peak, night]})
    at = lambda h: book.full_price(1, DAY + timedelta(hours=h), DK)  # noqa: E731
    assert [round(at(h), 3) for h in (0, 12, 17, 21)] == [1.399, 1.289, 2.279, 1.399]
    summer = datetime(2026, 7, 1, 18, tzinfo=DK)
    assert book.full_price(1, summer, DK) == pytest.approx(1.289)
    with pytest.raises(BookError, match="tariff"):
        book.set_settings({"tariffs": [{"from": "17:00"}]})
    assert len(book.settings["tariffs"]) == 2


def test_backup_er_den_samme_bog() -> None:
    book = Book()
    raw = {"name": "Vask", "ready": "07:00", "quiet_from": "22:00", "quiet_to": "06:30"}
    key = book.save_machine({**raw, "starter": "switch.x", "meter": "sensor.w"})
    other = book.save_machine({"name": "Ovn"})
    run(book, key, [2000] * 30 + [0] * 15)
    book.started(other, PRICES, DAY + timedelta(hours=1), DK)
    book.set_settings({"vat": 25, "tariffs": [{"from": "17:00", "to": "21:00", "price": 1}]})
    data = book.dump()
    copy = Book.restore(data)
    for machine in data["machines"].values():
        machine.update(last=None, plan=None)
    assert copy.dump() == data and copy.usual(key) == book.usual(key)
    book.plan(key, DAY, True, DAY)
    assert Book.restore(book.dump()).machines[key]["plan"] is None  # må ikke tænde noget
    book.remove_machine(other)
    book.machines[key]["name"] = "Min"
    book.add_missing(copy)
    assert book.machines[key]["name"] == "Min" and other in book.machines and len(book.runs) == 2


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(machines=3),
        lambda d: next(iter(d["machines"].values())).update(starter="lock.x"),
        lambda d: d["machines"].update(x=next(iter(d["machines"].values()))),
        lambda d: d["runs"][0].update(kwh="nan"),
        lambda d: d["runs"][0].update(start="2026-01-01"),
        lambda d: d["runs"][0].update(kind="<b>"),
        lambda d: d["settings"].update(tariffs=[{}]),
    ],
)
def test_en_forkert_backup_bliver_afvist(change) -> None:
    book = Book()
    book.started(book.save_machine({"name": "Vask"}), PRICES, DAY, DK)
    data = book.dump()
    change(data)
    with pytest.raises(BookError, match="backup"):
        Book.restore(data)


def test_til_skaermen() -> None:
    book = Book()
    book.save_machine({"name": "Vask", "hours": 1, "kwh": 1})
    data = book.public(PRICES, DAY + timedelta(hours=13), DK)
    (row,) = data["machines"]
    assert row["now"] == 3 and row["best"]["cost"] == 3
    assert "run" in row and "last" not in row and data["level"] == "dear"
    assert len(data["hours"]) == 35 and data["price"] == 3
    empty = book.public(Prices(), DAY, DK)
    assert empty["price"] is None and empty["machines"][0]["best"] is None and not empty["hours"]


@pytest.mark.parametrize("total", [False, True])
def test_en_tavs_maaler_er_ikke_en_faerdig_maskine(total) -> None:
    book = Book()
    key = book.save_machine({"name": "Vask", "meter": "sensor.w"})
    count = [100 + i / 30 for i in range(91)]  # 2000 W
    on = count[:31] if total else [2000] * 31
    assert run(book, key, [*on, *[None] * 40], total) == []
    later = [count[70]] * 1 + count[71:91] + [count[90]] * 20 if total else [2000] * 20 + [0] * 20
    (row,) = run(book, key, later, total, DAY + MINUTE * 71)
    assert row["start"] <= (DAY + MINUTE).isoformat() and len(book.runs) == 1
    # Kommer måleren aldrig igen, slutter kørslen til sidst, der hvor den sidst blev set
    run(book, key, count[:31] if total else on, total, DAY + timedelta(hours=8))
    now = DAY + timedelta(hours=8, minutes=31)
    book.measure(key, None, total, PRICES, now)
    assert book.finished(key, PRICES, now + timedelta(hours=5), DK) is None
    assert book.finished(key, PRICES, now + timedelta(hours=7), DK)["end"] < now.isoformat()


def test_en_ny_koersel_efter_en_genstart() -> None:
    book = Book()
    key = book.save_machine({"name": "Vask"})
    book.cycle(key, "ready", "run", "eco", PRICES, DAY, DK)
    assert book.cycle(key, "run", "finished", "", PRICES, DAY + timedelta(hours=1), DK)
    # Home Assistant startede igen, og imens gik den næste vask i gang
    start = DAY + timedelta(hours=5)
    book.cycle(key, None, "run", "kort", PRICES, start, DK)
    row = book.cycle(key, "run", "finished", "", PRICES, start + timedelta(hours=1), DK)
    assert row["program"] == "kort" and row["start"] == start.isoformat() and not row["timed"]


def test_maaneden_foelger_uret_derhjemme() -> None:
    """Kl. 00.30 den 1. januar er stadig december i UTC."""
    book = Book(zone=ZoneInfo("Europe/Copenhagen"))
    run = {"start": "2026-12-31T23:30:00+00:00", "cost": 1.0, "usual": 3.0, "measured": True}
    book._save(run, 1)
    assert book.saved == {"2027-01": [2.0, 0.0]}


@pytest.mark.parametrize(
    ("start", "end"),
    [("0001-01-01T00:00:00+14:00", "2026-12-28T10:00:00+00:00"),
     ("2026-12-28T10:00:00+00:00", "9999-12-31T23:00:00+00:00"),
     ("2020-12-28T10:00:00+00:00", "2026-12-28T10:00:00+00:00")],
)  # fmt: skip
def test_en_umulig_koersel_i_en_backup(start, end) -> None:
    """En kørsel på tusind år bliver til så mange kvarterer, at hukommelsen løber tør."""
    book = Book(zone=DK)
    key = book.save_machine({"name": "Vask", "hours": 1, "kwh": 1})
    run = {"id": "a" * 12, "machine": key, "name": "Vask", "kind": "washer", "kwh": 1, "cost": 1,
           "usual": 1, "measured": False, "program": "x.eco", "timed": True}  # fmt: skip
    data = book.dump()
    data["runs"] = [
        {**run, "start": "2026-12-28T10:00:00+00:00", "end": "2026-12-28T12:00:00+00:00"}
    ]
    assert len(Book.restore(data, DK).runs) == 1
    data["runs"] = [{**run, "start": start, "end": end}]
    with pytest.raises(BookError, match="backup"):
        Book.restore(data, DK)


def test_backup_afbryder_ikke_det_der_er_i_gang() -> None:
    book, now = Book(), datetime(2026, 12, 28, 12, tzinfo=UTC)
    key = book.save_machine({"name": "Vask", "kind": "washer", "meter": "sensor.vask"})
    book.plan(key, now + timedelta(hours=3), False, now)
    run = {"start": now.isoformat(), "kwh": 0.2, "cost": 0.5}
    book.machines[key]["run"], book.paused = run, True
    data = book.dump()
    new = Book.restore(data)
    assert new.machines[key]["plan"] is None and new.machines[key]["run"] is None
    new.go_on(book)
    assert new.machines[key]["plan"] == book.machines[key]["plan"]
    assert new.machines[key]["run"] == run and new.paused
    new = Book.restore(data)
    new.machines[key].update(meter="sensor.en_anden", starter="switch.x")
    new.go_on(book)
    assert new.machines[key]["plan"] is None and new.machines[key]["run"] is None


def test_backup_glemmer_ikke_det_der_er_sagt() -> None:
    """Bilen stopper stadig ved sit mål, og det, man har sagt ja til, bliver der ikke spurgt om."""
    book, now = Book(), datetime(2026, 12, 28, 12, tzinfo=UTC)
    raw = {
        "name": "Bil",
        "kind": "car",
        "meter": "sensor.bil",
        "starter": "switch.lader",
        "watch": True,
    }
    key = book.save_machine(raw)
    odd = {"since": now.isoformat(), "usual": 1.0, "more": 40}
    book.calm(key, now)
    book.machines[key].update(charging=True, odd=odd)
    flow = {"id": "sensor.vand", "kind": "water"}
    book.set_settings({"flows": [flow]})
    book.leak("sensor.vand", 60, now.date())
    data = book.dump()
    assert Book.restore(data).machines[key]["calm"] == now.isoformat()
    assert not Book.restore(data).machines[key]["charging"]  # filen kan være gammel
    new = Book.restore(data)
    new.go_on(book)
    assert new.machines[key]["charging"] and new.machines[key]["odd"] == odd
    assert not new.leak("sensor.vand", 60, now.date())
    data["machines"][key]["calm"] = "i går"
    with pytest.raises(BookError, match="backup"):
        Book.restore(data)


def test_uret_bliver_stillet_tilbage_midt_i_en_koersel() -> None:
    """En lille computer uden ur kan rette tiden baglæns. Det må ikke give minus eller en fejl."""
    book = Book()
    key = book.save_machine({"name": "Vask", "meter": "sensor.w"})
    book.measure(key, 2000, False, PRICES, DAY + timedelta(hours=2))
    for back in (0, 1, 2):  # minutter efter, at uret sprang en time tilbage
        book.measure(key, 2000, False, PRICES, DAY + timedelta(hours=1, minutes=back))
    going = book.machines[key]["run"]
    assert going["kwh"] == pytest.approx(2 * 2 / 60) and sum(going["shape"]) == going["kwh"]


def test_noget_der_altid_er_taendt_fylder_ikke_mere_og_mere() -> None:
    book = Book()
    key = book.save_machine({"name": "Router", "meter": "sensor.w"})
    for day in range(60):
        for minute in (0, 1):
            at = DAY + timedelta(days=day, minutes=minute)
            book.measure(key, 100, False, PRICES, at)
    going = book.machines[key]["run"]
    assert len(going["shape"]) == MAX_SHAPE
    assert sum(going["shape"]) == pytest.approx(going["kwh"])


def test_beløb_med_tusinder() -> None:
    for written, meant in (
        ("1.500", "1500"), ("12.500,75", "12500,75"), ("1,250.50", "1250.50"), ("1 5,5", "15,5"),
        ("1.50", "1.50"), ("0.125", "0.125"), ("1,500", "1500"), ("1500", "1500"), (1.234, 1.234),
        ("", ""), (None, None), ("x", "x"),
    ):  # fmt: skip
        assert _plain(written) == meant, written
