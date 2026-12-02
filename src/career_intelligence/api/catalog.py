"""Read-only absence probe; no database creation, selection, migration or recovery."""

from pathlib import Path


def catalog_missing(path: Path) -> bool:
    """Only a proven missing path is 'missing'; unreadable/corrupt remains unavailable."""
    try:
        path.stat()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return False
