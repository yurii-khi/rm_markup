import sqlite3
from dataclasses import astuple, dataclass, fields
from datetime import datetime
from pathlib import Path


@dataclass
class Item:
    path: str
    digest: str
    name: str | None = None
    sent_at: datetime | None = None
    baseline: datetime | None = None
    seen: datetime | None = None
    seen_at: datetime | None = None
    staged: str | None = None
    gone: bool = False
    retry_at: datetime | None = None
    failures: int = 0


COLUMNS = [field.name for field in fields(Item)]
TIMES = {"sent_at", "baseline", "seen", "seen_at", "retry_at"}


class Store:
    def __init__(self, database: Path | str):
        self._db = sqlite3.connect(database, isolation_level=None)
        self._db.execute(f"create table if not exists items ({', '.join(COLUMNS)}, primary key (path))")
        self._db.execute("create table if not exists meta (key primary key, value)")

    def install(self, now: datetime) -> None:
        self._db.execute("insert or ignore into meta values ('installed_at', ?)", (now.isoformat(),))

    @property
    def installed_at(self) -> datetime:
        (value,) = self._db.execute("select value from meta where key = 'installed_at'").fetchone()
        return datetime.fromisoformat(value)

    def meta(self, key: str) -> str | None:
        row = self._db.execute("select value from meta where key = ?", (key,)).fetchone()
        return row and row[0]

    def set_meta(self, key: str, value: str) -> None:
        self._db.execute("replace into meta values (?, ?)", (key, value))

    def items(self) -> list[Item]:
        return [self._item(row) for row in self._db.execute(f"select {', '.join(COLUMNS)} from items")]

    def get(self, path: str) -> Item | None:
        row = self._db.execute(f"select {', '.join(COLUMNS)} from items where path = ?", (path,)).fetchone()
        return self._item(row) if row else None

    def save(self, item: Item, previous_path: str | None = None) -> None:
        if previous_path:
            self._db.execute("delete from items where path = ?", (previous_path,))
        values = [value.isoformat() if isinstance(value, datetime) else value for value in astuple(item)]
        self._db.execute(f"replace into items values ({', '.join('?' * len(COLUMNS))})", values)

    @staticmethod
    def _item(row) -> Item:
        values = dict(zip(COLUMNS, row))
        for name in TIMES:
            values[name] = values[name] and datetime.fromisoformat(values[name])
        values["gone"] = bool(values["gone"])
        return Item(**values)
