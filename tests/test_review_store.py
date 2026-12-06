from core.editor.review import ReviewStore, diff_payloads


def test_comments_and_resolve(tmp_path):
    store = ReviewStore(str(tmp_path / "project.json"))
    first = store.add_comment(2.5, "tighten this cut", "editor")
    assert first["time"] == 2.5
    assert store.comments()[0]["text"] == "tighten this cut"
    store.resolve(first["id"])
    assert store.comments()[0]["resolved"] is True


def test_approvals_persist(tmp_path):
    store = ReviewStore(str(tmp_path / "project.json"))
    store.approve("v1", "approved", "reviewer", "looks good")
    rows = ReviewStore(str(tmp_path / "project.json")).approvals()
    assert rows[0]["status"] == "approved"
    assert rows[0]["reviewer"] == "reviewer"


def test_diff_narration_and_settings():
    before = {"segments": [{"id": 1, "narration": "old"}],
              "settings": {"fps": 30}}
    after = {"segments": [{"id": 1, "narration": "new"}],
             "settings": {"fps": 24}}
    diff = diff_payloads(before, after)
    assert diff["narration_changes"][0]["before"] == "old"
    assert diff["narration_changes"][0]["after"] == "new"
    assert diff["settings_changes"] == ["fps"]
