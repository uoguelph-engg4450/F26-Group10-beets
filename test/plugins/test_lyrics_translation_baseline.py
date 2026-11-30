"""Baseline tests for the lyrics plugin's existing (Azure) translation.

SCRUM-180. These tests describe how translation behaves *today*. They must keep
passing after DeepL is added: that is how we verify FR5, FR8, FR9, FR11, QR2
and the key redaction of FR3/QR3 for the existing provider. They also close
coverage gaps found in the baseline run (the plugin-level translation call in
``add_item_lyrics``, the ``from_languages`` skip, and request failures).

All network access is mocked, so no API key is needed.
"""

from __future__ import annotations

import pytest

from beets.util.lyrics import Lyrics
from beetsplug import lyrics

from .test_lyrics import LyricsPluginMixin

SECRET = "SECRET-KEY-123"

ENGLISH = (
    "Hard for me to let you go\n"
    "My body wouldn't let me hide it\n"
    "Riding through the thunder and the lightning tonight"
)
ENGLISH_REPEATED = (
    "Dancing in the moonlight all night long\n"
    "Dancing in the moonlight all night long\n"
    "Dancing in the moonlight all night long\n"
    "Singing about the summer rain that falls"
)
FRENCH = (
    "Quelques paroles de chanson sont écrites ici\n"
    "Pour vérifier que la langue est bien détectée"
)


@pytest.fixture(scope="module")
def helper(module_helper):
    return module_helper


def translation_response(text: str) -> list[dict]:
    return [{"translations": [{"text": text, "to": "fr"}]}]


@pytest.mark.requires_import("langdetect")
class TestTranslationBaseline(LyricsPluginMixin):
    @pytest.fixture
    def backend_name(self):
        return "lrclib"

    @pytest.fixture
    def plugin_config(self):
        return {
            "translate": {
                "api_key": SECRET,
                "to_language": "fr",
                "from_languages": ["EN"],
            }
        }

    @pytest.fixture
    def translator(self, lyrics_plugin) -> lyrics.Translator:
        assert lyrics_plugin.translator is not None
        return lyrics_plugin.translator

    def test_translation_is_stored_by_the_plugin(
        self, monkeypatch, helper, lyrics_plugin, requests_mock
    ):
        """FR4/FR11 baseline: the plugin translates found lyrics and stores them."""
        monkeypatch.setattr(
            lyrics_plugin, "find_lyrics", lambda _: Lyrics(ENGLISH)
        )
        requests_mock.post(
            lyrics.Translator.TRANSLATE_URL,
            json=translation_response(
                "Difficile pour moi de te laisser partir"
                " | Mon corps ne me laissait pas le cacher"
                " | Chevauchant à travers le tonnerre et la foudre ce soir"
            ),
        )
        item = helper.create_item(id=1, lyrics="")

        lyrics_plugin.add_item_lyrics(item, False)

        assert item.lyrics == (
            "Hard for me to let you go / Difficile pour moi de te laisser partir\n"
            "My body wouldn't let me hide it / Mon corps ne me laissait pas le cacher\n"
            "Riding through the thunder and the lightning tonight / Chevauchant à travers le tonnerre et la foudre ce soir"  # noqa: E501
        )
        assert item.lyrics_translation_language == "FR"
        assert requests_mock.call_count == 1

    def test_language_not_in_from_languages_is_not_translated(
        self, translator, requests_mock
    ):
        """FR5 baseline: lyrics outside ``from_languages`` are left alone."""
        requests_mock.post(lyrics.Translator.TRANSLATE_URL, json=[])
        translator.to_language = "DE"

        result = translator.translate(Lyrics(FRENCH), Lyrics(""))

        assert result.full_text == FRENCH
        assert result.translation_language is None
        assert requests_mock.call_count == 0

    def test_existing_translation_is_reused_without_a_request(
        self, translator, requests_mock
    ):
        """FR8 baseline: unchanged lyrics are never sent to the service again."""
        requests_mock.post(lyrics.Translator.TRANSLATE_URL, json=[])
        old = Lyrics(
            "Some lyrics / Quelques paroles",
            language="EN",
            translation_language="FR",
        )

        result = translator.translate(Lyrics("Some lyrics"), old)

        assert result.full_text == "Some lyrics / Quelques paroles"
        assert requests_mock.call_count == 0

    def test_each_distinct_line_is_sent_once_in_one_request(
        self, translator, requests_mock
    ):
        """FR8/QR5 baseline: one request, and a repeated line is sent once."""
        requests_mock.post(
            lyrics.Translator.TRANSLATE_URL,
            json=translation_response(
                "Danser au clair de lune toute la nuit"
                " | Chanter la pluie d'été qui tombe"
            ),
        )

        result = translator.translate(Lyrics(ENGLISH_REPEATED), Lyrics(""))

        assert requests_mock.call_count == 1
        sent = requests_mock.last_request.json()[0]["text"]
        assert sent.count("Dancing in the moonlight all night long") == 1
        assert result.full_text.count("Danser au clair de lune") == 3

    @pytest.mark.parametrize("status_code", [401, 429, 502])
    def test_service_error_keeps_the_original_lyrics(
        self, translator, requests_mock, status_code
    ):
        """FR9/QR1 baseline: a failing service never stops the import."""
        requests_mock.post(
            lyrics.Translator.TRANSLATE_URL, status_code=status_code
        )

        result = translator.translate(Lyrics(ENGLISH), Lyrics(""))

        assert result.full_text == ENGLISH
        assert result.translation_language is None

    def test_api_key_is_hidden_in_configuration_output(self, lyrics_plugin):
        """FR3/QR3 baseline: the key is redacted in configuration output."""
        dump = self.config.dump(full=True, redact=True)

        assert SECRET not in dump
        assert "REDACTED" in dump
