"""Owner-only text files for local exports that contain student data."""

import os
from typing import TextIO

PRIVATE_FILE_MODE = 0o600


def open_private_text_file(
    path: str | os.PathLike[str],
    *,
    encoding: str = "utf-8",
    newline: str | None = None,
) -> TextIO:
    """Open ``path`` for writing as an owner-only (0o600) text file.

    Overwrites an existing file, like ``open(path, "w")``. An existing file is
    set to 0o600 before it is truncated, because the mode given to ``os.open``
    only applies when the file is created. A symlink at ``path`` is refused
    (``OSError``) where the platform supports ``O_NOFOLLOW``, so pass the path
    before ``Path.resolve()``, which would already have followed it.

    Windows has no permission bits: the mode only controls the read-only
    attribute, and access follows the ACL inherited from the folder.
    """
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_BINARY", 0)
    )
    fd = os.open(path, flags, PRIVATE_FILE_MODE)
    try:
        if hasattr(os, "fchmod"):
            os.fchmod(fd, PRIVATE_FILE_MODE)
        os.ftruncate(fd, 0)
        return os.fdopen(fd, "w", encoding=encoding, newline=newline)
    except BaseException:
        os.close(fd)
        raise
