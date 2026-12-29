import re
from collections.abc import Iterable
from urllib.parse import urlsplit

_DEFAULT_PORTS = {"http": 80, "https": 443}
READ_ONLY_METHODS = frozenset({"GET", "HEAD"})

# Spazi, caratteri di controllo e "\\" sono interpretati diversamente dai browser.
_AMBIGUOUS = re.compile(r"[\x00-\x20\x7f\\]")
_HOSTNAME = re.compile(r"[a-z0-9_-]+(\.[a-z0-9_-]+)*|[0-9a-f:.]*:[0-9a-f:.]*")

Origin = tuple[str, str, int]


class PolicyViolation(Exception):
    """La navigazione richiesta è fuori dal perimetro autorizzato."""


def parse_origin(url: str) -> Origin:
    if _AMBIGUOUS.search(url):
        raise PolicyViolation("L'URL contiene caratteri non ammessi")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as error:
        raise PolicyViolation("URL non valido") from error
    if parts.scheme not in _DEFAULT_PORTS or not parts.hostname:
        raise PolicyViolation("Sono ammessi solo URL http e https con un host")
    if parts.username is not None or parts.password is not None:
        raise PolicyViolation("Credenziali non ammesse nell'URL")
    if not _HOSTNAME.fullmatch(parts.hostname):
        raise PolicyViolation("Nome host non valido: per i domini internazionali usa la forma xn--")
    if port == 0:
        raise PolicyViolation("Porta non valida")
    return parts.scheme, parts.hostname, port or _DEFAULT_PORTS[parts.scheme]


def format_origin(origin: Origin) -> str:
    scheme, host, port = origin
    netloc = f"[{host}]" if ":" in host else host
    return f"{scheme}://{netloc}" + ("" if port == _DEFAULT_PORTS[scheme] else f":{port}")


class CrawlPolicy:
    """Autorizza origini esatte: nessun sottodominio, porta o schema implicito."""

    def __init__(
        self,
        allowed_origins: Iterable[str],
        related: Iterable[str] = (),
        login: Iterable[str] = (),
    ) -> None:
        self._origins = frozenset(parse_origin(origin) for origin in allowed_origins)
        # Servizi usati dalle pagine (API, CDN): si caricano, ma non si navigano.
        self._related = frozenset(parse_origin(origin) for origin in related) - self._origins
        # Siti di accesso (SSO): si aprono per far entrare la persona, mai per esplorarli.
        self._login = frozenset(parse_origin(origin) for origin in login) - self._origins
        self._declared_reads: frozenset[str] = frozenset()
        if not self._origins:
            raise ValueError("Serve almeno un'origine autorizzata")

    @property
    def origins(self) -> list[str]:
        return sorted(format_origin(origin) for origin in self._origins)

    @property
    def related(self) -> list[str]:
        return sorted(format_origin(origin) for origin in self._related | self._login)

    def is_login_site(self, url: str) -> bool:
        try:
            return parse_origin(url) in self._login
        except PolicyViolation:
            return False

    def check_page(self, url: str) -> None:
        """Pagina su cui il browser può trovarsi: l'applicazione o il suo sito di accesso."""
        if not self.is_login_site(url):
            self.check(url)

    def allows_page(self, method: str, url: str) -> bool:
        return self.allows_request(method, url) or (
            method.upper() in READ_ONLY_METHODS and self.is_login_site(url)
        )

    def declare_reads(self, urls: Iterable[str]) -> None:
        """POST che una persona ha dichiarato di sola lettura; sostituisce l'elenco."""
        self._declared_reads = frozenset(urls)

    def is_declared_read(self, method: str, url: str) -> bool:
        """Vale l'indirizzo esatto, senza parametri, e solo verso un sito ancora autorizzato."""
        if method.upper() != "POST" or url not in self._declared_reads:
            return False
        try:
            return parse_origin(url) in self._origins | self._related
        except PolicyViolation:
            return False

    def check(self, url: str) -> None:
        if parse_origin(url) not in self._origins:
            raise PolicyViolation("Origine non autorizzata")

    def allows_request(self, method: str, url: str) -> bool:
        if method.upper() not in READ_ONLY_METHODS:
            return False
        try:
            self.check(url)
        except PolicyViolation:
            return False
        return True

    def allows_resource(self, method: str, url: str) -> bool:
        """Richieste fatte da una pagina già aperta, non navigazioni."""
        if self.allows_request(method, url):
            return True
        try:
            allowed = self._related | self._login
            return method.upper() in READ_ONLY_METHODS and parse_origin(url) in allowed
        except PolicyViolation:
            return False
