import socket

import pytest

from app.services.crawler.crawl4ai_adapter import host_rules
from app.services.crawler.policy import PolicyViolation
from app.services.crawler.resolver import OriginResolver

URL = "https://example.test"


def resolver(*addresses: str, private: tuple[str, ...] = ()) -> OriginResolver:
    return OriginResolver(private, lookup=lambda *_: list(addresses))


def test_public_address_is_accepted() -> None:
    resolved = resolver("2606:4700::1111", "1.1.1.1").resolve(URL)
    assert (str(resolved.address), resolved.private_exception) == ("1.1.1.1", False)


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "10.0.0.1",
        "172.16.0.1",
        "192.168.1.1",
        "100.64.0.1",
        "169.254.169.254",
        "0.0.0.0",  # noqa: S104
        "224.0.0.1",
        "255.255.255.255",
        "::1",
        "::",
        "fe80::1%eth0",
        "fc00::1",
        "fec0::1",
        "ff02::1",
        "::ffff:127.0.0.1",
        "2002:7f00:1::",
        "64:ff9b::7f00:1",
    ],
)
def test_non_public_addresses_are_rejected(address: str) -> None:
    with pytest.raises(PolicyViolation):
        resolver(address).resolve(URL)
    with pytest.raises(PolicyViolation):
        resolver("1.1.1.1", address).resolve(URL)


def test_unknown_host_is_rejected() -> None:
    def fail(*_: object) -> list[str]:
        raise socket.gaierror

    with pytest.raises(PolicyViolation, match="risolvibile"):
        OriginResolver(lookup=fail).resolve(URL)
    with pytest.raises(PolicyViolation, match="risolvibile"):
        resolver().resolve(URL)


def test_private_exception_is_limited_to_the_exact_origin() -> None:
    allowed = resolver("10.0.0.1", private=("http://demo:8000",))
    assert allowed.resolve("http://demo:8000/x").private_exception
    for url in ("http://demo:8001", "https://demo:8000", "http://other:8000"):
        with pytest.raises(PolicyViolation):
            allowed.resolve(url)


def test_link_local_is_never_allowed() -> None:
    with pytest.raises(PolicyViolation, match="link-local"):
        resolver("169.254.169.254", private=(URL,)).resolve(URL)


def test_browser_rules_pin_address_and_port() -> None:
    v4 = resolver("1.1.1.1").resolve(URL)
    v6 = resolver("2606:4700::1111").resolve("http://v6.test:8080")
    assert host_rules([v4, v6]) == (
        "MAP example.test:443 1.1.1.1:443, MAP v6.test:8080 [2606:4700::1111]:8080, MAP * ~NOTFOUND"
    )
