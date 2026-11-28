"""Stand-ins for urllib responses. No test touches the network."""

import io
import json
import pathlib
import urllib.error
from email.message import Message
from unittest import mock

FIXTURES = json.loads((pathlib.Path(__file__).parent / "fixtures" / "v2.json").read_text())


def example(example_id):
    """One of the API's own example lookups: {"request": ..., "response": ...}."""
    for item in FIXTURES["lookup_examples"]:
        if item["id"] == example_id:
            return item
    raise KeyError(example_id)


def _headers(headers):
    message = Message()
    for name, value in (headers or {}).items():
        message[name] = value
    return message


def fake_response(body, headers=None):
    """A successful response, usable as the context manager urlopen returns."""
    res = mock.MagicMock()
    res.read.return_value = (body if isinstance(body, bytes) else json.dumps(body).encode())
    res.headers = _headers(headers)
    res.__enter__ = mock.MagicMock(return_value=res)
    res.__exit__ = mock.MagicMock(return_value=False)
    return res


def http_error(status, body, headers=None):
    """A non-2xx response, as urlopen raises it."""
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    return urllib.error.HTTPError("https://api.checkthatphone.com/", status, "error", _headers(headers), io.BytesIO(raw))


def problem(status, code, title, detail=None, headers=None):
    """An API v2 error: RFC 9457 problem details with a stable code."""
    body = {"type": "about:blank", "title": title, "status": status, "code": code}
    if detail:
        body["detail"] = detail
    return http_error(status, body, {"Content-Type": "application/problem+json; charset=utf-8", **(headers or {})})


class Recorder:
    """Records every request the client makes and answers with canned responses."""

    def __init__(self, *responses):
        self._responses = list(responses)
        self.requests = []
        self.timeouts = []

    def __call__(self, req, timeout=None):
        self.requests.append(req)
        self.timeouts.append(timeout)
        response = self._responses.pop(0) if len(self._responses) > 1 else self._responses[0]
        if isinstance(response, Exception):
            raise response
        return response

    @property
    def last(self):
        return self.requests[-1]

    def body(self):
        return json.loads(self.last.data.decode()) if self.last.data is not None else None

    def patch(self):
        return mock.patch("urllib.request.urlopen", side_effect=self)
