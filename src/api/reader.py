"""Doc Zeek conn.log: cho file chua ton tai, dong do, rotation/truncate, replay tu dau."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Iterator


def _file_id(path: Path) -> tuple[int | None, int]:
    try:
        st = path.stat()
        return getattr(st, "st_ino", None), st.st_size
    except OSError:
        return None, 0


def follow_conn_log(
    path: Path,
    *,
    from_start: bool = False,
    poll_interval: float = 0.5,
) -> Iterator[dict[str, str] | None]:
    """Yield dict theo #fields; yield None khi tam thoi khong co dong moi.

    Xu ly file chua co, dong chua ket thuc, truncate, rotation (inode doi), replay from_start.
    """
    path = Path(path)
    fields: list[str] | None = None
    fh = None
    last_ino: int | None = None

    while True:
        try:
            if not path.exists():
                yield None
                time.sleep(poll_interval)
                continue
            fh = open(path, encoding="utf-8", errors="replace")
            last_ino, _ = _file_id(path)
            fields = None
            if not from_start:
                for line in fh:
                    if line.startswith("\ufeff"):
                        line = line.lstrip("\ufeff")
                    if line.startswith("#fields"):
                        fields = line.rstrip("\n").split("\t")[1:]
                fh.seek(0, os.SEEK_END)
            break
        except OSError:
            yield None
            time.sleep(poll_interval)

    assert fh is not None
    try:
        while True:
            ino, size = _file_id(path)
            if not path.exists() or (last_ino is not None and ino is not None and ino != last_ino):
                try:
                    fh.close()
                except Exception:
                    pass
                while not path.exists():
                    yield None
                    time.sleep(poll_interval)
                fh = open(path, encoding="utf-8", errors="replace")
                last_ino, _ = _file_id(path)
                fields = None
                continue

            pos = fh.tell()
            if size < pos:
                fh.seek(0)
                fields = None
                continue

            line = fh.readline()
            if not line or not line.endswith("\n"):
                fh.seek(pos)
                yield None
                time.sleep(poll_interval)
                continue

            if line.startswith("\ufeff"):
                line = line.lstrip("\ufeff")
            if line.startswith("#"):
                if line.startswith("#fields"):
                    fields = line.rstrip("\n").split("\t")[1:]
                continue
            if fields is None:
                continue
            values = line.rstrip("\n").split("\t")
            if len(values) != len(fields):
                continue
            yield dict(zip(fields, values))
    finally:
        try:
            fh.close()
        except Exception:
            pass
