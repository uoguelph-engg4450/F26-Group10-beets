"""Tests for the DeepL translation backend of the lyrics plugin."""

from __future__ import annotations

import re
from http import HTTPStatus

import pytest

from beets.util.lyrics import Lyrics
from beetsplug import lyrics

FREE_KEY = "secret-free-key:fx"
PRO_KEY = "secret-pro-key"
TEXT = "Some lyrics\n\nSome more lyrics\nSome lyrics"


def deepl_response(*texts):
    return {
        "translations": [
            {"detected_source_language": "EN", "text": t} for t in texts
        ]
    }


@pytest.fixture
def plugin(config):
    return lyrics.LyricsPlugin()


@pytest.fixture
def translator(plugin):
    plugin.config["translate"].set(
        {"provider": "deepl", "api_key": FREE_KEY, "to_language": "de"}
    )
    return plugin.translator


@pytest.fixture
def post(requests_mock):
    return lambda **kwargs: requests_mock.post(
        lyrics.DeepLTranslator.FREE_URL, **kwargs
    )


def warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]


class TestSetup:
    def test_deepl_provider_is_registered(self, translator):
        assert type(translator) is lyrics.DeepLTranslator
        assert translator.SERVICE == "DeepL"

    @pytest.mark.parametrize(
        "api_key, url",
        [
            (FREE_KEY, lyrics.DeepLTranslator.FREE_URL),
            (PRO_KEY, lyrics.DeepLTranslator.PRO_URL),
        ],
    )
    def test_server_matches_the_key(self, plugin, api_key, url):
        plugin.config["translate"].set(
            {"provider": "deepl", "api_key": api_key, "to_language": "de"}
        )

        assert plugin.translator.TRANSLATE_URL == url

    def test_azure_url_is_unchanged(self, plugin):
        plugin.config["translate"].set({"api_key": "k", "to_language": "de"})

        assert plugin.translator.TRANSLATE_URL == (
            lyrics.Translator.TRANSLATE_URL
        )


class TestLanguageMapping:
    @pytest.mark.parametrize(
        "code, expected",
        [
            ("DE", "DE"),
            ("EN-GB", "EN-GB"),
            ("EN", "EN-US"),
            ("PT", "PT-PT"),
            ("PT-BR", "PT-BR"),
            ("NO", "NB"),
            ("ZH", "ZH"),
            ("ZH-CN", "ZH-HANS"),
            ("ZH-TW", "ZH-HANT"),
            ("IW", "HE"),
        ],
    )
    def test_supported(self, code, expected):
        assert lyrics.DeepLTranslator.deepl_language(code) == expected

    @pytest.mark.parametrize("code", ["XX", "GER", "", "EN-AU"])
    def test_unsupported(self, code):
        with pytest.raises(
            lyrics.UnsupportedLanguageError, match=re.escape(repr(code))
        ):
            lyrics.DeepLTranslator.deepl_language(code)

    def test_aliases_point_at_supported_languages(self):
        targets = lyrics.DeepLTranslator.TARGET_LANGUAGES
        assert set(lyrics.DeepLTranslator.LANGUAGE_ALIASES.values()) <= targets


class TestTranslate:
    def test_request(self, translator, post):
        route = post(json=deepl_response("Ein paar Worte", "Mehr Worte"))

        translator.get_translations(TEXT.splitlines())

        (request,) = route.request_history
        assert request.headers["Authorization"] == f"DeepL-Auth-Key {FREE_KEY}"
        # unique, non-blank lines only, in order
        assert request.json() == {
            "text": ["Some lyrics", "Some more lyrics"],
            "target_lang": "DE",
        }

    def test_translations_line_up_with_the_lines(self, translator, post):
        post(json=deepl_response("Ein paar Worte", "Mehr Worte"))

        result = translator.get_translations(TEXT.splitlines())

        assert result == ["Ein paar Worte", "", "Mehr Worte", "Ein paar Worte"]

    def test_lyrics_are_translated(self, translator, post):
        post(json=deepl_response("Ein paar Worte", "Mehr Worte"))

        result = translator.translate(Lyrics(TEXT), Lyrics(""))

        assert result.translation_language == "DE"
        assert result.full_text == (
            "Some lyrics / Ein paar Worte\n"
            "\n"
            "Some more lyrics / Mehr Worte\n"
            "Some lyrics / Ein paar Worte"
        )

    def test_mapped_language_is_sent(self, plugin, post):
        plugin.config["translate"].set(
            {"provider": "deepl", "api_key": FREE_KEY, "to_language": "en"}
        )
        route = post(json=deepl_response("Some words"))

        plugin.translator.get_translations(["Ein paar Worte"])

        assert route.last_request.json()["target_lang"] == "EN-US"

    def test_only_blank_lines_send_nothing(self, translator, post):
        route = post(json=deepl_response())

        assert translator.get_translations(["", "  "]) == ["", ""]
        assert route.call_count == 0

    def test_long_lyrics_are_sent_in_batches(self, translator, requests_mock):
        size = lyrics.DeepLTranslator.BATCH_SIZE
        lines = [f"line {i}" for i in range(size + 3)]

        def respond(request, context):
            return deepl_response(*(t.upper() for t in request.json()["text"]))

        route = requests_mock.post(translator.TRANSLATE_URL, json=respond)

        result = translator.get_translations(lines)

        assert [len(r.json()["text"]) for r in route.request_history] == [
            size,
            3,
        ]
        assert result == [line.upper() for line in lines]


class TestSameLanguage:
    """Lyrics already in the target language are left alone (defect D-05)."""

    @staticmethod
    def translate(plugin, lyrics_language, to_language):
        plugin.config["translate"].set(
            {
                "provider": "deepl",
                "api_key": FREE_KEY,
                "to_language": to_language,
            }
        )
        return plugin.translator.translate(
            Lyrics(TEXT, language=lyrics_language), Lyrics("")
        )

    @pytest.mark.parametrize(
        "lyrics_language, to_language",
        [
            ("DE", "de"),
            ("EN", "en"),
            ("EN", "en-gb"),
            ("EN", "en-us"),
            ("PT", "pt-br"),
            ("PT", "pt-pt"),
            ("ZH-CN", "zh-hans"),
            ("ZH-TW", "zh-hant"),
        ],
    )
    def test_not_sent(self, plugin, post, lyrics_language, to_language):
        route = post(json=deepl_response())

        result = self.translate(plugin, lyrics_language, to_language)

        assert route.call_count == 0
        assert not result.translated

    @pytest.mark.parametrize(
        "lyrics_language, to_language",
        [
            ("EN", "de"),
            ("PT", "es"),
            ("ZH-CN", "zh-hant"),
            ("ZH-TW", "zh-hans"),
        ],
    )
    def test_other_language_is_translated(
        self, plugin, post, lyrics_language, to_language
    ):
        route = post(json=deepl_response("a", "b"))

        result = self.translate(plugin, lyrics_language, to_language)

        assert route.call_count == 1
        assert result.translated

    @pytest.mark.parametrize("language", [None, ""])
    def test_undetected_language_is_not_the_target(self, translator, language):
        assert not translator.is_target_language(language)


class TestErrors:
    @staticmethod
    def translate(translator):
        return translator.translate(Lyrics(TEXT), Lyrics(""))

    @pytest.mark.parametrize(
        "status, expected",
        [
            (HTTPStatus.FORBIDDEN, "API key was rejected"),
            (456, "quota is used up"),
        ],
    )
    def test_fatal_status(self, translator, post, caplog, status, expected):
        post(status_code=status)

        result = self.translate(translator)

        assert translator.disabled
        assert not result.translated
        assert result.full_text == TEXT
        (message,) = warnings(caplog)
        assert expected in message

    def test_unsupported_language_sends_no_request(self, plugin, post, caplog):
        plugin.config["translate"].set(
            {"provider": "deepl", "api_key": FREE_KEY, "to_language": "xx"}
        )
        translator = plugin.translator
        route = post(json=deepl_response())

        result = self.translate(translator)

        assert route.call_count == 0
        assert translator.disabled
        assert not result.translated
        (message,) = warnings(caplog)
        assert "DeepL cannot translate to 'XX'" in message

    def test_language_refused_by_deepl(self, translator, post, caplog):
        post(
            status_code=HTTPStatus.BAD_REQUEST,
            text='{"message":"Value for \'target_lang\' not supported."}',
        )

        self.translate(translator)

        assert translator.disabled
        assert "language is not supported" in warnings(caplog)[0]

    @pytest.mark.parametrize(
        "response",
        [
            deepl_response("only one"),
            {"translations": [{"no_text": "x"}, {"no_text": "y"}]},
            {"message": "no translations"},
        ],
    )
    def test_unexpected_response(self, translator, post, caplog, response):
        post(json=response)

        result = self.translate(translator)

        assert not result.translated
        assert not translator.disabled
        (message,) = warnings(caplog)
        assert "could not be understood" in message

    def test_api_key_is_never_logged(self, translator, post, caplog):
        caplog.set_level("DEBUG")
        post(status_code=HTTPStatus.FORBIDDEN)

        self.translate(translator)

        assert caplog.records
        assert all(FREE_KEY not in r.getMessage() for r in caplog.records)
