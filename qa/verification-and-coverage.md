# Verification and Coverage Plan for the DeepL Translation Provider

ENGG\*4450, Group 10. SCRUM-180 (coverage and verification). Author: Hosameldin Issa.

This document says how we will show that the DeepL feature (SCRUM-177 and SCRUM-178) was built correctly. It has three parts: the coverage of the existing code before our change (measured), how to measure coverage of the change itself, and a matrix that checks every requirement from the requirements analysis (FR1 to FR12 and QR1 to QR8). The results columns stay empty until the implementation is merged.

## 1. Baseline before the DeepL change

Measured on the group repository at `main` (tag `v2.14.1-g10-a2` plus 8 commits, HEAD `29c667a`), Python 3.12.3 on Linux, with `uv sync --locked --extra lyrics`. The 16 skipped tests are the network-dependent lyrics source tests, which the project skips when the source code has not changed.

| Measure | Existing tests only | With our 8 baseline tests |
| --- | --- | --- |
| Lyrics tests | 128 passed, 16 skipped | 136 passed, 16 skipped |
| `beetsplug/lyrics.py` statements covered | 482 of 555 (86.8%) | 486 of 555 (87.6%) |
| `beetsplug/lyrics.py` branches covered | 105 of 150 (70.0%) | 108 of 150 (72.0%) |
| Combined figure that coverage.py prints as `Cover` | 83.26% | 84.26% |
| `Translator` class statements covered | 33 of 34 | 34 of 34 |
| The call that translates found lyrics inside `add_item_lyrics` | not run by any test | run |

The baseline run found gaps in the translation code that already exists:

1. Nothing tested the plugin-level path from found lyrics to a stored translation, so the call `translator.translate(...)` in `add_item_lyrics` never ran.
2. The branch that skips translation when the song's language is not in `from_languages` never ran.
3. No test checked that the translation key is hidden in configuration output. The line that hides it runs, but nothing asserts the result.
4. No test made the translation service fail, so nothing showed that a failing service leaves the lyrics alone.
5. No test checked that the number of requests stays at one per song, or that a repeated line is sent only once.

The file `test/plugins/test_lyrics_translation_baseline.py` closes all five gaps for the existing Azure provider. Its tests describe how translation behaves today and must keep passing after DeepL is added, which is how we verify FR11 and QR2. They use mocked network calls, so they need no key. As a check on the tests themselves, we broke the code on purpose in four places (removed the key hiding, disabled the reuse of existing translations, ignored `from_languages`, and let service errors escape). The tests failed each time and passed again once the code was restored.

## 2. How to measure coverage

Set up once, from the repository root:

```
uv sync --locked --extra lyrics
```

**Run the lyrics tests only:**

```
uv run pytest test/plugins/test_lyrics.py test/plugins/test_lyrics_translation_baseline.py
```

**Run the whole suite with the project's own coverage task** (writes an HTML report to `.reports/html/index.html`, which shows the uncovered lines and which test covers each line):

```
uv tool install poethepoet
poe test-with-coverage
```

**Measure only the lines we changed.** Overall coverage of a large plugin hides how well our own change is tested, so use the script `qa/coverage_check.py`. It runs the tests with coverage, finds the source lines added or changed since the base tag, and reports which of them the tests run, including branches that are only partly covered. Commit or stage new files first, so that git can see them.

```
uv run python qa/coverage_check.py
uv run python qa/coverage_check.py --base v2.14.1-g10-a2 --min 90
uv run python qa/coverage_check.py --all
```

By default it runs every `test/plugins/test_lyrics*.py` file plus any test file changed since the base. The exit code is 1 when the changed lines fall below the pass mark. We checked the script on a deliberately half-tested change: it reported 5 of 6 changed lines covered and named the untested line and the partial branch.

## 3. Pass criteria

We call the feature verified when all of these hold. The 90% mark is our proposal and the team can change it.

1. At least 90% of the changed executable lines are covered, and every uncovered line is either tested or explained in the results log below (for example, defensive code that cannot be reached in a test).
2. Every row of the matrix in section 4 is marked Pass, with the name of the test or the evidence.
3. The full test suite passes with no new failures, and the 8 baseline tests still pass unchanged.
4. These project checks pass: `poe lint`, `poe check-format`, `poe check-types`, and `poe docs` (the documentation build).
5. The pull request checks are green on every Python version in the project's test matrix (3.10 to 3.14, on Ubuntu and Windows), with one exception. The live-website tests in `test/plugins/test_lyrics.py` (`TestLyricsSources::test_backend_source`) run only in the Ubuntu and Python 3.10 job, and only when `lyrics.py` or `test_lyrics.py` changed. They fetch real websites, so the set that fails changes from run to run. We record these as environmental failures, with the run links as evidence, and we do not count them as defects in our code.

## 4. Verification matrix

Methods: **T** automated test with the DeepL service mocked, **D** demonstration with a real DeepL key, **I** inspection of code or documents, **A** analysis of tool output.

| ID | What we check | Method | How we check it | Test or evidence | Result |
| --- | --- | --- | --- | --- | --- |
| FR1 | Provider setting | T | Set the provider to `deepl`, to `azure`, to nothing, and to an invalid value. The matching translator is used, Azure is the default, and an invalid value gives a clear warning, not a crash. | | |
| FR2 | DeepL key setting | T | With provider `deepl` and a key set, DeepL requests carry exactly that key (in a header, never in the URL). | | |
| FR3 | Key kept secret | T, I | The configuration dump with redaction on does not contain the key, and logs captured at debug level during an import do not contain it. Inspect that no log call prints the key. | | |
| FR4 | Translate with DeepL | T, D | With a mocked DeepL service, plain and synced lyrics are stored as "original / translation" and the translation language is set, as in the Azure tests. Demonstration: translate one real song with a real key. | | |
| FR5 | Same language rules as today | T | Lyrics already in the target language, or outside `from_languages`, cause no DeepL call. Lyrics inside `from_languages` do. | | |
| FR6 | Language codes | T | A table of codes users write (for example `fr`, `FR`, `en`, `pt`) maps to codes DeepL accepts. An unsupported target language gives a warning, leaves the lyrics unchanged, and raises no error. | | |
| FR7 | Lines stay aligned | T | When DeepL returns a different number of lines than were sent, a warning is logged and no translation is stored. When the counts match, lines stay paired, including blank lines and headers such as [Chorus]. | | |
| FR8 | Reuse and no repeats | T | An existing translation of unchanged lyrics causes no DeepL call. A repeated line is sent once. | | |
| FR9 | Failures never break the import | T | Simulate an invalid key, an exhausted quota, too many requests, a connection error and a general DeepL error. Each time `add_item_lyrics` finishes, the original lyrics are saved, and a warning names the cause. Also run the import hook once. | | |
| FR10 | Missing key | T | Provider `deepl` with no key: the plugin loads, logs one warning, saves the lyrics untranslated, and never creates a DeepL client. | | |
| FR11 | Defaults unchanged | T | With no provider setting, and with only the existing Azure settings, the Azure translator is built and behaves as before. The 8 baseline tests and all existing lyrics tests pass unchanged. | | |
| FR12 | Documentation and changelog | I, A | `docs/plugins/lyrics.rst` has a DeepL section (provider setting, key, example output), `docs/changelog.rst` has an entry, and `poe docs` and `poe lint-docs` pass. | | |
| QR1 | Reliability | T | The failure cases of FR9 and FR10 all finish the import: 100% of simulated failures. | | |
| QR2 | Compatibility | T | The existing lyrics tests and the 8 baseline tests pass unchanged, and the whole suite shows no new failures. | | |
| QR3 | Security and privacy | T, I | As FR3, and the documentation states that lyrics text is sent to DeepL. | | |
| QR4 | Ease of setup | D | On a clean environment, follow the documentation, count the settings (at most three), and confirm a translation appears. | | |
| QR5 | Cost | T | At most one DeepL request per song, and a debug log line reports the billed characters. Finding F1 in `scrum-180-results.md`: the code sends at most 50 distinct lines per request (`BATCH_SIZE`), so a song with more than 50 distinct lines needs more than one request. The team must revise this requirement or the code. | | |
| QR6 | Responsiveness | T, I | A simulated stalled request ends within the agreed time (the value is still to be agreed). Inspect where the timeout is set. | | |
| QR7 | Maintainability | I, A | The change adds no new dependency (the DeepL backend calls the web API through the `requests` code the plugin already uses; check that `pyproject.toml` and `uv.lock` are unchanged), the code follows the plugin's patterns, and the lint, format and type checks pass. | | |
| QR8 | Portability | A | The pull request checks are green on every Python version in the test matrix. The backend uses only `requests`, which the plugin already needs. | | |

## 5. Results log

Fill this in after SCRUM-177, SCRUM-178 and SCRUM-179 are merged. Record who ran it, on which commit, and on which date.

| Item | Result |
| --- | --- |
| Commit and branch tested | |
| Full suite (passed, failed, skipped) | |
| Changed-line coverage (covered of executable, percent) | |
| Uncovered lines and what we did about each | |
| Lint, format, types, docs checks | |
| Pull request checks (Python versions, platforms) | |
| Demonstration with a real key (date, who, screenshot name) | |
| Matrix rows that failed and how they were fixed | |

## 6. What happened to the notes for the implementers

Before the code existed we flagged four risks. After reading pull requests #5 and #6, this is where each stands.

1. **A new key under `translate` would break `from_config`.** Resolved. `LyricsPlugin.translator` now reads the provider, validates the settings, and builds the translator from `TRANSLATOR_BY_NAME`. The baseline tests pass against the new code.
2. **The `deepl` library raises its own exception types.** Not applicable. The backend calls the DeepL web API directly through `requests`, and `Translator.handle_request` handles the resulting failures.
3. **DeepL needs its own language codes.** Resolved. `DeepLTranslator` maps beets codes with `LANGUAGE_ALIASES` (for example EN to EN-US and PT to PT-PT) and refuses unsupported targets before sending anything.
4. **Add `deepl` to the `lyrics` extra.** Not applicable, because no new dependency was added.
