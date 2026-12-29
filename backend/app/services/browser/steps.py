"""Moduli a più passaggi: si percorrono con valori finti, senza mai inviarli.

Chi chiama tiene bloccate le scritture: se un passaggio salva sul server, ci si ferma lì.
"""

import re
from collections.abc import Awaitable, Callable

from playwright.async_api import Error, Page
from pydantic import BaseModel

from app.schemas.components import FormField, Step
from app.services.browser.capture import PageCapture, StepInput, capture_page, fill

_MAX_STEPS = 8
_TIMEOUT = 3_000
_BY_TYPE = {
    "email": "prova@example.com",
    "tel": "0000000000",
    "url": "https://example.com",
    "date": "2030-01-15",
    "month": "2030-01",
    "week": "2030-W03",
    "time": "10:00",
    "datetime-local": "2030-01-15T10:00",
}
_TEXTS = ("Prova", "12345", "00100", "AB123", "A", "1", "2030-01-15")


class WalkedStep(BaseModel):
    capture: PageCapture
    step: Step


class Walk(BaseModel):
    steps: list[WalkedStep]
    # Vuoto se si è arrivati al pulsante che invia.
    stopped: str = ""


def sample_value(field: FormField) -> str | None:
    """Un valore finto accettabile, o None se non si può indovinare."""
    if field.custom:
        return None
    if field.options and not field.suggested:
        return next((option for option in field.options if option), None)
    if field.type in ("number", "range"):
        return field.min or field.max or "1"
    if field.type in _BY_TYPE:
        return field.min or _BY_TYPE[field.type]
    if field.type == "checkbox":
        return "true"
    if field.type not in ("text", "textarea", "search", "one-time-code"):
        return None
    for text in _TEXTS:
        value = text[: field.max_length] if field.max_length else text
        try:
            if not field.pattern or re.fullmatch(field.pattern, value):
                return value
        except re.error:
            return None
    return None


async def _advance(page: Page, step: StepInput) -> None:
    page.set_default_timeout(_TIMEOUT)
    form = page.locator(step.selector)
    for name, value in step.values.items():
        await fill(form, name, value)
    await page.locator(step.button.selector).click()


async def walk(
    page: Page, first: str, settle: Callable[[], Awaitable[None]], blocked: Callable[[], int]
) -> Walk:
    walked: list[WalkedStep] = []
    initial: set[str] = set()
    while True:
        capture = await capture_page(page)
        if not walked:
            initial = {step.button.selector for step in capture.steps} - {first}
        # Contano solo i pulsanti comparsi durante il percorso, non quelli del resto della pagina.
        found = [step for step in capture.steps if step.button.selector not in initial]
        current = next((s for s in found if not s.last), None) or next(iter(found), None)
        if current is None:
            return Walk(steps=walked, stopped="il passaggio successivo non è stato riconosciuto")
        seen = [(s.step.button, [f.name for f in s.step.fields], s.capture.dom) for s in walked]
        if (current.button, [f.name for f in current.fields], capture.dom) in seen:
            return Walk(steps=walked, stopped="non accetta i valori di prova")
        walked.append(WalkedStep(capture=capture, step=current))
        if current.last:
            return Walk(steps=walked)
        if len(walked) >= _MAX_STEPS:
            return Walk(steps=walked, stopped="ha troppi passaggi")
        values: dict[str, str] = {}
        for field in current.fields:
            if field.filled or (field.type == "checkbox" and not field.required):
                continue
            value = sample_value(field)
            if value is None and field.required:
                return Walk(steps=walked, stopped=f"richiede «{field.label or field.name}»")
            if value is not None:
                values[field.name] = value
        before = blocked()
        try:
            await _advance(
                page, StepInput(selector=current.selector, button=current.button, values=values)
            )
        except Error:
            return Walk(steps=walked, stopped="non accetta i valori di prova")
        await settle()
        if blocked() > before:
            return Walk(steps=walked, stopped="per proseguire deve scrivere sul server")


async def replay(
    page: Page,
    steps: list[StepInput],
    last: str,
    label: str,
    settle: Callable[[], Awaitable[None]],
) -> None:
    """Ripete i passaggi con i valori approvati; si ferma se il modulo è cambiato."""
    for step in steps:
        shown = {s.button.selector: s.button.label for s in (await capture_page(page)).steps}
        if shown.get(step.button.selector) != step.button.label:
            raise Error("Il modulo a passaggi è cambiato: non è stato inviato nulla")
        await _advance(page, step)
        await settle()
    shown = {s.button.selector: s.button.label for s in (await capture_page(page)).steps if s.last}
    if shown.get(last) != label:
        raise Error("L'ultimo passaggio non è stato raggiunto: non è stato inviato nulla")
