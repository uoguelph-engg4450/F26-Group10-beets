"""QA tests for the DeepL translation feature (beets #5646, SCRUM-179).

These tests drive the real ``DeepLTranslator`` through the lyrics plugin the
way a user would, with the DeepL API mocked so they run offline and without a
key. They complement the developer tests in ``test_lyrics_deepl.py`` and
``test_lyrics_translation.py``, which test the pieces on their own.
"""

from __future__ import annotations

from http import HTTPStatus

import pytest
import requests

from beets.util.lyrics import Lyrics
from beetsplug import lyrics

FREE_KEY = "qa-free-key:fx"

ENGLISH = (
    "I walked along the river in the morning light\n"
    "The city was still sleeping and the sky was bright\n"
    "I walked along the river in the morning light"
)
GERMAN = (
    "Ich ging am Fluss entlang im Licht des Morgens\n"
    "Die Stadt hat noch geschlafen und der Himmel war hell\n"
    "Ich ging am Fluss entlang im Licht des Morgens"
)
SYNCED = (
    "[00:01.00] I walked along the river in the morning light\n"
    "[00:05.50] The city was still sleeping and the sky was bright"
)


def deepl_response(*texts):
    return {
        "translations": [
            {"detected_source_language": "EN", "text": t} for t in texts
        ]
    }


def echo(request, context):
    """Answer like DeepL: one translation per text sent, in order."""
    return deepl_response(*(f"<{t}>" for t in request.json()["text"]))


def warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelname == "WARNING"]


@pytest.fixture
def plugin(config):
    return lyrics.LyricsPlugin()


def deepl(plugin, **translate):
    plugin.config["translate"].set(
        {"provider": "deepl", "api_key": FREE_KEY, **translate}
    )
    return plugin.translator


@pytest.fixture
def route(requests_mock):
    return requests_mock.post(lyrics.DeepLTranslator.FREE_URL, json=echo)


class TestEndToEnd:
    """Fetch lyrics with the plugin and translate them with DeepL."""

    @pytest.fixture
    def item(self, module_helper, plugin, monkeypatch):
        monkeypatch.setattr(
            plugin, "find_lyrics", lambda _item: Lyrics(ENGLISH, "lrclib")
        )
        return module_helper.add_item(title="Song", artist="Artist", lyrics="")

    @pytest.mark.requires_import("langdetect")
    def test_translation_is_stored_on_the_item(
        self, plugin, module_helper, item, route
    ):
        deepl(plugin, to_language="de")

        plugin.add_item_lyrics(item, False)

        item = module_helper.lib.get_item(item.id)
        assert item.lyrics_translation_language == "DE"
        assert item.lyrics_language == "EN"
        first = ENGLISH.splitlines()[0]
        assert item.lyrics.splitlines()[0] == f"{first} / <{first}>"
        # the repeated line was only sent once
        assert route.call_count == 1
        assert route.last_request.json()["text"] == ENGLISH.splitlines()[:2]

    @pytest.mark.requires_import("langdetect")
    def test_quota_error_keeps_lyrics_and_stops_further_requests(
        self, plugin, module_helper, item, requests_mock, caplog
    ):
        deepl(plugin, to_language="de")
        route = requests_mock.post(
            lyrics.DeepLTranslator.FREE_URL, status_code=456
        )
        other = module_helper.add_item(title="B", artist="Artist", lyrics="")

        plugin.add_item_lyrics(item, False)
        plugin.add_item_lyrics(other, False)

        assert route.call_count == 1
        for stored in (item, other):
            stored = module_helper.lib.get_item(stored.id)
            assert stored.lyrics == ENGLISH
            assert "lyrics_translation_language" not in stored
        (message,) = warnings(caplog)
        assert "quota is used up" in message

    @pytest.mark.requires_import("langdetect")
    def test_refetch_reuses_the_saved_translation(
        self, plugin, module_helper, item, route
    ):
        deepl(plugin, to_language="de")
        plugin.add_item_lyrics(item, False)
        item = module_helper.lib.get_item(item.id)

        plugin.add_item_lyrics(item, False)

        assert route.call_count == 1


class TestLanguageChecks:
    @pytest.mark.requires_import("langdetect")
    @pytest.mark.parametrize("to_language", ["en", "EN"])
    def test_lyrics_in_the_target_language_are_not_sent(
        self, plugin, route, to_language
    ):
        translator = deepl(plugin, to_language=to_language)

        result = translator.translate(Lyrics(ENGLISH), Lyrics(""))

        assert route.call_count == 0
        assert not result.translated

    @pytest.mark.requires_import("langdetect")
    @pytest.mark.xfail(
        strict=True,
        reason="Defect D-05: regional target codes re-translate lyrics",
    )
    @pytest.mark.parametrize("to_language", ["en-gb", "en-us"])
    def test_lyrics_in_a_regional_variant_of_the_target_are_not_sent(
        self, plugin, route, to_language
    ):
        """English lyrics need no translation to British or US English."""
        translator = deepl(plugin, to_language=to_language)

        result = translator.translate(Lyrics(ENGLISH), Lyrics(""))

        assert route.call_count == 0
        assert not result.translated

    @pytest.mark.requires_import("langdetect")
    def test_from_languages_filter_applies_to_deepl(self, plugin, route):
        translator = deepl(plugin, to_language="fr", from_languages=["en"])

        result = translator.translate(Lyrics(GERMAN), Lyrics(""))

        assert route.call_count == 0
        assert not result.translated

    @pytest.mark.xfail(
        strict=True, reason="Defect D-06: user guide shows a different warning"
    )
    def test_unsupported_language_warning_matches_the_user_guide(
        self, plugin, route, caplog
    ):
        """The guide's error table lists this exact message."""
        translator = deepl(plugin, to_language="xx")

        translator.translate(Lyrics(ENGLISH), Lyrics(""))

        (message,) = warnings(caplog)
        assert (
            "The language is not supported. Check translate.to_language"
            in message
        )


class TestLyricsShapes:
    def test_synced_lyrics_keep_their_timestamps(self, plugin, route):
        translator = deepl(plugin, to_language="de")

        result = translator.translate(Lyrics(SYNCED), Lyrics(""))

        assert route.last_request.json()["text"] == [
            "I walked along the river in the morning light",
            "The city was still sleeping and the sky was bright",
        ]
        assert result.full_text.splitlines()[0] == (
            "[00:01.00] I walked along the river in the morning light"
            " / <I walked along the river in the morning light>"
        )

    def test_exactly_one_batch(self, plugin, route):
        translator = deepl(plugin, to_language="de")
        lines = [f"line {i}" for i in range(lyrics.DeepLTranslator.BATCH_SIZE)]

        result = translator.get_translations(lines)

        assert route.call_count == 1
        assert result == [f"<{line}>" for line in lines]

    def test_text_with_the_azure_separator_is_kept_whole(self, plugin, route):
        """DeepL sends lines separately, so ' | ' inside a line is safe."""
        translator = deepl(plugin, to_language="de")

        result = translator.get_translations(["left | right", "next"])

        assert result == ["<left | right>", "<next>"]

    def test_whitespace_around_the_key_is_ignored(self, plugin, route):
        translator = deepl(plugin, to_language="de")
        plugin.config["translate"]["api_key"].set(f"  {FREE_KEY}  ")
        del plugin.translator
        translator = plugin.translator

        translator.get_translations(["hello"])

        assert route.last_request.headers["Authorization"] == (
            f"DeepL-Auth-Key {FREE_KEY}"
        )


class TestTransientErrors:
    @pytest.mark.parametrize(
        "exc", [requests.ConnectionError("down"), requests.Timeout("slow")]
    )
    def test_network_error_is_retried_on_the_next_song(
        self, plugin, requests_mock, caplog, exc
    ):
        translator = deepl(plugin, to_language="de")
        route = requests_mock.post(lyrics.DeepLTranslator.FREE_URL, exc=exc)

        translator.translate(Lyrics(ENGLISH), Lyrics(""))
        translator.translate(Lyrics(ENGLISH), Lyrics(""))

        assert route.call_count == 2
        assert not translator.disabled
        assert all("Could not reach DeepL" in w for w in warnings(caplog))

    def test_busy_service(self, plugin, requests_mock, caplog):
        translator = deepl(plugin, to_language="de")
        requests_mock.post(
            lyrics.DeepLTranslator.FREE_URL,
            exc=requests.exceptions.RetryError("too many 429s"),
        )

        result = translator.translate(Lyrics(ENGLISH), Lyrics(""))

        assert not result.translated
        assert not translator.disabled
        assert "DeepL is busy or unavailable" in warnings(caplog)[0]

    def test_other_client_error_is_not_fatal(
        self, plugin, requests_mock, caplog
    ):
        translator = deepl(plugin, to_language="de")
        requests_mock.post(
            lyrics.DeepLTranslator.FREE_URL,
            status_code=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        )

        translator.translate(Lyrics(ENGLISH), Lyrics(""))

        assert not translator.disabled
        assert "413" in warnings(caplog)[0]
