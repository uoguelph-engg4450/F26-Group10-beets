.. note::

    **ENGG 4450 Group 10, final release:** check out the tag ``v-g10-a4``. It
    contains our fixes for beets issues #6961 and #6984 (Assignment 2) and our
    new feature, DeepL as a second translation provider for lyrics in the
    ``lyrics`` plugin (beets issue #5646, Assignment 4).

    **1. Install.** You need Git, Python 3.10 or newer and uv
    (https://docs.astral.sh/uv/). From a fresh clone:

    ::

        git clone https://github.com/uoguelph-engg4450/F26-Group10-beets.git
        cd F26-Group10-beets
        git checkout v-g10-a4
        uv sync --locked --group test --extra lyrics

    **2. Configure.** Run ``uv run beet config -e`` to open the configuration
    file (``uv run beet config -p`` prints where it is), and add:

    ::

        directory: ~/beets-test/music
        library: ~/beets-test/library.db
        plugins: lyrics
        lyrics:
          translate:
            provider: deepl
            api_key: YOUR_DEEPL_API_KEY
            to_language: de

    A free DeepL API key comes from https://www.deepl.com/pro-api (free keys end
    in ``:fx``). Never commit your key to the repository. Leaving out
    ``provider`` keeps the default, Azure.

    **3. Run.** Import a song, then fetch and translate its lyrics:

    ::

        uv run beet import -A path/to/song.mp3
        uv run beet lyrics -f -p "song title"

    The output shows ``Translated lyrics to DE`` and each lyric line followed by
    its translation. If the song file has no artist or title tags, set them
    first with ``uv run beet modify -y title="..." artist="..."``. With a wrong
    key, beets warns that the key was rejected and saves the lyrics
    untranslated. The full user guide is in ``docs/plugins/lyrics.rst``.

    **4. Test.** The tests mock the DeepL API, so they need no key or network:

    ::

        uv run pytest test/plugins/test_lyrics_deepl.py test/plugins/test_lyrics_deepl_qa.py
        uv run pytest test/plugins/test_lyrics_translation_baseline.py test/plugins/test_lyrics_translator_whitebox.py
        uv run pytest test

    The first two commands run the feature's tests. The last runs the full beets
    suite; ``test_no_write_permission`` fails only when the suite runs as root
    (a known environment issue that also happens without our changes).

.. note::

    **ENGG 4450 Group 10, Assignment 2:** the release to mark is the tag
    ``v2.14.1-g10-a2``. It contains our fixes for beets issues #6961 and #6984.
    To get it:

    ::

        git clone https://github.com/uoguelph-engg4450/F26-Group10-beets.git
        cd F26-Group10-beets
        git checkout v2.14.1-g10-a2

    Group details are in ``ENGG4450-GROUP-INFO.md``.

.. image:: https://img.shields.io/pypi/v/beets.svg
    :target: https://pypi.python.org/pypi/beets

.. image:: https://img.shields.io/codecov/c/github/beetbox/beets.svg
    :target: https://app.codecov.io/github/beetbox/beets

.. image:: https://img.shields.io/github/actions/workflow/status/beetbox/beets/ci.yaml
    :target: https://github.com/beetbox/beets/actions

.. image:: https://repology.org/badge/tiny-repos/beets.svg
    :target: https://repology.org/project/beets/versions

beets
=====

Beets is the media library management system for obsessive music geeks.

The purpose of beets is to get your music collection right once and for all. It
catalogs your collection, automatically improving its metadata as it goes. It
then provides a suite of tools for manipulating and accessing your music.

Here's an example of beets' brainy tag corrector doing its thing:

::

    $ beet import ~/music/ladytron
    Tagging:
        Ladytron - Witching Hour
    (Similarity: 98.4%)
     * Last One Standing      -> The Last One Standing
     * Beauty                 -> Beauty*2
     * White Light Generation -> Whitelightgenerator
     * All the Way            -> All the Way...

Because beets is designed as a library, it can do almost anything you can
imagine for your music collection. Via plugins_, beets becomes a panacea:

- Fetch or calculate all the metadata you could possibly need: `album art`_,
  lyrics_, genres_, tempos_, ReplayGain_ levels, or `acoustic fingerprints`_.
- Get metadata from MusicBrainz_, Discogs_, and Beatport_. Or guess metadata
  using songs' filenames or their acoustic fingerprints.
- `Transcode audio`_ to any format you like.
- Check your library for `duplicate tracks and albums`_ or for `albums that are
  missing tracks`_.
- Clean up crufty tags left behind by other, less-awesome tools.
- Embed and extract album art from files' metadata.
- Browse your music library graphically through a Web browser and play it in any
  browser that supports `HTML5 Audio`_.
- Analyze music files' metadata from the command line.
- Listen to your library with a music player that speaks the MPD_ protocol and
  works with a staggering variety of interfaces.

If beets doesn't do what you want yet, `writing your own plugin`_ is shockingly
simple if you know a little Python.

.. _acoustic fingerprints: https://beets.readthedocs.org/page/plugins/chroma.html

.. _album art: https://beets.readthedocs.org/page/plugins/fetchart.html

.. _albums that are missing tracks: https://beets.readthedocs.org/page/plugins/missing.html

.. _beatport: https://www.beatport.com

.. _discogs: https://www.discogs.com/

.. _duplicate tracks and albums: https://beets.readthedocs.org/page/plugins/duplicates.html

.. _genres: https://beets.readthedocs.org/page/plugins/lastgenre.html

.. _html5 audio: https://html.spec.whatwg.org/multipage/media.html#the-audio-element

.. _lyrics: https://beets.readthedocs.org/page/plugins/lyrics.html

.. _mpd: https://www.musicpd.org/

.. _musicbrainz: https://musicbrainz.org/

.. _musicbrainz music collection: https://musicbrainz.org/doc/Collections/

.. _plugins: https://beets.readthedocs.org/page/plugins/

.. _replaygain: https://beets.readthedocs.org/page/plugins/replaygain.html

.. _tempos: https://beets.readthedocs.org/page/plugins/acousticbrainz.html

.. _transcode audio: https://beets.readthedocs.org/page/plugins/convert.html

.. _writing your own plugin: https://beets.readthedocs.org/page/dev/plugins/index.html

Install
-------

You can install beets by typing ``pip install beets`` or directly from Github
(see details here_). Beets has also been packaged in the `software
repositories`_ of several distributions. Check out the `Getting Started`_ guide
for more information.

.. _getting started: https://beets.readthedocs.org/page/guides/main.html

.. _here: https://beets.readthedocs.io/en/latest/faq.html#run-the-latest-source-version-of-beets

.. _software repositories: https://repology.org/project/beets/versions

Contribute
----------

Thank you for considering contributing to ``beets``! Whether you're a programmer
or not, you should be able to find all the info you need at CONTRIBUTING.rst_.

.. _contributing.rst: https://github.com/beetbox/beets/blob/master/CONTRIBUTING.rst

Read More
---------

Learn more about beets at `its Web site`_. Follow `@b33ts`_ on Mastodon for news
and updates.

.. _@b33ts: https://fosstodon.org/@beets

.. _its web site: https://beets.io/

Contact
-------

- Encountered a bug you'd like to report? Check out our `issue tracker`_!

  - If your issue hasn't already been reported, please `open a new ticket`_ and
    we'll be in touch with you shortly.
  - If you'd like to vote on a feature/bug, simply give a :+1: on issues you'd
    like to see prioritized over others.
  - Need help/support, would like to start a discussion, have an idea for a new
    feature, or would just like to introduce yourself to the team? Check out
    `GitHub Discussions`_!

.. _github discussions: https://github.com/beetbox/beets/discussions

.. _issue tracker: https://github.com/beetbox/beets/issues

.. _open a new ticket: https://github.com/beetbox/beets/issues/new/choose

Authors
-------

Beets is by `Adrian Sampson`_ with a supporting cast of thousands.

.. _adrian sampson: https://www.cs.cornell.edu/~asampson/
