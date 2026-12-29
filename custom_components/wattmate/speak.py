"""Tal med appen gennem Home Assistants Assist. Filen er ens i de apps, der har den.

Appen giver sætningerne og et svar på hver af dem, og her bliver de meldt til hos Assist.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.helpers.script import ScriptRunResult
from homeassistant.helpers.start import async_at_started
from homeassistant.helpers.trigger import async_initialize_triggers

_LOGGER = logging.getLogger(__name__)
FAILED = ("Det gik galt. Prøv igen.", "Something went wrong. Try again.")
type Answer = Callable[[str, dict[str, str]], Awaitable[str]]


def listed(names: list[str], danish: bool) -> str:
    """ "a, b og c" """
    if len(names) < 2:
        return "".join(names)
    return f"{', '.join(names[:-1])} {'og' if danish else 'and'} {names[-1]}"


class Speak:
    """Lytter, så længe stemmestyring er slået til i appen."""

    def __init__(
        self,
        hass: HomeAssistant,
        name: str,
        sentences: Mapping[str, list[str]],
        answer: Answer,
        wanted: Callable[[], bool],
    ) -> None:
        self.hass = hass
        self.name = name
        self.sentences = sentences
        self.answer = answer
        self.wanted = wanted
        self.on = False
        self._stops: list[CALLBACK_TYPE] = []
        self._run = 0

    @callback
    def listen(self) -> None:
        """Kaldes ved start, og når indstillingerne er ændret."""
        if self.on == self.wanted():
            return
        self.stop()
        if not self.wanted():
            return
        self.on, run = True, self._run

        async def add(_hass: HomeAssistant) -> None:
            await self._add(run)

        self._stops.append(async_at_started(self.hass, add))

    @callback
    def stop(self) -> None:
        self.on = False
        self._run += 1  # en lytter, der stadig er ved at blive sat op, må ikke blive hængende
        for stop in self._stops:
            stop()
        self._stops = []

    async def _add(self, run: int) -> None:
        if run != self._run or "conversation" not in self.hass.config.components:
            return
        triggers = [
            {"platform": "conversation", "command": lines, "id": what}
            for what, lines in self.sentences.items()
        ]
        stop = await async_initialize_triggers(
            self.hass, triggers, self._heard, self.name.lower(), self.name, _LOGGER.log
        )
        if stop is None:
            return
        if run != self._run:
            stop()
            return
        self._stops.append(stop)

    async def _heard(
        self, variables: dict[str, Any], context: Context | None = None
    ) -> ScriptRunResult:
        trigger = variables["trigger"]
        slots = {k: str(v or "").strip() for k, v in (trigger.get("slots") or {}).items()}
        try:
            reply = await self.answer(trigger["id"], slots)
        except Exception:
            _LOGGER.exception("Uventet fejl ved en stemmekommando")
            danish = (self.hass.config.language or "en").startswith("da")
            reply = FAILED[0 if danish else 1]
        return ScriptRunResult(reply[:1].upper() + reply[1:], None, {})
