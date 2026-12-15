"""Collect read-only, attributed GitHub.com evidence for local source previews."""
import json
import re
from datetime import date
from pathlib import PurePosixPath
from urllib.parse import quote

import httpx

from . import github
from .local_sources import _safe

REPO = re.compile(r"(?:https://github\.com/)?([\w-]+/[\w.-]+)/?", re.ASCII | re.I)
SHA = re.compile(r"[0-9a-f]{40}")
MAX_BYTES = 1_000_000
MAX_PAGES = 10
MEDIA = {
    "json": "application/vnd.github+json",
    "diff": "application/vnd.github.diff",
    "raw": "application/vnd.github.raw+json",
}


def _repo(value):
    match = REPO.fullmatch(value)
    if not match or match[1].split("/")[-1] in (".", ".."):
        raise ValueError("Use OWNER/REPO or an HTTPS GitHub.com repository URL.")
    return match[1]


def _link(value, kind):
    match = github.LINK.fullmatch(re.split(r"[?#]", value)[0])
    pattern = r"[1-9][0-9]*" if kind == "pull" else r"[a-fA-F0-9]{7,40}"
    if not match or match[3].lower() != kind or not re.fullmatch(pattern, match[4]):
        raise ValueError(f"Supply a GitHub.com {kind} URL.")
    return _repo(f"{match[1]}/{match[2]}"), match[4]


def _sha(value):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError("GitHub returned an invalid revision.")
    return value


def _login(item):
    return (item.get("user") or item.get("author") or {}).get("login") or "unknown"


def _request(client, path, *, params=None, media="json"):
    # Only locally constructed endpoints reach this client. Never follow a
    # download URL, redirect or pagination URL supplied by a remote response.
    headers = {"Accept": MEDIA[media]}
    maximum = 8 * MAX_BYTES if media == "json" else MAX_BYTES
    with client.stream("GET", path, params=params, headers=headers) as response:
        if response.status_code != 200:
            raise RuntimeError(f"GitHub returned {response.status_code}. Check repository access, ref and rate limits.")
        payload = bytearray()
        for chunk in response.iter_bytes():
            if len(payload) + len(chunk) > maximum:
                raise ValueError("GitHub returned too much data. Select a smaller change or file.")
            payload.extend(chunk)
        data = json.loads(payload) if media == "json" else payload.decode("utf-8")
        return data, "next" in response.links


def _get(client, path, **kwargs):
    return _request(client, path, **kwargs)[0]


def _rows(client, path, *, params=None, limit=None):
    query = dict(params or {}, per_page=min(100, limit or 100))
    count = 0
    for page in range(1, MAX_PAGES + 1):
        data, more = _request(client, path, params={**query, "page": page})
        if path == "/search/issues":
            if data.get("incomplete_results"):
                raise RuntimeError("GitHub search was incomplete. Narrow the search and retry.")
            data = data["items"]
        if not isinstance(data, list):
            raise ValueError("Unexpected GitHub list response.")
        for row in data:
            yield row
            count += 1
            if count == limit:
                return
        if not more:
            return
    raise ValueError("GitHub returned too many pages. Narrow the selection.")


def _source(kind, title, origin, author, revision, visibility, body):
    text = f"{origin}\nRevision {revision} · {visibility} · Author {author}\n\n{body}"
    if len(text.encode()) > MAX_BYTES or "\0" in text:
        raise ValueError("Select a smaller GitHub source with at most 1 MB of UTF-8 text.")
    return dict(kind=kind, title=title, origin=origin, author=author,
                revision=revision, visibility=visibility, text=text)


def _patch(client, path):
    diff = _get(client, path, media="diff")
    if not diff.startswith("diff --git "):
        raise ValueError("GitHub returned no usable patch for this change.")
    return diff


def _pull(client, repo, number, author, visibility, discover):
    path = f"/repos/{repo}/pulls/{number}"
    url = f"https://github.com/{repo}/pull/{number}"
    pr = _get(client, path)
    head = _sha(pr["head"]["sha"])
    base = _sha(pr["base"]["sha"])
    title = f"{repo} PR #{number}"
    if discover:
        title += f" · {pr['title']}"
    parts = [f"{pr['title']} · opened by @{_login(pr)} · base {base} · head {head}"]
    if not discover:
        parts.append(f"Description by @{_login(pr)}\n{pr.get('body') or ''}")
        if pr.get("commits", 0) > 250:
            raise ValueError("GitHub limits PR history to 250 commits. Select individual commit links.")
        for commit in _rows(client, path + "/commits"):
            sha = _sha(commit["sha"])
            parts.append(f"Commit by @{_login(commit)} https://github.com/{repo}/commit/{sha}\n{commit['commit']['message']}")
        feeds = [
            (path + "/reviews", "Review", "pullrequestreview-"),
            (path + "/comments", "Inline comment", "discussion_r"),
            (f"/repos/{repo}/issues/{number}/comments", "Discussion", "issuecomment-"),
        ]
        for endpoint, label, anchor in feeds:
            for row in _rows(client, endpoint):
                login = _login(row)
                if author and login.casefold() != author.casefold():
                    continue
                entry = f"{label} by @{login} {url}#{anchor}{int(row['id'])}"
                if row.get("state"):
                    entry += " · " + row["state"]
                if row.get("commit_id"):
                    entry += " · revision " + _sha(row["commit_id"])
                timestamp = row.get("submitted_at") or row.get("created_at")
                if timestamp:
                    entry += " · " + timestamp
                if row.get("path"):
                    entry += f" · {row['path']} line {row.get('line') or row.get('original_line') or '?'}"
                if row.get("in_reply_to_id"):
                    entry += f" · reply to {row['in_reply_to_id']}"
                parts.append("\n".join(filter(None, [entry, row.get("diff_hunk"), row.get("body")])))
        patch = _patch(client, path)
        latest = _get(client, path)
        if ((latest["head"]["sha"], latest["base"]["sha"]) != (head, base)
                or latest.get("updated_at") != pr.get("updated_at")):
            raise RuntimeError("The pull request changed during collection. Preview it again.")
        if pr.get("changed_files", 0) > patch.count("\ndiff --git ") + 1:
            raise ValueError("GitHub returned an incomplete pull request patch.")
        parts.append("Patch (code context)\n" + patch)
    return _source("pr", title, url, _login(pr), head, visibility, "\n\n".join(parts))


def _commit(client, repo, ref, visibility, discover, paths=(), item=None):
    if item is None:
        item = _get(client, f"/repos/{repo}/commits/{ref}")
    sha = _sha(item["sha"])
    if not sha.startswith(ref.lower()):
        raise ValueError("GitHub resolved the commit link to a different revision.")
    origin = f"https://github.com/{repo}/commit/{sha}"
    body = item["commit"]["message"]
    if not discover:
        diff = _patch(client, f"/repos/{repo}/commits/{sha}")
        if paths:
            sections = re.split(r"(?m)(?=^diff --git )", diff)
            selected = []
            for section in sections:
                header = re.match(r"diff --git a/(.+) b/([^\n]+)\n", section)
                if header and all(any(name.startswith(path + "/") for path in paths)
                                  and _safe(PurePosixPath(name)) for name in header.groups()):
                    selected.append(section)
            diff = "".join(selected)
            if not diff:
                raise ValueError("No matching patch for the selected directory. Choose an explicit file.")
        body += "\n\nPatch (code context)\n" + diff
    title = f"{repo} commit {sha[:12]}"
    if discover:
        title += " · " + body.partition("\n")[0]
    return _source("commit", title, origin, _login(item), sha, visibility, body)


def _tree_entry(client, repo, tree, path, trees):
    for segment in path.split("/"):
        if tree not in trees:
            directory = _get(client, f"/repos/{repo}/git/trees/{tree}")
            if directory.get("truncated"):
                raise ValueError("GitHub returned an incomplete repository tree.")
            trees[tree] = {entry["path"]: entry for entry in directory["tree"]}
        entry = trees[tree].get(segment)
        if not entry or entry.get("mode") in ("120000", "160000"):
            raise ValueError("Select an existing repository path without symlinks or submodules.")
        tree = _sha(entry["sha"])
    return entry


def _repository(client, repo, metadata, args, author, discover):
    ref = args.ref or metadata["default_branch"]
    if not ref or re.search(r'[\s"\\?#]', ref) or any(part in ("", ".", "..") for part in ref.split("/")):
        raise ValueError("Supply a valid branch, tag or revision.")
    visibility = metadata["visibility"]
    root = f"/repos/{repo}"
    pinned = next(_rows(client, root + "/commits", params={"sha": ref}, limit=1), None)
    if not pinned:
        raise ValueError("No GitHub commits found for that ref.")
    revision = _sha(pinned["sha"])
    trees = {}
    directories = []
    for original in dict.fromkeys(args.path or []):
        path = original.rstrip("/")
        if any(part in ("", ".", "..") for part in path.split("/")) or not _safe(PurePosixPath(path)):
            raise ValueError("Select a repository-relative path outside private or generated files.")
        entry = _tree_entry(client, repo, _sha(pinned["commit"]["tree"]["sha"]), path, trees)
        if entry["type"] == "tree":
            directories.append(path)
            continue
        if entry["type"] != "blob" or entry["size"] > MAX_BYTES:
            raise ValueError("Select a regular repository file under 1 MB.")
        body = f"File · {entry['size']} bytes" if discover else _get(client, f"{root}/git/blobs/{entry['sha']}", media="raw")
        origin = f"https://github.com/{repo}/blob/{quote(ref, safe='')}/{quote(path)}"
        yield _source("file", path, origin, "project", revision, visibility, body)

    if args.path and not directories:
        return
    query = {"sha": revision}
    if author:
        query["author"] = author
    if args.since:
        query["since"] = args.since + "T00:00:00Z"
    candidates = {}
    commits = {}
    for directory in directories or [None]:
        params = {**query, "path": directory} if directory else query
        for row in _rows(client, root + "/commits", params=params, limit=args.limit):
            candidates["commit", _sha(row["sha"])] = row["commit"]["author"]["date"]
            commits[row["sha"]] = row
    if not directories and not SHA.fullmatch(ref):
        terms = [f"repo:{repo}", "is:pr", f'base:"{ref}"']
        if args.since:
            terms.append(f"updated:>={args.since}")
        # A mention or assignment alone is not authored evidence.
        queries = [terms]
        if author:
            queries = [terms + [f"{role}:{author}"] for role in ("author", "reviewed-by", "commenter")]
        for query_terms in queries:
            params = {"q": " ".join(query_terms), "sort": "updated", "order": "desc"}
            for row in _rows(client, "/search/issues", params=params, limit=args.limit):
                candidates["pr", str(int(row["number"]))] = row["updated_at"]
    for kind, key in sorted(candidates, key=candidates.get, reverse=True)[:args.limit]:
        if kind == "pr":
            yield _pull(client, repo, key, author, visibility, discover)
        else:
            yield _commit(client, repo, key, visibility, discover, directories, commits[key])


def collect(args):
    """Return source records without sending material to Melitra or writing files."""
    changes = [(_link(url, "pull"), "pr") for url in args.pr or []]
    changes.extend((_link(url, "commit"), "commit") for url in args.commit or [])
    repo = _repo(args.repo) if args.repo else None
    if not changes and not repo:
        return []
    if not 1 <= args.limit <= 50:
        raise ValueError("Choose a GitHub history limit from 1 to 50.")
    if args.since and date.fromisoformat(args.since).isoformat() != args.since:
        raise ValueError("Use YYYY-MM-DD for --since.")
    author = args.author
    if author and not re.fullmatch(r"[a-zA-Z0-9-]{1,39}", author):
        raise ValueError("Use a GitHub login or me for --author.")
    discover = getattr(args, "discover_only", False)
    token = github.credentials()
    if author == "me" and not token:
        raise ValueError("Sign in with gh or set GH_TOKEN to use --author me.")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    sources = {}
    size = 0

    def add(source):
        nonlocal size
        if source["origin"] in sources:
            return
        size += len(source["text"].encode())
        if size > 10_000_000:
            raise ValueError("Select fewer GitHub sources to fit the 10 MB snapshot limit.")
        sources[source["origin"]] = source

    metadata = {}
    try:
        with httpx.Client(base_url="https://api.github.com", headers=headers, timeout=30,
                          follow_redirects=False) as client:
            if author == "me":
                author = _get(client, "/user")["login"]
            for name in dict.fromkeys([pair[0] for pair, _ in changes] + ([repo] if repo else [])):
                metadata[name] = _get(client, f"/repos/{name}")
            for (name, key), kind in dict.fromkeys(changes):
                visibility = metadata[name]["visibility"]
                if kind == "pr":
                    add(_pull(client, name, key, author, visibility, discover))
                else:
                    add(_commit(client, name, key, visibility, discover))
            if repo:
                for source in _repository(client, repo, metadata[repo], args, author, discover):
                    add(source)
    except httpx.HTTPError:
        raise RuntimeError("GitHub request failed. Check connectivity and repository access.") from None
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError):
        raise ValueError("GitHub returned unexpected source metadata.") from None
    return list(sources.values())
