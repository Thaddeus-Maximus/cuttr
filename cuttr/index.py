"""Disposable SQLite index: sheets, cuts, warnings and full-text search."""
from __future__ import annotations

import json
import re
import sqlite3
import threading
from pathlib import Path

from . import frontmatter, lint, paths
from .model import build

SCHEMA = """
CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, mtime REAL, id TEXT);
CREATE TABLE IF NOT EXISTS sheets (id TEXT PRIMARY KEY, path TEXT, species TEXT, live REAL,
                     hanging REAL, carcass REAL, fields TEXT, body TEXT);
CREATE TABLE IF NOT EXISTS cuts (sheet TEXT, number INTEGER, name TEXT, subs TEXT, weight REAL,
                   treatment TEXT, bone TEXT, packaging TEXT, packages INTEGER,
                   PRIMARY KEY (sheet, number));
CREATE TABLE IF NOT EXISTS warnings (path TEXT, line INTEGER, code TEXT, message TEXT, severity TEXT);
"""


class Index:
    def __init__(self, root: Path, cfg):
        self.root = root
        self.cfg = cfg
        self.lock = threading.RLock()   # the server holds it across writes that re-enter refresh()
        paths.ensure_index(root, cfg.index_dir)
        self.path = root / cfg.index_dir / "index.sqlite"
        self.db = sqlite3.connect(self.path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.generation = 0
        self.fts5 = True
        self._setup()

    def _setup(self):
        with self.db:
            self.db.executescript(SCHEMA)
            self._make_fts()
        self.refresh(force=True)

    def _make_fts(self):
        """Rebuilt from scratch on every index refresh."""
        self.db.execute("DROP TABLE IF EXISTS fts")
        if self.fts5:
            try:
                self.db.execute("CREATE VIRTUAL TABLE fts USING fts5(id UNINDEXED, text)")
                return
            except sqlite3.Error:
                self.fts5 = False
        self.db.execute("CREATE TABLE fts (id TEXT, text TEXT)")

    def _sheet_files(self) -> dict[str, float]:
        d = self.root / self.cfg.sheets_dir
        if not d.is_dir():
            return {}
        return {p.relative_to(self.root).as_posix(): p.stat().st_mtime
                for p in d.glob("*.md") if p.is_file()}

    def refresh(self, force: bool = False) -> bool:
        """Rebuild when any sheet file changed or disappeared. → whether it did."""
        with self.lock:
            current = self._sheet_files()
            old = {r["path"]: r["mtime"] for r in self.db.execute("SELECT path, mtime FROM files")}
            if not force and current == old:
                return False
            with self.db:
                for table in ("files", "sheets", "cuts", "warnings"):
                    self.db.execute(f"DELETE FROM {table}")
                self._make_fts()
                for rel, mtime in current.items():
                    path = self.root / rel
                    try:
                        fields, body = frontmatter.read(path)
                    except Exception as exc:
                        self.db.execute("INSERT INTO warnings VALUES (?,?,?,?,?)",
                                        (rel, 1, "bad-frontmatter", str(exc), "error"))
                        continue
                    eid = str(fields.get("id") or path.stem)
                    species = str(fields.get("species") or self.cfg.raw["default_species"])
                    s = build(eid, species, rel, fields, body,
                              default_status=self.cfg.statuses[0][0])
                    for w in lint.lint_sheet(s, self.cfg):
                        self.db.execute("INSERT INTO warnings VALUES (?,?,?,?,?)",
                                        (w.path, w.line, w.code, w.message, w.severity))
                    self.db.execute(
                        "INSERT INTO sheets VALUES (?,?,?,?,?,?,?,?)",
                        (eid, rel, species, s.live_weight, s.hanging_weight, s.carcass_weight,
                         json.dumps(dict(fields), default=str), body))
                    for c in s.cuts:
                        self.db.execute("INSERT INTO cuts VALUES (?,?,?,?,?,?,?,?,?)",
                                        (eid, c.number, c.name, c.subs, c.weight, c.treatment,
                                         c.bone, c.packaging, c.packages))
                    self.db.execute("INSERT INTO files VALUES (?,?,?)", (rel, mtime, eid))
                    text = " ".join([eid, species, body] +
                                    [c.name + " " + c.subs + " " + c.treatment + " " + c.packaging
                                     for c in s.cuts])
                    self.db.execute("INSERT INTO fts (id, text) VALUES (?,?)", (eid, text))
            self.generation += 1
            return True

    def sheet(self, eid: str):
        return self.db.execute("SELECT * FROM sheets WHERE id=?", (eid,)).fetchone()

    def sheets(self):
        return self.db.execute("SELECT * FROM sheets ORDER BY id COLLATE NOCASE").fetchall()

    def cuts(self, eid: str):
        return self.db.execute("SELECT * FROM cuts WHERE sheet=? ORDER BY number", (eid,)).fetchall()

    def warnings(self, include_info: bool = True):
        q = "SELECT * FROM warnings"
        if not include_info:
            q += " WHERE severity != 'info'"
        return self.db.execute(q + " ORDER BY path, line, code").fetchall()

    def search(self, query: str, limit: int = 100):
        words = re.findall(r"[\w-]+", query)
        if not words:
            return []
        if self.fts5:
            match = " ".join('"' + w + '"*' for w in words)
            try:
                return self.db.execute(
                    "SELECT id, text FROM fts WHERE fts MATCH ? ORDER BY rank LIMIT ?",
                    (match, limit)).fetchall()
            except sqlite3.Error:
                pass
        like = "%" + "%".join(words) + "%"
        return self.db.execute("SELECT id, text FROM fts WHERE text LIKE ? LIMIT ?",
                               (like, limit)).fetchall()
