# White-Box Test Design for the Translator Class

ENGG\*4450, Group 10. SCRUM-204. Author: Hosameldin Issa.

**Class under test:** `Translator` in `beetsplug/lyrics.py`, the translation provider that Azure uses directly and that `DeepLTranslator` inherits from. **Code analysed:** commit `09b5f85` (head of pull request #6, which contains pull request #5). **Test file:** `test/plugins/test_lyrics_translator_whitebox.py` (42 tests, no network, no API key).

**Criterion:** branch (decision) coverage, plus condition coverage for the compound decisions. The reasons are in `scrum-180-results.md`, section 1.

## 1. Decisions in the class

Each row is one decision point, found by reading the control flow of each method. The IDs are used in the test docstrings.

| ID | Method | Decision | Outcomes to exercise |
| --- | --- | --- | --- |
| D1 | `from_config` | `from_languages or []` | no list (None or empty); a list that is upper-cased |
| D2 | `classify_error` | status found in `ERROR_BY_STATUS` | found (401, 403); not found |
| D3 | `classify_error` | status is 400 (C1) and body contains "lang" (C2) | see truth table |
| D4 | `request` | the request succeeds | success |
| D5 | `request` | response is not None (C1) and the error is known (C2) | see truth table |
| D6 | `handle_request` | no error in the body | nothing logged |
| D7 | `handle_request` | `TranslatorHTTPError` that is FATAL, or not | fatal (3 subclasses); non-fatal |
| D8 | `handle_request` | `RetryError` | "busy or unavailable" |
| D9 | `handle_request` | `ConnectionError` or `Timeout` | "could not reach", each member |
| D10 | `handle_request` | `JSONDecodeError`, `KeyError`, `IndexError` or `TypeError` | "could not be understood", each member |
| D11 | `handle_request` | any other `RequestException` | generic warning |
| D12 | `handle_request` | an error that is not a request error | propagates |
| D13 | `get_translations` | repeated lines | sent once, mapped back to every line |
| D14 | `get_translations` | a line with no translation returned | empty string |
| D15 | `get_translations` | reply with an unexpected shape | `IndexError` or `KeyError` |
| T1 | `translate` | same original text (C1) and old lyrics translated (C2) | see truth table |
| T2 | `translate` | lyrics already in the target language | skipped |
| T3 | `translate` | source languages configured (C1) and language not permitted (C2) | see truth table |
| T4 | `translate` | translator is switched off | skipped |
| T5 | `translate` | the request works, or fails | success; fatal failure; non-fatal failure |

## 2. Truth tables for the compound conditions

C2 is evaluated only when C1 is true, because Python stops at the first false condition.

| Decision | C1 | C2 | Result | Test |
| --- | --- | --- | --- | --- |
| D3 | true | true | `UnsupportedLanguageError` | `test_d3_c1_true_c2_true` (two bodies, one in capitals) |
| D3 | true | false | no error found | `test_d3_c1_true_c2_false` |
| D3 | false | true | no error found | `test_d3_c1_false` (status 500, body says "language") |
| D5 | true | true | classified error raised, with the original as cause | `test_d5_c1_true_c2_true_raises_the_classified_error` |
| D5 | true | false | original error re-raised | `test_d5_c1_true_c2_false_reraises_the_original` |
| D5 | false | not evaluated | original error re-raised | `test_d5_c1_false_reraises_when_there_is_no_response` |
| T1 | true | true | old lyrics returned, no request | `test_t1_c1_true_c2_true_reuses_the_old_translation` |
| T1 | true | false | translate again | `test_t1_c1_true_c2_false_translates_again` |
| T1 | false | true | translate the new lyrics | `test_t1_c1_false_translates_new_lyrics` |
| T3 | true | true | skipped (language not permitted) | `test_t3_c1_true_c2_true_skips_a_language_not_permitted` |
| T3 | true | false | translated | `test_t3_c1_true_c2_false_translates_a_permitted_language` |
| T3 | false | not evaluated | translated (empty list allows everything) | `test_t3_c1_false_translates_when_no_languages_are_configured` |

For D3 and T1 each condition is shown to change the result on its own, which is the idea behind modified condition coverage. For D5 and T3 the second condition cannot change the result when the first is false.

## 3. Results

| Measure | Result |
| --- | --- |
| Tests in the file | 42, all passing |
| `Translator` covered by this file alone | 49 of 49 statements, 16 of 16 branches (100%) |
| Mutation check: 19 deliberate bugs placed in the class | 19 of 19 caught by the tests |
| Python versions run | 3.10, 3.12 and 3.14 on Linux |
| Lint and format (`ruff check`, `ruff format --check`) | clean for the whole repository |

The 19 bugs flipped or removed one thing each, for example: an upper-casing call, `==` changed to `!=`, `and` changed to `or`, the FATAL check inverted, one exception removed from a handler, duplicate lines no longer removed, the stored translation language dropped.

**To reproduce the coverage figure** (from the repository root):

```
uv run pytest test/plugins/test_lyrics_translator_whitebox.py --cov=beetsplug.lyrics --cov-branch --cov-report=json:.reports/wb.json
```

The per-class figures are in the JSON file under `files`, `beetsplug/lyrics.py`, `classes`, `Translator`, `summary`.

## 4. Limits

- This file does not test `DeepLTranslator`. Stefan's `test_lyrics_deepl.py` covers all 17 statements and 6 branches of that class.
- 100% coverage shows that every branch ran, not that every behaviour is right. The mutation check is our evidence that the assertions would catch a fault, but 19 bugs are a sample, not all possible faults.
- Several tests check log wording, so they need updating if the messages change.
- We have not run the tests on Windows. The pull request checks will be the first run there.
