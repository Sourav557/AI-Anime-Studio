"""Voice consent records. No cloning without an explicit, scoped consent."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
import tempfile
import uuid


@dataclass
class ConsentRecord:
    speaker: str
    voice_name: str
    allowed: bool = True
    scope: str = "narration"
    territory: str = "worldwide"
    expires_at: str = ""
    evidence: str = ""
    recorded_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat())
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "speaker": self.speaker,
            "voice_name": self.voice_name, "allowed": self.allowed,
            "scope": self.scope, "territory": self.territory,
            "expires_at": self.expires_at,
            "evidence": self.evidence, "recorded_at": self.recorded_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ConsentRecord":
        return cls(
            speaker=str(data.get("speaker", "")),
            voice_name=str(data.get("voice_name", "")),
            allowed=bool(data.get("allowed", False)),
            scope=str(data.get("scope", "narration")),
            territory=str(data.get("territory", "worldwide")),
            expires_at=str(data.get("expires_at", "")),
            evidence=str(data.get("evidence", "")),
            recorded_at=str(data.get("recorded_at", "")),
            id=str(data.get("id", uuid.uuid4().hex)))


class ConsentStore:
    def __init__(self, project_path: str):
        self.path = os.path.join(
            os.path.dirname(os.path.abspath(project_path)),
            ".anime_ai_studio", "consent.json")

    def _read(self) -> list[dict]:
        if not os.path.exists(self.path):
            return []
        try:
            with open(self.path, encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _write(self, rows: list[dict]) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        fd, temp = tempfile.mkstemp(
            dir=os.path.dirname(self.path), suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(rows, handle, indent=2)
            os.replace(temp, self.path)
        finally:
            if os.path.exists(temp):
                os.remove(temp)

    def add(self, record: ConsentRecord) -> ConsentRecord:
        if not record.speaker.strip() or not record.voice_name.strip():
            raise ValueError("speaker and voice_name are required")
        rows = self._read()
        rows.append(record.to_dict())
        self._write(rows)
        return record

    def records(self) -> list[ConsentRecord]:
        return [ConsentRecord.from_dict(row) for row in self._read()]

    def has_consent(self, speaker: str, scope: str = "narration",
                    territory: str = "worldwide",
                    now=None) -> bool:
        from datetime import datetime, timezone
        current = now or datetime.now(timezone.utc)
        for record in self.records():
            if (record.speaker != speaker or not record.allowed
                    or record.scope != scope):
                continue
            if record.territory not in ("worldwide", territory):
                continue
            if record.expires_at:
                try:
                    expiry = datetime.fromisoformat(
                        record.expires_at.replace("Z", "+00:00"))
                    if expiry.tzinfo is None:
                        expiry = expiry.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                if expiry < current:
                    continue
            return True
        return False

    def require(self, speaker: str, scope: str = "narration") -> None:
        if not self.has_consent(speaker, scope):
            raise PermissionError(
                f"No voice consent recorded for {speaker!r} scope {scope!r}")

    def revoke(self, record_id: str) -> None:
        rows = self._read()
        for row in rows:
            if row.get("id") == record_id:
                row["allowed"] = False
        self._write(rows)
