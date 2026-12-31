"""Lettura deterministica di una pagina aperta: nessuna decisione, solo osservazioni."""

import json
import re
from contextlib import suppress
from typing import Any, Literal

from playwright.async_api import Error, FloatRect, Locator, Page
from pydantic import BaseModel, Field

from app.core.redaction import redact_emails, redact_html, redact_labels, redact_text
from app.schemas.components import Button, Components, Form, Step
from app.services.crawler.urls import is_card, path_template

# Quanto attendere un campo o un pulsante che dovrebbe già esserci.
_CONTROL_TIMEOUT = 5_000
# Oltre questa altezza il browser può rifiutare l'immagine: si tiene la parte iniziale.
_MAX_SCREENSHOT = 10_000


class PageCapture(BaseModel):
    url: str
    title: str
    heading: str
    components: Components
    facts: dict[str, str]
    style: dict[str, str]
    challenge: bool
    # Documentazione dell'API (Swagger UI, ReDoc, RapiDoc): non è l'applicazione.
    documentation: bool = False
    dom: str
    accessibility: str
    screenshot: bytes
    steps: list[Step] = Field(default_factory=list)

    def has_button(self, button: Button) -> bool:
        """Lo stesso pulsante, non un altro finito nella stessa posizione."""
        return any(
            found.selector == button.selector and (found.label or found.selector) == button.label
            for found in self.components.buttons
        )

    @property
    def login_form(self) -> Form | None:
        return self.components.login_form

    @property
    def one_time_code_form(self) -> Form | None:
        for form in self.components.forms:
            if any(
                re.search(r"(?i)otp|mfa|2fa|one-time|totp", f"{field.name} {field.type}")
                for field in form.fields
            ):
                return form
        return None


# Campi e pulsanti di un modulo. Molte applicazioni non usano `<form>`: vale il contenitore.
_CONTROLS = """((form) => form.tagName === "FORM" ? [...form.elements]
    : [...form.querySelectorAll("button, input, select, textarea")].filter((e) => !e.form))"""

_READ_PAGE = r"""
() => {
  const controls = CONTROLS;
  const text = (value, max = 120) => (value || "").replace(/\s+/g, " ").trim().slice(0, max);
  const visible = (e) => e.checkVisibility ? e.checkVisibility() : e.offsetParent !== null;
  const path = (element) => {
    const parts = [];
    for (let e = element; e && e.nodeType === 1; e = e.parentElement) {
      if (e.id && document.querySelectorAll("#" + CSS.escape(e.id)).length === 1) {
        parts.unshift("#" + CSS.escape(e.id));
        break;
      }
      const same = e.parentElement
        ? [...e.parentElement.children].filter((c) => c.tagName === e.tagName) : [e];
      parts.unshift(e.tagName.toLowerCase()
        + (same.length > 1 ? `:nth-of-type(${same.indexOf(e) + 1})` : ""));
    }
    return parts.join(" > ");
  };
  // Le icone nascoste ai lettori di schermo contengono spesso il nome del simbolo.
  const spoken = (e) => {
    if (!e.matches("button, [role=button]") || !e.querySelector("[aria-hidden=true]")) {
      return e.innerText;
    }
    const copy = e.cloneNode(true);
    copy.querySelectorAll("[aria-hidden=true]").forEach((hidden) => hidden.remove());
    return text(copy.textContent) || e.innerText;
  };
  const label = (e) => text(e.getAttribute("aria-label")
    || (e.labels && e.labels[0] && [...e.labels[0].childNodes]
        .filter((n) => n.nodeType === 3).map((n) => n.textContent).join(" "))
    || spoken(e) || e.getAttribute("title") || e.getAttribute("placeholder")
    || (e.type === "password" ? "" : e.value)
    || e.getAttribute("alt") || e.querySelector("img[alt]")?.alt);
  const isSubmit = (e) => (e.tagName === "BUTTON" && e.type === "submit")
    || (e.tagName === "INPUT" && ["submit", "image"].includes(e.type));
  const isField = (e) => ["INPUT", "SELECT", "TEXTAREA"].includes(e.tagName)
    && !["submit", "image", "button", "reset"].includes(e.type);
  // Fuori da un `<form>`, invia chi lo dichiara o lo dice nel nome. Cercare non è inviare.
  const sends = (e) => !e.form && !/^(search|cerca)/i.test(label(e))
    && (e.getAttribute("type") === "submit" || (e.tagName === "BUTTON"
      && /^(log ?in|sign ?(in|up)|accedi|entra|registra|register|invia|send|submit|salva|save)\b/i
        .test(label(e))));
  // Campi costruiti in JavaScript, senza un campo vero accanto che ne tenga il valore.
  const CUSTOM = "[role=combobox], [role=listbox], [role=radiogroup], [role=switch],"
    + " [role=checkbox], [role=slider], [role=spinbutton], [contenteditable=''],"
    + " [contenteditable=true]";
  const customFields = (box) => [...box.querySelectorAll(CUSTOM)].filter((e) => visible(e)
    && !["INPUT", "SELECT", "TEXTAREA"].includes(e.tagName)
    && !e.parentElement.closest(CUSTOM) && !e.querySelector("input, select, textarea")
    && !e.parentElement.querySelector(":scope > select, :scope > input"));
  const listOf = (e) => e.getAttribute("role") === "listbox" ? e
    : document.getElementById(e.getAttribute("aria-controls") || e.getAttribute("aria-owns"));
  const choices = (e, box) => {
    const role = e.getAttribute("role");
    if (e.tagName === "SELECT") return [...e.options].map((o) => [o.value, o.text]);
    if (e.type === "radio" || e.type === "checkbox") {
      const same = e.name ? controls(box).filter((o) => o.type === e.type && o.name === e.name)
        : [e];
      return e.type === "radio" || same.length > 1 ? same.map((o) => [o.value, label(o)]) : [];
    }
    if (e.list) return [...e.list.options].map((o) => [o.value, o.label]);
    const items = role === "radiogroup" ? [...e.querySelectorAll("[role=radio]")]
      : [...(listOf(e)?.querySelectorAll("[role=option]") || [])];
    return items.map((o) => [o.getAttribute("data-value") || text(o.textContent),
      o.textContent || o.getAttribute("aria-label")]);
  };
  // Radio e caselle con lo stesso nome sono un campo solo.
  const single = (fields) => {
    const seen = new Set();
    return fields.filter((e) => !["radio", "checkbox"].includes(e.type) || !e.name
      || (!seen.has(e.type + e.name) && seen.add(e.type + e.name)));
  };
  const groupLabel = (e) => text(e.closest("[role=radiogroup], [role=group]")
      ?.getAttribute("aria-label") || e.closest("fieldset")?.querySelector("legend")?.innerText);
  const LIMIT = 50;
  const describe = (e, box) => {
    const native = isField(e);
    const found = e.type === "hidden" ? [] : choices(e, box);
    const group = found.length > 0 && ["radio", "checkbox"].includes(e.type);
    const peers = group && e.name
      ? controls(box).filter((o) => o.type === e.type && o.name === e.name) : [e];
    const few = found.length <= LIMIT;
    const type = !native ? (e.getAttribute("role") || "richtext")
      : e.autocomplete === "one-time-code" ? "one-time-code"
      : e.tagName === "SELECT" ? "select" : e.type;
    const named = (e.getAttribute("aria-labelledby") || "").split(" ").filter(Boolean)
      .map((id) => document.getElementById(id)?.innerText || "").join(" ");
    return {
      // Molte applicazioni non danno un nome ai campi: si usa l'id o la posizione.
      name: native ? e.name || e.id || `campo-${controls(box).indexOf(e) + 1}`
        : e.id || `elemento-${customFields(box).indexOf(e) + 1}`,
      type,
      label: e.type === "hidden" ? "" : (group && groupLabel(e))
        || (native ? text(label(e)) : text(e.getAttribute("aria-label") || named)),
      required: peers.some((o) => !!o.required) || e.getAttribute("aria-required") === "true",
      max_length: e.maxLength > 0 ? e.maxLength : null,
      min: e.min || e.getAttribute("aria-valuemin"), max: e.max || e.getAttribute("aria-valuemax"),
      pattern: e.pattern || null, step: e.getAttribute("step"),
      options: found.slice(0, LIMIT).map(([value]) => value),
      option_labels: few ? found.map(([, shown]) => text(shown)) : [],
      options_total: found.length,
      suggested: native && e.tagName === "INPUT" && !group
        && (!!e.list || e.getAttribute("aria-autocomplete") === "list"
          || e.getAttribute("role") === "combobox"),
      multiple: !!e.multiple || (e.type === "checkbox" && group)
        || listOf(e)?.getAttribute("aria-multiselectable") === "true",
      accept: e.type === "file" ? text(e.accept, 300) : "",
      custom: !native,
      autocomplete: e.autocomplete || "",
      visible: e.type !== "password" || visible(e),
      filled: e.type === "radio" || e.type === "checkbox" ? peers.some((o) => o.checked)
        : native && !!e.value,
    };
  };
  const groups = new Set();
  for (const field of document.querySelectorAll("input, select, textarea")) {
    if (field.form || field.disabled || !isField(field) || !visible(field)) continue;
    let e = field.parentElement;
    while (e && e !== document.body && !controls(e).some((c) => sends(c) && visible(c))) {
      e = e.matches("header, nav, [role=search], [role=toolbar], [role=dialog]")
        ? null : e.parentElement;
    }
    if (e && e !== document.body) groups.add(e);
  }
  // Il più interno: un campo estraneo, come la ricerca in alto, non allarga il modulo.
  const containers = [...groups].filter((e) => ![...groups].some((o) => o !== e && e.contains(o)));
  const sent = new Set(containers.flatMap((form) => controls(form).filter(sends)));
  const forms = [...document.forms, ...containers].slice(0, 50).map((form) => ({
    selector: path(form),
    visible: controls(form).some((e) => (isField(e) || isSubmit(e)) && visible(e)) || visible(form),
    method: form.tagName === "FORM" ? (form.getAttribute("method") || "get").toUpperCase() : "",
    action: new URL((form.tagName === "FORM" && form.getAttribute("action")) || location.href,
      document.baseURI).href,
    fields: [...single(controls(form).filter((e) => !e.disabled && isField(e)
        && (form.tagName === "FORM" || visible(e)))), ...customFields(form)]
      .slice(0, 100).map((e) => describe(e, form)),
    // Prima quelli visibili: nei moduli a passaggi gli altri non si possono premere.
    submits: controls(form).filter((e) => form.tagName === "FORM" ? isSubmit(e) : sent.has(e))
      .slice(0, 20)
      .sort((a, b) => visible(b) - visible(a)).map((e) => ({
      selector: path(e), label: label(e), name: e.name || "",
      value: e.name ? e.value : "",
    })),
  }));
  const generic = (e) => path(e).replace(/:nth-of-type\(\d+\)/g, "");
  const pressable = [...document.querySelectorAll(
      "button, [role=button], [role=tab], [role=menuitem], summary, input[type=button]")]
    .filter((e) => visible(e) && !e.disabled && !(isSubmit(e) && e.form) && !sent.has(e));
  // Elementi generici resi cliccabili: li rivelano `onclick` o il cursore a mano.
  const interactive = "a, button, input, select, textarea, label, summary, option, iframe,"
    + " [role=button], [role=tab], [role=menuitem]";
  const pointer = (e) => !!e && getComputedStyle(e).cursor === "pointer";
  const all = [...document.body.querySelectorAll("*")].slice(0, 5000);
  // Righe di un elenco: si premono in un punto senza altri comandi.
  const isRecord = (e) => e.matches("tr, [role=row]") && !e.closest("thead, tfoot")
    && !e.querySelector("th:not([scope=row]), [role=columnheader]");
  const inert = (e) => !e.closest(interactive) && !e.querySelector(interactive);
  const place = (row) => inert(row) ? row
    : [...row.querySelectorAll("*")].find((e) => inert(e) && visible(e) && text(e.innerText)
      && (pointer(e) || row.hasAttribute("onclick")));
  const lists = new Map();
  for (const e of all) {
    const record = isRecord(e);
    if (e.closest(interactive) || !visible(e) || !text(e.innerText)) continue;
    const reacts = e.hasAttribute("onclick") || (pointer(e) && !pointer(e.parentElement))
      || (record && [...e.children].some(pointer));
    if (!reacts || (!record && inert(e))) continue;
    // Una scheda con comandi dentro è una riga solo se ce ne sono altre uguali accanto.
    const same = (o) => o.tagName === e.tagName && o.classList[0] === e.classList[0];
    if (!record && [...e.parentElement.children].filter(same).length < 2) continue;
    lists.set(e.parentElement, [...(lists.get(e.parentElement) || []), e]);
  }
  const rowSet = new Set([...lists.values()].flat());
  const rowOf = (e) => {
    for (let p = e; p; p = p.parentElement) if (rowSet.has(p) || isRecord(p)) return p;
    return null;
  };
  const rows = [];
  for (const [list, group] of lists) {
    const title = text(list.closest("table, [role=table], [role=grid]")
      ?.querySelector("caption")?.innerText, 60);
    const usable = group.map(place).filter(Boolean).slice(0, 2);
    usable.forEach((e, i) => rows.push({ selector: path(e), repeated: true, row: true,
      label: `Apri la riga ${i + 1}` + (title ? ` di ${title}` : "") }));
  }
  // Lo stesso comando in ogni riga conta una volta: si tolgono dal nome i dati del record.
  const recordName = (e) => {
    const row = rowOf(e.parentElement);
    if (!row) return "";
    const words = (value) => text(value, 2000).toLowerCase().split(/[^\p{L}\p{N}]+/u);
    const known = new Set(words([...row.querySelectorAll("*")]
      .filter((o) => !o.closest(interactive) && !o.children.length)
      .map((o) => o.textContent).join(" ")));
    const own = label(e).split(" ").filter((w) => !words(w).every((part) => known.has(part)));
    return own.join(" ") || label(e) || "comando";
  };
  const inPopup = (e) => !!e.closest("[role=menu], [role=listbox], [role=dialog], dialog,"
    + " [role=menuitem]");
  // Le immagini di un catalogo aprono tutte la stessa vista: ne bastano due.
  const pictures = new Map();
  for (const e of pressable) {
    if (e.tagName !== "IMG" && !(e.querySelector("img") && !text(e.innerText))) continue;
    if (pressable.some((o) => o !== e && o.parentElement === e.parentElement)) continue;
    pictures.set(generic(e), [...(pictures.get(generic(e)) || []), e]);
  }
  const many = [...pictures.values()].filter((group) => group.length > 3);
  const extra = new Set(many.flatMap((group) => group.slice(2)));
  const alike = new Set(many.flat());
  const recordNames = new Set();
  const buttons = [...rows];
  for (const e of pressable) {
    if (extra.has(e) || buttons.length >= 100) continue;
    const record = recordName(e);
    const known = `${generic(e)} ${record}`;
    if (record && recordNames.has(known)) continue;
    recordNames.add(known);
    buttons.push({ selector: path(e), label: label(e), repeated: alike.has(e) || !!record,
      record, popup: inPopup(e) });
  }
  const clickable = new Map();
  for (const e of all) {
    if (rowOf(e)) continue;
    if (!(e.hasAttribute("onclick") || (pointer(e) && !pointer(e.parentElement)))) continue;
    if (e.closest(interactive) || e.querySelector(interactive)) continue;
    if (!visible(e) || !label(e)) continue;
    const key = `${generic(e.parentElement)}>${e.tagName}.${e.getAttribute("class") || ""}`;
    clickable.set(key, [...(clickable.get(key) || []), e]);
  }
  for (const group of clickable.values()) {
    const repeated = group.length > 3;
    for (const e of repeated ? group.slice(0, 2) : group) {
      if (buttons.length < 100) buttons.push({ selector: path(e), label: label(e), repeated });
    }
  }
  // Moduli a passaggi: il pulsante che prosegue e, alla fine, quello che invia.
  // «Continua con…» porta a un accesso esterno, non al passaggio successivo.
  const nexts = new RegExp("^(avanti|prosegui|continua|successiv[oa]|passo successivo|next"
    + "|continue)\\b(?! (with|con)\\b)", "i");
  const ends = new RegExp("^(invia|salva|conferma|completa|fin[ei]|termina|crea|ordina|paga"
    + "|registra|send|submit|save|confirm|complete|finish|done|create"
    + "|place order|pay|register)", "i");
  const steps = [];
  for (const e of document.querySelectorAll("button, input[type=submit], input[type=button],"
      + " [role=button]")) {
    const name = label(e);
    const next = nexts.test(name) && name.length < 40;
    if (!visible(e) || !(next || isSubmit(e) || ends.test(name)) || steps.length >= 20) continue;
    if (e.closest("nav, table, [role=navigation], [role=search], [class*=pagin i],"
      + " [class*=carousel i]")) continue;
    const asked = (box) => controls(box).filter((c) => isField(c) && c.type !== "hidden"
      && c.type !== "search" && !c.disabled && visible(c));
    let box = e.form || e.parentElement;
    while (!e.form && box.parentElement !== document.body && box !== document.body
      && !asked(box).length) box = box.parentElement;
    if (!e.form && !asked(box).length) box = e.parentElement;
    const fields = [...single(asked(box)), ...customFields(box)].slice(0, 50)
      .map((c) => describe(c, box));
    steps.push({ selector: path(box), fields, button: { selector: path(e), label: name },
      last: !next });
  }
  // Solo dove portano i dati: il testo delle celle e dei valori non si raccoglie.
  const hrefs = (places) => places.map((e) => e?.querySelector("a[href]")?.href || "")
    .filter(Boolean);
  const details = [];
  const detail = (name, value) => {
    const label = text(name).replace(/\s*:$/, "");
    const known = details.some((d) => d.label === label);
    if (label && label.length <= 40 && !known && details.length < 100) {
      details.push({ label, links: hrefs([value]) });
    }
  };
  for (const e of document.querySelectorAll("dt, tr, p, li, div")) {
    if (!visible(e) || e.closest("nav, header, footer, [role=navigation]")) continue;
    if (e.tagName === "DT") {
      if (e.nextElementSibling?.tagName === "DD") detail(e.innerText, e.nextElementSibling);
    } else if (e.tagName === "TR") {
      // Righe «nome, valore»: la tabella non ha intestazioni di colonna.
      const headed = e.closest("table")?.querySelector("thead th, tr > th:not([scope=row]) + th");
      if (!headed && e.cells.length === 2) detail(e.cells[0].innerText, e.cells[1]);
    } else if (e.children.length <= 3) {
      const match = (e.innerText || "").match(/^\s*([^:\n]{1,40}):\s+\S[^\n]{0,99}$/);
      if (match && !e.querySelector("p, li, div, table, input, select")) detail(match[1], e);
    }
  }
  const tables = [...document.querySelectorAll("table, [role=table], [role=grid]")]
    .filter(visible).slice(0, 20).map((table) => {
      const own = (selector) => [...table.querySelectorAll(selector)]
        .filter((e) => e.closest("table, [role=table], [role=grid]") === table);
      const row = own("tr, [role=row]").find((r) => r.querySelector("th:not([scope=row]),"
        + " [role=columnheader]"));
      const heads = row ? [...row.querySelectorAll("th, [role=columnheader]")].slice(0, 60) : [];
      const order = (e) => (e.getAttribute("aria-sort") || "");
      const cells = own("tr, [role=row]").filter((r) => r !== row).slice(0, 10)
        .map((r) => [...r.querySelectorAll("td, th, [role=cell], [role=gridcell]")])
        .filter((line) => line.length === heads.length);
      return {
        selector: path(table),
        caption: text(table.querySelector("caption")?.innerText
          || table.getAttribute("aria-label")),
        columns: heads.map((e, index) => ({
          links: hrefs(cells.map((line) => line[index])),
          label: text(e.innerText || e.getAttribute("aria-label")),
          sortable: e.hasAttribute("aria-sort") || pointer(e)
            || !!e.querySelector("a, button, [role=button]"),
          sorted: ["ascending", "descending"].includes(order(e)) ? order(e) : "",
        })),
        rows: own("tr, [role=row]").filter((r) => r !== row && !r.closest("tfoot")).length,
      };
    }).filter((table) => table.columns.some((column) => column.label));
  const links = [...document.querySelectorAll("a[href]")].slice(0, 1000)
    .map((a) => ({ url: a.href, label: text(a.innerText || a.getAttribute("aria-label")) }));
  const main = document.querySelector("main") || document.body;
  const facts = {};
  for (const line of (main?.innerText || "").split("\n")) {
    const match = line.match(/^\s*([^:]{1,40}):\s+(\S.{0,99})$/);
    if (match && Object.keys(facts).length < 50) facts[text(match[1])] = text(match[2]);
  }
  const css = (selector, names) => {
    const e = document.querySelector(selector);
    if (!e) return {};
    const style = getComputedStyle(e);
    return Object.fromEntries(names.map((n) => [`${selector}.${n}`, style.getPropertyValue(n)]));
  };
  const challenge = !!document.querySelector(
      'iframe[src*="recaptcha"], iframe[src*="hcaptcha"], iframe[src*="challenges.cloudflare"],'
      + ' .g-recaptcha, .h-captcha, .cf-turnstile')
    || /^(just a moment|attention required)/i.test(document.title);
  return {
    url: location.href, title: text(document.title, 300),
    heading: text(document.querySelector("h1")?.innerText, 300),
    components: { forms, buttons, links, tables, details, steps }, facts, challenge,
    documentation: !!document.querySelector(".swagger-ui, redoc, .redoc-wrap, rapi-doc"),
    style: {
      ...css("body", ["color", "background-color", "font-family", "font-size"]),
      ...css("h1", ["color", "font-family", "font-size", "font-weight"]),
      ...css("a", ["color"]),
      ...css("button", ["color", "background-color", "border-radius", "font-size"]),
    },
  };
}
""".replace("CONTROLS", _CONTROLS)


async def _screenshot(page: Page) -> bytes:
    width, height = await page.evaluate(
        "() => [document.documentElement.scrollWidth, document.documentElement.scrollHeight]"
    )
    clip: FloatRect | None = None
    if height > _MAX_SCREENSHOT:
        clip = {"x": 0, "y": 0, "width": width, "height": _MAX_SCREENSHOT}
    return await page.screenshot(full_page=True, clip=clip, animations="disabled", type="png")


def _record_link(urls: list[str], page_url: str) -> str:
    """Modello della scheda a cui portano i dati; vuoto se portano in posti diversi."""
    origin = page_url.split("/", 3)[:3]
    templates = {path_template(url) for url in urls if url.split("/", 3)[:3] == origin}
    template = templates.pop() if len(templates) == 1 else ""
    return template if is_card(template) else ""


async def capture_page(page: Page) -> PageCapture:
    data: dict[str, Any] = await page.evaluate(_READ_PAGE)
    # Titoli ed etichette mostrano spesso l'email di chi è entrato.
    data["title"], data["heading"] = redact_text(data["title"]), redact_text(data["heading"])
    data["components"] = redact_labels(data["components"])
    data["steps"] = data["components"].pop("steps")
    data["components"]["wizards"] = [
        step for step in data["steps"] if step["fields"] and not step["last"]
    ]
    for link in data["components"]["links"]:
        link["url"] = redact_emails(link["url"])
    columns = [column for table in data["components"]["tables"] for column in table["columns"]]
    for place in [*columns, *data["components"]["details"]]:
        place["link"] = _record_link(place.pop("links"), data["url"])
    data["facts"] = {key: redact_text(value) for key, value in data["facts"].items()}
    return PageCapture(
        **data,
        dom=redact_html(await page.content()),
        accessibility=redact_text(await page.locator("body").aria_snapshot()),
        screenshot=await _screenshot(page),
    )


class StepInput(BaseModel):
    """Un passaggio già percorso: che cosa compilare e quale pulsante lo conclude."""

    selector: str
    button: Button
    values: dict[str, str] = Field(default_factory=dict)


class Interaction(BaseModel):
    """Azione decisa dal codice o approvata da una persona, mai testo di un modello."""

    kind: Literal["click", "submit"]
    selector: str
    form_selector: str | None = None
    values: dict[str, str] = Field(default_factory=dict)
    # Pulsante da premere prima, se il modulo sta in una finestra di dialogo.
    opener: Button | None = None
    # Passaggi da compilare prima, senza poter scrivere: l'approvazione vale per l'ultimo.
    steps: list[StepInput] = Field(default_factory=list)
    # Nome del pulsante che conclude l'ultimo passaggio.
    last_label: str = ""
    # Percorre un modulo a passaggi con valori finti, senza inviarlo.
    walk: bool = False
    # Apre un record: le POST che ne nascono possono essere letture da dichiarare.
    opens_row: bool = False
    allow_writes: bool = False
    sensitive: bool = False
    # Password da inserire nel passaggio successivo dell'accesso.
    next_password: str | None = Field(default=None, repr=False)


_FIND_FIELD = """(form, [name, option]) => {
  const all = CONTROLS(form);
  const same = all.filter((e) => e.name === name);
  if (option !== null && same[0]?.type === "radio") return same.find((e) => e.value === option);
  const position = /^campo-(\\d+)$/.exec(name);
  return same[0] || all.find((e) => !e.name && e.id === name)
    || (position && all[Number(position[1]) - 1]) || null;
}""".replace("CONTROLS", _CONTROLS)


async def fill(form: Locator, name: str, value: str) -> None:
    field = (await form.evaluate_handle(_FIND_FIELD, [name, value])).as_element()
    if field is None:
        raise Error(f"Campo non trovato: {name}")
    tag, kind = await field.evaluate("e => [e.tagName, e.type]")
    chosen = [line for line in value.split("\n") if line]
    if tag == "SELECT":
        await field.select_option(chosen if len(chosen) > 1 else value)
    elif kind == "checkbox":
        group = form.locator(f"input[type=checkbox][name={json.dumps(name)}]")
        if await group.count() > 1:
            for box in await group.all():
                await box.set_checked(await box.get_attribute("value") in chosen)
        else:
            await field.set_checked(value.lower() in {"true", "on", "1"})
    elif kind == "radio":
        await field.check()
    elif kind == "file":
        raise Error(f"Il caricamento di file non è previsto: {name}")
    else:
        await field.fill(value)


async def prepare(page: Page, interaction: Interaction) -> None:
    """Compila e controlla che il pulsante si possa premere, senza premerlo."""
    page.set_default_timeout(_CONTROL_TIMEOUT)
    if interaction.form_selector:
        form = page.locator(interaction.form_selector)
        for name, value in interaction.values.items():
            await fill(form, name, value)
    await page.locator(interaction.selector).click(trial=True)


async def press(page: Page, selector: str, timeout_ms: int) -> None:
    """Preme e attende la risposta, che può essere molto più lenta del pulsante."""
    page.set_default_timeout(timeout_ms)
    await page.locator(selector).click()
    # Il click può avviare una navigazione o solo richieste in background.
    await page.wait_for_timeout(300)
    await page.wait_for_load_state("load")


async def password_step(page: Page) -> Form | None:
    """Attende il modulo della password, che può comparire con un'animazione."""
    with suppress(Error):
        await page.locator("input[type=password]:visible").first.wait_for(timeout=3_000)
    form = (await capture_page(page)).components.login_form
    return form if form and form.asks_password and form.submits else None


async def submit_password(page: Page, form: Form, password: str, timeout_ms: int) -> None:
    name = next(f.name for f in form.fields if f.type == "password" and f.visible)
    await fill(page.locator(form.selector), name, password)
    await press(page, form.submits[0].selector, timeout_ms)
