"""Hard offline guard.

When enabled, every network connection made from this process is refused,
including connections to localhost (a local proxy or VPN client listening on
localhost could otherwise forward data to the internet). Proxy settings are
ignored. Only Unix-domain sockets (local files, never the network) still work.
This is enforced in code, so a bug or a third-party library cannot send your
images, file names or tags anywhere, even by accident.

The only command that turns the guard off is `localsort setup`, which downloads
the AI model files. It downloads; it never uploads anything.
"""

from __future__ import annotations

import os
import socket

_ENABLED = False
_proxies: dict[str, str] = {}  # what was set before the guard, for the download process
_original_connect = socket.socket.connect
_original_connect_ex = socket.socket.connect_ex
_original_create_connection = socket.create_connection
_original_getaddrinfo = socket.getaddrinfo


class NetworkBlockedError(ConnectionRefusedError):
    """Raised when code tries to reach the network while offline mode is on."""


def _check(address) -> None:
    # Unix domain sockets use a str/bytes path, not (host, port).
    if isinstance(address, (str, bytes)):
        return
    host = address[0] if isinstance(address, tuple) and address else address
    raise NetworkBlockedError(
        f"LocalSort privacy guard blocked a network connection to {host!r}. "
        "Your images never leave this device."
    )


def _guarded_connect(self, address):
    _check(address)
    return _original_connect(self, address)


def _guarded_connect_ex(self, address):
    _check(address)
    return _original_connect_ex(self, address)


def _guarded_create_connection(address, *args, **kwargs):
    _check(address)
    return _original_create_connection(address, *args, **kwargs)


def _guarded_getaddrinfo(host, *args, **kwargs):
    # Block DNS lookups too, so even the name of a server is never requested.
    raise NetworkBlockedError(f"LocalSort privacy guard blocked a DNS lookup for {host!r}.")


def enable_offline_mode() -> None:
    """Block all non-loopback network access for the rest of this process."""
    global _ENABLED
    # Tell common ML libraries not to phone home either.
    for var in (
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
        "HF_DATASETS_OFFLINE",
        "HF_HUB_DISABLE_TELEMETRY",
        "DO_NOT_TRACK",
    ):
        os.environ[var] = "1"
    # Drop proxy settings so nothing is routed through a local relay.
    for var in list(os.environ):
        if var.lower() in ("http_proxy", "https_proxy", "all_proxy", "ftp_proxy"):
            _proxies[var] = os.environ.pop(var)
    socket.socket.connect = _guarded_connect
    socket.socket.connect_ex = _guarded_connect_ex
    socket.create_connection = _guarded_create_connection
    socket.getaddrinfo = _guarded_getaddrinfo
    _ENABLED = True


def outside_env() -> dict[str, str]:
    """The environment for `localsort setup`, the one command that may go online. Some
    networks only reach the internet through the proxy set there."""
    return {**os.environ, **_proxies}


def disable_offline_mode() -> None:
    global _ENABLED
    socket.socket.connect = _original_connect
    socket.socket.connect_ex = _original_connect_ex
    socket.create_connection = _original_create_connection
    socket.getaddrinfo = _original_getaddrinfo
    _ENABLED = False


def is_offline() -> bool:
    return _ENABLED


def self_test() -> list[tuple[str, bool]]:
    """Try to reach the internet and confirm every attempt is blocked."""
    results = []

    def attempt(name, fn):
        try:
            fn()
            results.append((name, False))  # it got through: bad
        except NetworkBlockedError:
            results.append((name, True))
        except OSError:
            # Failed for another reason (e.g. no internet). Not proof of the guard.
            results.append((name, False))

    attempt("DNS lookup (example.com)", lambda: socket.getaddrinfo("example.com", 443))
    attempt(
        "TCP connect (1.1.1.1:443)",
        lambda: socket.create_connection(("1.1.1.1", 443), timeout=3).close(),
    )

    def raw_socket():
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.settimeout(3)
            s.connect(("8.8.8.8", 53))
        finally:
            s.close()

    attempt("Raw socket (8.8.8.8:53)", raw_socket)

    def urllib_request():
        import urllib.request

        urllib.request.urlopen("https://example.com", timeout=3)

    def urllib_wrapped():
        try:
            urllib_request()
        except Exception as e:  # urllib wraps errors in URLError
            reason = getattr(e, "reason", e)
            if isinstance(reason, NetworkBlockedError) or isinstance(e, NetworkBlockedError):
                raise NetworkBlockedError() from e
            raise

    attempt("HTTPS request (urllib)", urllib_wrapped)
    return results
