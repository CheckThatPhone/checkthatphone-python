"""The README, the changelog and context7.json against the code and the API's own examples."""

import json
import pathlib
import re
import unittest

import checkthatphone
from checkthatphone import CheckThatPhone

from helpers import example

ROOT = pathlib.Path(__file__).parent.parent
README = (ROOT / "README.md").read_text()
CHANGELOG = (ROOT / "CHANGELOG.md").read_text()
CONTEXT7 = json.loads((ROOT / "context7.json").read_text())
PYPROJECT = (ROOT / "pyproject.toml").read_text()

# The three files people and agents read, as text.
DOCS = {
    "README.md": README,
    "CHANGELOG.md": CHANGELOG,
    "context7.json": "\n".join([CONTEXT7["projectTitle"], CONTEXT7["description"], *CONTEXT7["rules"]]),
}

# Names the docs use that are not the package's or the API's: an environment
# variable, a sample function, a standard library exception, a site.
OTHER_NAMES = {"CHECKTHATPHONE_API_KEY", "lookup_with_retry", "TimeoutError", "PyPI"}


def code_blocks(language):
    return re.findall(r"```" + language + r"\n(.*?)```", README, flags=re.S)


def compound_names(text):
    """Every name in the text made of more than one word: snake_case, camelCase, PascalCase."""
    words = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)
    return {w for w in words if "_" in w.strip("_") or re.search(r"[a-z0-9][A-Z]", w)}


class ReadmeTests(unittest.TestCase):
    def test_the_sample_record_is_the_api_s_own_example(self):
        blocks = code_blocks("json")
        self.assertEqual(len(blocks), 1)
        self.assertEqual(json.loads(blocks[0]), example("litigator")["response"])

    def test_every_python_sample_compiles(self):
        blocks = code_blocks("python")
        self.assertGreater(len(blocks), 10)
        for block in blocks:
            compile(block, "README.md", "exec")

    def test_values_quoted_from_the_examples_are_right(self):
        impossible = example("impossible")
        self.assertIn(f'client.lookup("{impossible["request"]["phone"]}")', README)
        self.assertIn(f'# "{impossible["response"]["number"]["invalid_reason"]}"', README)


class NamesTests(unittest.TestCase):
    """The docs name nothing the package and the API's examples do not have.

    This is what keeps a name from another version of the API, or from an
    earlier version of this package, out of the public files.
    """

    def test_every_name_in_the_docs_is_in_the_package_or_the_api_s_examples(self):
        known = set(OTHER_NAMES)
        for path in ("checkthatphone/__init__.py", "checkthatphone/types.py", "tests/fixtures/v2.json"):
            known |= compound_names((ROOT / path).read_text())
        for name, text in DOCS.items():
            with self.subTest(name):
                self.assertEqual(sorted(compound_names(text) - known), [])

    def test_every_client_call_in_the_docs_exists(self):
        client = CheckThatPhone("k")
        for name, text in DOCS.items():
            calls = set(re.findall(r"\bclient\.([A-Za-z_][A-Za-z0-9_]*)", text))
            with self.subTest(name):
                self.assertTrue(calls)
                self.assertEqual(sorted(c for c in calls if not callable(getattr(client, c, None))), [])

    def test_the_public_names_of_the_package(self):
        self.assertEqual(
            sorted(checkthatphone.__all__),
            ["CheckThatPhone", "CheckThatPhoneError", "Lookup", "NumberInfo"],
        )
        public = sorted(n for n in vars(CheckThatPhone("k")) if not n.startswith("_"))
        self.assertEqual(public, [])
        methods = sorted(n for n in vars(CheckThatPhone) if not n.startswith("_"))
        self.assertEqual(methods, ["lookup", "number_info"])


class UpgradingTests(unittest.TestCase):
    def test_the_way_to_stay_on_0_2_x_is_an_install_command_for_this_package(self):
        package = re.search(r'^name = "([^"]+)"$', PYPROJECT, flags=re.M).group(1)
        command = f'pip install "{package}==0.2.*"'
        self.assertIn(command, README.split("## Upgrading from 0.x")[1].split("\n## ")[0])
        release = next(
            part for part in CHANGELOG.split("\n## ") if part.startswith("1.0.0")
        )
        self.assertIn(command, release)
        self.assertIn(command.replace('"', "'"), DOCS["context7.json"])

    def test_the_readme_links_the_section_it_points_to(self):
        self.assertIn("(#upgrading-from-0x)", README)
        self.assertIn("\n## Upgrading from 0.x\n", README)
        self.assertIn('"Upgrading from 0.x" in the README', CHANGELOG)


class VersionTests(unittest.TestCase):
    def test_one_version_everywhere(self):
        declared = re.search(r'^version = "([^"]+)"$', PYPROJECT, flags=re.M).group(1)
        self.assertEqual(checkthatphone.__version__, declared)
        newest = re.search(r"^## (\S+)", CHANGELOG, flags=re.M).group(1)
        self.assertEqual(newest, declared)


class Context7Tests(unittest.TestCase):
    def test_rules_fit_the_limit(self):
        config = CONTEXT7
        self.assertTrue(config["url"].endswith("/checkthatphone/checkthatphone-python"))
        self.assertTrue(config["public_key"])
        self.assertGreater(len(config["rules"]), 0)
        for rule in config["rules"]:
            # Context7 drops a rule longer than 255 characters.
            self.assertLessEqual(len(rule), 255, rule)
        self.assertLessEqual(len(config["description"]), 500)


if __name__ == "__main__":
    unittest.main()
