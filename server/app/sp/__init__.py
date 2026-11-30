"""SharePoint and OneDrive through the sharepointfiles package (the CLI in this
repository's root), with accounts and remotes kept in this server's database.

The package is used as it is, never copied. In a checkout it is one folder above
this project (server/..), so it is put on the path here when it is not already
importable; in the container image the Dockerfile copies it to
/app/sharepointfiles, which `python -m app` already has on its path.
"""
from __future__ import annotations

import sys
from pathlib import Path

try:
    import sharepointfiles  # noqa: F401
except ImportError:
    _REPO_ROOT = Path(__file__).resolve().parents[3]
    if (_REPO_ROOT / "sharepointfiles" / "__init__.py").is_file():
        sys.path.insert(0, str(_REPO_ROOT))
    import sharepointfiles  # noqa: F401
