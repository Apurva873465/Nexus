"""Shared SQLite connection tuning for Nexus (Phase 12).

Both the application database (``database/nexus.sqlite3``) and the memory
database (``database/memory.sqlite3``) connect through the same PRAGMA set:

- ``foreign_keys=ON``      enforce declared relationships;
- ``journal_mode=WAL``     allow readers and a writer to proceed concurrently;
- ``synchronous=NORMAL``   durability that is safe under WAL without an fsync
                           on every commit (the main throughput win);
- ``busy_timeout``         queue behind a concurrent writer instead of failing
                           immediately with "database is locked";
- ``cache_size``           a small in-memory page cache (KiB, negative form);
- ``temp_store=MEMORY``    keep temporary tables in RAM.

The values are deliberately modest: Nexus targets a lightweight desktop
process on an 8 GB laptop, so we prefer a bounded cache over aggressive tuning.
"""

from __future__ import annotations

# How long a connection waits for a competing writer before raising (ms).
DEFAULT_BUSY_TIMEOUT_MS = 5000
# Page cache size in KiB (SQLite expects a negative value to mean KiB).
DEFAULT_CACHE_SIZE_KIB = 8000


def apply_pragmas(
    connection,  # noqa: ANN001 - a raw DBAPI connection from SQLAlchemy
    *,
    busy_timeout_ms: int = DEFAULT_BUSY_TIMEOUT_MS,
    cache_size_kib: int = DEFAULT_CACHE_SIZE_KIB,
) -> None:
    """Apply the standard Nexus PRAGMA set to a fresh SQLite connection."""
    cursor = connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute(f"PRAGMA busy_timeout={int(busy_timeout_ms)}")
        cursor.execute(f"PRAGMA cache_size={-abs(int(cache_size_kib))}")
        cursor.execute("PRAGMA temp_store=MEMORY")
    finally:
        cursor.close()
