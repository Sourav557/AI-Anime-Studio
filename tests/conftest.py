"""Isolate app data (preferences, recents) from the developer's real profile.

Preferences now persist theme/recent-view across launches, so tests must
not read or write the user's actual data directory.
"""
import os
import tempfile

os.environ.setdefault(
    "ANIME_DATA_DIR", tempfile.mkdtemp(prefix="aas-tests-"))
os.environ.setdefault("ANIME_NO_RELINK_PROMPT", "1")
