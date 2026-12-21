# PatchTrail

**Show what changed in the tests, not just that CI turned green.**

PatchTrail compares two JUnit XML reports and writes one shareable, offline HTML report. It separates fixed tests, new failures, tests that still fail, and tests that are missing or skipped. It never runs the code under test.

## Try it

Requires Python 3.10+; no dependencies, API keys, or account needed.

```sh
python patchtrail.py examples/openbridge/before.xml examples/openbridge/after.xml \
  -o report.html --title 'OpenBridge provider filter' \
  --note 'Illustrative fixture; not upstream CI output.'
```

Open `report.html` in a browser, or download the [example HTML report](examples/sample-report.html). Add `--before-ref` and `--after-ref` to show the actual commit SHA or report label when you have it. Review reports before sharing: test names and short failure messages can contain private details.

### What the report shows

| Test in the sample | Before | After | What it tells you |
| --- | --- | --- | --- |
| Lists only models from the selected provider | Fail | Pass | The provider-filter bug is fixed in the sample. |
| Unfiltered listing still includes all providers | Pass | Pass | Listing without a filter still works in the sample. |

Start with **Fixed** and **New failures**. Then scan **Missing** and **Skipped** before you call a change verified: a test that disappeared did not pass.

### Example stories

| Example | Before → after |
| --- | --- |
| [OpenBridge #41](https://github.com/d-kavinraja/openbridge/pull/41) | Provider filter includes an extra result → only selected-provider models |
| [RecallOS #14](https://github.com/Wareeday/RecallOS/pull/14) | Two notes of the same text on different dates get treated as duplicates → both retained |
| [DeHTML #111](https://github.com/Aaqibhafeezkhan/DeHTML/pull/111) | Quoted attribute value can change during minification → value preserved |

Files in `examples/` are small illustrative fixtures inspired by those PRs, **not captured upstream CI logs**. They contain no production data.

## Rules and limits

- Test identity is the suite path, class name, and test name. A rename is reported as missing plus new; matching duplicates are marked ambiguous rather than guessed.
- Only a recorded failure or error followed by a pass counts as fixed. A skipped or missing test is not a fix. Aggregate totals alone are not enough to identify changes.
- `--fail-on-regression` writes the report then exits `1` on newly failing tests (including newly added failing tests). Existing failures and ambiguous identities remain visible and do not trigger that flag. Invalid input or an unwritable output exits `2`. Otherwise the exit code is `0`.
- Supports UTF-8 XML up to 8 MiB and 100,000 test cases per file. DTDs, external resources and custom entities are not supported. Stack traces and process logs are not embedded.
- The report compares supplied results; it does not independently verify the authenticity of tests or certify that a patch is correct.

## Development

```sh
python -m unittest discover -s tests -v
```
