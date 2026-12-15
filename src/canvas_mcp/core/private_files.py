"""Owner-only text files for local exports that contain student data."""

import errno
import os
import stat
import sys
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
    """Write ``path`` as a new text file with mode 0o600 (macOS and Linux).

    The data goes to a new temporary file in the same folder, created with
    mode 0o600, which then replaces ``path`` (``os.replace``). An existing file
    is replaced, not rewritten, so a program that already had it open keeps
    reading the old data. If anything fails, the temporary file is removed,
    ``path`` is left as it was, and the error is raised.

    An existing ``path`` must be a writable regular file, and a symlink at ``path`` is
    refused (``OSError``), so pass the path before ``Path.resolve()``, which
    would already have followed it.

    The mode is the only access setting changed: extra access rules (ACLs) the
    file inherits from its folder are not removed.

    On Windows the file is written in place with a plain ``open(path, "w")``,
    as before this helper existed: an existing file keeps its access rules, a
    new file gets the folder's, and a failed save can leave the file partly
    written.
    """
    if sys.platform == "win32":
        if os.path.islink(path):
            raise OSError(errno.ELOOP, "Refusing to follow a symlink", os.fspath(path))
        with open(path, "w", encoding=encoding, newline=newline) as f:
            yield f
        return

    # Opening without O_CREAT or O_TRUNC changes nothing, but fails if the
    # existing file is not writable or is a symlink (O_NOFOLLOW). O_NONBLOCK
    # keeps a FIFO without a reader from blocking.
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        pass
    else:
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise OSError(errno.EINVAL, "Not a regular file", os.fspath(path))
        finally:
            os.close(fd)

    folder = os.path.dirname(os.fspath(path)) or os.curdir
    fd, temp_path = tempfile.mkstemp(dir=folder, prefix=".canvas-mcp-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding=encoding, newline=newline) as f:
            os.fchmod(f.fileno(), PRIVATE_FILE_MODE)  # mkstemp's mode is cut by the umask
            yield f
        os.replace(temp_path, path)
    except BaseException:
        try:
            os.unlink(temp_path)
        except FileNotFoundError:
            pass
        raise
