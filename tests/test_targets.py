import pytest

from agent.targets import TargetError, check_scenario, check_url


def dns(*addresses):
    return lambda host, port, type: [(2, 1, 6, "", (address, port)) for address in addresses]


def test_public_site_is_allowed():
    assert check_url(" https://example.com/a?b=1 ", dns("93.184.216.34")) == "https://example.com/a?b=1"


@pytest.mark.parametrize("url", [
    "", "example.com", "ftp://example.com", "file:///etc/passwd", "javascript:alert(1)", "https://", "https://a b.com",
    "https://user:pass@example.com", "https://example.com:99999", "http://localhost:5000", "http://intranet",
    "http://printer.local", "http://metadata.google.internal", "http://127.0.0.1", "http://127.1", "http://2130706433",
    "http://0x7f.0.0.1", "http://169.254.169.254/latest/meta-data", "http://10.0.0.8", "http://192.168.1.1",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "http://0.0.0.0", "http://localhost./",
])
def test_everything_else_is_refused(url):
    with pytest.raises(TargetError):
        check_url(url, dns("93.184.216.34"))


def test_name_that_points_inside_is_refused():
    with pytest.raises(TargetError, match="private"):
        check_url("https://sneaky.example", dns("93.184.216.34", "10.0.0.8"))


def test_unknown_name_is_explained():
    def missing(*args, **kwargs):
        raise OSError
    with pytest.raises(TargetError, match="Couldn't find"):
        check_url("https://nope.example", missing)


def test_scenario_limits():
    assert check_scenario("  log in ") == "log in"
    for bad in ("", "   ", None, "x" * 2001):
        with pytest.raises(TargetError):
            check_scenario(bad)
