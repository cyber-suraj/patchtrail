"""Compare two JUnit reports and render traceable, offline test evidence."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from html import escape
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

MAX_BYTES = 8 * 1024 * 1024
MAX_CASES = 100_000
MAX_SUITE_DEPTH = 128
FAILURE_STATUSES = frozenset({"failed", "error"})

GROUPS = {
    "regression": "New failures",
    "fixed": "Fixed",
    "still failing": "Still failing",
    "not verified": "Not verified",
    "removed": "Missing from after",
    "added": "New tests",
    "started passing": "Previously skipped, now passing",
    "ambiguous": "Ambiguous identity",
    "unchanged": "Unchanged",
}


@dataclass(frozen=True, order=True)
class Key:
    suite: tuple[str, ...]
    classname: str
    name: str


@dataclass(frozen=True)
class Case:
    status: str
    detail: str = ""


@dataclass(frozen=True)
class Change:
    key: Key
    before: tuple[Case, ...]
    after: tuple[Case, ...]
    group: str


def local(name: str) -> str:
    return name.rsplit("}", 1)[-1]


def load_report(path: Path) -> dict[Key, list[Case]]:
    with path.open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("report exceeds 8 MiB")
    source = data.decode("utf-8-sig")
    if "<!DOCTYPE" in source or "<!ENTITY" in source:
        raise ValueError("DTD and custom entities are not allowed")
    root = ET.fromstring(source)
    if local(root.tag) not in {"testsuite", "testsuites"}:
        raise ValueError("expected a JUnit testsuite or testsuites root")
    cases: dict[Key, list[Case]] = defaultdict(list)
    count = 0
    work = [(root, (), 0)]
    while work:
        node, suite, depth = work.pop()
        tag = local(node.tag)
        if depth > MAX_SUITE_DEPTH:
            raise ValueError("report contains too many nested suites")
        if tag in {"testsuite", "testsuites"}:
            # The testsuites wrapper is not part of the test identity.
            if tag == "testsuite":
                suite += (node.get("name", "").strip() or "(unnamed suite)",)
            work.extend(
                (child, suite, depth + 1)
                for child in reversed(node)
                if local(child.tag) in {"testsuite", "testsuites", "testcase"}
            )
        elif tag == "testcase":
            count += 1
            if count > MAX_CASES:
                raise ValueError("report contains more than 100,000 tests")
            name = node.get("name", "").strip()
            if not name:
                raise ValueError("testcase is missing its name")
            outcomes = {local(child.tag): child for child in node}
            outcome = next((o for o in ("error", "failure", "skipped") if o in outcomes), None)
            detail = ""
            if outcome:
                child = outcomes[outcome]
                # Do not include system-out, stack traces, or arbitrary logs.
                detail = child.get("message", "")[:300]
            cases[Key(suite, node.get("classname", "").strip(), name)].append(
                Case({"error": "error", "failure": "failed", "skipped": "skipped"}.get(outcome, "passed"), detail)
            )
    return dict(cases)


def compare(before: dict[Key, list[Case]], after: dict[Key, list[Case]]) -> list[Change]:
    changes = []
    for key in sorted(before.keys() | after.keys()):
        a, b = tuple(before.get(key, ())), tuple(after.get(key, ()))
        old, new = a[0].status if a else None, b[0].status if b else None
        if len(a) > 1 or len(b) > 1:
            group = "ambiguous"
        elif not b:
            group = "removed"
        elif new in FAILURE_STATUSES:
            group = "still failing" if old in FAILURE_STATUSES else "regression"
        elif new == "passed" and old in FAILURE_STATUSES:
            group = "fixed"
        elif new == "skipped" and old != "skipped":
            group = "not verified"
        elif not a:
            group = "added"
        elif old == "skipped" and new == "passed":
            group = "started passing"
        else:
            group = "unchanged"
        changes.append(Change(key, a, b, group))
    return changes


def unresolved_failure(change: Change) -> bool:
    """An ambiguous identity has failures in the after report; do not guess a match."""
    return change.group == "ambiguous" and any(
        case.status in FAILURE_STATUSES for case in change.after
    )


CSS = """
:root{color-scheme:dark;--canvas:#0b101a;--paper:#141e30;--line:#30415c;--ink:#f2f5fc;--muted:#bdc9dc;--accent:#9ae6c7}
*{box-sizing:border-box}html{font-family:system-ui,sans-serif;background:var(--canvas);color:var(--ink)}
body{margin:0}main{max-width:70rem;margin:auto;padding:clamp(1rem,4vw,4rem)}
header{border-block-end:1px solid var(--line);padding:1rem 0 1.6rem}
.eyebrow{font:700 .72rem ui-monospace,monospace;letter-spacing:.2em;color:var(--accent);text-transform:uppercase}
h1{font-size:clamp(2.5rem,7vw,5rem);margin:.35rem 0;line-height:1.02;letter-spacing:-.07em}
h2{font-size:1.1rem}p{line-height:1.55}.muted,small{color:var(--muted)}a{color:var(--accent)}
.metrics{display:grid;grid-template-columns:repeat(auto-fit,minmax(9rem,1fr));gap:.75rem;margin:1.5rem 0}
.metric,details{background:var(--paper);border:1px solid var(--line);border-radius:12px;padding:1rem}
.metric strong{display:block;font-size:2rem;margin:.2rem 0;font-variant-numeric:tabular-nums}
details{margin:.65rem 0}summary{cursor:pointer;font-weight:700}summary:focus-visible{outline:2px solid var(--accent);outline-offset:5px}
.row{display:grid;grid-template-columns:minmax(11rem,2fr) 1fr 1fr;gap:.75rem;border-block-start:1px solid var(--line);padding:.85rem 0;overflow-wrap:anywhere}
ul{list-style:none;margin:1rem 0 0;padding:0}.row small{display:block}.status{font-weight:700}
.passed{color:#a5ebcd}.failed,.error{color:#ffb4c2}.skipped{color:#fbd594}
footer{margin-top:2rem}.inputs{overflow-wrap:anywhere}
@media(max-width:34rem){.row{grid-template-columns:1fr 1fr}.test{grid-column:1/-1}}
@media print{:root{color-scheme:light;--canvas:#fff;--paper:#fff;--line:#bbb;--ink:#111;--muted:#373737;--accent:#173f32}.row{break-inside:avoid}.status{color:#111}}
"""


def cell(cases: tuple[Case, ...], label: str) -> str:
    if len(cases) > 1:
        status = f"{len(cases)} matching records"
        counts = Counter(c.status for c in cases)
        detail = ", ".join(f"{count} {outcome}" for outcome, count in sorted(counts.items()))
    elif cases:
        status, detail = cases[0].status, cases[0].detail
    else:
        status, detail = "missing", ""
    status_class = status
    if len(cases) > 1 and any(c.status in FAILURE_STATUSES for c in cases):
        status_class = "error"
    return (
        f'<div><small>{label}</small><span class="status {escape(status_class)}">{escape(status)}</span>'
        + (f"<small>{escape(detail)}</small>" if detail else "")
        + "</div>"
    )


def render(changes: list[Change], before: str, after: str, title: str, note: str) -> str:
    groups: dict[str, list[Change]] = defaultdict(list)
    for change in changes:
        groups[change.group].append(change)
    sections = []
    for group, label in GROUPS.items():
        if not groups[group]:
            continue
        rows = []
        for c in groups[group]:
            trace = " / ".join((*c.key.suite, c.key.classname)) if c.key.classname else " / ".join(c.key.suite)
            rows.append(
                f'<li class="row"><div class="test"><strong>{escape(c.key.name)}</strong>'
                f'<small>{escape(trace)}</small></div>{cell(c.before, "Before")}{cell(c.after, "After")}</li>'
            )
        opened = " open" if group != "unchanged" else ""
        sections.append(f"<details{opened}><summary>{label} · {len(rows)}</summary><ul>{''.join(rows)}</ul></details>")
    metrics = [
        ("Test identities", len(changes)),
        ("Fixed", len(groups["fixed"])),
        ("New failures", len(groups["regression"])),
        ("Missing or skipped", len(groups["removed"]) + len(groups["not verified"])),
    ]
    ambiguity_note = ""
    if groups["ambiguous"]:
        unresolved = sum(unresolved_failure(c) for c in groups["ambiguous"])
        metrics.extend([
            ("Ambiguous identities", len(groups["ambiguous"])),
            ("Unresolved failing identities", unresolved),
        ])
        ambiguity_note = (
            '<p class="muted">Matching duplicate records cannot be paired reliably. '
            'An unresolved failing identity requires review; it is not counted as a '
            'definite new failure or fix.</p>'
        )
    tally = "".join(
        f'<div class="metric"><small>{label}</small><strong>{num}</strong></div>'
        for label, num in metrics
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{escape(title)} | PatchTrail</title><style>{CSS}</style></head>
<body><main><header><span class="eyebrow">PatchTrail / Test evidence</span><h1>{escape(title)}</h1>
<p class="inputs">Before: <strong>{escape(before)}</strong><br>After: <strong>{escape(after)}</strong></p>
{"<p class='muted'>" + escape(note) + "</p>" if note else ""}</header>
<div class="metrics" aria-label="Summary">{tally}</div>{ambiguity_note}<h2>Test transitions</h2>
{''.join(sections) or "<p>No individual test cases were present in either report.</p>"}
<footer class="muted">Compared supplied JUnit reports. Missing or skipped tests do not prove a fix.
PatchTrail does not execute tests or verify the authenticity of input reports.</footer></main></body></html>
"""


def _cli_symbol(symbol: str, fallback: str, stream) -> str:
    """Preserve decorative characters where the output stream supports them."""
    encoding = getattr(stream, "encoding", None)
    if encoding:
        try:
            symbol.encode(encoding)
        except UnicodeEncodeError:
            return fallback
    return symbol


def _print_cli(message: str, stream) -> None:
    """Keep report exit codes independent of the terminal or redirected log encoding."""
    encoding = getattr(stream, "encoding", None)
    if encoding:
        # A report filename or parse error can contain any Unicode character.
        # Escape otherwise unrepresentable characters, rather than losing the
        # diagnostic or failing after the UTF-8 HTML report has been written.
        message = message.encode(encoding, "backslashreplace").decode(encoding)
    print(message, file=stream)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("-o", "--output", type=Path, required=True, help="new HTML file (never overwrites)")
    p.add_argument("--title", default="Before / After")
    p.add_argument("--before-ref", help="optional source label, e.g. a base commit SHA")
    p.add_argument("--after-ref", help="optional source label, e.g. a fix commit SHA")
    p.add_argument("--note", default="", help="short source or fixture note printed on the report")
    p.add_argument("--fail-on-regression", action="store_true", help="return 1 for new failures or unresolved failures in ambiguous identities")
    args = p.parse_args(argv)

    reports = []
    for file in [args.before, args.after]:
        try:
            reports.append(load_report(file))
        except (OSError, ValueError, ET.ParseError) as e:
            _print_cli(f"patchtrail: {file.name}: {e}", sys.stderr)
            return 2
    changes = compare(*reports)
    try:
        with args.output.open("x", encoding="utf-8") as f:
            f.write(render(changes, args.before_ref or args.before.name,
                           args.after_ref or args.after.name, args.title, args.note))
    except OSError as e:
        _print_cli(f"patchtrail: cannot write report: {e}", sys.stderr)
        return 2
    fixed = sum(c.group == "fixed" for c in changes)
    regressions = sum(c.group == "regression" for c in changes)
    ambiguous = sum(c.group == "ambiguous" for c in changes)
    unresolved = sum(unresolved_failure(c) for c in changes)
    sep = _cli_symbol("\u00b7", "|", sys.stdout)
    arrow = _cli_symbol("\u2192", "->", sys.stdout)
    summary = f"{len(changes)} test identities {sep} {fixed} fixed {sep} {regressions} new failures"
    if ambiguous:
        summary += f" {sep} {ambiguous} ambiguous {sep} {unresolved} unresolved failing identities"
    _print_cli(f"{summary} {arrow} {args.output}", sys.stdout)
    return int(args.fail_on_regression and (regressions > 0 or unresolved > 0))


if __name__ == "__main__":
    raise SystemExit(main())
