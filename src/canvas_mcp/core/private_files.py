"""Owner-only text files for local exports that contain student data."""

import errno
import os
import stat
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TextIO

PRIVATE_FILE_MODE = 0o600


@contextmanager
def open_private_text_file(
    path: str | os.PathLike[str],
    *,
    encoding: str = "utf-8",
    newline: str | None = None,
) -> Iterator[TextIO]:
    """Write ``path`` as a new text file with mode 0o600.

    The data goes to a new temporary file in the same folder, created with
    mode 0o600, which then replaces ``path`` (``os.replace``). An existing file
    is replaced, not rewritten, so a program that already had it open keeps
    reading the old data. If anything fails, the temporary file is removed,
    ``path`` is left as it was, and the error is raised.

    A symlink at ``path`` is refused (``OSError``), so pass the path before
    ``Path.resolve()``, which would already have followed it.

    The mode is the only access setting changed: extra access rules (ACLs) the
    file inherits from its folder are not removed. Windows has no permission
    bits, so there the file's access follows the folder, and the replace fails
    while another program has the old file open.
    """
    try:
        if stat.S_ISLNK(os.lstat(path).st_mode):
            raise OSError(errno.ELOOP, "Refusing to replace a symlink", os.fspath(path))
    except FileNotFoundError:
        pass

    folder, name = os.path.split(os.fspath(path))
    fd, temp_path = tempfile.mkstemp(
        dir=folder or None, prefix=f".{name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline=newline) as f:
            yield f
        os.replace(temp_path, path)
    except BaseException:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass
        raise
