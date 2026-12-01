# SCRUM-180 Results: Class Selection, Static Analysis and Early Findings

ENGG\*4450, Group 10. Covers SCRUM-203 (class and criterion), SCRUM-205 (static analysis) and the data that SCRUM-204 and SCRUM-206 build on. Author: Hosameldin Issa.

**What was analysed.** The head of pull request #6 (commit `09b5f85`, branch `feature/SCRUM-177-deepl-backend`), which contains all seven commits of pull request #5 plus Stefan's four DeepL commits. The base is `main` at `29c667a`. Python 3.12.3 on Linux. Line numbers below refer to that commit. Re-run everything on the final merged `main` before submitting, because the numbers can move.

## 1. The most complex class (SCRUM-203)

**Method.** We measured the cyclomatic complexity of every method in `beetsplug/lyrics.py` with `radon cc`, added it up per class, and counted how many lines of each class the pull requests changed.

| Class | Lines | Methods | Total complexity | Highest method | Lines changed by our work |
| --- | --- | --- | --- | --- | --- |
| `LyricsPlugin` | 277 | 8 | 48 | 17 (`add_item_lyrics`, old code) | 55 |
| `Translator` | 189 | 6 | 27 | 7 (`handle_request`, `translate`) | 107 |
| `DeepLTranslator` | 90 | 3 | 11 | 7 (`get_translations`) | 90 (all new) |
| `TranslatorHTTPError` and its 3 subclasses | small | 1 | 2 | 2 | 31 |

**Choice: `Translator`.** `LyricsPlugin` is the most complex class in the file, but 80% of it is code from upstream that we did not write, and our change touches only 55 of its 277 lines. `Translator` is the most complex class that the feature actually builds on: it has 6 methods and 16 branch outcomes, it was substantially rewritten (107 changed lines), and `DeepLTranslator` inherits from it. The most complex new method overall is `LyricsPlugin.translator` (complexity 13, above the usual limit of 10). It is a good second target if the team wants one.

**Coverage criterion: branch (decision) coverage, plus condition coverage for the compound decisions.**
- Statement coverage is the weakest criterion, because a statement can run without every outcome of its decision being tried. Branch coverage requires every decision to be true at least once and false at least once, and it implies statement coverage.
- Branch coverage does not look inside a compound condition. `Translator` has three of those, so we add condition coverage for them with a truth table each:
  - `classify_error`: status is 400, and the body contains "lang".
  - `request`: the response is not None, and the error is known.
  - `translate`: the original text matches the old lyrics, and the old lyrics have a translation.
- Coverage.py measures statements and branches per class (`--cov-branch`), and the truth tables are checked by hand against the tests.

**Where `Translator` stands today.**

| Tests run | Statements | Branches |
| --- | --- | --- |
| Abdullah's 50 tests, Stefan's 33 tests and `test_lyrics.py` | 48 of 49 | 15 of 16 |
| The same plus our 8 baseline tests | 49 of 49 (100%) | 16 of 16 (100%) |

The missing statement is line 1082, the branch that skips translation when the song's language is not in `from_languages`. That code is old, so it is outside the "changed lines" that Abdullah's pull request reports as 100% covered. Our baseline test `test_language_not_in_from_languages_is_not_translated` is the only test that runs it. SCRUM-204 therefore needs its own white-box design for `Translator`, so that the class reaches 100% from the design and not by accident.

**Whole feature, changed lines only.** Running `qa/coverage_check.py --base main` on the head of pull request #6 together with our two test files gave 103 of 103 changed executable lines covered (100%) in `beetsplug/lyrics.py`, with 261 tests passing and 16 skipped. `beetsplug/_typing.py` has no executable changes (it only holds type declarations), so the script reports it as 0 of 0.

## 2. Static analysis of the new code (SCRUM-205)

| Tool | What it checks | Command | Result |
| --- | --- | --- | --- |
| ruff (project rules) | Lint | `uv run ruff check --config=pyproject.toml .` | 0 findings in the whole repository |
| ruff format | Formatting | `uv run ruff format --check .` | 318 files formatted |
| mypy (project rules) | Types | `uv run mypy beetsplug/lyrics.py` | 0 issues |
| bandit | Security | `bandit -r beetsplug/lyrics.py beetsplug/_typing.py` | 0 issues |
| pylint | General quality | `pylint beetsplug/lyrics.py beetsplug/_typing.py` | 65 messages in the two files, 7 on lines we changed (the other 58 are old code) |
| radon | Complexity | `radon cc beetsplug/lyrics.py -s` | See section 1 |
| Manual check | API key never logged | search every log call for the key | Pass |

**Findings on the new code.**

| ID | Tool | Where | Finding | Severity | Verdict and action |
| --- | --- | --- | --- | --- | --- |
| SA1 | pylint W0104 | `lyrics.py:1498` | `self.translator` is a bare statement. It is a property with side effects (it validates the settings and may log a warning) used only to trigger that check. | Low | Real design smell. Better to call a named method such as `check_translation_config()`, or leave a comment. |
| SA2 | complexity | `LyricsPlugin.translator` | Complexity 13, above the common limit of 10, because it reads settings, validates them and builds the translator. | Low | Real. Splitting it into a read step and a validation step would help. |
| SA3 | pylint C0115 | `lyrics.py:91, 96, 104` | The three new exception classes have no docstring. | Low | Real, style only. One line each. |
| SA4 | pylint C0103 | `lyrics.py:1140` | `TRANSLATE_URL` is assigned on the instance in `__post_init__`, which shadows the class constant. | Low | Accept. It works, and the name matches the parent class. |
| SA5 | pylint C0115, R0903 | `_typing.py:148` | `DeepLAPI` has no docstring and no public methods. | Low | False positive. It is a typing container, like the existing `TranslatorAPI`. |

**API key check.** The key is used in only three places: it is read from the settings, stored on the translator, and put into a request header (`Ocp-Apim-Subscription-Key` for Azure, `Authorization` for DeepL). It is never put in a URL, which the code comment notes is logged. No log or warning call names it, the warning text mentions only the option name `translate.api_key`, and the setting is marked as redacted.

## 3. Findings so far (the start of the defect data for SCRUM-206)

SCRUM-179 (Ali) owns the defect log. These are the items from this verification pass, to be merged into it. "Origin" says where the problem came from.

| ID | Finding | Origin | Found by | Severity | Status |
| --- | --- | --- | --- | --- | --- |
| F1 | Quality requirement QR5 says one DeepL request per song, but `BATCH_SIZE = 50` sends at most 50 distinct lines per request, so a long song needs more than one. | Requirements | Review against the code | Low | Open: revise QR5 to "one request per 50 distinct lines", or change the code |
| F2 | The text of pull request #5 says 49 new tests, but the file has 50. | Documentation | Counting the tests | Low | Open: correct before quoting numbers |
| F3 | The Lint check failed on `main` before this work: the README note and two older changelog entries were not formatted the way the checker wants. | Earlier assignments | CI Lint check | Low | Fixed in commits `3df1820` and `9afd1cc` of pull request #5 |
| F4 | `Translator` reaches 48 of 49 statements and 15 of 16 branches with the feature's own tests, because the `from_languages` skip was never tested. | Test gap in old code | Per-class coverage | Low | Closed by our baseline test |
| F5 | Live-website tests in `test_lyrics.py` fail in the Ubuntu and Python 3.10 CI job. They only run because `lyrics.py` was changed, they fetch real sites, and the failing set differs between runs. | Environment | CI | Not a code defect | Open: team to decide whether to skip them (see below) |
| F6 | Our earlier analysis documents said beets needs Python 3.11 or later (our version supports 3.10 to 3.14) and planned to use the official `deepl` library (the backend calls the web API directly). | Our analysis documents | Reading the code and CI configuration | Low | Fixed in the documents, and the report must describe the actual design |

**Why F5 is not a defect.** In `.github/workflows/ci.yaml`, only the Ubuntu and Python 3.10 job sets `LYRICS_UPDATED`, and the tests skip themselves unless that is `true` (`test/conftest.py`). It becomes true when `lyrics.py` or `test_lyrics.py` changes, so both pull requests trigger it. To show it is environmental, re-run the failed job and compare the names of the failing tests between runs. If they differ, the cause is the websites. Whether to skip these tests in CI is the team's call (the question Abdullah raised in his message). We suggest leaving the workflow alone and documenting the failures as environmental.

## 4. Status of the four subtasks

1. **SCRUM-203** (class and criterion): done. `Translator`, branch coverage plus condition coverage (section 1).
2. **SCRUM-204** (white-box tests): done in `test/plugins/test_lyrics_translator_whitebox.py` with the design in `whitebox-design-translator.md`. 42 tests give `Translator` 100% statement and branch coverage on their own, and all 19 deliberate bugs were caught.
3. **SCRUM-205** (static analysis): done (section 2). Re-run on the final merged `main`.
4. **SCRUM-206** (verification section): merge findings F1 to F6 with Ali's defect log, add the final numbers after the merge to `main`, and add the matrix results. The live demonstration with a real DeepL key is still blocked (open item on SCRUM-187).
