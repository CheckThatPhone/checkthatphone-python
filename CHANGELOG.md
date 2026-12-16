# Changelog

## 1.1.0 (2026-12-15)

### Added

- `carrier.voip_provider` in the lookup record and its type: VoIP detection, by carrier. It is `True` when the number's carrier is an internet-phone (VoIP) provider, such as Bandwidth, Twilio or a cable phone service. There is no VoIP line type: these numbers usually come back as `landline`. No option to pass and no extra credit.

## 1.0.0 (2026-11-28)

`client.lookup()` now calls API v2 and returns a new record. API v1 keeps working: to stay on it, stay on the 0.2.x releases of this package.

### Changed (breaking)

- `client.lookup(phone, ip=None, checks=None)` calls `POST /v2/lookup` and returns a `Lookup` with the v2 record in `result.data`. The record has real booleans, `None` for "not known", and keys that never disappear.
- The optional checks are named in one list: `checks=["litigator", "landline_sms", "dnc_state", "dnc_complainer"]`. `client.lookup()` raises `TypeError` for any keyword other than `ip` and `checks`.
- A number that cannot exist is no longer an error. The record comes back with `number.valid` set to `False` and costs 0 credits.
- `CheckThatPhoneError.code` is a stable code such as `rate_limited` or `unknown_check`.
- `CheckThatPhoneError.retryable` is `False` for the code `quota_exceeded`, although its status is 429.

### Removed (breaking)

- The 0.x lookup is not in 1.0. Its keyword options and its result class are gone.
- The 0.2.x releases keep working against API v1. To stay on API v1, install them: `pip install "checkthatphone==0.2.*"`.

### Added

- `client.number_info(phone)`: what the number alone tells you (formats, area code, country, region, time zones). 0 credits.
- `CheckThatPhoneError` has `title`, `request_id` (from `X-Request-Id`) and `retry_after` (seconds, from `Retry-After`).
- `Lookup.request_id`, also in `data["meta"]["request_id"]`.
- `checkthatphone.types`: `TypedDict` definitions of the v2 responses, and a `py.typed` marker.
- Test numbers: any area code followed by 555-0100 to 555-0199 returns a fixed record at 0 credits.

### Fixed

- The error response is closed after its body is read.

### Upgrading

Follow "Upgrading from 0.x" in the README to move to v2. To keep calling API v1, stay on 0.2.x.

## 0.2.1 (2026-11-22)

- README: the quick start reads the line type from the right field.

## 0.2.0 (2026-10-03)

- Separate options for the state do-not-call check and the complainer check. The earlier combined option turns both on.

## 0.1.0 (2026-08-20)

- First release.
