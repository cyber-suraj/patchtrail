# PatchTrail

**Show what changed in the tests, not just that CI turned green.**

PatchTrail compares two JUnit XML reports and writes one shareable, offline HTML report. It separates fixed tests, new failures, tests that still fail, and tests that are missing or skipped. It never runs the code under test.

[Quick start](#try-it) · [Use it on your own PR](#use-it-on-your-own-pr) · [Watch the walkthrough](#watch-the-full-workflow) · [Share feedback](https://github.com/cyber-suraj/patchtrail/discussions)

## Try it

Requires Python 3.10+; no dependencies, API keys, or account needed. Clone or download this repository and open a terminal in its root.

```sh
python patchtrail.py examples/openbridge/before.xml examples/openbridge/after.xml \
  -o sample-report.html --title 'OpenBridge provider filter' \
  --note 'Illustrative fixture; not upstream CI output.'
```

Open `sample-report.html` in a browser, or download the [example HTML report](examples/sample-report.html). Add `--before-ref` and `--after-ref` to show the actual commit SHA or report label when you have it. Review reports before sharing: test names and short failure messages can contain private details.

### What the report shows

| Test in the sample | Before | After | What it tells you |
| --- | --- | --- | --- |
| Lists only models from the selected provider | Fail | Pass | The provider-filter bug is fixed in the sample. |
| Unfiltered listing still includes all providers | Pass | Pass | Listing without a filter still works in the sample. |

Start with **Fixed** and **New failures**. If present, check **Ambiguous identities** and **Unresolved failing identities**. Then scan **Missing** and **Skipped** before you call a change verified: a test that disappeared did not pass.

### Example stories

| Example | Before → after |
| --- | --- |
| [OpenBridge #41](https://github.com/d-kavinraja/openbridge/pull/41) | Provider filter includes an extra result → only selected-provider models |
| [RecallOS #14](https://github.com/Wareeday/RecallOS/pull/14) | Two notes of the same text on different dates get treated as duplicates → both retained |
| [DeHTML #111](https://github.com/Aaqibhafeezkhan/DeHTML/pull/111) | Quoted attribute value can change during minification → value preserved |

Files in `examples/` are small illustrative fixtures inspired by those PRs, **not captured upstream CI logs**. They contain no production data.

## Use it on your own PR

The images below use a **real run of a synthetic pytest example**. For your project, install its test dependencies and run the same tests with the same settings in both checkouts.

1. **Before the change:** run `python -m pytest -q --junitxml=before.xml` in the baseline checkout. Keep the XML even if the tests fail.

   ![Baseline pytest output: one failing test and one passing test](docs/quickstart/01.jpg)

2. **After the change:** in the updated checkout, run `python -m pytest -q --junitxml=after.xml`. Keep both reports under different names.

   ![Updated pytest output: both tests passed](docs/quickstart/02.jpg)

3. **Compare:** in your PatchTrail folder, create `before/` and `after/`, then copy the generated XML files to `before/before.xml` and `after/after.xml`. Run:

   ```sh
   python patchtrail.py before/before.xml after/after.xml -o report.html
   ```

   ![PatchTrail command output: two test identities, one fix, and no new failures](docs/quickstart/03.jpg)

4. **Read the result:** open `report.html`. The demo shows **1 fixed, 1 unchanged, and 0 new failures**. Check **Missing** and **Skipped** too: neither counts as a fix.

   ![Actual PatchTrail HTML report showing one fixed test and zero new failures](docs/quickstart/04.jpg)

Want to recreate the exact example? Follow the [pytest demo instructions](https://github.com/cyber-suraj/patchtrail/blob/demo-pytest-proof/README.md#reproduce-the-pytest-ci-demo).

## Rules and limits

- Test identity is the suite path, class name, and test name. A rename is reported as missing plus new; matching duplicates are marked ambiguous rather than guessed. For example, pytest can emit two records with the same identity if a test fails and fixture teardown also errors. Other report producers can have genuine duplicate executions. PatchTrail shows record counts and outcomes but cannot reliably distinguish these cases from identity alone.
- Only a recorded failure or error followed by a pass counts as fixed. A skipped or missing test is not a fix. Aggregate totals alone are not enough to identify changes.
- `--fail-on-regression` writes the report then exits `1` on newly failing tests (including newly added failing tests). It also exits `1` when an ambiguous identity contains any failure or error in the after report, even when it may have existed before. This is an unresolved failure, not a definite regression. Ambiguous identities containing only passes/skips or missing after records do not trigger the flag on their own; neither is proof of a fix. Existing unambiguous failures remain visible without triggering the flag. Invalid input or an unwritable output exits `2`. Otherwise the exit code is `0`.
- Supports UTF-8 XML up to 8 MiB and 100,000 test cases per file. DTDs, external resources and custom entities are not supported. Stack traces and process logs are not embedded.
- Terminal summaries keep the documented exit codes on legacy Windows and ASCII redirected logs. Where a terminal cannot represent a separator or path character, the summary uses an ASCII equivalent or Unicode escape; HTML reports are always UTF-8.
- The report compares supplied results; it does not independently verify the authenticity of tests or certify that a patch is correct.

## Development

```sh
python -m unittest discover -s tests -v
```

The CLI needs no dependencies. To also run the real pytest JUnit integration tests (xunit1 and xunit2), install `pytest==9.2.0` in a development virtual environment and repeat the test command.

## Watch the full workflow

Four screens, one step at a time: **baseline → updated tests → compare → read the report**.

![Slow animation of the four PatchTrail steps with captions and the final report](docs/quickstart/workflow.gif)

[Play the 32-second tutorial in your browser](https://cdn.jsdelivr.net/gh/cyber-suraj/patchtrail@7cc876a48e92fd699ac14129ba6e08b32bb2a9b4/docs/quickstart/quickstart.mp4) · [Download the MP4](docs/quickstart/quickstart.mp4?raw=true)

The looping walkthrough above stays right in the README. The video is captioned and works without sound.
