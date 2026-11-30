import os
import tempfile

import pytest

from core.media_engine.cache import MediaCache


@pytest.fixture()
def cache(tmp_path):
    return MediaCache(str(tmp_path / "cache"))


def test_probe_is_cached(cache):
    source = os.path.abspath("samples/audio/segment_1.wav")
    first = cache.probe(source)
    second = cache.probe(source)
    assert first["has_audio"] is True
    assert second == first


def test_thumbnail_is_written(cache):
    source = os.path.abspath("acceptance/pilot_5.png")
    if not os.path.exists(source):
        pytest.skip("sample image missing")
    path = cache.thumbnail(source, 0.0, 96)
    assert path is not None
    assert os.path.getsize(path) > 100
    assert cache.thumbnail(source, 0.0, 96) == path


def test_waveform_is_cached(cache):
    source = os.path.abspath("samples/audio/segment_1.wav")
    first = cache.waveform(source, 80, 0.0, 3.0)
    second = cache.waveform(source, 80, 0.0, 3.0)
    assert len(first) == 80
    assert first == second
    assert max(first) > 0


def test_enforce_limit_removes_oldest(cache):
    source = os.path.abspath("samples/audio/segment_1.wav")
    cache.probe(source)
    cache.thumbnail(source, 0.0, 96)
    before = cache.size_bytes()
    assert before > 0
    cache.enforce_limit(max(1, before // 2))
    assert cache.size_bytes() <= before // 2


def test_clear_removes_entries(cache):
    source = os.path.abspath("samples/audio/segment_1.wav")
    cache.probe(source)
    cache.clear()
    assert not any(
        os.path.isfile(os.path.join(cache.root, "probe", name))
        for name in os.listdir(os.path.join(cache.root, "probe")))
