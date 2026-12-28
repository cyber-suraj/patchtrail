import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from patchtrail import Case, Key, compare, load_report, render

CLI = Path(__file__).resolve().parents[1] / "patchtrail.py"
K = Key(("suite",), "pkg", "test")
P, F, E, S = [Case(s) for s in ("passed", "failed", "error", "skipped")]


class CompareTests(unittest.TestCase):
    def test_transition_matrix(self):
        for a, b, expected in [
            (F, P, "fixed"), (E, P, "fixed"), (P, F, "regression"),
            (S, E, "regression"), (None, F, "regression"),
            (F, E, "still failing"), (F, S, "not verified"),
            (P, S, "not verified"), (None, S, "not verified"),
            (F, None, "removed"), (P, None, "removed"),
            (S, P, "started passing"), (None, P, "added"),
            (P, P, "unchanged"), (S, S, "unchanged"),
        ]:
            with self.subTest(before=a, after=b):
                self.assertEqual(compare({K: [a]} if a else {}, {K: [b]} if b else {})[0].group, expected)

    def test_duplicates_are_ambiguous(self):
        self.assertEqual(compare({K: [F, P]}, {K: [P]})[0].group, "ambiguous")
        self.assertEqual(compare({K: [F]}, {K: [P, P]})[0].group, "ambiguous")

    def test_identical_case_in_distinct_suites(self):
        a = Key(("alpha",), "pkg", "same")
        b = Key(("beta",), "pkg", "same")
        self.assertEqual([(r.key, r.group) for r in compare({a: [F], b: [P]}, {a: [P], b: [P]})],
                         [(a, "fixed"), (b, "unchanged")])

    def test_empty_inputs(self):
        self.assertEqual(compare({}, {}), [])
        self.assertIn("No individual test cases", render([], "before", "after", "Empty", ""))

    def test_html_escapes_input_text(self):
        payload = "<img src=x onerror=alert(1)>"
        key = Key((payload,), payload, payload)
        html = render(compare({key: [Case("failed", payload)]}, {key: [P]}), payload, payload, payload, payload)
        self.assertNotIn(payload, html)
        self.assertGreaterEqual(html.count("&lt;img"), 7)
        self.assertIn("default-src 'none'", html)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def write(self, text, name="sample.xml"):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_nested_namespaces(self):
        p = self.write("""<j:testsuites xmlns:j="urn:report" name="ignored"><j:testsuite name="suite">
            <j:testsuite name="inner"><j:testcase name="test" classname="pkg"><j:error message="timeout"/>
            <j:system-out>unused log</j:system-out></j:testcase></j:testsuite>
            </j:testsuite></j:testsuites>""")
        self.assertEqual(load_report(p), {Key(("suite", "inner"), "pkg", "test"): [Case("error", "timeout")]})

    def test_wrapper_name_does_not_change_identity(self):
        suite = '<testsuite name="suite"><testcase name="test" classname="pkg"/></testsuite>'
        self.assertEqual(load_report(self.write(suite)), load_report(self.write(f"<testsuites>{suite}</testsuites>")))

    def test_aggregate_counters_do_not_invent_cases(self):
        self.assertEqual(load_report(self.write('<testsuite tests="50" failures="10"/>')), {})

    def test_bom_and_predefined_entities(self):
        p = self.write('\ufeff<testsuite name="suite"><testcase name="Test &amp; check"/></testsuite>')
        self.assertEqual(next(iter(load_report(p))).name, "Test & check")

    def test_invalid_inputs(self):
        for src, diagnostic in [
            ("<wrong/>", "JUnit"), ("<testsuite><testcase/></testsuite>", "missing"),
            ("<!DOCTYPE testsuite><testsuite/>", "DTD"),
            ("<testsuite>" + "<testsuite>" * 130 + "</testsuite>" * 131, "nested"),
        ]:
            with self.subTest(diagnostic=diagnostic):
                with self.assertRaisesRegex(ValueError, diagnostic):
                    load_report(self.write(src))

    def test_size_and_case_limits(self):
        p = self.write('<testsuite><testcase name="x"/></testsuite>')
        with patch("patchtrail.MAX_BYTES", 10):
            with self.assertRaisesRegex(ValueError, "exceeds"):
                load_report(p)
        with patch("patchtrail.MAX_CASES", 0):
            with self.assertRaisesRegex(ValueError, "more than"):
                load_report(p)

    def invoke(self, a, b, output, *flags):
        return subprocess.run([sys.executable, str(CLI), str(a), str(b), "-o", str(output), *flags],
                              capture_output=True, text=True, check=False, timeout=15)

    def test_cli_writes_and_refuses_overwrite(self):
        a = self.write('<testsuite name="suite"><testcase name="test"><failure/></testcase></testsuite>', "before.xml")
        b = self.write('<testsuite name="suite"><testcase name="test"/></testsuite>', "after.xml")
        out = self.root / "result.html"
        result = self.invoke(a, b, out, "--before-ref", "base-commit", "--after-ref", "fix-commit")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1 fixed", result.stdout)
        original = out.read_text(encoding="utf-8")
        self.assertIn("base-commit", original)
        self.assertIn("fix-commit", original)
        self.assertEqual(self.invoke(a, b, out).returncode, 2)
        self.assertEqual(out.read_text(encoding="utf-8"), original)

    def test_cli_exit_codes(self):
        a = self.write('<testsuite name="suite"><testcase name="test"/></testsuite>', "before.xml")
        b = self.write('<testsuite name="suite"><testcase name="test"><failure/></testcase></testsuite>', "after.xml")
        self.assertEqual(self.invoke(a, b, self.root / "normal.html").returncode, 0)
        self.assertEqual(self.invoke(a, b, self.root / "ci.html", "--fail-on-regression").returncode, 1)
        self.assertTrue((self.root / "ci.html").exists())
        for i, malformed in enumerate(("<testsuite>", "bad", "<html/>")):
            bad = self.write(malformed, f"bad{i}.xml")
            out = self.root / f"bad{i}.html"
            self.assertEqual(self.invoke(bad, b, out).returncode, 2)
            self.assertFalse(out.exists())

    def test_redirected_legacy_output_encodings_keep_exit_codes(self):
        a = self.write('<testsuite name="suite"><testcase name="test"/></testsuite>', "before.xml")
        b = self.write('<testsuite name="suite"><testcase name="test"><failure/></testcase></testsuite>', "after.xml")
        for encoding in ("ascii", "cp1252"):
            for regression_gate, expected in ((False, 0), (True, 1)):
                with self.subTest(encoding=encoding, gate=regression_gate):
                    out = self.root / f"\u65e5\u672c\u2192-{encoding}-{expected}.html"
                    flags = ["--fail-on-regression"] if regression_gate else []
                    result = subprocess.run(
                        [sys.executable, str(CLI), str(a), str(b), "-o", str(out), *flags],
                        capture_output=True, encoding=encoding, check=False, timeout=15,
                        env={**os.environ, "PYTHONIOENCODING": encoding + ":strict"},
                    )
                    self.assertEqual(result.returncode, expected, result.stderr)
                    self.assertIn("1 new failures", result.stdout)
                    self.assertIn("->", result.stdout)
                    self.assertIn(r"\u65e5\u672c\u2192", result.stdout)
                    self.assertTrue(out.is_file())
                    duplicate = subprocess.run(
                        [sys.executable, str(CLI), str(a), str(b), "-o", str(out)],
                        capture_output=True, encoding=encoding, check=False, timeout=15,
                        env={**os.environ, "PYTHONIOENCODING": encoding + ":strict"},
                    )
                    self.assertEqual(duplicate.returncode, 2, duplicate.stderr)
                    self.assertIn("cannot write report", duplicate.stderr)
                    self.assertNotIn("Traceback", duplicate.stderr)

    def test_ambiguous_failure_gate(self):
        def report(records):
            return '<testsuite name="suite">' + ''.join(
                '<testcase classname="pkg" name="test">' + {
                    "passed": "", "failed": "<failure/>",
                    "error": "<error/>", "skipped": "<skipped/>",
                }[status] + '</testcase>' for status in records
            ) + '</testsuite>'

        for i, (before, after, unresolved) in enumerate([
            (["passed"], ["failed", "error"], True),
            (["passed", "passed"], ["failed"], True),
            ([], ["passed", "error"], True),
            (["failed", "passed"], ["failed", "passed"], True),
            (["failed", "error"], ["passed", "passed"], False),
            (["passed"], ["passed", "passed"], False),
            (["failed", "passed"], ["skipped"], False),
            (["failed", "passed"], [], False),
        ]):
            with self.subTest(before=before, after=after):
                a = self.write(report(before), f"before-{i}.xml")
                b = self.write(report(after), f"after-{i}.xml")
                out = self.root / f"ci-{i}.html"
                result = self.invoke(a, b, out, "--fail-on-regression")
                self.assertEqual(result.returncode, int(unresolved), result.stderr)
                self.assertIn("0 fixed", result.stdout)
                self.assertIn("0 new failures", result.stdout)
                self.assertIn("1 ambiguous", result.stdout)
                self.assertIn(f"{int(unresolved)} unresolved failing identities", result.stdout)
                html = out.read_text(encoding="utf-8")
                self.assertIn("Ambiguous identity · 1", html)
                self.assertIn(f"Unresolved failing identities</small><strong>{int(unresolved)}", html)
                self.assertEqual(self.invoke(a, b, self.root / f"normal-{i}.html").returncode, 0)

    def test_ordinary_and_unresolved_failures_are_separate(self):
        a = self.write('<testsuite name="suite"><testcase name="duplicate"/>'
                       '<testcase name="new-failure"/><testcase name="fix"><failure/></testcase>'
                       '<testcase name="existing"><error/></testcase></testsuite>', "before.xml")
        b = self.write('<testsuite name="suite"><testcase name="duplicate"><failure/></testcase>'
                       '<testcase name="duplicate"><error/></testcase>'
                       '<testcase name="new-failure"><failure/></testcase><testcase name="fix"/>'
                       '<testcase name="existing"><failure/></testcase></testsuite>', "after.xml")
        result = self.invoke(a, b, self.root / "mixed.html", "--fail-on-regression")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("1 fixed · 1 new failures · 1 ambiguous", result.stdout)
        self.assertIn("1 unresolved failing identities", result.stdout)
        html = (self.root / "mixed.html").read_text(encoding="utf-8")
        self.assertIn("Still failing · 1", html)
        self.assertIn("New failures</small><strong>1", html)
        self.assertIn("Unresolved failing identities</small><strong>1", html)

    def test_unambiguous_existing_failure_does_not_trigger_gate(self):
        a = self.write('<testsuite><testcase name="test"><failure/></testcase></testsuite>', "before.xml")
        b = self.write('<testsuite><testcase name="test"><error/></testcase></testsuite>', "after.xml")
        result = self.invoke(a, b, self.root / "existing.html", "--fail-on-regression")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("0 new failures", result.stdout)

    def test_duplicate_counts_are_visible(self):
        html = render(compare({K: [P]}, {K: [P, P, F, E]}), "before", "after", "Duplicates", "")
        self.assertIn("4 matching records", html)
        self.assertIn("1 error, 1 failed, 2 passed", html)
        self.assertIn("requires review", html)
        self.assertIn("New failures</small><strong>0", html)
        self.assertIn("Unresolved failing identities</small><strong>1", html)

    def test_report_omits_failure_stacktrace(self):
        p = self.write('<testsuite><testcase name="x"><failure message="expected 1">stack trace</failure>'
                       '<system-out>log content</system-out></testcase></testsuite>')
        self.assertEqual(next(iter(load_report(p).values())), [Case("failed", "expected 1")])
