"""SQLite checkpoint configuration for the local Stage 3 demo."""

from __future__ import annotations

from pathlib import Path

from lingxigraph import SqliteSaver


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CHECKPOINT_PATH = PROJECT_ROOT / "data" / "checkpoints.sqlite"


def create_sqlite_saver(
    database: str | Path = CHECKPOINT_PATH,
) -> SqliteSaver:
    """Create a SQLite saver and ensure its parent directory exists."""

    path = Path(database)
    path.parent.mkdir(parents=True, exist_ok=True)

    return SqliteSaver(str(path))
