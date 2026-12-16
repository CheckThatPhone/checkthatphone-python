"""The shapes of API v2 responses, as ``TypedDict`` definitions.

Responses are plain dictionaries. These types describe them for editors and
type checkers; nothing is checked at run time.

Three rules hold for every v2 response:

* A key never disappears. ``None`` means "not known".
* The result fields of a check are present only when its ``status`` is
  ``"checked"``. Read ``status`` first.
* Fields with a fixed vocabulary (line types, statuses, reasons, error codes)
  are typed ``str``, because the API can add values. Handle a value you do
  not know as the cautious case.
"""

from __future__ import annotations

from typing import List, Optional, TypedDict

__all__ = [
    "AreaCode",
    "Carrier",
    "Compliance",
    "DncComplainerCheck",
    "DncStateCheck",
    "IpLocation",
    "LandlineSmsCheck",
    "LitigatorCheck",
    "Location",
    "LookupCredits",
    "LookupData",
    "LookupMeta",
    "LookupNumber",
    "NumberInfoData",
    "NumberInfoMeta",
    "NumberInfoNumber",
    "OriginalCarrier",
    "Sms",
    "TimeZone",
]


# ── Shared ───────────────────────────────────────────────────────────────────


class TimeZone(TypedDict):
    name: str
    """IANA name, for example ``America/New_York``."""
    utc_offset: Optional[str]
    """Offset from UTC at the moment of the request, for example ``-05:00``.
    It follows daylight saving."""


class _Check(TypedDict):
    status: str
    """One of:

    * ``checked``: the check ran. Its result fields are present.
    * ``not_requested``: the request did not ask for this check. Nothing is
      known either way.
    * ``not_applicable``: the check cannot apply to this number, for example
      the landline SMS check on a mobile line.
    * ``not_covered``: there is no data for this number's state or country,
      so a "clear" result would mean nothing.
    * ``skipped``: the check was requested and applies, but did not run for
      this lookup. Nothing is known either way.
    * ``error``: the check ran and failed. Treat the result as unavailable,
      never as clear.
    """


# ── Lookup: client.lookup() ──────────────────────────────────────────────────


class OriginalCarrier(TypedDict):
    """The company the number was first assigned to. Not who serves it today:
    that is ``carrier``."""

    name: str
    """Named the same way as ``carrier.name``, so the two can be compared."""
    brand: Optional[str]
    """One name for that company and its variants, as in ``carrier.brand``."""
    registered_name: str
    """The same company under its registered name. For a US number this is a
    legal name in capitals, for example
    ``NEW CINGULAR WIRELESS PCS, LLC - GA``."""
    ocn: Optional[str]
    """That company's Operating Company Number."""


class LookupNumber(TypedDict):
    """The number itself: how to write it, whether it exists, what kind of
    line it is."""

    e164: Optional[str]
    """E.164 form, for example ``+12125551234``. None when the number cannot
    exist."""
    national: Optional[str]
    """National format: ``(212) 555-1234``."""
    international: Optional[str]
    """International format: ``+1 212-555-1234``."""
    rfc3966: Optional[str]
    """As a ``tel:`` link: ``tel:+1-212-555-1234``."""
    valid: Optional[bool]
    """True when the live carrier lookup found the number. False when the
    number is not assigned to anyone or cannot exist. None when the carrier
    lookup gave no answer."""
    invalid_reason: Optional[str]
    """Why the number is not valid. None for a valid number. Known values:
    ``not_assigned``, ``wrong_length``, ``area_code_starts_0_or_1``,
    ``area_code_is_service_code``, ``exchange_starts_0_or_1``."""
    line_type: str
    """Known values: ``mobile``, ``landline`` (this includes most internet
    phone numbers; ``carrier.category`` says more), ``toll_free``,
    ``premium``, ``non_geographic``, ``unknown``."""
    ported: Optional[bool]
    """True when the number has been moved to a different carrier than the
    one it was first assigned to."""
    deactivation_date: Optional[str]
    """The date a carrier deactivated the number, as ``YYYY-MM-DD``. It shows
    for up to 45 days after the deactivation, then becomes None."""
    original_carrier: Optional[OriginalCarrier]
    """None when there is no record."""
    test_number: bool
    """True for one of the test numbers (555-0100 to 555-0199). The record is
    then a fixed example, not a real lookup."""


class Carrier(TypedDict):
    """The carrier that serves the number now."""

    name: Optional[str]
    """Carrier name. It is the company that holds the number, so one network
    appears under several names (``AT&T Illinois``, ``AT&T Mobility``)."""
    brand: Optional[str]
    """One name for the carrier and its variants: ``AT&T`` for
    ``AT&T Illinois``."""
    voip_provider: Optional[bool]
    """VoIP detection, by carrier: True when the carrier is an internet-phone
    (VoIP) provider, such as Bandwidth, Twilio or a cable phone service. It
    describes the carrier, not the person. None when the lookup names no
    carrier."""
    voip_wholesale: Optional[bool]
    """True when the carrier is one of the wholesale providers behind calling
    and texting apps and business phone systems. A narrower fact than
    ``voip_provider``. None when the lookup names no carrier."""
    ocn: Optional[str]
    """Operating Company Number. Four characters; it can contain a letter."""
    lrn: Optional[str]
    """Local Routing Number: the number calls and texts are routed to."""
    category: Optional[str]
    """How the carrier registry classes the company, for example
    ``WIRELESS``, ``PCS``, ``CLEC``, ``ILEC``, ``RBOC``, ``IPES``. A registry
    class, not a line type: use ``number.line_type`` for that."""


class LandlineSmsCheck(_Check, total=False):
    """The ``landline_sms`` check."""

    enabled: bool
    """Present when the status is ``checked``: True when the landline is
    text-enabled."""
    provider: Optional[str]
    """Present when the status is ``checked``: the messaging provider that
    serves the landline, when there is one."""


class Sms(TypedDict):
    """Whether the line can take a text message. A fact about the line, not
    advice to send."""

    line_can_receive: bool
    """True when the number is valid, on a line that takes texts (a mobile
    line, or a landline the landline SMS check found to be text-enabled) and
    has not been deactivated recently. Litigator and do-not-call results
    never change it."""
    reasons: List[str]
    """Why ``line_can_receive`` is False. Empty when it is True. Known
    values: ``invalid_number``, ``not_sms_capable``, ``recently_deactivated``,
    ``unspecified``."""
    landline: LandlineSmsCheck


class LitigatorCheck(_Check, total=False):
    """The ``litigator`` check."""

    match: bool
    """Present when the status is ``checked``: True when the number is in the
    TCPA litigator database."""
    type: Optional[str]
    """For a match, how it is classed: ``litigator``, ``plaintiff`` or
    ``agitator``. None when there is no match."""
    name: Optional[str]
    """For a match, the name on record, when there is one. Handle it with
    care and do not log it without need."""


class DncStateCheck(_Check, total=False):
    """The ``dnc_state`` check."""

    listed: bool
    """Present when the status is ``checked``: True when the number is on a
    state do-not-call list the check covers."""


class DncComplainerCheck(_Check, total=False):
    """The ``dnc_complainer`` check."""

    listed: bool
    """Present when the status is ``checked``: True when the number is on the
    complainer list."""


class Compliance(TypedDict):
    """The checks you asked for, each with its own status. None of these
    results changes ``sms.line_can_receive``."""

    litigator: LitigatorCheck
    dnc_state: DncStateCheck
    dnc_complainer: DncComplainerCheck


class Location(TypedDict):
    """Where the number was issued. It is not where the person is now: people
    keep their numbers when they move."""

    country: Optional[str]
    """Two-letter country code. None for toll-free and other codes that
    belong to no country."""
    region: Optional[str]
    """State, province or territory, as a two-letter code. None when the area
    code spans more than one (see ``regions``)."""
    regions: List[str]
    """Every state, province or territory the area code covers."""
    city: Optional[str]
    """A city for the number, when the lookup supplied one."""
    rate_center: Optional[str]
    """The rate centre: the local calling area the number was issued in. For
    a US number it is an abbreviation (``JERSEYCITY``), for a Canadian number
    a place name (``Toronto``). None when there is no record."""
    time_zones: List[TimeZone]
    """Every time zone the area code covers. An area code that spans two
    zones lists both."""


class IpLocation(TypedDict):
    """Where the IP address you sent is. It describes that address, which can
    be a home connection, a mobile network, an office or a VPN."""

    located: bool
    """True when the IP address could be placed. When False the other fields
    are None."""
    country: Optional[str]
    region: Optional[str]
    city: Optional[str]
    time_zone: Optional[str]
    """IANA time zone of the IP address."""
    in_number_region: Optional[bool]
    """True when the IP address is in the same state or province as the
    number's area code. None when either is not known."""


class LookupCredits(TypedDict):
    total: int
    """Credits this lookup cost. 0 for a test number and for a number that
    cannot exist."""
    lookup: Optional[int]
    """Of the total: the lookup itself."""
    litigator: Optional[int]
    """Of the total: the litigator check."""
    landline_sms: Optional[int]
    """Of the total: the landline SMS check. 0 when it did not run."""


class LookupMeta(TypedDict):
    checked_at: str
    """When the lookup ran, in UTC: ``2026-11-23T00:26:43Z``."""
    credits: LookupCredits
    request_id: str
    """An id for this request. Quote it when you contact support."""


class LookupData(TypedDict):
    """The record ``client.lookup()`` returns in ``result.data``."""

    number: LookupNumber
    carrier: Optional[Carrier]
    """None for a number that is not assigned."""
    sms: Sms
    compliance: Compliance
    location: Location
    ip_location: Optional[IpLocation]
    """None when the request sent no ``ip``."""
    meta: LookupMeta


# ── Number info: client.number_info() ────────────────────────────────────────


class NumberInfoNumber(TypedDict):
    possible: bool
    """True when the number passes the fixed rules of the North American
    Numbering Plan. It does not say the number is assigned to anyone."""
    invalid_reason: Optional[str]
    """Known values: ``wrong_length``, ``area_code_starts_0_or_1``,
    ``area_code_is_service_code``, ``exchange_starts_0_or_1``."""
    e164: Optional[str]
    national: Optional[str]
    international: Optional[str]
    rfc3966: Optional[str]
    test_number: bool
    """True for one of the test numbers (555-0100 to 555-0199)."""


class AreaCode(TypedDict):
    code: str
    known: bool
    """False when the area code is not in the API's copy of the numbering
    plan. It may be new."""
    in_service: Optional[bool]
    in_service_from: Optional[str]
    """For a code that is assigned but not in service yet: the date it
    starts, when one is set."""
    kind: Optional[str]
    """Known values: ``geographic``, ``toll_free``, ``premium``,
    ``non_geographic``."""
    country: Optional[str]
    """Two-letter country code. None for toll-free and other codes that
    belong to no country."""
    region: Optional[str]
    """State, province or territory. None when the code spans several (see
    ``regions``) or has none."""
    regions: List[str]


class NumberInfoMeta(TypedDict):
    checked_at: str
    credits_used: int
    """Always 0."""
    area_code_data_date: Optional[str]
    """Date of the numbering-plan data this answer was read from."""


class NumberInfoData(TypedDict):
    """The answer ``client.number_info()`` returns in ``result.data``."""

    number: NumberInfoNumber
    area_code: Optional[AreaCode]
    """None when the number cannot exist."""
    time_zones: List[TimeZone]
    """Every time zone the area code covers."""
    meta: NumberInfoMeta
