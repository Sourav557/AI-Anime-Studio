from core.audio.mixer import _rewrite_preserves_meaning


def test_generic_shrink_is_rejected():
    assert not _rewrite_preserves_meaning(
        "Ji-u grips the +99 wooden stick as the guild laughs.",
        "The hero steps forward into the unknown arena.")


def test_real_shrink_is_accepted():
    assert _rewrite_preserves_meaning(
        "Ji-u grips the +99 wooden stick as the guild laughs.",
        "Ji-u grips the +99 stick while the guild laughs.")
