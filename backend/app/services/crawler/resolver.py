"""Verifica gli indirizzi IP di un'origine prima di autorizzarla o visitarla."""

import ipaddress
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from app.services.crawler.policy import PolicyViolation, parse_origin

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Lookup = Callable[[str, int], list[str]]

_NAT64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))


@dataclass(frozen=True)
class ResolvedOrigin:
    host: str
    port: int
    address: IPAddress
    private_exception: bool


def system_lookup(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]


def is_public(address: IPAddress) -> bool:
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return is_public(address.ipv4_mapped)
        # Gli indirizzi di transizione possono nascondere un IPv4 privato.
        if address.sixtofour or address.teredo or any(address in net for net in _NAT64):
            return False
        if address.is_site_local:
            return False
    return address.is_global and not address.is_multicast and not address.is_reserved


class OriginResolver:
    """`private_origins` elenca le sole origini esatte ammesse su rete privata."""

    def __init__(self, private_origins: Iterable[str] = (), lookup: Lookup = system_lookup) -> None:
        self._private_origins = frozenset(parse_origin(origin) for origin in private_origins)
        self._lookup = lookup

    def resolve(self, url: str) -> ResolvedOrigin:
        origin = parse_origin(url)
        _, host, port = origin
        try:
            # L'eventuale zona IPv6 (fe80::1%eth0) non serve alla verifica.
            found = {ipaddress.ip_address(a.split("%")[0]) for a in self._lookup(host, port)}
        except (OSError, UnicodeError) as error:
            raise PolicyViolation("Il nome host non è risolvibile") from error
        if not found:
            raise PolicyViolation("Il nome host non è risolvibile")

        private = not all(is_public(address) for address in found)
        if private:
            if origin not in self._private_origins:
                raise PolicyViolation("L'host punta a una rete privata, locale o riservata")
            if any(address.is_link_local for address in found):
                raise PolicyViolation("Gli indirizzi link-local non sono mai ammessi")
        address = min(found, key=lambda a: (a.version, int(a)))
        return ResolvedOrigin(host, port, address, private)
