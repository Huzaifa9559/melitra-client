"""Private credential files for the supported POSIX CLI platforms."""
import os
import secrets
import stat
from contextlib import ExitStack, contextmanager


@contextmanager
def _parent(root, path, *, create=False):
    if os.name != "posix":
        raise RuntimeError("Private CLI credential storage requires macOS or Linux.")
    from fcntl import LOCK_EX, flock

    relative = path.relative_to(root)
    if not relative.parts or ".." in relative.parts:
        raise ValueError("Invalid credential path.")
    flags = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW
    with ExitStack() as cleanup:
        directory = os.open(root.parent, flags)
        cleanup.callback(os.close, directory)
        home = os.fstat(directory)
        if home.st_uid != os.getuid() or home.st_mode & 0o022:
            raise ValueError("Use a user-owned credential home with no group or public write access.")
        for name in (root.name, *relative.parts[:-1]):
            if create:
                try:
                    os.mkdir(name, 0o700, dir_fd=directory)
                except FileExistsError:
                    pass
            directory = os.open(name, flags, dir_fd=directory)
            cleanup.callback(os.close, directory)
            info = os.fstat(directory)
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError("Restrict the Melitra credential directory to its owner (chmod 700).")
        flock(directory, LOCK_EX)
        yield directory


def read_secret(root, path, *, remove=False):
    with _parent(root, path) as directory:
        fd = os.open(path.name, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o077 or info.st_nlink != 1):
                raise ValueError("Use a private, user-owned credential file (chmod 600) without links.")
            with os.fdopen(fd, "r", encoding="utf-8", closefd=False) as stream:
                value = stream.read(4097)
            if len(value) > 4096:
                raise ValueError("Invalid saved credential.")
            if remove:
                os.unlink(path.name, dir_fd=directory)
            return value.strip()
        finally:
            os.close(fd)


def forget_secret(root, path):
    try:
        with _parent(root, path) as directory:
            os.unlink(path.name, dir_fd=directory)
    except FileNotFoundError:
        pass


def save_secret(root, path, value):
    with _parent(root, path, create=True) as directory:
        name = ".credential-" + secrets.token_hex(16)
        fd = os.open(name, os.O_WRONLY | os.O_EXCL | os.O_CREAT, 0o600, dir_fd=directory)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(value)
            os.replace(name, path.name, src_dir_fd=directory, dst_dir_fd=directory)
        finally:
            try:
                os.unlink(name, dir_fd=directory)
            except FileNotFoundError:
                pass
