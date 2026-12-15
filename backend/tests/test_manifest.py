from pathlib import Path
from typing import Any

import pytest

from repomind.config import Settings
from repomind.localgit import LocalGit, apply_delta
from repomind.manifest import build, changes, content_rule, path_rule, policy
from repomind.screening import sensitive
from repomind.sources import Budget, Entry, Failure, GitHub, branch_name, git_hash


def source(name: str = "sample", **options: object) -> LocalGit:
    return LocalGit(
        Path("/sources"), name, Budget(Settings().model_copy(update=options))
    )


@pytest.mark.parametrize("provider", ["sample", "packed"])
def test_incremental_matches_full_and_skips_reads(
    provider: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    reader = source(provider)
    cfg = Settings()
    branch, commit = reader.resolve(None)
    assert branch == "main"
    _, base = reader.resolve("base")
    assert base != commit
    old = build(reader, reader.entries(base), cfg)
    assert old.files["empty"].size == 0
    assert "src/你好 world.md" in old.files
    assert set(old.skipped) >= {
        "secret",
        "sensitive_path",
        "oversize",
        "generated",
        "binary",
        "encoding",
        "submodule",
        "symlink",
        "ignored",
        "dependency_or_build",
    }
    assert "src/old.bak" not in old.files and "ignored/x" not in old.files
    assert all(b"fixture-canary" not in data for data in old.content.values())
    current = source(provider)
    full = build(current, current.entries(commit), cfg)
    probe = source(provider)
    opened = []
    read = probe.blob

    def spy(entry: Entry) -> bytes:
        opened.append(entry.path)
        return read(entry)

    monkeypatch.setattr(probe, "blob", spy)
    result = build(
        probe, reversed(list(probe.entries(commit))), cfg, old.files.values()
    )
    assert result.checksum == full.checksum
    assert result.files == full.files
    assert result.processed == 2
    assert "src/stable.py" not in opened and "new.txt" not in opened
    assert "src/hello.py" in opened
    delta = {d.path: (d.kind, d.old_path) for d in changes(old.files, result.files)}
    assert delta["new.txt"] == ("renamed", "old.txt")
    assert delta["gone.txt"] == ("deleted", None)
    assert delta["src/hello.py"] == ("modified", None)
    assert delta["src/stable.py"] == ("unchanged", None)
    assert delta["added.txt"] == ("added", None)
    assert "gone.txt" in old.files


@pytest.mark.parametrize(
    "path",
    [
        "../secret",
        "/absolute",
        "a\\b",
        "C:/outside",
        "foo//test",
        "a/./b",
        "a/\x00",
        "a/..",
        "a/hidden\u202e",
    ],
)
def test_hostile_paths(path: str) -> None:
    with pytest.raises(Failure):
        Budget(Settings()).path(path)


def test_path_collision_and_depth() -> None:
    budget = Budget(Settings())
    budget.path("A/é")
    with pytest.raises(Failure, match="ambiguous_path"):
        budget.path("a/e\u0301")
    with pytest.raises(Failure, match="path_limit"):
        budget.path("a/" * 45 + "b")


@pytest.mark.parametrize(
    "branch",
    [
        "-c",
        "../outside",
        "refs/../a",
        "file://test",
        "x.lock",
        "a b",
        "foo//bar",
        "foo;ls",
        "@{0}",
    ],
)
def test_bad_refs(branch: str) -> None:
    with pytest.raises(Failure):
        branch_name(branch)


def test_symlink_alternates_and_missing_refs(tmp_path: Path) -> None:
    target = tmp_path / "operator"
    target.mkdir()
    (target / "HEAD").write_bytes(b"ref: refs/heads/main\n")
    (tmp_path / "bad").symlink_to(target)
    with pytest.raises(OSError):
        LocalGit(tmp_path, "bad", Budget(Settings())).resolve(None)
    with pytest.raises(Failure):
        LocalGit(tmp_path, "../operator", Budget(Settings()))
    (target / "refs").symlink_to(tmp_path)
    with pytest.raises(OSError):
        LocalGit(tmp_path, "operator", Budget(Settings())).resolve("main")
    (target / "objects/info").mkdir(parents=True)
    (target / "objects/info/alternates").write_text("/outside")
    with pytest.raises(Failure, match="unsafe_source"):
        LocalGit(tmp_path, "operator", Budget(Settings())).resolve("main")
    with pytest.raises(Failure, match="ref_missing"):
        source().resolve("absent")


def test_limits_and_invalidation() -> None:
    reader = source(max_entries=3)
    commit = reader.resolve(None)[1]
    with pytest.raises(Failure, match="entry_limit"):
        list(reader.entries(commit))
    small = source(acquisition_bytes=64)
    with pytest.raises(Failure, match="acquisition_limit"):
        list(small.entries(commit))
    with pytest.raises(Failure, match="source_limit"):
        regular = source()
        build(regular, regular.entries(commit), Settings(source_bytes=2))
    cfg = Settings(max_file_bytes=10)
    assert policy(cfg) != policy(Settings())
    assert path_rule(Entry("main.py", "100644", "a" * 40, 11), cfg) == "oversize"
    budget = Budget(Settings())
    budget.deadline = 0
    with pytest.raises(Failure, match="timeout"):
        budget.charge()


def test_secrets_and_lfs() -> None:
    import base64

    assert sensitive(b"rm_" + b"x" * 43)

    secret = b"api_key = 'synthetic-protected-text'"
    assert sensitive(secret) and sensitive(base64.b64encode(secret))
    assert sensitive(b"-----BEGIN " + b"RSA PRIVATE KEY-----")
    assert content_rule(b"version https://git-lfs.github.com/spec/v1") == "lfs"
    assert content_rule(b"\x00") == "binary"
    assert content_rule(b"\xff") == "encoding"
    assert content_rule(b"") is None


def test_git_delta_bounds() -> None:
    assert apply_delta(b"abc", b"\x03\x04\x90\x03\x01d", 4) == b"abcd"
    with pytest.raises(Failure):
        apply_delta(b"abc", b"\x03\x04\x90\x03\x01d", 3)


def test_bulk_tree_binding(monkeypatch: pytest.MonkeyPatch) -> None:
    import gzip
    import io
    import tarfile
    from unittest.mock import MagicMock

    reader = GitHub("demo/source", Budget(Settings()))
    buffer = io.BytesIO()
    wanted = {str(i): git_hash("blob", str(i).encode()) for i in range(65)}
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for name in [*wanted, "../escape"]:
            body = (name if name != "0" else "substituted").encode()
            info = tarfile.TarInfo("prefix/" + name)
            info.size = len(body)
            archive.addfile(info, io.BytesIO(body))
    fetch = MagicMock(return_value=buffer.getvalue())
    monkeypatch.setattr(reader, "download", fetch)
    reader.prefetch("1" * 40, wanted)
    fetch.assert_called_once_with(
        "codeload.github.com",
        "/demo/source/tar.gz/" + "1" * 40,
        "archive_missing",
        8 << 20,
    )
    assert len(reader.bulk) == 64 and wanted["0"] not in reader.bulk
    assert reader.blob(Entry("3", "100644", wanted["3"])) == b"3"
    reader.budget.remaining = 1024
    fetch.return_value = gzip.compress(b"x" * 2048)
    with pytest.raises(Failure, match="acquisition_limit"):
        reader.prefetch("1" * 40, wanted)


def test_github_public_and_integrity(monkeypatch: pytest.MonkeyPatch) -> None:
    reader = GitHub("demo/source", Budget(Settings()))
    blob = git_hash("blob", b"hi")
    commit = "1" * 40
    tree = "2" * 40
    info: dict[str, Any] = {
        "full_name": "demo/source",
        "private": False,
        "visibility": "public",
        "default_branch": "main",
    }
    responses = {
        "": info,
        "/branches/main": {"name": "main", "commit": {"sha": commit}},
        "/git/commits/" + commit: {"sha": commit, "tree": {"sha": tree}},
        "/git/trees/" + tree + "?recursive=1": {"truncated": True},
        "/git/trees/" + tree: {
            "truncated": False,
            "sha": tree,
            "tree": [
                {
                    "path": "file.py",
                    "sha": blob,
                    "size": 2,
                    "mode": "100644",
                    "type": "blob",
                }
            ],
        },
        "/git/blobs/" + blob: {"encoding": "base64", "content": "aGk="},
    }
    monkeypatch.setattr(reader, "get", lambda path, *args: responses[path])
    assert reader.resolve(None) == ("main", commit)
    assert build(reader, reader.entries(commit), Settings()).total == 2
    responses["/git/blobs/" + blob]["content"] = "YmFk"
    reader.budget = Budget(Settings())
    with pytest.raises(Failure, match="invalid_object"):
        build(reader, reader.entries(commit), Settings())
    info["private"] = True
    with pytest.raises(Failure, match="repository_unavailable"):
        reader.verify()


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (302, "redirect_refused"),
        (404, "repository_unavailable"),
        (429, "rate_limited"),
        (500, "provider_unavailable"),
    ],
)
def test_provider_status(
    monkeypatch: pytest.MonkeyPatch, status: int, code: str
) -> None:
    from unittest.mock import MagicMock

    conn = MagicMock()
    conn.getresponse.return_value.__enter__.return_value.status = status
    monkeypatch.setattr("repomind.sources.PublicHTTPS", lambda *args, **kwargs: conn)
    with pytest.raises(Failure, match=code):
        GitHub("demo/source", Budget(Settings())).verify()
    conn.request.assert_called_once()


def test_github_rejects_private_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "socket.getaddrinfo", lambda *args: [(0, 0, 0, "", ("127.0.0.1", 443))]
    )
    with pytest.raises(Failure, match="unsafe_destination"):
        GitHub("demo/source", Budget(Settings())).verify()


def test_moving_branch_preserves_commit_and_operator_exclusions(tmp_path: Path) -> None:
    import shutil

    shutil.copytree("/sources/sample", tmp_path / "copy")
    reader = LocalGit(tmp_path, "copy", Budget(Settings()))
    _, pinned = reader.resolve("main")
    (tmp_path / "copy/refs/heads/main").write_bytes(
        (tmp_path / "copy/refs/heads/base").read_bytes()
    )
    assert reader.resolve("main")[1] != pinned
    entries = list(reader.entries(pinned))
    result = build(reader, entries, Settings(source_excludes=["src/stable.py"]))
    assert "added.txt" in result.files and "src/stable.py" not in result.files
    assert all(p.name != "outside" for p in tmp_path.iterdir())


def test_controlled_credential_in_metadata() -> None:
    from repomind.repositories import Registration

    with pytest.raises(ValueError):
        Registration(
            source_kind="github",
            source_locator="https://github.com/demo/ghp_" + "A" * 36,
        )
