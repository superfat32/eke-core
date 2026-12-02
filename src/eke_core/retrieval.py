"""A minimal SQLite FTS5 adapter for authorized, already parsed source pages."""
import hashlib
import re
import sqlite3


class PageIndex:
    def __init__(self, database=":memory:"):
        self.db = sqlite3.connect(database)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS page (
                record_id TEXT PRIMARY KEY, source_hash TEXT NOT NULL,
                title TEXT NOT NULL, page_number INTEGER NOT NULL, text TEXT NOT NULL
            );
            CREATE VIRTUAL TABLE IF NOT EXISTS page_fts USING fts5(title, text);
        """)

    def put_document(self, title, pages):
        """Index one edition. Page order and title determine its stable source identity."""
        pages = tuple(pages)
        if not isinstance(title, str) or not title.strip() or not pages:
            raise ValueError("A document needs a title and at least one page")
        digest = hashlib.sha256()
        for value in (title, *pages):
            if not isinstance(value, str):
                raise TypeError("Expected source text")
            raw = value.encode("utf8")
            digest.update(len(raw).to_bytes(8, "big"))
            digest.update(raw)
        source = digest.hexdigest()
        with self.db:
            for number, text in enumerate(pages, 1):
                rid = f"{source}-pdf-{number}"
                cur = self.db.execute("INSERT OR IGNORE INTO page VALUES(?,?,?,?,?)",
                                      (rid, source, title, number, text))
                if cur.rowcount:
                    self.db.execute("INSERT INTO page_fts(rowid,title,text) VALUES(?,?,?)",
                                    (cur.lastrowid, title, text))
        return source

    def search(self, query, *, sources, limit=8):
        """Apply source permissions before BM25 ranking and limiting."""
        allowed = tuple(sorted(set(sources)))
        words = list(dict.fromkeys(re.findall(r"[^\W_]+", query)))
        if not words or not allowed:
            return []
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("limit must be in 1..100")
        match = " OR ".join(f'"{word}"' for word in words)
        placeholders = ",".join("?" for _ in allowed)
        rows = self.db.execute(f"""
            SELECT p.* FROM page_fts JOIN page p ON page_fts.rowid=p.rowid
            WHERE page_fts MATCH ? AND p.source_hash IN ({placeholders})
            ORDER BY bm25(page_fts),p.record_id LIMIT ?
        """, (match, *allowed, limit))
        return [dict(row) for row in rows]

    def close(self):
        self.db.close()
