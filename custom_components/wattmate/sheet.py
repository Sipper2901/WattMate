"""Maskinens rigtige forbrug fra producentens EU-datablad, fundet ud fra modelnummeret.

Bosch, Siemens, Neff, Gaggenau og Constructa har ét datablad pr. model på en fast adresse. Kun
modelnummeret bliver sendt. Kan bladet ikke læses, bruges de typiske tal i stedet."""

from __future__ import annotations

import re
import zlib
from typing import Any

from aiohttp import ClientTimeout
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

URL = "https://media3.bsh-group.com/Documents/eudatasheet/{place}/{model}.pdf"
MAKERS = ("bosch", "siemens", "neff", "gaggenau", "constructa", "balay", "pitsos", "profilo")
MODEL = re.compile(r"^[A-Z0-9]{6,16}$")
PLACES = ("da-DK", "de-DE", "en-GB")
LIMIT = 8_000_000  # et datablad fylder ca. 1 MB
STREAM = re.compile(rb"stream\r?\n(.*?)endstream", re.S)
# En tekst står som "1 0 0 1 x y Tm … (tegn)Tj", hvor hvert tegn er to byte
TEXT = re.compile(rb"1 0 0 1 ([\d.]+) ([\d.]+) Tm\s(?:[-\d.]+ Tc\s)?\(((?:\\.|[^\\)])*)\)Tj", re.S)
ESCAPED = re.compile(rb"\\(.)", re.S)
PLAIN = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}
GLYPH = 29  # bogstavets nummer i skriften er 29 lavere end i ASCII
LIKELY = {"dishwasher": (0.3, 1.6), "washer": (0.15, 1.8), "dryer": (0.3, 5.5)}


def clean(model: str | None) -> str:
    """ "SN43HI55VS/01" -> "SN43HI55VS". Tomt, hvis det ikke ligner et modelnummer."""
    short = str(model or "").split("/")[0].strip().upper()
    return short if MODEL.match(short) else ""


def lines(pdf: bytes) -> list[tuple[float, float, str]]:
    """[(x, y, tekst)] for alt, der står på siderne. y er højest øverst."""
    out = []
    for part in STREAM.finditer(pdf):
        try:
            data = zlib.decompressobj().decompress(part[1], 400_000)
        except zlib.error:
            continue
        if b" Tm" not in data:
            continue  # skrifttyper og tegninger
        for x, y, raw in TEXT.findall(data):
            codes = ESCAPED.sub(lambda m: PLAIN.get(m[1], m[1]), raw)
            text = "".join(
                chr(int.from_bytes(codes[i : i + 2]) + GLYPH) for i in range(0, len(codes) - 1, 2)
            )
            out.append((float(x), float(y), text.strip()))
    return out


def parse(pdf: bytes, model: str, kind: str) -> dict[str, float] | None:
    """{"kwh", "hours"} for Eco. None, hvis tallene ikke er til at tage fejl af."""
    rows = lines(pdf)
    if not any(text == model for _, _, text in rows):
        return None
    low, high = LIKELY[kind]
    label = next(((x, y) for x, y, text in rows if "kWh" in text), None)
    if label is None:
        return None
    # Tallet står til højre for sin tekst og lidt under dens første linje
    right = sorted(
        (label[1] - y, x, float(text))
        for x, y, text in rows
        if x > label[0] and -2 <= label[1] - y < 90 and re.fullmatch(r"\d\.\d{2,3}", text)
    )
    if not right or not low <= right[0][2] <= high:
        return None
    clock = next((t for _, _, t in rows if re.fullmatch(r"\d{1,2}:[0-5]\d", t)), "0:0")
    hours, minutes = map(int, clock.split(":"))
    return {"kwh": right[0][2], "hours": round(hours + minutes / 60, 2)}


async def fetch(hass: HomeAssistant, model: str, kind: str) -> dict[str, Any] | None:
    """Hent databladet på landets eget sprog, eller et af de store. None = findes ikke."""
    own = f"{hass.config.language.split('-')[0]}-{hass.config.country or 'DK'}"
    session = async_get_clientsession(hass)
    for place in dict.fromkeys((own, *PLACES)):
        async with session.get(
            URL.format(place=place, model=model),
            allow_redirects=False,
            timeout=ClientTimeout(total=30),
        ) as answer:
            if answer.status != 200 or "pdf" not in answer.headers.get("Content-Type", ""):
                continue  # siden sender videre, når bladet ikke findes
            if int(answer.headers.get("Content-Length") or 0) > LIMIT:
                continue
            pdf = await answer.read()
        if found := await hass.async_add_executor_job(parse, pdf, model, kind):
            return found
    return None
