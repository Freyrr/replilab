"""Struttura di una pagina acquisita. Senza browser: la usano anche API e analisi."""

import re
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

_LOGIN_PATH = re.compile(
    r"(?i)(?:^|[/#_-])(log-?in|log-?on|sign-?in|sso|accedi|accesso)(?=$|[/?#_.-])"
)
_NOT_LOGIN = re.compile(
    r"(?i)forgot|reset|recover|recuper|regist|sign-?up|newsletter|subscri|iscri"
)
_USERNAME = re.compile(r"(?i)user|utente|e-?mail|login|account|identifi")


class FormField(BaseModel):
    name: str
    type: str
    label: str = ""
    required: bool = False
    max_length: int | None = None
    min: str | None = None
    max: str | None = None
    pattern: str | None = None
    step: str | None = None
    # Al massimo 50 valori: `options_total` dice quanti ne offre la pagina.
    options: list[str] = Field(default_factory=list)
    # Testi mostrati accanto ai valori. Vuoto oltre il massimo: è un elenco di record.
    option_labels: list[str] = Field(default_factory=list)
    options_total: int = 0
    # Vero se i valori sono solo suggeriti e se ne può scrivere un altro.
    suggested: bool = False
    # Più valori insieme. Nei dati approvati stanno su righe separate.
    multiple: bool = False
    # Tipi di file ammessi.
    accept: str = ""
    # Costruito in JavaScript: si descrive, ma non si sa compilare.
    custom: bool = False
    autocomplete: str = ""
    # Falso per i campi password non ancora mostrati.
    visible: bool = True
    # Vero se la pagina propone già un valore.
    filled: bool = False


class Submit(BaseModel):
    selector: str
    label: str = ""
    name: str = ""
    value: str = ""


class Form(BaseModel):
    """Modulo della pagina, anche quando i campi non stanno in un `<form>`."""

    selector: str
    # Vuoto se decide JavaScript: il metodo si conosce solo osservando l'invio.
    method: str
    action: str
    fields: list[FormField]
    submits: list[Submit]
    # Falso se la pagina lo tiene nascosto, per esempio in un menu chiuso.
    visible: bool = True

    @property
    def _place(self) -> str:
        parts = urlsplit(self.action)
        return f"{parts.path}#{parts.fragment}"

    @property
    def sets_password(self) -> bool:
        """Registrazione o cambio password: chiede una password, ma non per entrare."""
        passwords = [f for f in self.fields if f.type == "password" and f.visible]
        if len(passwords) > 1:
            return True
        # Alcuni accessi dichiarano `new-password` per disattivare il riempimento automatico.
        if not passwords or _LOGIN_PATH.search(self._place):
            return False
        return "new-password" in passwords[0].autocomplete.split() or bool(
            _NOT_LOGIN.search(self._place)
        )

    @property
    def has_password(self) -> bool:
        return not self.sets_password and any(field.type == "password" for field in self.fields)

    @property
    def asks_password(self) -> bool:
        return self.has_password and any(f.type == "password" and f.visible for f in self.fields)

    @property
    def asks_username(self) -> bool:
        """Primo passaggio di un accesso che chiede la password solo dopo."""
        asked = [f for f in self.fields if f.type not in ("hidden", "checkbox")]
        asked = [f for f in asked if f.visible and not f.custom]
        if len(asked) != 1 or asked[0].type not in ("text", "email", "tel"):
            return False
        if "username" in asked[0].autocomplete.split():
            return True
        place = self._place
        return bool(
            _LOGIN_PATH.search(place)
            and not _NOT_LOGIN.search(f"{place} {asked[0].name} {asked[0].label}")
            and _USERNAME.search(f"{asked[0].type} {asked[0].name} {asked[0].label}")
        )

    @property
    def is_login(self) -> bool:
        return self.has_password or self.asks_username


class Button(BaseModel):
    selector: str
    label: str = ""
    # Uno di tanti elementi uguali, come le righe di un elenco.
    repeated: bool = False
    # Riga di un elenco: premerla apre il singolo record.
    row: bool = False
    # Comando presente in ogni riga: il suo nome senza i dati del record, es. "Elimina".
    record: str = ""
    # Voce di un menu o di una finestra, visibile solo dopo averli aperti.
    popup: bool = False


class Step(BaseModel):
    """Passaggio di un modulo: solo i campi visibili e il pulsante per proseguire."""

    selector: str
    fields: list[FormField]
    button: Button
    # Vero se il pulsante invia invece di portare al passaggio successivo.
    last: bool = False

    @property
    def is_login(self) -> bool:
        form = Form(selector=self.selector, method="", action="", fields=self.fields, submits=[])
        return form.is_login or any(field.type == "password" for field in self.fields)


class Column(BaseModel):
    label: str
    sortable: bool = False
    sorted: Literal["", "ascending", "descending"] = ""
    # Pagina di dettaglio a cui portano le celle, es. `/customers/{id}`.
    link: str = ""


class Table(BaseModel):
    """Struttura di una tabella: i dati delle celle non vengono raccolti."""

    selector: str
    caption: str = ""
    columns: list[Column]
    rows: int


class Detail(BaseModel):
    """Etichetta di un dato in una scheda: il valore non viene raccolto."""

    label: str
    link: str = ""


class Link(BaseModel):
    url: str
    label: str = ""


class Components(BaseModel):
    forms: list[Form] = Field(default_factory=list)
    buttons: list[Button] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)
    tables: list[Table] = Field(default_factory=list)
    details: list[Detail] = Field(default_factory=list)
    # Primo passaggio dei moduli che ne hanno più di uno.
    wizards: list[Step] = Field(default_factory=list)

    @property
    def login_form(self) -> Form | None:
        """Il modulo con la password, altrimenti quello che chiede solo l'utente."""
        for matches in (
            lambda form: form.asks_password,
            lambda form: form.asks_username,
            lambda form: form.has_password,
        ):
            if found := next(filter(matches, self.forms), None):
                return found
        return None
