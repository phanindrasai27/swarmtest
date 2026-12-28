import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from swarmtest.model import ApiBackend, RateLimitExhausted, TestRequest


EVENTS = []


def _note(note):
    """Record an event with no I/O: a list append, so the timing stays as it is."""
    EVENTS.append((time.time(), note))


def _dump(exc):
    """The only I/O the probe does, and only when something already failed."""
    print(f"\nprobe: {type(exc).__name__}: {exc}")
    for when, note in EVENTS:
        print(f"{when:.6f} {note}")


class Handler(BaseHTTPRequestHandler):
    """429 for the first ``limit`` requests, then a normal completion."""

    limit = 0
    seen = 0
    retry_after = "0"

    def _record(self, note):
        port = self.client_address[1] if self.client_address else 0
        conn = self.headers.get("Connection") if getattr(self, "headers", None) else None
        _note(f"S port={port} conn={conn} seen={type(self).seen} {note}")

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except Exception as exc:  # a server-side abort has to be visible too
            self._record(f"server error {type(exc).__name__}: {exc}")
            raise

    def finish(self):
        self._record("closing connection")
        super().finish()

    def do_POST(self):  # noqa: N802
        type(self).seen += 1
        self._record("POST start")
        if type(self).seen <= type(self).limit:
            self.send_response(429)
            self.send_header("retry-after", type(self).retry_after)
            self.end_headers()
            self.wfile.write(b'{"error": "rate limited"}')
            self._record("sent 429")
            return
        body = json.dumps({"choices": [{"message": {"content": "```python\nfrom m import f\n\ndef test_f():\n    assert f() == 1\n```"}}]})
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(body.encode())
        self._record("sent 200")

    def log_message(self, *args):
        pass


@pytest.fixture(autouse=True)
def probe(monkeypatch):
    """Timestamp each request attempt, in memory, with no printing on the way through."""
    import urllib.request
    real = urllib.request.urlopen

    def wrapped(*args, **kwargs):
        _note("C urlopen")
        try:
            result = real(*args, **kwargs)
        except BaseException as exc:
            _note(f"C urlopen raised {type(exc).__name__}: {exc}")
            raise
        _note("C urlopen returned")
        return result

    monkeypatch.setattr(urllib.request, "urlopen", wrapped)
    EVENTS.clear()


@pytest.fixture
def server():
    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()


def request():
    return TestRequest(worktree=None, module="m", function="f", source="def f():\n    return 1\n")


def test_a_429_is_waited_out_and_the_same_request_retried(server, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    Handler.seen = 0
    Handler.limit = 2
    backend = ApiBackend(model="test-model", base_url=f"http://127.0.0.1:{server.server_port}")

    try:
        code = backend.write_tests(request())
    except BaseException as exc:
        _note(f"C failed after requests={backend.requests} limited={backend.limited} "
              f"server_seen={Handler.seen}")
        _dump(exc)
        raise

    assert code.startswith("from m import f")
    assert backend.requests == 3  # two refusals, then the real call
    assert backend.limited == 2
    assert backend.stats()["rate_limited"] == 2


def test_it_gives_up_after_the_waits_are_spent(server, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    Handler.seen = 0
    Handler.limit = 99
    backend = ApiBackend(model="test-model", base_url=f"http://127.0.0.1:{server.server_port}", max_waits=2)

    try:
        with pytest.raises(RateLimitExhausted):
            backend.write_tests(request())
    except BaseException as exc:
        _note(f"C ended with {type(exc).__name__} after requests={backend.requests} "
              f"limited={backend.limited} server_seen={Handler.seen}")
        _dump(exc)
        raise
    assert backend.limited >= 3


def test_a_missing_key_is_a_clear_error(server, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    backend = ApiBackend(model="test-model", base_url=f"http://127.0.0.1:{server.server_port}")
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        backend.write_tests(request())
