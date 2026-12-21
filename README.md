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

## Use it on your own PR

The images below use a **real run of a synthetic pytest example**. For your project, use the same test selection and comparable settings in both checkouts.

1. **Before the change:** run `python -m pytest -q --junitxml=before.xml` in the baseline checkout. Keep the XML even if the tests fail.

   ![Baseline pytest output: one failing test and one passing test](docs/quickstart/01.jpg)

2. **After the change:** in the updated checkout, run `python -m pytest -q --junitxml=after.xml`. Keep both reports under different names.

   ![Updated pytest output: both tests passed](docs/quickstart/02.jpg)

3. **Compare:** from the PatchTrail folder, point the command at the two reports. Adjust the paths if the files are elsewhere.

   ```sh
   python patchtrail.py before/before.xml after/after.xml -o report.html
   ```

   ![PatchTrail command output: two test identities, one fix, and no new failures](docs/quickstart/03.jpg)

4. **Read the result:** open `report.html`. A test that failed and then passed is **Fixed**. A test that vanished or was skipped is **not** a fix.

   ![Actual PatchTrail HTML report showing one fixed test and zero new failures](docs/quickstart/04.jpg)

## Reproduce the pytest CI demo

This example runs the same two pytest tests against a before version and an after version. The `before` run is expected to fail one test. PatchTrail confirms **one fixed test, one unchanged test, and zero new failures**. The input is synthetic; it is not evidence about any external project.

From a fresh checkout, in a Python 3.12 virtual environment on Linux or macOS:

```sh
python -m pip install --only-binary=:all: --no-deps -r examples/pytest/requirements.txt
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 bash examples/pytest/verify.sh
```

Open `output/patchtrail-report.html`. The same example runs on GitHub Actions on this test branch. Look for **PatchTrail pytest proof → Summary → Artifacts → patchtrail-pytest-report**. Artifacts expire after three days; the local example does not expire. PatchTrail will not overwrite an existing report.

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

## Watch the full workflow

Four screens, one step at a time: **baseline → updated tests → compare → read the report**.

![Slow animation of the four PatchTrail steps with captions and the final report](docs/quickstart/workflow.gif)

[Watch or download the 32-second how-to video (MP4)](docs/quickstart/quickstart.mp4?raw=true). The video is captioned and works without sound.
