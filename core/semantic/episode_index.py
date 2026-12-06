"""Cross-episode semantic index backed by SQLite."""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone

from core.paths import data_dir
from core.project import load_project
from core.semantic.indexer import build_semantic_index


class EpisodeIndex:
    def __init__(self, path: str = ""):
        self.path = path or os.path.join(data_dir(), "semantic_index.sqlite")
        os.makedirs(os.path.dirname(os.path.abspath(self.path)),
                    exist_ok=True)
        self._db = sqlite3.connect(self.path)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._create()

    def _create(self):
        self._db.executescript("""
        CREATE TABLE IF NOT EXISTS projects(
          project_id TEXT PRIMARY KEY, path TEXT, name TEXT,
          indexed_at TEXT, content_hash TEXT);
        CREATE TABLE IF NOT EXISTS entities(
          project_id TEXT, entity_id TEXT, name TEXT, kind TEXT,
          PRIMARY KEY(project_id, entity_id));
        CREATE TABLE IF NOT EXISTS shots(
          project_id TEXT, shot_id TEXT, start REAL, end REAL,
          description TEXT, confidence REAL,
          PRIMARY KEY(project_id, shot_id));
        CREATE TABLE IF NOT EXISTS shot_entities(
          project_id TEXT, shot_id TEXT, entity_id TEXT,
          PRIMARY KEY(project_id, shot_id, entity_id));
        CREATE TABLE IF NOT EXISTS beats(
          project_id TEXT, beat_id TEXT, summary TEXT, emotion TEXT,
          PRIMARY KEY(project_id, beat_id));
        """)
        self._db.commit()

    def index_project(self, path: str) -> str:
        project = load_project(path)
        content_hash = hashlib.sha256(
            open(path, "rb").read()).hexdigest()
        project_id = content_hash[:16]
        existing = self._db.execute(
            "SELECT project_id FROM projects WHERE project_id=?",
            (project_id,)).fetchone()
        if existing is not None:
            return existing["project_id"]
        index = build_semantic_index(project)
        self._db.execute("DELETE FROM projects WHERE project_id=?",
                         (project_id,))
        for table in ("entities", "shots", "shot_entities", "beats"):
            self._db.execute(f"DELETE FROM {table} WHERE project_id=?",
                             (project_id,))
        self._db.execute(
            "INSERT INTO projects VALUES(?,?,?,?,?)",
            (project_id, os.path.abspath(path), project.name,
             datetime.now(timezone.utc).isoformat(), content_hash))
        for entity in index.entities.values():
            self._db.execute(
                "INSERT INTO entities VALUES(?,?,?,?)",
                (project_id, entity.id, entity.name, entity.kind))
        for shot in index.shots:
            confidence = max((item.confidence for item in shot.evidence),
                             default=1.0)
            self._db.execute(
                "INSERT INTO shots VALUES(?,?,?,?,?,?)",
                (project_id, shot.id, shot.start, shot.end,
                 shot.description, confidence))
            for entity_id in shot.entity_ids:
                self._db.execute(
                    "INSERT OR IGNORE INTO shot_entities VALUES(?,?,?)",
                    (project_id, shot.id, entity_id))
        for beat in index.beats:
            self._db.execute(
                "INSERT INTO beats VALUES(?,?,?,?)",
                (project_id, beat.id, beat.summary, beat.emotion))
        self._db.commit()
        return project_id

    def index_folder(self, folder: str) -> list[str]:
        indexed = []
        for base, _dirs, files in os.walk(folder):
            for name in files:
                if not name.lower().endswith(".json"):
                    continue
                path = os.path.join(base, name)
                try:
                    indexed.append(self.index_project(path))
                except Exception:
                    continue
        return indexed

    def projects(self) -> list[dict]:
        rows = self._db.execute(
            "SELECT * FROM projects ORDER BY name").fetchall()
        return [dict(row) for row in rows]

    def search_entity(self, name: str) -> list[dict]:
        rows = self._db.execute("""
            SELECT p.name AS project, p.path, s.shot_id, s.start, s.end,
                   s.description, s.confidence
            FROM shots s
            JOIN shot_entities se ON se.project_id=s.project_id
                 AND se.shot_id=s.shot_id
            JOIN entities e ON e.project_id=se.project_id
                 AND e.entity_id=se.entity_id
            JOIN projects p ON p.project_id=s.project_id
            WHERE lower(e.name)=lower(?)
            ORDER BY p.name, s.start
        """, (name.strip(),)).fetchall()
        return [dict(row) for row in rows]

    def search_beats(self, text: str) -> list[dict]:
        rows = self._db.execute("""
            SELECT p.name AS project, p.path, b.beat_id, b.summary,
                   b.emotion
            FROM beats b JOIN projects p ON p.project_id=b.project_id
            WHERE lower(b.summary) LIKE ?
            ORDER BY p.name, b.beat_id
        """, (f"%{text.strip().lower()}%",)).fetchall()
        return [dict(row) for row in rows]

    def close(self):
        self._db.close()
