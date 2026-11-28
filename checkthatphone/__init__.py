"""Official Python client for the CheckThatPhone API.

https://checkthatphone.com/docs

Zero dependencies — standard library only. Python 3.9+.

``client.lookup()`` and ``client.number_info()`` call API v2. API v1 keeps
working: to call it, use the 0.2.x releases of this package.
"""

from __future__ import annotations

import json
import math
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, List, Optional, Sequence, Tuple

from .types import LookupData, NumberInfoData

__version__ = "1.0.0"
__all__ = [
    "CheckThatPhone",
    "CheckThatPhoneError",
    "Lookup",
    "NumberInfo",
]

_DEFAULT_BASE_URL = "https://api.checkthatphone.com"

class CheckThatPhoneError(Exception):
    """Raised for non-2xx API responses.

    Branch on ``code`` and ``status``. ``title`` and ``detail`` are written
    for people and can be reworded.

    Attributes:
        status: HTTP status.
        code: a stable code: ``invalid_request``, ``unknown_check``,
            ``unauthorized``, ``payment_required``,
            ``safety_limit_reached``, ``method_not_allowed``,
            ``rate_limited``, ``quota_exceeded``, ``upstream_error``,
            ``lookup_timeout``, ``service_busy``. The API can add codes. A
            response with no code gives its error text, or
            ``HTTP <status>``.
        title: short summary of the problem, when the response carried one,
            else None.
        detail: human-readable detail, when the API provides one.
        request_id: the request's id, from the ``X-Request-Id`` header, when
            the response carried one. Quote it when you contact support.
        retry_after: seconds to wait before retrying, from the
            ``Retry-After`` header, when the response carried one.
    """

    def __init__(
        self,
        status: int,
        code: str,
        detail: Optional[str] = None,
        *,
        title: Optional[str] = None,
        request_id: Optional[str] = None,
        retry_after: Optional[int] = None,
    ):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.status = status
        self.code = code
        self.detail = detail
        self.title = title
        self.request_id = request_id
        self.retry_after = retry_after

    @property
    def retryable(self) -> bool:
        """True when retrying the identical request may succeed.

        True for a 429 and for any 5xx, except ``quota_exceeded``: the
        plan's credits for the billing period are used up, so the same
        request fails until the period ends or the plan changes.
        """
        if self.code == "quota_exceeded":
            return False
        return self.status == 429 or self.status >= 500


class Lookup:
    """The result of ``client.lookup()`` (API v2).

    Attributes:
        data: the record, a plain dictionary (see
            ``checkthatphone.types.LookupData``). A key never disappears;
            None means "not known".
        credits_used: credits this lookup cost. Same as
            ``data["meta"]["credits"]["total"]``.
        request_id: an id for this request. Quote it when you contact
            support.
    """

    def __init__(self, data: LookupData, credits_used: int, request_id: Optional[str] = None):
        self.data = data
        self.credits_used = credits_used
        self.request_id = request_id

    def __repr__(self) -> str:  # pragma: no cover
        return f"Lookup(credits_used={self.credits_used}, request_id={self.request_id!r})"


class NumberInfo:
    """The result of ``client.number_info()`` (API v2). Costs no credits.

    Attributes:
        data: the answer, a plain dictionary (see
            ``checkthatphone.types.NumberInfoData``).
        request_id: the request's id, when the response carried one, else
            None.
    """

    def __init__(self, data: NumberInfoData, request_id: Optional[str] = None):
        self.data = data
        self.request_id = request_id

    def __repr__(self) -> str:  # pragma: no cover
        return f"NumberInfo(request_id={self.request_id!r})"


def _header(headers: Any, name: str) -> Optional[str]:
    """One response header as a string, or None."""
    if headers is None:
        return None
    try:
        value = headers.get(name)
    except AttributeError:
        return None
    return value if isinstance(value, str) and value != "" else None


def _retry_after(headers: Any) -> Optional[int]:
    """``Retry-After`` in whole seconds, rounded up. None when absent or not a number."""
    value = _header(headers, "Retry-After")
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        return None
    if not math.isfinite(seconds) or seconds < 0:
        return None
    return math.ceil(seconds)


def _error_from(e: urllib.error.HTTPError) -> CheckThatPhoneError:
    """Turn an error response into the exception.

    The API sends problem details (RFC 9457) with a stable ``code``. A
    response that is not a problem document, for example from a path the API
    does not have, is read as far as it goes: its ``error`` text when it has
    one, else ``HTTP <status>``.
    """
    try:
        body = json.loads(e.read().decode() or "{}")
    except (ValueError, OSError, AttributeError):
        body = {}
    finally:
        try:
            e.close()  # the body is read; let go of the connection
        except (OSError, AttributeError):
            pass
    if not isinstance(body, dict):
        body = {}

    code = body.get("code")
    if not isinstance(code, str) or not code:
        code = body.get("error") or f"HTTP {e.code}"
    title = body.get("title")
    detail = body.get("detail")
    headers = getattr(e, "headers", None)
    return CheckThatPhoneError(
        e.code,
        code,
        detail if isinstance(detail, str) else None,
        title=title if isinstance(title, str) else None,
        request_id=_header(headers, "X-Request-Id"),
        retry_after=_retry_after(headers),
    )


def _check_names(checks: Optional[Sequence[str]]) -> List[str]:
    """The ``checks`` argument as a list. Types are checked; names are not."""
    if checks is None:
        return []
    if isinstance(checks, (str, bytes)):
        raise TypeError('checks must be a list of check names, for example ["litigator"], not one string')
    names = list(checks)
    for name in names:
        if not isinstance(name, str):
            raise TypeError("checks must contain only strings")
    return names


def _meta(payload: Any, key: str) -> Any:
    try:
        return payload["meta"][key]
    except (KeyError, TypeError, IndexError):
        return None


def _request_id(payload: Any, headers: Any) -> Optional[str]:
    """The request's id: the ``X-Request-Id`` header, else ``meta.request_id``."""
    from_body = _meta(payload, "request_id")
    return _header(headers, "X-Request-Id") or (from_body if isinstance(from_body, str) else None)


class CheckThatPhone:
    """CheckThatPhone API client.

    Usage::

        from checkthatphone import CheckThatPhone

        client = CheckThatPhone(api_key="ctp_live_...")
        result = client.lookup("2125550100", checks=["litigator", "dnc_state"])
        result.data["number"]["line_type"]      # "mobile"
        result.data["sms"]["line_can_receive"]  # True
        litigator = result.data["compliance"]["litigator"]
        if litigator["status"] == "checked" and litigator["match"]:
            ...
    """

    def __init__(self, api_key: str, *, base_url: str = _DEFAULT_BASE_URL, timeout: float = 15.0):
        if not api_key or not isinstance(api_key, str):
            raise ValueError(
                "api_key is required — create one at https://checkthatphone.com/dashboard/keys"
            )
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def lookup(
        self,
        phone: str,
        *,
        ip: Optional[str] = None,
        checks: Optional[Sequence[str]] = None,
    ) -> Lookup:
        """Look up one US/Canada phone number (API v2).

        Args:
            phone: the number as written. 10 digits, or 11 digits starting
                with 1; other characters are ignored, so "(212) 555-0100"
                and "+1 212 555 0100" are fine. A number that cannot exist
                is not an error: the record comes back with
                ``number.valid`` False and costs 0 credits.
            ip: an IPv4 or IPv6 address to place. The answer is in
                ``ip_location``, apart from the number's own ``location``.
            checks: the optional checks to run, by name:

                * ``litigator``: checks the number against the TCPA
                  litigator database. 1 credit, charged whenever it is
                  requested.
                * ``landline_sms``: for a landline, checks whether the line
                  is text-enabled. 1 credit, charged only when the check
                  ran (it does not run on mobile lines).
                * ``dnc_state``: checks the number against state
                  do-not-call lists (38 states plus DC). Free. It does not
                  look at the federal Do Not Call registry.
                * ``dnc_complainer``: checks the number against a list of
                  people who have lodged complaints against telemarketers.
                  Free.

                A check you do not name does not run and reports
                ``not_requested``. The API refuses a name it does not know
                (``unknown_check``), so a typo never skips a check
                silently.

        Returns:
            A ``Lookup``. ``result.data`` is the record, a plain dictionary:
            ``number``, ``carrier``, ``sms``, ``compliance``, ``location``,
            ``ip_location``, ``meta``.

            ``data["sms"]["line_can_receive"]`` is a fact about the line.
            It is not advice to send: read the ``compliance`` results and
            your own consent records before you message anyone.

        Raises:
            CheckThatPhoneError: for any non-2xx API response.
            TypeError: when ``checks`` is a single string or holds a
                non-string, or when a keyword other than ``ip`` and
                ``checks`` is passed.
        """
        body: dict[str, Any] = {"phone": phone}
        if ip:
            body["ip"] = ip
        names = _check_names(checks)
        if names:
            body["checks"] = names

        payload, headers = self._send("POST", "/v2/lookup", body)

        total = _meta(payload, "credits")
        total = total.get("total") if isinstance(total, dict) else None
        if not isinstance(total, int) or isinstance(total, bool):
            try:
                total = int(_header(headers, "X-Credits-Used") or 0)
            except ValueError:
                total = 0
        return Lookup(
            data=payload,
            credits_used=total,
            request_id=_request_id(payload, headers),
        )

    def number_info(self, phone: str) -> NumberInfo:
        """What a North American number says on its own (API v2). Free.

        Whether the number can exist, how to write it, and the area code's
        country, region, kind and time zones. No carrier lookup is made, so
        it does not say whether the number is assigned to anyone. Costs 0
        credits.

        The number travels in the URL of a GET request. ``lookup`` sends it
        in the body of a POST.

        Args:
            phone: the number as written, in any common format.

        Raises:
            CheckThatPhoneError: for any non-2xx API response.
        """
        if not isinstance(phone, str):
            raise TypeError("phone must be a string")
        payload, headers = self._send("GET", "/v2/number-info/" + urllib.parse.quote(phone, safe=""))
        return NumberInfo(data=payload, request_id=_header(headers, "X-Request-Id"))

    def _send(self, method: str, path: str, body: Optional[dict[str, Any]] = None) -> Tuple[Any, Any]:
        """One request. Returns the decoded JSON body and the response headers."""
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": f"checkthatphone-python/{__version__}",
        }
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(f"{self._base_url}{path}", data=data, headers=headers, method=method)

        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as res:
                payload = json.loads(res.read().decode() or "{}")
                return payload, getattr(res, "headers", None)
        except urllib.error.HTTPError as e:
            raise _error_from(e) from None
