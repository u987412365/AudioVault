import os
import re
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

import projects
from audio import NoAudio, open_audio

# The rules CHECK constraint and existing backups use BGM.
def kind_code(label):
    return "BGM" if label == "Music" else label


def kind_label(code):
    return "Music" if code == "BGM" else code


KINDS = ("Music", "SFX", "AMB", "Voice")
KIND_CODES = tuple(map(kind_code, KINDS))
KIND_NAMES = {kind.lower(): kind for kind in KIND_CODES}
KIND_PATTERN = re.compile(
    r"(?<![a-z0-9])(" + "|".join(KIND_CODES) + r")(?![a-z0-9])", re.IGNORECASE | re.ASCII
)
HEADERS = ["파일명", "분류", "형식", "재생 시간", "크기", "수정일시", "경로", "태그"]
KEYS = [
    "filename_key(name)",
    "kind",
    "ext",
    "duration",
    "size",
    "modified",
    "folder",
    "tags COLLATE NOCASE",
    "played",
]
PAGE = 300


def clock(ms):
    minutes, rest = divmod(int(ms), 60000)
    return f"{minutes:02}:{rest // 1000:02}:{rest % 1000:03}"


def file_size(size):
    return f"{size / 1048576:.2f} MB" if size >= 1048576 else f"{size / 1024:.1f} KB"


def display(row):
    return [
        row["name"],
        kind_label(row["kind"]),
        row["ext"],
        clock(row["duration"]),
        file_size(row["size"]),
        datetime.fromtimestamp(row["modified"] / 1e9).strftime("%Y-%m-%d %H:%M"),
        row["folder"],
        ", ".join(row["tags"].split(",")),
    ]


def filename_key(name):
    # Sort each digit run by significant length, then value. No integer overflow.
    def number(match):
        digits = match[0].lstrip("0") or "0"
        return f"0{len(digits):06}{digits}"

    return re.sub("[0-9]+", number, (name or "").casefold())


def classify_folder(db, folder, kind):
    if not folder or kind not in (*KINDS, "미분류"):
        raise ValueError("잘못된 폴더 또는 분류")
    with db:
        return db.execute(
            "UPDATE files SET kind=? WHERE folder=? OR instr(folder,?)=1",
            (kind_code(kind), folder, os.path.join(folder, "")),
        ).rowcount


def connect(path):
    db = sqlite3.connect(path, timeout=15)
    db.create_function("filename_key", 1, filename_key, deterministic=True)
    db.execute("PRAGMA foreign_keys=ON")
    db.row_factory = sqlite3.Row
    return db


def setup(path):
    db = connect(path)
    db.executescript("""
    PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS colors(scope TEXT, name TEXT, color TEXT, PRIMARY KEY(scope,name));
    CREATE TABLE IF NOT EXISTS roots(path TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS subfolders(
      root TEXT NOT NULL, folder TEXT NOT NULL, PRIMARY KEY(root,folder)
    );
    CREATE TABLE IF NOT EXISTS files(
      path TEXT PRIMARY KEY, root TEXT, folder TEXT, name TEXT COLLATE NOCASE, ext TEXT,
      size INTEGER, modified INTEGER, duration INTEGER, rate INTEGER, channels INTEGER,
      subtype TEXT, kind TEXT, tags TEXT DEFAULT '', fav INTEGER DEFAULT 0,
      played INTEGER DEFAULT 0, seen INTEGER, problem TEXT DEFAULT '');
    CREATE INDEX IF NOT EXISTS natural_names ON files(filename_key(name));
    CREATE INDEX IF NOT EXISTS roots_idx ON files(root);
    CREATE INDEX IF NOT EXISTS folder_idx ON files(root,folder);
    CREATE INDEX IF NOT EXISTS history ON files(played);
    """)
    db.executescript(projects.SCHEMA)
    if "memo" not in {row[1] for row in db.execute("PRAGMA table_info(files)")}:
        db.execute("ALTER TABLE files ADD COLUMN memo TEXT NOT NULL DEFAULT ''")
    # Rebuild the original two-category CHECK constraint atomically.
    schema = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='rules'"
    ).fetchone()
    if not schema or "'Voice'" not in schema[0]:
        with db:
            db.execute("BEGIN")
            if schema:
                db.execute("ALTER TABLE rules RENAME TO old_rules")
            db.execute(
                f"CREATE TABLE rules(folder TEXT PRIMARY KEY, kind TEXT CHECK(kind IN {KIND_CODES}))"
            )
            if schema:
                db.execute("INSERT INTO rules SELECT folder,kind FROM old_rules")
                db.execute("DROP TABLE old_rules")
    db.close()


def backup(db, destination):
    """Create a consistent snapshot, including committed WAL changes."""
    path = Path(destination)
    with path.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(path)) as target:
            db.backup(target)
            target.execute("PRAGMA journal_mode=DELETE")
    except Exception:
        path.unlink(missing_ok=True)
        raise


def data_directory(base):
    target = base / "AudioVault"
    legacy = base / "SoundVault"
    if target.exists():
        if not target.is_dir():
            raise NotADirectoryError(target)
        if any(target.iterdir()):
            return target
    if not legacy.exists():
        target.mkdir(parents=True, exist_ok=True)
        return target

    # Publish both files together. Leave backups and all other user files in place.
    source = legacy / "library.sqlite3"
    settings = legacy / "library.ini"
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        stage = Path(tmp) / "AudioVault"
        stage.mkdir()
        if source.exists():
            with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                db.execute("BEGIN")
                if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise sqlite3.DatabaseError("기존 라이브러리가 손상되었습니다.")
                backup(db, stage / source.name)
        elif any(legacy.glob("library.sqlite3-*")):
            raise FileNotFoundError("기존 라이브러리의 기본 DB 파일이 없습니다.")
        if settings.exists():
            shutil.copyfile(settings, stage / settings.name)
        if target.exists():
            target.rmdir()  # Only an empty directory can be replaced.
        stage.rename(target)
    return target


def restore(db, source):
    # Import only library data, never the backup's triggers or schema.
    with closing(
        sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True)
    ) as src:
        src.execute("PRAGMA trusted_schema=OFF")
        src.execute("BEGIN")
        if src.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("손상된 라이브러리입니다.")
        columns = [r[1] for r in db.execute("PRAGMA table_info(files)")]
        if [r[1] for r in src.execute("PRAGMA table_info(files)")] != columns or [
            r[1] for r in src.execute("PRAGMA table_info(roots)")
        ] != ["path"]:
            raise ValueError("호환되는 AudioVault 백업이 아닙니다.")
        with db:
            for table, fields in [
                ("subfolders", "root,folder"),
                ("colors", "scope,name,color"),
                ("rules", "folder,kind"),
            ]:
                db.execute(f"DELETE FROM {table}")
                if src.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                    (table,),
                ).fetchone():
                    marks = ",".join("?" for _ in fields.split(","))
                    db.executemany(
                        f"INSERT INTO {table} VALUES({marks})",
                        src.execute(f"SELECT {fields} FROM {table}"),
                    )
            db.execute("DELETE FROM files")
            db.execute("DELETE FROM roots")
            db.executemany(
                "INSERT INTO roots(path) VALUES(?)",
                src.execute("SELECT path FROM roots"),
            )
            marks = ",".join("?" for _ in columns)
            db.executemany(
                f"INSERT INTO files VALUES({marks})", src.execute("SELECT * FROM files")
            )
            projects.restore(db, src)
            if db.execute(
                "SELECT 1 FROM files WHERE root NOT IN (SELECT path FROM roots) OR root IS NULL OR path IS NULL OR memo IS NULL LIMIT 1"
            ).fetchone():
                raise ValueError("파일과 폴더 정보가 일치하지 않습니다.")


def rename_tag(db, old, new):
    new = new.strip()
    if not new or "," in new:
        raise ValueError("태그 이름을 입력하세요. 쉼표는 사용할 수 없습니다.")
    if new == old:
        return
    with db:
        if db.execute(
            "SELECT 1 FROM files WHERE instr(','||tags||',',?) LIMIT 1",
            ("," + new + ",",),
        ).fetchone():
            raise ValueError("이미 사용 중인 태그 이름입니다.")
        rows = db.execute(
            "SELECT path,tags FROM files WHERE instr(','||tags||',',?)",
            ("," + old + ",",),
        ).fetchall()
        db.executemany(
            "UPDATE files SET tags=? WHERE path=?",
            (
                (",".join(new if t == old else t for t in tags.split(",")), path)
                for path, tags in rows
            ),
        )
        db.execute("DELETE FROM colors WHERE scope='tag' AND name=?", (new,))
        db.execute("UPDATE colors SET name=? WHERE scope='tag' AND name=?", (new, old))


def set_rule(db, folder, kind):
    with db:
        if kind:
            db.execute("INSERT OR REPLACE INTO rules VALUES(?,?)", (folder, kind_code(kind)))
        else:
            db.execute("DELETE FROM rules WHERE folder=?", (folder,))


def register(db, folder):
    folder = os.path.realpath(folder)
    for row in db.execute("SELECT path FROM roots"):
        a, b = map(os.path.normcase, (folder, row[0]))
        if a == b:
            return row[0]
        if a.startswith(b.rstrip(os.sep) + os.sep) or b.startswith(
            a.rstrip(os.sep) + os.sep
        ):
            raise ValueError("이미 등록된 폴더와 경로가 겹칩니다.")
    with db:
        db.execute("INSERT INTO roots VALUES(?)", (folder,))
    return folder


def unregister(db, root):
    with db:
        db.execute("DELETE FROM files WHERE root=?", (root,))
        db.execute("DELETE FROM subfolders WHERE root=?", (root,))
        db.execute("DELETE FROM roots WHERE path=?", (root,))
        args = (root, os.path.join(root, ""))
        db.execute("DELETE FROM rules WHERE folder=? OR instr(folder,?)=1", args)
        db.execute(
            "DELETE FROM colors WHERE scope='folder' AND (name=? OR instr(name,?)=1)",
            args,
        )


def missing_root(root):
    # An offline volume or inaccessible parent cannot confirm a deletion.
    path = Path(root)
    if not path.is_absolute() or path == path.parent:
        return False
    try:
        with os.scandir(path.parent) as entries:
            if any(
                os.path.normcase(entry.name) == os.path.normcase(path.name)
                for entry in entries
            ):
                return False
    except OSError:
        return False
    try:
        os.lstat(path)
    except FileNotFoundError:
        return True
    except OSError:
        pass
    return False


def discover(root, stop):
    errors = []
    folders = []
    for directory, dirs, names in os.walk(root, onerror=errors.append):
        if stop():
            break
        dirs[:] = [
            d for d in dirs if not os.path.isjunction(os.path.join(directory, d))
        ]
        audio = [
            name
            for name in names
            if name.lower().endswith(
                (".wav", ".flac", ".ogg", ".mp3", ".aiff", ".aif", ".mp4")
            )
        ]
        folders.append((directory, audio))
    return folders, errors


def scan(db, root, progress=lambda n: None, stop=lambda: False, *, inventory=None):
    stamp = time.time_ns()
    next_report = time.monotonic() + 0.1
    count = 0
    folders, errors = inventory if inventory is not None else discover(root, stop)
    if (
        not folders
        and len(errors) == 1
        and isinstance(errors[0], FileNotFoundError)
        and errors[0].filename == os.fspath(root)
        and not stop()
        and missing_root(root)
    ):
        if stop():
            return
        unregister(db, root)
        return 0, 0
    updates = []
    unchanged = []

    # Only hold the writer lock while flushing, never during file I/O.
    def flush():
        with db:
            db.executemany("UPDATE files SET seen=? WHERE path=?", unchanged)
            db.executemany(
                """INSERT INTO files(path,root,folder,name,ext,size,modified,duration,rate,channels,subtype,kind,seen,problem)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET
                    size=excluded.size,modified=excluded.modified,duration=excluded.duration,
                    rate=excluded.rate,channels=excluded.channels,subtype=excluded.subtype,
                    seen=excluded.seen,problem=excluded.problem""",
                updates,
            )
        unchanged.clear()
        updates.clear()

    rules = dict(db.execute("SELECT folder,kind FROM rules"))
    for directory, names in folders:
        if not names:
            continue
        here = Path(directory)
        default = next(
            (rules[str(p)] for p in (here, *here.parents) if str(p) in rules), None
        )
        for name in names:
            if stop():
                db.rollback()
                return
            ext = Path(name).suffix[1:].upper()
            path = os.path.join(directory, name)
            try:
                stat = os.stat(path)
                old = db.execute(
                    "SELECT modified,size,problem FROM files WHERE path=?", (path,)
                ).fetchone()
                if old and tuple(old) == (stat.st_mtime_ns, stat.st_size, ""):
                    unchanged.append((stamp, path))
                else:
                    duration = rate = channels = 0
                    subtype = problem = ""
                    try:
                        with closing(open_audio(path)) as f:
                            duration = round(len(f) * 1000 / f.samplerate)
                            rate, channels, subtype = (
                                f.samplerate,
                                f.channels,
                                f.subtype,
                            )
                            if not len(f):
                                problem = "빈 파일"
                    except NoAudio:
                        problem = "오디오 트랙 없음"
                    except (RuntimeError, ValueError, OSError, OverflowError):
                        problem = "읽기 오류"
                    # A parent Music directory must not override an existing SFX etc. match.
                    match = KIND_PATTERN.search(path)
                    kind = default or (
                        KIND_NAMES[match[1].lower()] if match
                        else "BGM" if re.search(r"(?<![a-z0-9])music(?![a-z0-9])", path, re.I | re.ASCII)
                        else "미분류"
                    )
                    updates.append(
                        (
                            path,
                            root,
                            directory,
                            name,
                            ext,
                            stat.st_size,
                            stat.st_mtime_ns,
                            duration,
                            rate,
                            channels,
                            subtype,
                            kind,
                            stamp,
                            problem,
                        ),
                    )
            except OSError as exc:
                errors.append(exc)
            count += 1
            if count % 250 == 0:
                flush()
            if time.monotonic() >= next_report:
                progress(count)
                next_report = time.monotonic() + 0.1
    if stop():
        return
    flush()
    # A failed walk (e.g. a disconnected drive) is not evidence of deletion.
    missing = []
    if not errors:
        for (path,) in db.execute(
            "SELECT path FROM files WHERE root=? AND seen IS NOT ?", (root, stamp)
        ):
            if stop():
                return
            try:
                os.lstat(path)
            except FileNotFoundError:
                missing.append((path, root, stamp))
            except OSError as exc:
                errors.append(exc)
    if stop():
        return
    with db:
        complete = not errors and os.path.isdir(root)
        if complete:
            db.execute("DELETE FROM subfolders WHERE root=?", (root,))
        # Files already supply their own folders, including for pre-upgrade DBs.
        db.executemany(
            "INSERT OR IGNORE INTO subfolders(root,folder) VALUES(?,?)",
            ((root, folder) for folder, names in folders if not names and folder != root),
        )
        if missing and complete:
            db.executemany(
                "DELETE FROM files WHERE path=? AND root=? AND seen IS NOT ?", missing
            )
        db.execute(
            "UPDATE files SET problem='접근 불가' WHERE root=? AND seen IS NOT ?",
            (root, stamp),
        )
    return count, len(errors)


def search(
    db,
    query="",
    kind="",
    root="",
    tag="",
    mode=0,
    order=0,
    desc=False,
    page=0,
    limit_ms=0,
    folder="",
    collection=None,
):
    where = ["1"]
    args = []
    for key, val in [("kind", kind_code(kind)), ("root", root)]:
        if val:
            where.append(key + "=?")
            args.append(val)
    if collection:
        where.append(f"path IN ({projects.FILTER})")
        args.append(collection)
    if folder:
        where.append("(folder=? OR instr(folder,?)=1)")
        args.extend((folder, os.path.join(folder, "")))
    if mode:
        where.append("fav=1" if mode == 1 else "played>0")
    if limit_ms:
        where.append("duration<=?")
        args.append(limit_ms)
    if tag:
        where.append("instr(','||tags||',',?)>0")
        args.append("," + tag + ",")
    for term in query.split():
        where.append("instr(lower(path||' '||tags||' '||memo),lower(?))>0")
        args.append(term)
    source = " FROM files WHERE " + " AND ".join(where)
    count = db.execute("SELECT count(*)" + source, args).fetchone()[0]
    page = min(page, max(0, (count - 1) // PAGE))
    sort = KEYS[order] + (" DESC" if desc else " ASC")
    rows = db.execute(
        "SELECT *" + source + " ORDER BY " + sort + ",rowid LIMIT ? OFFSET ?",
        (*args, PAGE, page * PAGE),
    ).fetchall()
    return rows, count, page
