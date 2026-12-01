"""White-box tests for ``beetsplug.lyrics.Translator`` (SCRUM-204).

The tests are designed from the control flow of the class, not from its
documentation. Every decision outcome has a test, and every compound
condition has a truth table. The IDs in the test docstrings match the design
table in ``qa/whitebox-design-translator.md``.

Criterion: branch (decision) coverage, plus condition coverage for the three
compound decisions (classify_error C1/C2, request C1/C2, translate T1 and T3).

This file reaches 100% statement and branch coverage of ``Translator`` on its
own. All network access is mocked, so no API key is needed.
"""

from __future__ import annotations

import pytest
import requests

from beets.util.lyrics import Lyrics
from beetsplug import lyrics

URL = lyrics.Translator.TRANSLATE_URL
KEY = "test-key"


class FakeLog:
    """Collect formatted log messages, so tests can check what the user sees."""

    def __init__(self) -> None:
        self.records: list[tuple[str, str]] = []

    def _add(self, level: str, message: str, *args) -> None:
        self.records.append((level, message.format(*args)))

    def debug(self, message: str, *args) -> None:
        self._add("debug", message, *args)

    def info(self, message: str, *args) -> None:
        self._add("info", message, *args)

    def warning(self, message: str, *args) -> None:
        self._add("warning", message, *args)

    def messages(self, level: str) -> list[str]:
        return [m for lvl, m in self.records if lvl == level]


def make_translator(to="fr", from_languages=("EN",)) -> lyrics.Translator:
    return lyrics.Translator.from_config(
        FakeLog(), KEY, to, list(from_languages)
    )


def response(status: int, text: str = "") -> requests.Response:
    r = requests.Response()
    r.status_code = status
    r._content = text.encode()
    return r


def service_reply(text: str) -> list[dict]:
    return [{"translations": [{"text": text, "to": "fr"}]}]


def english(text: str = "Hello world") -> Lyrics:
    return Lyrics(text, language="EN")


# --------------------------------------------------------------------------
# from_config  (decision D1: ``from_languages or []``)
# --------------------------------------------------------------------------


class TestFromConfig:
    @pytest.mark.parametrize("from_languages", [None, []])
    def test_d1_no_source_languages_gives_an_empty_list(self, from_languages):
        """D1 false branch: None and [] both become []."""
        t = lyrics.Translator.from_config(FakeLog(), KEY, "fr", from_languages)
        assert t.from_languages == []

    def test_d1_languages_are_upper_cased(self):
        """D1 true branch: every code is normalised to upper case."""
        t = lyrics.Translator.from_config(FakeLog(), KEY, "fr", ["en", "De"])
        assert (t.to_language, t.from_languages) == ("FR", ["EN", "DE"])
        assert t.disabled is False


# --------------------------------------------------------------------------
# classify_error  (D2, D3 with conditions C1: status is 400, C2: body names
# a language)
# --------------------------------------------------------------------------


class TestClassifyError:
    @pytest.mark.parametrize(
        "status, error",
        [(401, lyrics.InvalidAPIKeyError), (403, lyrics.QuotaExceededError)],
    )
    def test_d2_known_status_gives_its_error(self, status, error):
        """D2 true: the status is in ERROR_BY_STATUS."""
        assert make_translator().classify_error(response(status)) is error

    @pytest.mark.parametrize("body", ["Unsupported language", "LANG invalid"])
    def test_d3_c1_true_c2_true(self, body):
        """D3 (C1 true, C2 true): a 400 that names a language, any case."""
        t = make_translator()
        assert t.classify_error(response(400, body)) is (
            lyrics.UnsupportedLanguageError
        )

    def test_d3_c1_true_c2_false(self):
        """D3 (C1 true, C2 false): a 400 that does not name a language."""
        assert make_translator().classify_error(response(400, "bad")) is None

    def test_d3_c1_false(self):
        """D3 (C1 false): another status, even if the body says language."""
        t = make_translator()
        assert t.classify_error(response(500, "language")) is None


# --------------------------------------------------------------------------
# request  (D4 success; D5 with conditions C1: response is not None,
# C2: the failure is a known error)
# --------------------------------------------------------------------------


class TestRequest:
    def test_d4_success_returns_the_response(self, requests_mock):
        """D4: no exception, the response comes back."""
        requests_mock.post(URL, json=[])
        assert make_translator().request("post", URL).status_code == 200

    def test_d5_c1_true_c2_true_raises_the_classified_error(
        self, requests_mock
    ):
        """D5 (C1 true, C2 true): a known status becomes a user-facing error."""
        requests_mock.post(URL, status_code=401)
        with pytest.raises(lyrics.InvalidAPIKeyError) as caught:
            make_translator().request("post", URL)
        assert caught.value.response.status_code == 401
        assert isinstance(caught.value.__cause__, requests.HTTPError)

    def test_d5_c1_true_c2_false_reraises_the_original(self, requests_mock):
        """D5 (C1 true, C2 false): an unknown status is re-raised unchanged."""
        requests_mock.post(URL, status_code=500)
        with pytest.raises(requests.HTTPError) as caught:
            make_translator().request("post", URL)
        assert not isinstance(caught.value, lyrics.TranslatorHTTPError)

    def test_d5_c1_false_reraises_when_there_is_no_response(self, monkeypatch):
        """D5 (C1 false): an HTTPError without a response is re-raised."""

        def broken(self, *args, **kwargs):
            raise requests.HTTPError("no response attached")

        monkeypatch.setattr(lyrics.LyricsRequestHandler, "request", broken)
        with pytest.raises(requests.HTTPError, match="no response attached"):
            make_translator().request("post", URL)


# --------------------------------------------------------------------------
# handle_request  (D6 to D13: one test per handler, each member of the
# grouped handlers, and an error that is not handled)
# --------------------------------------------------------------------------


def run_handled(translator: lyrics.Translator, error: Exception | None):
    with translator.handle_request():
        if error:
            raise error


class TestHandleRequest:
    def test_d6_no_error_logs_nothing(self):
        """D6: the body finishes normally."""
        t = make_translator()
        run_handled(t, None)
        assert t._log.records == []
        assert t.disabled is False

    @pytest.mark.parametrize(
        "error",
        [
            lyrics.InvalidAPIKeyError,
            lyrics.QuotaExceededError,
            lyrics.UnsupportedLanguageError,
        ],
    )
    def test_d7_fatal_error_switches_translation_off(self, error):
        """D7 true (FATAL): warn, and stay off until beets restarts."""
        t = make_translator()
        run_handled(t, error())
        assert t.disabled is True
        (message,) = t._log.messages("warning")
        assert "stays off until beets is restarted" in message
        assert error.MESSAGE in message

    def test_d7_non_fatal_error_only_warns(self):
        """D7 false (not FATAL): warn, translation stays on."""
        t = make_translator()
        run_handled(t, lyrics.TranslatorHTTPError())
        assert t.disabled is False
        (message,) = t._log.messages("warning")
        assert "Lyrics are saved untranslated." in message
        assert "stays off" not in message

    def test_d8_retry_error_says_the_service_is_busy(self):
        """D8: exhausted retries."""
        t = make_translator()
        run_handled(t, requests.exceptions.RetryError())
        (message,) = t._log.messages("warning")
        assert message == (
            "Translator: Azure Translator is busy or unavailable."
            " Lyrics are saved untranslated."
        )

    @pytest.mark.parametrize(
        "error", [requests.ConnectionError("down"), requests.Timeout("slow")]
    )
    def test_d9_network_errors_say_the_service_is_unreachable(self, error):
        """D9: both members of the (ConnectionError, Timeout) handler."""
        t = make_translator()
        run_handled(t, error)
        (message,) = t._log.messages("warning")
        assert message.startswith("Translator: Could not reach Azure")

    @pytest.mark.parametrize(
        "error",
        [
            requests.JSONDecodeError("bad", "doc", 0),
            KeyError("x"),
            IndexError("x"),
            TypeError("x"),
        ],
    )
    def test_d10_unexpected_response_is_reported(self, error):
        """D10: each of the four members of the response-shape handler."""
        t = make_translator()
        run_handled(t, error)
        assert len(t._log.messages("debug")) == 1
        (message,) = t._log.messages("warning")
        assert "could not be understood" in message

    def test_d11_any_other_request_error_gets_the_generic_warning(self):
        """D11: a RequestException that no earlier handler matches."""
        t = make_translator()
        run_handled(t, requests.exceptions.TooManyRedirects("loop"))
        (message,) = t._log.messages("warning")
        assert message.startswith("Translator: Translation request failed")

    def test_d12_unhandled_errors_propagate(self):
        """D12: an error that is not a request error is not swallowed."""
        with pytest.raises(ValueError, match="bug"):
            run_handled(make_translator(), ValueError("bug"))


# --------------------------------------------------------------------------
# get_translations  (D13 unique lines, D14 ``.get(t, "")`` default,
# D15 response shape)
# --------------------------------------------------------------------------


class TestGetTranslations:
    def test_d13_repeated_lines_are_sent_once_and_mapped_back(
        self, requests_mock
    ):
        """D13: unique lines go out once, results return for every line."""
        requests_mock.post(URL, json=service_reply("Un | Deux"))
        t = make_translator()

        result = t.get_translations(["One", "Two", "One"])

        assert result == ["Un", "Deux", "Un"]
        sent = requests_mock.last_request
        assert sent.json() == [{"text": "One | Two"}]
        assert sent.headers["Ocp-Apim-Subscription-Key"] == KEY
        assert sent.qs["to"] == ["fr"]

    def test_d14_missing_translation_becomes_an_empty_string(
        self, requests_mock
    ):
        """D14: the service returned fewer parts than lines were sent."""
        requests_mock.post(URL, json=service_reply("Un"))
        assert make_translator().get_translations(["One", "Two"]) == ["Un", ""]

    @pytest.mark.parametrize(
        "body, error", [([], IndexError), ([{}], KeyError)]
    )
    def test_d15_unexpected_shape_raises(self, requests_mock, body, error):
        """D15: an empty or malformed reply raises, to be handled upstream."""
        requests_mock.post(URL, json=body)
        with pytest.raises(error):
            make_translator().get_translations(["One"])


# --------------------------------------------------------------------------
# translate  (T1 with conditions C1: same original, C2: already translated;
# T2 target language; T3 with C1: source languages set, C2: language not
# permitted; T4 disabled; T5 translate or fail)
# --------------------------------------------------------------------------


class TestTranslate:
    def test_t1_c1_true_c2_true_reuses_the_old_translation(self, requests_mock):
        """T1 (C1 true, C2 true): no request, the old lyrics come back."""
        requests_mock.post(URL, json=[])
        old = Lyrics("Hello world / Bonjour", language="EN",
                     translation_language="FR")  # fmt: skip
        t = make_translator()

        assert t.translate(english(), old) is old
        assert requests_mock.call_count == 0
        assert t._log.messages("info") == [
            "Translator: 🔵 Translations already exist"
        ]

    def test_t1_c1_true_c2_false_translates_again(self, requests_mock):
        """T1 (C1 true, C2 false): same text but the old lyrics had none."""
        requests_mock.post(URL, json=service_reply("Bonjour le monde"))
        result = make_translator().translate(english(), english())
        assert result.translated
        assert requests_mock.call_count == 1

    def test_t1_c1_false_translates_new_lyrics(self, requests_mock):
        """T1 (C1 false): the text changed, so the old translation is stale."""
        requests_mock.post(URL, json=service_reply("Bonjour le monde"))
        old = Lyrics("Other / Autre", language="EN", translation_language="FR")
        result = make_translator().translate(english(), old)
        assert result.translated
        assert requests_mock.call_count == 1

    def test_t2_lyrics_already_in_the_target_language(self, requests_mock):
        """T2 true: nothing is sent, and the lyrics are returned as they are."""
        requests_mock.post(URL, json=[])
        lyr = Lyrics("Bonjour le monde", language="FR")
        t = make_translator(from_languages=())

        assert t.translate(lyr, english("other")) is lyr
        assert requests_mock.call_count == 0
        assert not lyr.translated
        assert "already in the target language FR" in t._log.messages("info")[0]

    def test_t3_c1_true_c2_true_skips_a_language_not_permitted(
        self, requests_mock
    ):
        """T3 (C1 true, C2 true): the song's language is not in the list."""
        requests_mock.post(URL, json=[])
        lyr = Lyrics("Hallo Welt", language="DE")
        t = make_translator(from_languages=("EN",))

        assert t.translate(lyr, english("other")) is lyr
        assert requests_mock.call_count == 0
        assert (
            "does not permit translating from DE" in t._log.messages("info")[0]
        )

    def test_t3_c1_true_c2_false_translates_a_permitted_language(
        self, requests_mock
    ):
        """T3 (C1 true, C2 false): the song's language is in the list."""
        requests_mock.post(URL, json=service_reply("Bonjour le monde"))
        result = make_translator(from_languages=("EN", "DE")).translate(
            english(), english("other")
        )
        assert result.translated

    def test_t3_c1_false_translates_when_no_languages_are_configured(
        self, requests_mock
    ):
        """T3 (C1 false): an empty list means every language is allowed."""
        requests_mock.post(URL, json=service_reply("Bonjour le monde"))
        result = make_translator(from_languages=()).translate(
            Lyrics("Hallo Welt", language="DE"), english("other")
        )
        assert result.translated

    def test_t4_disabled_translator_does_not_send_anything(self, requests_mock):
        """T4 true: a switched-off translator skips the request."""
        requests_mock.post(URL, json=[])
        t = make_translator()
        t.disabled = True

        result = t.translate(english(), english("other"))

        assert not result.translated
        assert requests_mock.call_count == 0
        assert t._log.messages("debug") == [
            "Translator: Translation is switched off, skipping"
        ]

    def test_t5_success_stores_the_translation(self, requests_mock):
        """T5 success: translations and their language are set."""
        requests_mock.post(URL, json=service_reply("Bonjour le monde"))
        t = make_translator()

        result = t.translate(english(), english("other"))

        assert result.translation_language == "FR"
        assert result.full_text == "Hello world / Bonjour le monde"
        assert "Translated lyrics to FR" in t._log.messages("info")[0]

    def test_t5_fatal_failure_keeps_lyrics_and_disables_the_translator(
        self, requests_mock
    ):
        """T5 failure, then T4: a rejected key stops all further requests."""
        requests_mock.post(URL, status_code=401)
        t = make_translator()

        first = t.translate(english(), english("other"))
        second = t.translate(english("Another line"), english("other"))

        assert not first.translated
        assert not second.translated
        assert t.disabled is True
        assert requests_mock.call_count == 1
        assert t._log.messages("debug")[-1].endswith("switched off, skipping")

    def test_t5_non_fatal_failure_is_retried_for_the_next_song(
        self, requests_mock
    ):
        """T5 failure without FATAL: the next song still tries the service."""
        requests_mock.post(URL, exc=requests.ConnectionError("down"))
        t = make_translator()

        t.translate(english(), english("other"))
        t.translate(english("Another line"), english("other"))

        assert t.disabled is False
        assert requests_mock.call_count == 2
