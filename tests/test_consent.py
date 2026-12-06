import pytest

from core.trust.consent import ConsentRecord, ConsentStore


def test_consent_required_before_cloning(tmp_path):
    store = ConsentStore(str(tmp_path / "project.json"))
    with pytest.raises(PermissionError):
        store.require("Kael")
    store.add(ConsentRecord("Kael", "kael_voice", evidence="signed-form.pdf"))
    store.require("Kael")
    assert store.has_consent("Kael")


def test_consent_is_scoped_and_revocable(tmp_path):
    store = ConsentStore(str(tmp_path / "project.json"))
    record = store.add(ConsentRecord(
        "Kael", "kael_voice", scope="dubbing", evidence="form"))
    assert store.has_consent("Kael", "dubbing")
    assert not store.has_consent("Kael", "narration")
    store.revoke(record.id)
    assert not store.has_consent("Kael", "dubbing")


def test_consent_persists(tmp_path):
    path = str(tmp_path / "project.json")
    ConsentStore(path).add(ConsentRecord("Kael", "kael_voice"))
    assert ConsentStore(path).has_consent("Kael")
