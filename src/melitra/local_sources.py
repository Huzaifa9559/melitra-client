"""Bounded local document selection and authored Git changes for review."""
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from .participation import _CREDENTIAL
from .terminal import status
from .ui import prompt

_MAX_SOURCE = 1_000_000
_MAX_TOTAL = 10_000_000
_SKIP = {
    "node_modules", "vendor", "venv", "env", "__pycache__", "build", "dist", "out",
    "target", "generated", "coverage", "bower_components", "pods", "deriveddata",
    "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock", "uv.lock",
}
_PRIVATE = re.compile(r"(^|[._-])(secrets?|credentials?|passwords?|tokens?|id_rsa|id_ed25519)([._-]|$)")
_BINARY = (".key", ".pem", ".p12", ".pfx", ".der", ".crt", ".zip", ".gz", ".pdf", ".png",
           ".jpg", ".jpeg", ".gif", ".webp", ".sqlite3", ".db", ".pyc", ".map", ".min.js", ".min.css")


def _safe(relative):
    for part in relative.parts:
        name = part.casefold()
        if (name.startswith((".", ":")) or name in _SKIP or not part.isprintable()
                or _PRIVATE.search(name) or name.endswith(_BINARY)):
            return False
    return True


def _git(root, *args, data=b"", allowed=(0,), limit=_MAX_TOTAL):
    # Ignore ambient repository overrides, disable external helpers and avoid
    # fetching missing history from a partial clone during a local preview.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    if "check-ignore" not in args:
        env["GIT_LITERAL_PATHSPECS"] = "1"
    command = ["git", "--no-optional-locks", "--no-replace-objects", "-c", "core.fsmonitor=false",
               "-c", "log.showSignature=false", "-C", str(root), *args]
    with tempfile.TemporaryFile() as output:
        try:
            result = subprocess.run(command, input=data, stdout=output, stderr=subprocess.DEVNULL,
                                    timeout=30, env=env)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            raise RuntimeError("Local Git is unavailable or timed out. Check Git and the project path.") from None
        if result.returncode not in allowed:
            raise ValueError("Cannot read local Git data. Check the selected project, revision and Git identity.")
        if output.tell() > limit:
            raise ValueError("Git output is too large. Narrow the selected project or history.")
        output.seek(0)
        return output.read().decode("utf-8")


def _repository(root):
    return any((parent / ".git").exists() for parent in (root, *root.parents))


def _ignored(root, paths):
    if not paths:
        return set()
    data = b"".join(os.fsencode(path) + b"\0" for path in paths)
    options = ("check-ignore", "--no-index", "--stdin", "-z")
    if _repository(root):
        result = _git(root, *options, data=data, allowed=(0, 1))
    else:
        folders = {parent for path in paths for parent in path.parents}
        if not any((root / folder / ".gitignore").exists() for folder in folders):
            return set()
        # Evaluate nested ignore rules without initializing the user's folder.
        with tempfile.TemporaryDirectory() as directory:
            _git(root, "init", "--quiet", "--bare", "--template=", directory)
            result = _git(root, "--git-dir=" + directory, "--work-tree=" + str(root),
                          *options, data=data, allowed=(0, 1))
    return {Path(item) for item in result.split("\0") if item}


def _files(root, selections):
    paths = set()
    explicit = set()
    for item in selections:
        relative = Path(item)
        if relative.is_absolute() or ".." in relative.parts or not _safe(relative):
            raise ValueError("Select non-sensitive paths inside the project.")
        path = root / relative
        if path.resolve() != path or not path.exists():
            raise ValueError(f"Missing or linked project path {str(relative)!r}.")
        if path.is_file():
            explicit.add(relative)
            paths.add(relative)
            continue
        if not path.is_dir():
            raise ValueError("Select a regular file or directory.")
        for folder, directories, files in os.walk(path):
            base = Path(folder)
            directories[:] = [name for name in directories if _safe(Path(name))
                              and not (base / name).is_symlink() and not (base / name / ".git").exists()]
            for name in files:
                candidate = base / name
                if _safe(Path(name)) and candidate.is_file() and not candidate.is_symlink():
                    paths.add(candidate.relative_to(root))
            if len(paths) > 100_000:
                raise ValueError("Narrow the selection to a smaller project directory.")
    ignored = _ignored(root, paths)
    if ignored & explicit:
        raise ValueError("An explicitly selected file is ignored by Git.")
    return paths - ignored, explicit


def _read_file(root, relative):
    path = root / relative
    if path.resolve() != path or not path.is_file():
        raise ValueError("Select regular files inside the project.")
    with path.open("rb") as stream:
        raw = stream.read(_MAX_SOURCE + 1)
    if not raw.strip() or len(raw) > _MAX_SOURCE or re.search(rb"[\x00-\x08\x0b\x0e-\x1f]", raw):
        raise ValueError(f"Use nonempty UTF-8 text up to 1 MB for {str(relative)!r}.")
    text = raw.decode("utf-8")
    if _CREDENTIAL.search(text):
        raise ValueError(f"Possible credentials in {str(relative)!r}. Remove them before importing.")
    return dict(title=str(relative), text=text, origin=str(path), author="", kind="file",
                revision=hashlib.sha256(raw).hexdigest())


def _pick(root):
    paths, _ = _files(root, ["."])
    tracked = set()
    if _repository(root):
        tracked = {Path(item) for item in _git(root, "ls-files", "-z", "--", ".").split("\0") if item}
    docs = [path for path in paths if path.suffix.lower() in (".md", ".mdx", ".txt", ".rst", ".adoc")
            or path.name.upper() == "README"]

    def priority(path):
        name = path.name.upper()
        preferred = name in ("AGENTS.MD", "CLAUDE.MD") or name.startswith("README")
        decision = any(part.casefold() in ("adr", "adrs", "decisions", "architecture") for part in path.parts)
        return path not in tracked, not preferred, not decision, len(path.parts), str(path)

    choices = []
    for path in sorted(docs, key=priority):
        try:
            _read_file(root, path)
        except (OSError, ValueError):
            continue
        choices.append(path)
        label = "tracked" if path in tracked else "local"
        status(f"{len(choices)}. {path} ({label})")
        if len(choices) == 50:
            break
    if not choices:
        raise ValueError("No suitable documents found. Select a text file with --file.")
    answer = prompt("Choose documents by number, separated by commas, or use --include for other paths > ")
    indices = re.split(r"[,\s]+", answer.strip())
    if any(not number.isdecimal() or not 1 <= int(number) <= len(choices) for number in indices):
        raise ValueError("Choose numbers from the document list.")
    return [str(choices[int(number) - 1]) for number in indices]


def _commits(root, args):
    if not _repository(root):
        raise ValueError("Use --history in a Git project.")
    author = args.author
    if author == "me":
        author = _git(root, "config", "--get", "user.email", allowed=(0, 1)).strip()
        if not author:
            raise ValueError("Set Git user.email or supply --author with a name or email.")
    options = ["log", "--no-merges", "-z", "--format=%H%x00%an%x00%ae%x00%B", f"--max-count={args.limit}"]
    if author:
        options.extend(["--fixed-strings", "--regexp-ignore-case", "--author=" + author])
    if args.since:
        options.append("--since=" + date.fromisoformat(args.since).isoformat() + "T00:00:00")
    output = _git(root, *options, "--", ".")
    fields = output.removesuffix("\0").split("\0") if output else []
    for index in range(0, len(fields), 4):
        sha, name, email, message = fields[index:index + 4]
        if author and author.casefold() not in (name.casefold(), email.casefold()):
            continue
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
            raise ValueError("Invalid local Git revision.")
        show = ("show", "--format=", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative")
        paths = _git(root, *show, "--name-only", "-z", sha, "--", ".")
        candidates = {Path(path) for path in paths.split("\0") if path and _safe(Path(path))}
        selected = candidates - _ignored(root, candidates)
        if not selected:
            continue
        patch = _git(root, *show, sha, "--", *map(str, sorted(selected)), limit=_MAX_SOURCE)
        text = message.strip() + "\n\n" + patch
        if _CREDENTIAL.search(text) or not name.isprintable() or not email.isprintable():
            status(f"Skipped {sha[:12]} because it may contain credentials or unsafe metadata.")
            continue
        yield dict(title=f"Git commit {sha[:12]}", text=text, origin=str(root), author=f"{name} <{email}>",
                   kind="git-commit", revision=sha)


def collect(args):
    project = args.project.expanduser().resolve() if args.project else Path.cwd()
    if not project.is_dir():
        raise ValueError("Select an existing local project directory.")
    refreshing = getattr(args, "refresh", False)
    if refreshing and args.project and args.project != project:
        raise ValueError("The project path changed. Create a new preview.")
    selections = list(args.include or [])
    pinned_files = []
    roots = {}
    for item in args.file or []:
        path = item.expanduser()
        if args.project and not path.is_absolute():
            path = project / path
        if not path.is_file() or path.is_symlink():
            raise ValueError("Select a regular file with --file.")
        resolved = path.resolve()
        if refreshing and resolved != path:
            raise ValueError("A selected file moved. Create a new preview.")
        pinned_files.append(resolved)
        if args.project:
            if not resolved.is_relative_to(project):
                raise ValueError("Choose files inside the selected project.")
            selections.append(resolved.relative_to(project))
        else:
            if not _safe(resolved):
                raise ValueError("Select non-sensitive local files outside generated directories.")
            root = resolved.parent
            if not _repository(root):
                for parent in resolved.parents:
                    if (parent / ".gitignore").is_file():
                        root = parent
            roots.setdefault(root, []).append(resolved.relative_to(root))
    args.file = pinned_files
    if args.project:
        args.project = project
    if args.project and not selections and not args.history:
        if refreshing or not sys.stdin.isatty():
            raise ValueError("Choose documents with --include or --file.")
        args.include = selections = _pick(project)
    if selections:
        roots.setdefault(project, []).extend(selections)
    rows = []
    total = 0

    def append(row):
        nonlocal total
        size = len(row["text"].encode("utf-8"))
        total += size
        if size > _MAX_SOURCE or total > _MAX_TOTAL:
            raise ValueError("Select smaller sources. The limit is 1 MB per source and 10 MB total.")
        rows.append(row)

    for root, entries in roots.items():
        paths, explicit = _files(root, entries)
        skipped = 0
        for path in sorted(paths):
            try:
                row = _read_file(root, path)
            except ValueError:
                if path in explicit:
                    raise
                skipped += 1
                continue
            append(row)
        if skipped:
            status(f"Skipped {skipped} unsuitable files. Check the local preview.")
    if args.history:
        if not 1 <= args.limit <= 50:
            raise ValueError("Use a history limit from 1 to 50.")
        for row in _commits(project, args):
            append(row)
    return rows
