"""Read-only public issue and pull request imports."""

import json
import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from repomind import intelligence
from repomind.browsing import Pinned, Repo, scope
from repomind.generation import safe
from repomind.manifest import content_rule, path_rule
from repomind.patches import MAX_FILES, apply_patch
from repomind.review import files, read
from repomind.security import DB, Actor, config, current
from repomind.sources import HOST, Budget, Entry, Failure, GitHub, git_hash, oid
from repomind.syntax import Record

router = APIRouter(prefix=intelligence.router.prefix)


class Import(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal["pull", "issues"]
    url: str = Field(max_length=256)


def number(locator: str, data: Import) -> int:
    prefix = f"https://github.com/{locator}/{data.kind}/"
    match = re.fullmatch(
        r"(?:" + re.escape(prefix) + r")?([1-9][0-9]{0,8})/?", data.url, re.I
    )
    if not match:
        raise Failure("invalid_url")
    return int(match[1])


def clean(value: object) -> str:
    if not isinstance(value, str) or not safe(value):
        raise Failure("unsafe")
    return value


def commits(row: Record) -> tuple[str, str]:
    base, head = row["base"]["sha"], row["head"]["sha"]
    if not all(re.fullmatch("[0-9a-f]{40}", v) for v in (base, head)):
        raise Failure("invalid_commit")
    return base, head


def fetch(gh: GitHub, data: Import, commit: str) -> Record:
    n = number(gh.root.removeprefix("/repos/"), data)
    gh.verify()
    path = f"/{'pulls' if data.kind == 'pull' else 'issues'}/{n}"
    row = gh.get(path, "missing")
    if (
        row["number"] != n
        or "pull_request" in row
        or row["state"] not in ("open", "closed")
    ):
        raise Failure("wrong_item")
    result: Record = dict(
        number=n,
        title=clean(row["title"])[:200],
        state=row["state"],
        snapshot_commit=commit,
    )
    if data.kind == "issues":
        body = row["body"] or ""
        if not isinstance(body, str):
            raise Failure("invalid_issue")
        text = clean(
            result["title"] + "\n" + re.sub(r"https?://\S+", "[link]", body, flags=re.I)
        )
        return result | dict(description=text[:900], truncated=len(text) > 900)
    base, head = commits(row)
    count = row["changed_files"]
    if type(count) is not int or count < 0:
        raise Failure("invalid_count")
    result.update(base=base, head=head, count=count, files=[], patch=None)
    if count > 100:
        return result | dict(reason="Over 100 files. Narrow the change.")
    files: list[Record] = []
    for page in range(1, (count + 49) // 50 + 1):
        group = json.loads(
            gh.download(
                HOST,
                gh.root + path + f"/files?per_page=50&page={page}",
                "missing",
                2 << 20,
            )
        )
        if not isinstance(group, list) or len(group) != min(50, count - len(files)):
            raise Failure("incomplete")
        files.extend(group)
    paths = Budget(gh.budget.settings)
    chunks = []
    for item in files:
        name = clean(item["filename"])
        status = item["status"]
        old = clean(item.get("previous_filename", name))
        if status not in (
            "added",
            "removed",
            "modified",
            "renamed",
            "changed",
            "copied",
        ):
            raise Failure("invalid_status")
        for p in {name, old}:
            paths.path(p)
            if path_rule(Entry(p, "100644", ""), paths.settings):
                raise Failure("unsafe_path")
        hunk = item.get("patch")
        available = (
            isinstance(hunk, str)
            and hunk.startswith("@@ ")
            and not content_rule(hunk.encode())
        )
        result["files"].append(
            dict(
                path=name,
                status=status,
                available=available,
                blob=oid(item["sha"]) if status != "removed" else None,
            )
        )
        if isinstance(hunk, str) and available and status != "copied":
            left = "/dev/null" if status == "added" else "a/" + old
            right = "/dev/null" if status == "removed" else "b/" + name
            chunks.append(f"--- {left}\n+++ {right}\n{hunk.rstrip(chr(10))}\n")
    if commits(gh.get(path, "missing")) != (base, head):
        raise Failure("changed")
    try:
        merge = gh.get(f"/compare/{base}...{head}?per_page=1", "commit_missing")[
            "merge_base_commit"
        ]["sha"]
    except Failure as exc:
        if exc.code == "commit_missing":
            return result | dict(reason="Comparison commits inaccessible.")
        raise
    if not re.fullmatch("[0-9a-f]{40}", merge):
        raise Failure("invalid_commit")
    result["merge_base"] = merge
    patch = "".join(chunks)
    if (
        not count
        or len(chunks) != count
        or count > MAX_FILES
        or len(patch.encode()) > 49152
        or content_rule(patch.encode())
    ):
        result["reason"] = (
            "Incomplete, unsupported or oversized diff. Compare analyzed snapshots instead."
        )
    elif merge != commit:
        result["reason"] = (
            "Select the analyzed merge-base snapshot before importing this diff."
        )
    else:
        result["patch"] = patch
    return result


@router.post("/github")
def load(
    request: Request, db: DB, repo: Repo, record: Pinned, actor: Actor, data: Import
) -> Record:
    if repo.source_kind != "github":
        raise HTTPException(422)
    cfg = config(request)
    repo_id = repo.id
    db.commit()
    if (
        int(
            request.app.state.broker.eval(
                "local n=redis.call('INCR',KEYS[1]); if n==1 then redis.call('EXPIRE',KEYS[1],60) end; return n",
                1,
                "rm:github:" + str(actor.user.id),
            )
        )
        > 10
    ):
        raise HTTPException(429)
    try:
        result = fetch(
            GitHub(repo.source_locator, Budget(cfg)), data, record.commit_oid
        )
        if len(intelligence.encoder.dump_json(result)) > cfg.response_bytes:
            raise HTTPException(413)
    except Failure as exc:
        raise HTTPException(
            429 if exc.code == "rate_limited" else 503 if exc.transient else 422
        ) from exc
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as exc:
        raise HTTPException(422) from exc
    scope(repo_id, request, db, current(request, db))
    if result.get("patch"):
        prior = files(db, record)
        try:
            applied = apply_patch(
                cfg, result["patch"], set(prior), lambda path: read(db, prior[path])
            )
            for item in result["files"]:
                body = applied[item["path"]]
                if (
                    git_hash("blob", body.encode()) if body is not None else None
                ) != item["blob"]:
                    raise Failure("blob_mismatch")
        except (Failure, KeyError):
            result.update(
                patch=None,
                reason="Cannot verify this patch against screened source and GitHub blob IDs.",
            )
    return result
