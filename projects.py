"""Virtual collections. Only explicit exports write audio copies."""

import re
import shutil
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS collections(
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 100),
 parent INTEGER REFERENCES collections(id) ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED,
 position INTEGER NOT NULL, color TEXT NOT NULL CHECK(length(color)=7 AND color GLOB '#*'));
CREATE UNIQUE INDEX IF NOT EXISTS sibling_name ON collections(ifnull(parent,0),name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS collection_files(
 collection INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
 path TEXT NOT NULL REFERENCES files(path) ON DELETE CASCADE,
 PRIMARY KEY(collection,path));
CREATE INDEX IF NOT EXISTS collection_path ON collection_files(path);
"""
DESCENDANTS = """WITH RECURSIVE tree(id) AS (
SELECT id FROM collections WHERE id=? UNION
SELECT c.id FROM collections c JOIN tree ON c.parent=tree.id) SELECT id FROM tree"""
FILTER = f"SELECT path FROM collection_files WHERE collection IN ({DESCENDANTS})"


def tree(db):
    return db.execute("""WITH RECURSIVE ancestry(root,id) AS (
       SELECT id,id FROM collections UNION ALL
       SELECT a.root,c.id FROM ancestry a JOIN collections c ON c.parent=a.id)
       SELECT c.*,count(DISTINCT f.path) AS total FROM collections c
       JOIN ancestry a ON c.id=a.root LEFT JOIN collection_files f ON f.collection=a.id
       GROUP BY c.id ORDER BY c.position,c.id""").fetchall()


def validate(db):
    rows = db.execute("SELECT id,parent,color FROM collections").fetchall()
    parents = {i: p for i, p, _ in rows}
    for i, _, color in rows:
        if i <= 0 or not re.fullmatch("#[0-9a-fA-F]{6}", color):
            raise ValueError("컬렉션 정보가 잘못되었습니다.")
        for _ in range(32):
            i = parents.get(i, -1)
            if i is None:
                break
        else:
            raise ValueError("컬렉션은 순환할 수 없으며 최대 32단계까지 지원합니다.")


def save(db, name, parent, color, key=None, before=None):
    name = name.strip()
    if not 1 <= len(name) <= 100:
        raise ValueError("이름을 1~100자로 입력하세요.")
    with db:
        current = db.execute(
            "SELECT parent FROM collections WHERE id=?", (key,)
        ).fetchone()
        if current:
            db.execute(
                "UPDATE collections SET name=?,parent=?,color=? WHERE id=?",
                (name, parent, color, key),
            )
        else:
            key = db.execute(
                "INSERT INTO collections(name,parent,color,position) VALUES(?,?,?,0)",
                (name, parent, color),
            ).lastrowid
        validate(db)
        if not current or current[0] != parent or before is not None:
            ids = [
                r[0]
                for r in db.execute(
                    "SELECT id FROM collections WHERE parent IS ? AND id<>? ORDER BY position,id",
                    (parent, key),
                )
            ]
            ids.insert(ids.index(before) if before in ids else len(ids), key)
            db.executemany(
                "UPDATE collections SET position=? WHERE id=?", enumerate(ids)
            )
    return key


def link(db, key, paths, remove=False):
    sql = (
        "DELETE FROM collection_files WHERE collection=? AND path=?"
        if remove
        else "INSERT OR IGNORE INTO collection_files VALUES(?,?)"
    )
    with db:
        return db.executemany(sql, ((key, p) for p in paths)).rowcount


def duplicate(db, key):
    def copy_node(src, parent, name):
        new = db.execute(
            "INSERT INTO collections(name,parent,position,color) SELECT ?,?,position,color FROM collections WHERE id=?",
            (name, parent, src),
        ).lastrowid
        db.execute(
            "INSERT INTO collection_files SELECT ?,path FROM collection_files WHERE collection=?",
            (new, src),
        )
        for child, title in db.execute(
            "SELECT id,name FROM collections WHERE parent=? ORDER BY position,id",
            (src,),
        ).fetchall():
            copy_node(child, new, title)
        return new

    with db:
        name, parent = db.execute(
            "SELECT name,parent FROM collections WHERE id=?", (key,)
        ).fetchone()
        title = name[:90] + " 복사본"
        n = 1
        while db.execute(
            "SELECT 1 FROM collections WHERE parent IS ? AND name=? COLLATE NOCASE",
            (parent, title),
        ).fetchone():
            n += 1
            title = f"{name[:85]} 복사본 {n}"
        return copy_node(key, parent, title)


def restore(db, src):
    db.execute("DELETE FROM collections")
    tables = {
        r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    if not tables.intersection({"collections", "collection_files"}):
        return
    db.executemany(
        "INSERT INTO collections VALUES(?,?,?,?,?)",
        src.execute("SELECT id,name,parent,position,color FROM collections"),
    )
    validate(db)
    db.executemany(
        "INSERT INTO collection_files VALUES(?,?)",
        src.execute("SELECT collection,path FROM collection_files"),
    )


def export_plan(db, key, flat):
    def part(name):
        text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .") or "_"
        return (
            "_" + text
            if re.match(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", text, re.IGNORECASE)
            else text
        )

    rows = db.execute(
        f"SELECT id,name,parent FROM collections WHERE id IN ({DESCENDANTS})", (key,)
    ).fetchall()
    nodes = {i: (part(n), p) for i, n, p in rows}
    plan = []
    seen = set()
    for cid, path, size in db.execute(
        f"SELECT collection,path,size FROM collection_files JOIN files USING(path) WHERE collection IN ({DESCENDANTS}) ORDER BY path",
        (key,),
    ):
        if flat and path in seen:
            continue
        seen.add(path)
        parts = []
        while not flat and cid != key:
            name, cid = nodes[cid]
            parts.insert(0, name)
        plan.append((Path(path), Path(*parts, part(Path(path).name)), size))
    return plan


def export(plan, dest, rename):
    done = skipped = failed = 0
    root = Path(dest).resolve()
    for source, rel, _ in plan:
        try:
            folder = root / rel.parent
            if not folder.resolve().is_relative_to(root):
                raise OSError
            folder.mkdir(parents=True, exist_ok=True)
            if not source.is_file():
                raise OSError
            target = folder / rel.name
            n = 1
            while True:
                try:
                    out = target.open("xb")
                except FileExistsError:
                    if not rename:
                        skipped += 1
                        break
                    n += 1
                    target = folder / f"{rel.stem} ({n}){rel.suffix}"
                    continue
                try:
                    with out, source.open("rb") as inp:
                        shutil.copyfileobj(inp, out)
                except OSError:
                    target.unlink(missing_ok=True)
                    raise
                done += 1
                break
        except OSError:
            failed += 1
    return f"내보내기 완료 · 복사 {done} · 건너뜀 {skipped} · 실패 {failed}"
