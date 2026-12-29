import pytest

from app.services.crawler.policy import CrawlPolicy, PolicyViolation, format_origin, parse_origin
from app.services.crawler.urls import split_origin


@pytest.fixture
def policy() -> CrawlPolicy:
    return CrawlPolicy(["https://example.test"])


@pytest.mark.parametrize("url", ["https://example.test/a?b=1", "https://EXAMPLE.test:443/"])
def test_same_origin_is_allowed(policy: CrawlPolicy, url: str) -> None:
    policy.check(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/",
        "https://example.test:8443/",
        "https://sub.example.test/",
        "https://example.test.evil.test/",
        "https://example.test@evil.test/",
        "https://user:pw@example.test/",
        "https://example.test:invalid/",
        "https://example.test:0/",
        "https://example.test\\@evil.test/",
        " https://example.test/",
        "https://exa\tmple.test/",
        "https://esèmpio.test/",
        "file:///etc/passwd",
        "raw:<p>x</p>",
        "",
    ],
)
def test_everything_else_is_rejected(policy: CrawlPolicy, url: str) -> None:
    with pytest.raises(PolicyViolation):
        policy.check(url)


def test_empty_allowlist_is_an_error() -> None:
    with pytest.raises(ValueError):
        CrawlPolicy([])


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_write_methods_are_rejected(policy: CrawlPolicy, method: str) -> None:
    assert policy.allows_request("get", "https://example.test/")
    assert not policy.allows_request(method, "https://example.test/")


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("HTTPS://Example.test:443/a", "https://example.test"),
        ("http://example.test:8080", "http://example.test:8080"),
        ("http://[2606:4700::1]:81/", "http://[2606:4700::1]:81"),
    ],
)
def test_origin_is_normalized(url: str, expected: str) -> None:
    assert format_origin(parse_origin(url)) == expected


def test_related_origins_load_resources_but_are_never_navigated() -> None:
    policy = CrawlPolicy(["https://example.test"], ["https://api.example.test"])
    url = "https://api.example.test/orders"
    assert policy.allows_resource("GET", url)
    assert not policy.allows_resource("POST", url)
    assert not policy.allows_request("GET", url)
    assert not policy.allows_resource("GET", "https://cdn.example.test/lib.js")
    with pytest.raises(PolicyViolation):
        policy.check(url)


def test_declared_read_is_exact() -> None:
    policy = CrawlPolicy(
        ["https://example.test"], ["https://api.example.test"], ["https://sso.test"]
    )
    url = "https://example.test/search"
    assert not policy.is_declared_read("POST", url)
    policy.declare_reads(
        [url, "https://api.example.test/find", "https://sso.test/x", "https://a.b/x"]
    )
    assert policy.is_declared_read("POST", url)
    assert policy.is_declared_read("POST", "https://api.example.test/find")
    for other in (f"{url}?a=1", f"{url}/", f"{url}/all", "https://sso.test/x", "https://a.b/x"):
        assert not policy.is_declared_read("POST", other)
    assert not policy.is_declared_read("DELETE", url)
    # Una navigazione o l'invio di un modulo non passa da qui.
    assert not policy.allows_page("POST", url)
    policy.declare_reads([])
    assert not policy.is_declared_read("POST", url)


def test_split_origin() -> None:
    assert split_origin("/orders/{id}") == ("", "/orders/{id}")
    assert split_origin("https://api.x/orders") == ("https://api.x", "/orders")
    assert split_origin("https://api.x") == ("https://api.x", "/")
