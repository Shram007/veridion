"""Checks a web address before an agent is sent to it."""
import ipaddress
import re
import socket
from urllib.parse import urlsplit

MAX_URL = 2000
MAX_SCENARIO = 2000
_LOCAL_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")


class TargetError(ValueError):
    """The address or scenario can't be used. The message is safe to show."""


def _as_ip(host):
    """Read a host as an IP address, including forms like 127.1 or 2130706433."""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    if re.fullmatch(r"[0-9a-fx.]+", host, re.I):
        try:
            return ipaddress.ip_address(socket.inet_aton(host))
        except OSError:
            pass
    return None


def _is_public(ip):
    mapped = getattr(ip, "ipv4_mapped", None)
    ip = mapped or ip
    return ip.is_global and not ip.is_multicast


def check_url(url, resolve=socket.getaddrinfo):
    """Return the address if it is a public web page, or raise TargetError."""
    url = (url or "").strip()
    if not url or len(url) > MAX_URL or re.search(r"[\s\x00-\x1f\\]", url):
        raise TargetError("Enter a full web address, like https://example.com.")
    try:
        parts = urlsplit(url)
        host, port = (parts.hostname or "").rstrip("."), parts.port
    except ValueError:
        raise TargetError("That web address isn't valid.") from None
    if parts.scheme not in ("http", "https") or not host:
        raise TargetError("The address has to start with http:// or https://.")
    if parts.username is not None or parts.password is not None:
        raise TargetError("Leave user names and passwords out of the address.")

    private = TargetError("That address is on a private network. The test browser runs in the cloud and only opens public sites.")
    ip = _as_ip(host)
    if ip is not None:
        if not _is_public(ip):
            raise private
        return url
    if "." not in host or host.endswith(_LOCAL_SUFFIXES):
        raise private
    try:
        found = resolve(host, port or (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise TargetError(f"Couldn't find a site at {host}.") from None
    if not found or not all(_is_public(ipaddress.ip_address(item[4][0].split("%")[0])) for item in found):
        raise private
    return url


def check_scenario(scenario):
    scenario = (scenario or "").strip()
    if not scenario:
        raise TargetError("Describe what to test.")
    if len(scenario) > MAX_SCENARIO:
        raise TargetError(f"Keep the scenario under {MAX_SCENARIO} characters.")
    return scenario
