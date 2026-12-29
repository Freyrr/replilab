"""Finestre che coprono la pagina: benvenuto, avvisi, consenso ai cookie.

Si chiudono solo quando impediscono un'interazione, e mai accettando qualcosa.
"""

import re

from playwright.async_api import Error, Page

# Chiudere o rifiutare: nessuna di queste scelte concede un consenso.
_CLOSE = re.compile(
    r"(?i)^(\u00d7|✕|✖|x|close|dismiss|chiudi|annulla|no,? (thanks|grazie)|not now|non ora|later|"
    r"maybe later|più tardi|skip|salta|(reject|decline|refuse|deny)( all)?( cookies)?|"
    r"rifiuta( tutt[io])?( i cookie)?|(only |solo )?(necessary|necessari|essential)( only)?|"
    r"continua senza accettare|continue without accepting)$"
)
_CLOSE_NAME = re.compile(r"(?i)^(close|dismiss|chiudi)\b")
# «Ok» va bene per un avviso, non quando significa accettare.
_ACKNOWLEDGE = re.compile(r"(?i)^(ok|okay|got it|ho capito|capito|continue|continua)$")
_CONSENT = re.compile(r"(?i)cookie|consen|privacy|gdpr|terms|termini|condizioni|licen")

_FIND = r"""(target) => {
  const visible = (e) => e.checkVisibility() && e.getBoundingClientRect().height > 0;
  const text = (v) => (v || "").replace(/\s+/g, " ").trim().slice(0, 300);
  const marked = "[role=dialog], [role=alertdialog], dialog[open], [aria-modal=true],"
    + " [id*=cookie i], [class*=cookie i], [id*=consent i], [class*=consent i], [id*=onetrust i]";
  const wanted = document.querySelector(target);
  document.querySelectorAll("[data-replilab-close]")
    .forEach((e) => e.removeAttribute("data-replilab-close"));
  const windows = [...document.querySelectorAll(marked)].filter((e) => visible(e)
    && !(wanted && e.contains(wanted)) && !(wanted && wanted.contains(e)));
  const outer = windows.filter((e) => !windows.some((o) => o !== e && o.contains(e)));
  // Quella in primo piano: le altre, sotto, non si possono ancora premere.
  const onTop = (e) => {
    const box = e.getBoundingClientRect();
    const x = Math.min(Math.max(box.x + box.width / 2, 0), innerWidth - 1);
    const y = Math.min(Math.max(box.y + box.height / 2, 0), innerHeight - 1);
    return e.contains(document.elementFromPoint(x, y));
  };
  const overlay = outer.find(onTop) || outer[0];
  if (!overlay) return null;
  // Una finestra con campi fa parte dell'applicazione: un accesso, un modulo.
  const fields = [...overlay.querySelectorAll("input, select, textarea")]
    .filter((e) => visible(e) && !["checkbox", "radio", "hidden", "button"].includes(e.type));
  if (fields.length) return { title: text(overlay.innerText).slice(0, 80), text: "", buttons: [] };
  const buttons = [...overlay.querySelectorAll("button, [role=button], a:not([href])")]
    .filter((e) => visible(e) && !e.disabled).slice(0, 20);
  buttons.forEach((e, index) => e.setAttribute("data-replilab-close", index));
  const heading = overlay.querySelector("h1, h2, h3, [role=heading]");
  return {
    title: text(heading?.innerText || overlay.getAttribute("aria-label") || overlay.innerText)
      .slice(0, 80),
    text: text(overlay.innerText),
    buttons: buttons.map((e) => [text(e.innerText), text(e.getAttribute("aria-label"))]),
  };
}"""

_COVERED = """(target) => {
  const e = document.querySelector(target);
  if (!e) return false;
  e.scrollIntoView({ block: "center", behavior: "instant" });
  const box = e.getBoundingClientRect();
  const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
  return !!top && top !== e && !e.contains(top) && !top.contains(e);
}"""


def closing_button(text: str, buttons: list[tuple[str, str]]) -> int | None:
    """Il pulsante che chiude senza accettare, se c'è."""
    for index, (label, name) in enumerate(buttons):
        if _CLOSE.match(label) or _CLOSE_NAME.match(name) or _CLOSE.match(name):
            return index
    if _CONSENT.search(text):
        return None
    return next(
        (i for i, (label, _) in enumerate(buttons) if _ACKNOWLEDGE.match(label)),
        None,
    )


async def is_covered(page: Page, selector: str) -> bool:
    return bool(await page.evaluate(_COVERED, selector))


async def uncover(page: Page, selector: str) -> list[str]:
    """Chiude ciò che copre il pulsante. Restituisce i titoli delle finestre chiuse."""
    closed: list[str] = []
    # Benvenuto e cookie possono comparire insieme: oltre tre c'è qualcosa di anomalo.
    for _ in range(3):
        if not await is_covered(page, selector):
            break
        found = await page.evaluate(_FIND, selector)
        if found is None:
            break
        index = closing_button(found["text"], [tuple(pair) for pair in found["buttons"]])
        try:
            if index is not None:
                await page.locator(f'[data-replilab-close="{index}"]').click(timeout=2_000)
            elif found["text"]:
                await page.keyboard.press("Escape")
            else:
                break
        except Error:
            break
        await page.wait_for_timeout(400)  # animazione di chiusura
        if await page.evaluate(_FIND, selector) == found:
            break
        closed.append(found["title"])
    return closed
