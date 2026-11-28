import copy
import inspect
import unittest

import checkthatphone
from checkthatphone import CheckThatPhone, CheckThatPhoneError, Lookup, NumberInfo

from helpers import FIXTURES, Recorder, example, fake_response, http_error, problem

REQUEST_ID = "req_3f9c2a71b04e4d5a9c1e"


def lookup_headers(credits=0):
    return {"X-Credits-Used": str(credits), "X-Request-Id": REQUEST_ID, "X-Api-Version": "2"}


class LookupRequestTests(unittest.TestCase):
    def test_posts_the_number_to_v2_with_the_key(self):
        http = Recorder(fake_response(example("mobile")["response"], lookup_headers()))
        with http.patch():
            CheckThatPhone("ctp_live_test").lookup("(212) 555-0100")

        req = http.last
        self.assertEqual(req.full_url, "https://api.checkthatphone.com/v2/lookup")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(http.body(), {"phone": "(212) 555-0100"})
        self.assertEqual(req.get_header("Authorization"), "Bearer ctp_live_test")
        self.assertEqual(req.get_header("Content-type"), "application/json")
        self.assertEqual(req.get_header("User-agent"), f"checkthatphone-python/{checkthatphone.__version__}")

    def test_sends_ip_and_checks_as_given(self):
        http = Recorder(fake_response(example("mobile")["response"], lookup_headers()))
        with http.patch():
            CheckThatPhone("k").lookup("2125550100", ip="203.0.113.7", checks=("dnc_state", "litigator"))
        self.assertEqual(
            http.body(),
            {"phone": "2125550100", "ip": "203.0.113.7", "checks": ["dnc_state", "litigator"]},
        )

    def test_no_checks_means_no_checks_key(self):
        http = Recorder(fake_response(example("mobile")["response"], lookup_headers()))
        with http.patch():
            client = CheckThatPhone("k")
            client.lookup("2125550100", checks=None)
            self.assertEqual(http.body(), {"phone": "2125550100"})
            client.lookup("2125550100", checks=[])
            self.assertEqual(http.body(), {"phone": "2125550100"})

    def test_check_names_are_not_validated_by_the_client(self):
        # The API is the one place that knows the checks. A name it does not
        # know is refused there, so the client must pass it on untouched.
        fixture = FIXTURES["problem_example"]
        http = Recorder(http_error(400, fixture, {"X-Request-Id": REQUEST_ID}))
        with http.patch():
            with self.assertRaises(CheckThatPhoneError) as ctx:
                CheckThatPhone("k").lookup("2125550100", checks=["litigater"])
        self.assertEqual(http.body()["checks"], ["litigater"])
        err = ctx.exception
        self.assertEqual(err.status, 400)
        self.assertEqual(err.code, "unknown_check")
        self.assertEqual(err.title, "Unknown check")
        self.assertEqual(err.detail, fixture["detail"])
        self.assertEqual(err.request_id, REQUEST_ID)
        self.assertIsNone(err.retry_after)
        self.assertFalse(err.retryable)

    def test_a_single_string_for_checks_is_refused_before_any_request(self):
        http = Recorder(fake_response({}))
        with http.patch():
            client = CheckThatPhone("k")
            with self.assertRaises(TypeError):
                client.lookup("2125550100", checks="litigator")
            with self.assertRaises(TypeError):
                client.lookup("2125550100", checks=["litigator", True])
        self.assertEqual(http.requests, [])

    def test_a_keyword_lookup_does_not_take_is_refused_before_any_request(self):
        # lookup takes phone, ip and checks. Anything else must fail loudly,
        # never be ignored: code written for 0.x passes other keywords.
        http = Recorder(fake_response({}))
        with http.patch():
            with self.assertRaises(TypeError) as ctx:
                CheckThatPhone("k").lookup("2125550100", not_an_option=True)
        self.assertIn("unexpected keyword argument 'not_an_option'", str(ctx.exception))
        self.assertEqual(http.requests, [])

    def test_lookup_takes_phone_ip_and_checks_and_nothing_else(self):
        params = inspect.signature(CheckThatPhone.lookup).parameters
        self.assertEqual(list(params), ["self", "phone", "ip", "checks"])
        self.assertTrue(all(p.kind is not p.VAR_KEYWORD for p in params.values()))

    def test_base_url_and_timeout_apply_to_every_method(self):
        http = Recorder(fake_response({}))
        with http.patch():
            client = CheckThatPhone("k", base_url="http://localhost:8787/", timeout=3.5)
            client.lookup("2125550100")
            client.number_info("2125550100")
        self.assertEqual(
            [r.full_url for r in http.requests],
            [
                "http://localhost:8787/v2/lookup",
                "http://localhost:8787/v2/number-info/2125550100",
            ],
        )
        self.assertEqual(http.timeouts, [3.5, 3.5])

    def test_requires_api_key(self):
        with self.assertRaises(ValueError):
            CheckThatPhone("")


class LookupRecordTests(unittest.TestCase):
    def lookup(self, example_id, credits=0):
        item = example(example_id)
        http = Recorder(fake_response(item["response"], lookup_headers(credits)))
        with http.patch():
            result = CheckThatPhone("k").lookup(item["request"]["phone"], checks=item["request"].get("checks"))
        # The request the client made is the request of the API's own example.
        self.assertEqual(http.body(), item["request"])
        self.assertIsInstance(result, Lookup)
        self.assertEqual(result.data, item["response"])
        return result

    def test_mobile_number_without_checks(self):
        result = self.lookup("mobile")
        data = result.data
        self.assertIs(data["number"]["valid"], True)
        self.assertEqual(data["number"]["line_type"], "mobile")
        self.assertEqual(data["carrier"]["name"], "Test Wireless")
        self.assertIs(data["sms"]["line_can_receive"], True)
        self.assertEqual(data["sms"]["reasons"], [])
        for check in (data["sms"]["landline"], *data["compliance"].values()):
            self.assertEqual(check, {"status": "not_requested"})
        self.assertIsNone(data["ip_location"])
        self.assertEqual(result.credits_used, 0)
        self.assertEqual(result.request_id, REQUEST_ID)

    def test_litigator_match_does_not_change_the_line_fact(self):
        data = self.lookup("litigator").data
        litigator = data["compliance"]["litigator"]
        self.assertEqual(litigator["status"], "checked")
        self.assertIs(litigator["match"], True)
        self.assertEqual(litigator["type"], "litigator")
        self.assertEqual(litigator["name"], "Test Litigator")
        self.assertEqual(data["compliance"]["dnc_state"], {"status": "checked", "listed": False})
        self.assertEqual(data["compliance"]["dnc_complainer"], {"status": "checked", "listed": False})
        self.assertIs(data["sms"]["line_can_receive"], True)

    def test_text_enabled_landline(self):
        data = self.lookup("landline").data
        self.assertEqual(data["number"]["line_type"], "landline")
        self.assertEqual(data["sms"]["landline"], {"status": "checked", "enabled": True, "provider": "Test Messaging"})
        self.assertIs(data["sms"]["line_can_receive"], True)

    def test_deactivated_number_in_a_state_the_dnc_check_does_not_cover(self):
        data = self.lookup("deactivated").data
        self.assertEqual(data["number"]["deactivation_date"], "2026-11-09")
        self.assertIs(data["sms"]["line_can_receive"], False)
        self.assertEqual(data["sms"]["reasons"], ["recently_deactivated"])
        # No result fields: only "checked" carries them.
        self.assertEqual(data["compliance"]["dnc_state"], {"status": "not_covered"})

    def test_number_that_is_not_assigned(self):
        data = self.lookup("unassigned").data
        self.assertIs(data["number"]["valid"], False)
        self.assertEqual(data["number"]["invalid_reason"], "not_assigned")
        self.assertIsNone(data["carrier"])
        self.assertEqual(data["sms"]["reasons"], ["invalid_number"])
        self.assertEqual(
            data["compliance"]["litigator"],
            {"status": "checked", "match": False, "type": None, "name": None},
        )

    def test_number_that_cannot_exist_is_a_record_not_an_error(self):
        result = self.lookup("impossible")
        number = result.data["number"]
        self.assertIs(number["valid"], False)
        self.assertEqual(number["invalid_reason"], "exchange_starts_0_or_1")
        self.assertIsNone(number["e164"])
        self.assertEqual(result.data["location"]["time_zones"], [])
        self.assertEqual(result.credits_used, 0)

    def test_credits_used_is_the_total_in_the_record(self):
        response = copy.deepcopy(example("litigator")["response"])
        response["meta"]["credits"] = {"total": 2, "lookup": 1, "litigator": 1, "landline_sms": 0}
        http = Recorder(fake_response(response, lookup_headers(2)))
        with http.patch():
            result = CheckThatPhone("k").lookup("2125550104", checks=["litigator"])
        self.assertEqual(result.credits_used, 2)

    def test_credits_and_request_id_fall_back_to_the_other_source(self):
        # Headers only.
        http = Recorder(fake_response({"number": {}}, {"X-Credits-Used": "3", "X-Request-Id": "req_header"}))
        with http.patch():
            result = CheckThatPhone("k").lookup("2125550100")
        self.assertEqual(result.credits_used, 3)
        self.assertEqual(result.request_id, "req_header")

        # Body only.
        http = Recorder(fake_response(example("mobile")["response"]))
        with http.patch():
            result = CheckThatPhone("k").lookup("2125550100")
        self.assertEqual(result.credits_used, 0)
        self.assertEqual(result.request_id, REQUEST_ID)

    def test_unknown_values_and_new_fields_pass_through(self):
        # Vocabularies are open and the API can add fields: nothing is
        # checked or dropped on the way.
        response = copy.deepcopy(example("mobile")["response"])
        response["number"]["line_type"] = "satellite"
        response["compliance"]["litigator"] = {"status": "paused"}
        response["new_group"] = {"new_field": 1}
        http = Recorder(fake_response(response, lookup_headers()))
        with http.patch():
            data = CheckThatPhone("k").lookup("2125550100").data
        self.assertEqual(data["number"]["line_type"], "satellite")
        self.assertEqual(data["compliance"]["litigator"]["status"], "paused")
        self.assertEqual(data["new_group"], {"new_field": 1})


class NumberInfoTests(unittest.TestCase):
    def test_gets_the_number_in_the_path(self):
        fixture = FIXTURES["number_info_example"]
        http = Recorder(fake_response(fixture["response"], {"X-Credits-Used": "0", "X-Api-Version": "2"}))
        with http.patch():
            result = CheckThatPhone("ctp_live_test").number_info(fixture["phone"])

        req = http.last
        self.assertEqual(req.full_url, "https://api.checkthatphone.com/v2/number-info/4165550100")
        self.assertEqual(req.get_method(), "GET")
        self.assertIsNone(req.data)
        self.assertEqual(req.get_header("Authorization"), "Bearer ctp_live_test")
        self.assertEqual(req.get_header("User-agent"), f"checkthatphone-python/{checkthatphone.__version__}")
        self.assertIsInstance(result, NumberInfo)
        self.assertEqual(result.data, fixture["response"])
        self.assertIs(result.data["number"]["possible"], True)
        self.assertEqual(result.data["area_code"]["region"], "ON")
        self.assertEqual(result.data["time_zones"][0]["name"], "America/Toronto")
        self.assertEqual(result.data["meta"]["credits_used"], 0)
        self.assertIsNone(result.request_id)

    def test_a_formatted_number_is_percent_encoded(self):
        http = Recorder(fake_response(FIXTURES["number_info_example"]["response"]))
        with http.patch():
            CheckThatPhone("k").number_info("+1 (416) 555-0100 / x2?")
        self.assertEqual(
            http.last.full_url,
            "https://api.checkthatphone.com/v2/number-info/%2B1%20%28416%29%20555-0100%20%2F%20x2%3F",
        )

    def test_phone_must_be_a_string(self):
        http = Recorder(fake_response({}))
        with http.patch():
            with self.assertRaises(TypeError):
                CheckThatPhone("k").number_info(4165550100)
        self.assertEqual(http.requests, [])

    def test_a_wrong_key_is_a_401(self):
        http = Recorder(problem(401, "unauthorized", "Unauthorized", "The API key is missing, malformed, invalid or revoked."))
        with http.patch():
            with self.assertRaises(CheckThatPhoneError) as ctx:
                CheckThatPhone("ctp_live_wrong").number_info("4165550100")
        self.assertEqual((ctx.exception.status, ctx.exception.code), (401, "unauthorized"))
        self.assertIsNone(ctx.exception.request_id)


class ErrorTests(unittest.TestCase):
    def raised(self, error, call=lambda c: c.lookup("2125550100")):
        http = Recorder(error)
        with http.patch():
            with self.assertRaises(CheckThatPhoneError) as ctx:
                call(CheckThatPhone("k"))
        return ctx.exception

    def test_rate_limited_carries_retry_after(self):
        err = self.raised(
            problem(429, "rate_limited", "Rate limit exceeded", "Space out requests.", {"Retry-After": "60", "X-Request-Id": REQUEST_ID})
        )
        self.assertEqual((err.status, err.code, err.title), (429, "rate_limited", "Rate limit exceeded"))
        self.assertEqual(err.retry_after, 60)
        self.assertEqual(err.request_id, REQUEST_ID)
        self.assertTrue(err.retryable)
        self.assertEqual(str(err), "rate_limited: Space out requests.")

    def test_quota_exceeded_is_a_429_that_a_retry_cannot_fix(self):
        err = self.raised(problem(429, "quota_exceeded", "Quota exceeded"))
        self.assertEqual(err.code, "quota_exceeded")
        self.assertFalse(err.retryable)
        self.assertIsNone(err.detail)
        self.assertEqual(str(err), "quota_exceeded")

    def test_payment_codes_are_not_retryable(self):
        for code in ("payment_required", "safety_limit_reached"):
            err = self.raised(problem(402, code, "Request refused"))
            self.assertEqual((err.status, err.code), (402, code))
            self.assertFalse(err.retryable)

    def test_failed_lookups_are_retryable(self):
        for status, code in ((502, "upstream_error"), (502, "lookup_timeout"), (503, "service_busy")):
            err = self.raised(problem(status, code, "Failed", headers={"X-Request-Id": REQUEST_ID}))
            self.assertEqual((err.status, err.code), (status, code))
            self.assertTrue(err.retryable)

    def test_retry_after_is_whole_seconds_rounded_up(self):
        cases = {"1.2": 2, "0": 0, "soon": None, "-5": None, "Wed, 21 Oct 2026 07:28:00 GMT": None}
        for header, expected in cases.items():
            err = self.raised(problem(503, "service_busy", "Service busy", headers={"Retry-After": header}))
            self.assertEqual(err.retry_after, expected, header)

    def test_the_http_status_wins_over_the_status_in_the_body(self):
        err = self.raised(http_error(503, {"title": "Service busy", "status": 500, "code": "service_busy"}))
        self.assertEqual(err.status, 503)

    def test_an_error_that_is_not_a_problem_document_still_raises(self):
        # A path the API does not have answers with a plain error object.
        err = self.raised(http_error(404, {"error": "Not Found"}), call=lambda c: c.number_info("2125550100"))
        self.assertEqual((err.status, err.code, err.title, err.detail), (404, "Not Found", None, None))

        # Not JSON at all.
        err = self.raised(http_error(502, b"<html>Bad gateway</html>"), call=lambda c: c.number_info("2125550100"))
        self.assertEqual((err.status, err.code), (502, "HTTP 502"))
        self.assertTrue(err.retryable)

        # JSON, but not an object.
        err = self.raised(http_error(500, b"[]"))
        self.assertEqual((err.status, err.code), (500, "HTTP 500"))

    def test_the_exception_can_still_be_built_the_0x_way(self):
        err = CheckThatPhoneError(400, "Bad Request", "phone must be a string")
        self.assertEqual((err.status, err.code, err.detail), (400, "Bad Request", "phone must be a string"))
        self.assertEqual((err.title, err.request_id, err.retry_after), (None, None, None))


if __name__ == "__main__":
    unittest.main()
