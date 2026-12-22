"""Optional integration tests with actual pytest-generated JUnit reports."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from patchtrail import compare, load_report

CLI = Path(__file__).resolve().parents[1] / "patchtrail.py"


@unittest.skipUnless(importlib.util.find_spec("pytest"), "install pytest for integration tests")
class PytestJUnitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
        (self.root / "test_example.py").write_text(
            """import os
import pytest

@pytest.fixture
def resource():
    yield
    if os.getenv("PATCHTRAIL_SCENARIO") == "double":
        raise RuntimeError("synthetic cleanup error")

def test_behavior(resource):
    if os.getenv("PATCHTRAIL_SCENARIO") in ("fail", "double"):
        raise AssertionError("synthetic call failure")
""", encoding="utf-8")

    def generate(self, family, scenario, name):
        path = self.root / name
        env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "WINDIR")
               if key in os.environ}
        env.update(HOME=str(self.root), PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
                   PATCHTRAIL_SCENARIO=scenario)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-o", f"junit_family={family}",
             "--junitxml", str(path), "test_example.py"],
            cwd=self.root, env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0 if scenario == "pass" else 1,
                         result.stdout + result.stderr)
        return path

    def gate(self, before, after, name):
        path = self.root / name
        result = subprocess.run([sys.executable, str(CLI), str(before), str(after),
                                 "-o", str(path), "--fail-on-regression"],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("0 new failures", result.stdout)
        self.assertIn("1 unresolved failing identities", result.stdout)
        self.assertIn("Unresolved failing identities</small><strong>1", path.read_text(encoding="utf-8"))

    def test_call_failure_and_cleanup_error(self):
        for family in ("xunit1", "xunit2"):
            with self.subTest(family=family):
                before = self.generate(family, "pass", family + "-before.xml")
                after = self.generate(family, "double", family + "-after.xml")
                changes = compare(load_report(before), load_report(after))
                self.assertEqual(len(changes), 1)
                change = changes[0]
                self.assertEqual(change.group, "ambiguous")
                self.assertEqual([c.status for c in change.before], ["passed"])
                self.assertCountEqual([c.status for c in change.after], ["failed", "error"])
                self.gate(before, after, family + ".html")

    def test_distinct_executions_with_same_identity(self):
        before = self.generate("xunit2", "pass", "first.xml")
        failed = self.generate("xunit2", "fail", "second.xml")
        # Simulate a report aggregator combining two independently executed runs.
        root = ET.parse(before)
        suite = root.getroot().find("testsuite")
        suite.extend(ET.parse(failed).getroot().find("testsuite").findall("testcase"))
        combined = self.root / "combined.xml"
        root.write(combined, encoding="utf-8", xml_declaration=True)
        changes = compare(load_report(before), load_report(combined))
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0].group, "ambiguous")
        self.assertCountEqual([c.status for c in changes[0].after], ["passed", "failed"])
        self.gate(before, combined, "combined.html")
