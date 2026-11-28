"""The TypedDict definitions against the API's own example responses.

Every key an example carries must be declared, and every key declared as
always present must be in the example. This is what keeps
checkthatphone/types.py from drifting away from the API.
"""

import typing
import unittest

from checkthatphone import types

from helpers import FIXTURES


def _is_typeddict(tp):
    return isinstance(tp, type) and issubclass(tp, dict) and hasattr(tp, "__required_keys__")


def _check(case, tp, value, path):
    """Compare one value with its declared type, recursively."""
    origin = typing.get_origin(tp)
    if origin is typing.Union:  # Optional[X]
        if value is None:
            return
        inner = [a for a in typing.get_args(tp) if a is not type(None)]
        case.assertEqual(len(inner), 1, path)
        return _check(case, inner[0], value, path)
    if origin is list:
        case.assertIsInstance(value, list, path)
        for i, item in enumerate(value):
            _check(case, typing.get_args(tp)[0], item, f"{path}[{i}]")
        return
    if _is_typeddict(tp):
        case.assertIsInstance(value, dict, path)
        hints = typing.get_type_hints(tp)
        case.assertEqual(sorted(set(value) - set(hints)), [], f"{path}: keys the type does not declare")
        case.assertEqual(sorted(tp.__required_keys__ - set(value)), [], f"{path}: keys the example lacks")
        for key, item in value.items():
            _check(case, hints[key], item, f"{path}.{key}")
        return
    case.assertIsNotNone(value, f"{path} is None but its type is not Optional")
    if tp is bool:
        case.assertIsInstance(value, bool, path)
    elif tp is int:
        case.assertTrue(isinstance(value, int) and not isinstance(value, bool), path)
    elif tp is str:
        case.assertIsInstance(value, str, path)
    else:  # pragma: no cover
        case.fail(f"{path}: the test does not know the type {tp!r}")


class TypesMatchTheExamples(unittest.TestCase):
    def test_lookup_examples(self):
        self.assertGreaterEqual(len(FIXTURES["lookup_examples"]), 6)
        for item in FIXTURES["lookup_examples"]:
            with self.subTest(item["id"]):
                _check(self, types.LookupData, item["response"], item["id"])

    def test_number_info_example(self):
        _check(self, types.NumberInfoData, FIXTURES["number_info_example"]["response"], "number_info")

    def test_result_fields_of_a_check_are_optional_and_status_is_not(self):
        for check in (types.LandlineSmsCheck, types.LitigatorCheck, types.DncStateCheck, types.DncComplainerCheck):
            self.assertEqual(check.__required_keys__, frozenset({"status"}), check.__name__)

    def test_all_lists_every_public_type(self):
        declared = {
            name
            for name, value in vars(types).items()
            if _is_typeddict(value) and not name.startswith("_")
        }
        self.assertEqual(sorted(types.__all__), sorted(declared))


if __name__ == "__main__":
    unittest.main()
