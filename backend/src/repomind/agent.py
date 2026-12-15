"""Bounded LangGraph policy. Only references and completed steps cross checkpoints."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from itertools import pairwise
from time import monotonic, time
from typing import TypedDict, cast
from uuid import UUID

from fastapi import HTTPException
from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from repomind.agent_tools import Call, perform, pinned, resolve
from repomind.ai_store import Turn
from repomind.config import Settings
from repomind.embeddings import Local
from repomind.generation import (
    REVISION,
    External,
    LocalGenerator,
    Provider,
    safe,
    validate,
)
from repomind.ingestion import LEASE, LostLease, finish, now, transaction
from repomind.models import Attempt, Job
from repomind.ranking import tokens
from repomind.search import query_vector
from repomind.security import bind, digest
from repomind.sources import Failure
from repomind.syntax import Record


class State(TypedDict):
    scope: dict[str, str]
    objective: str
    question: str
    settings: Record
    events: list[Record]
    refs: list[Record]
    links: list[Record]
    neighbors: list[Record]
    hypotheses: list[str]
    calls: int
    rounds: int
    generations: int
    deadline: float
    reason: str
    status: str
    # Volatile fields never enter the checkpoint.
    action: Call | None
    context: dict[str, str]
    draft: str
    final: Record


STOP = set(
    "the and for with which this does that are from what how when where why into about between show explain give function class code file module here repository there using should could would application work works called issue after before error happens please describe used".split()
)


def concepts(question: str) -> set[str]:
    return {t for t in tokens(question) if len(t) >= 3 and t not in STOP}


def identifiers(question: str) -> list[str]:
    explicit = re.findall(r"\x60([\w.]+)\x60|\b([a-zA-Z_]\w*)\s*\(", question)
    return [
        name
        for name in dict.fromkeys(
            [a or b for a, b in explicit]
            + re.findall(
                r"\b(?:[a-zA-Z]+\w*_\w+|[a-z]\w*[A-Z]\w*|[A-Z]{3,})\b", question
            )
        )
        if len(name) <= 128 and all(x.isidentifier() for x in name.split("."))
    ][:2]


def enough(
    question: str,
    context: dict[str, str],
    missing: bool,
    declarations: set[str] | None = None,
) -> str:
    if missing or not context:
        return "missing_evidence"
    corpus = "\n".join(context.values())
    if any(
        name not in (declarations or set())
        and not re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", corpus)
        for name in identifiers(question)
    ):
        return "missing_identifier"
    terms = concepts(question)
    matches = terms.intersection(tokens(corpus))
    if not matches or (
        not identifiers(question) and len(terms) > 2 and len(matches) < 2
    ):
        return "limited_coverage"
    return ""


def choose(s: State) -> Call | None:
    question = s["question"]
    opts = s["settings"]
    events = s["events"]
    done = [
        e["name"]
        for e in events
        if e["stage"] == "tool" and e["outcome"] not in ("started", "interrupted")
    ]
    refs = s["refs"]
    if "inspect_snapshot" not in done:
        return Call(name="inspect_snapshot")
    if "search_code" not in done:
        return Call(
            name="search_code", query=question, mode=opts["mode"], prefix=opts["prefix"]
        )
    if opts["strategy"] != "agent":
        return None
    names = identifiers(question)
    n = done.count("find_symbol")
    if n < len(names):
        return Call(name="find_symbol", query=names[n])
    terms = concepts(question)
    if (
        done.count("search_code") == 1
        and terms
        and (not refs or not names or s["objective"] == "investigate" or s["reason"])
    ):
        reform = " ".join(sorted(terms, key=lambda v: (-len(v), v))[:8])
        if reform != question or opts["mode"] != "keyword":
            return Call(
                name="search_code", query=reform, mode="keyword", prefix=opts["prefix"]
            )
    if not refs:
        return None
    top = refs[0]
    if "read_source_range" not in done:
        return Call(
            name="read_source_range",
            file=UUID(top["file_id"]),
            start=top["start_line"],
            end=top["end_line"],
        )
    if "get_dependencies" not in done:
        return Call(name="get_dependencies", node=UUID(top["node"]))
    if "get_reverse_dependencies" not in done and (
        s["objective"] == "investigate"
        or not s["neighbors"]
        or "call" in question.lower()
    ):
        return Call(name="get_reverse_dependencies", node=UUID(top["node"]))
    if s["neighbors"]:
        other = s["neighbors"][0]
        if "read_file" not in done:
            return Call(name="read_file", file=UUID(other["file"]))
        if "find_dependency_path" not in done:
            src, dst = UUID(top["node"]), UUID(other["node"])
            if other.get("incoming"):
                src, dst = dst, src
            return Call(name="find_dependency_path", node=src, target=dst)
    return None


def assessment(s: State, db: Session, turn: Turn, cfg: Settings) -> None:
    snap, _ = pinned(db, turn)
    terms = concepts(s["question"])
    identifiers_used = {k.casefold() for k in identifiers(s["question"])}
    ranked = []
    for ref in s["refs"]:
        body = resolve(db, cfg, snap, ref)
        title = ref.get("symbol") or ""
        overlap = len(terms.intersection(tokens(body + " " + ref["path"])))
        priority = title.casefold() in identifiers_used or title.casefold() in terms
        ranked.append((int(priority), overlap, ref, body))
    ranked.sort(key=lambda r: (-r[0], -r[1]))
    s["refs"] = [row[2] for row in ranked][:10]
    remaining = min(2600, cfg.search_context)
    context: dict[str, str] = {}
    accepted: list[Record] = []
    for rank, overlap, ref, body in ranked[:10]:
        if len(context) == 5:
            break
        if any(
            old["file_id"] == ref["file_id"]
            and old["start_line"] <= ref["end_line"]
            and ref["start_line"] <= old["end_line"]
            for old in accepted
        ):
            continue
        if (
            context
            and not (rank or overlap)
            and not concepts(body).intersection(concepts(next(iter(context.values()))))
        ):
            continue
        cost = len(body.encode())
        if cost > remaining:
            continue
        context[ref["id"]] = body
        accepted.append(ref)
        remaining -= cost
    s["context"] = context
    missing = any(
        e["name"] == "find_symbol" and e.get("count") == 0 for e in s["events"]
    )
    s["reason"] = enough(
        s["question"],
        context,
        missing,
        {r["symbol"] for r in accepted if r.get("symbol")},
    )
    if any(e["name"] == "find_symbol" and e.get("count", 0) > 1 for e in s["events"]):
        s["reason"] = "ambiguous_declaration"
    if s["objective"] == "investigate":
        s["hypotheses"] = list(context)[:3]


def failure_branches(
    refs: list[Record], context: dict[str, str], error: str
) -> list[Record]:
    """Rank adjacent guard and exception lines. Persist coordinates, never source.

    These are textual leads, not control-flow proofs. A name match alone cannot
    establish that a particular implementation is invoked at runtime.
    """
    candidates = []
    for ref in refs:
        key = ref["id"]
        if key not in context or not ref["path"].endswith(
            (".py", ".js", ".jsx", ".ts", ".tsx")
        ):
            continue
        lines = context[key].split("\n")
        python = ref["path"].endswith(".py")
        for offset, (guard, failure) in enumerate(pairwise(lines)):
            if python:
                if not (
                    re.fullmatch(r"\s*(?:el)?if\s+.+:\s*", guard)
                    and re.match(r"\s+raise\s+\w", failure)
                    and len(failure) - len(failure.lstrip())
                    > len(guard) - len(guard.lstrip())
                ):
                    continue
            elif not (
                re.fullmatch(r"\s*if\s*\(.+\)\s*\{?\s*", guard)
                and re.match(r"\s*throw\s+\w", failure)
            ):
                continue
            calls = set(re.findall(r"\b(\w+)\s*\(", guard))
            related = [
                item["id"]
                for item in refs
                if item["id"] in context
                and item["id"] != key
                and (item.get("symbol") or "").split(".")[-1] in calls
            ]
            candidates.append(
                dict(
                    evidence=key,
                    guard_line=ref["start_line"] + offset,
                    exception_line=ref["start_line"] + offset + 1,
                    error_match=error.casefold() in failure.casefold()
                    if error
                    else None,
                    related=related,
                )
            )
    candidates.sort(key=lambda item: item["error_match"] is not True)
    return candidates[:3]


class Execution:
    def __init__(
        self, engine: Engine, cfg: Settings, job: Job, provider: Provider | None
    ):
        self.engine = engine
        self.cfg = cfg
        self.job = job
        self.provider = provider

    @contextmanager
    def lease(self) -> Iterator[tuple[Session, Job, Turn]]:
        with transaction(self.engine, self.job.id, self.job.attempt) as (db, job, _):
            bind(db, "epoch", str(job.attempt))
            turn = db.get_one(Turn, job.id)
            if (
                turn.actor_id != job.actor_id
                or turn.snapshot_id != job.target_id
                or turn.repo_id != job.repo_id
            ):
                raise LostLease
            if (
                turn.settings["external"]
                and db.scalar(text("SELECT rm_role(:r)"), {"r": job.repo_id}) != "owner"
            ):
                raise Failure("external_denied")
            yield db, job, turn

    def initial(self) -> State:
        with self.lease() as (db, job, turn):
            snap, index = pinned(db, turn)
            if not safe(turn.question) or turn.settings["revision"] != REVISION:
                raise Failure("configuration_changed")
            state: State = dict(
                scope=dict(
                    repo=str(job.repo_id),
                    actor=str(job.actor_id),
                    snapshot=str(snap.id),
                    commit=snap.commit_oid,
                    index=str(index.id),
                ),
                question=turn.question,
                objective=turn.objective,
                settings=turn.settings,
                events=[],
                refs=[],
                neighbors=[],
                links=[],
                hypotheses=[],
                calls=0,
                rounds=0,
                generations=0,
                deadline=time() + min(self.cfg.ai_seconds, self.cfg.ingestion_seconds),
                reason="",
                status="running",
                action=None,
                context={},
                draft="",
                final={},
            )
            if turn.checkpoint:
                if turn.checkpoint["scope"] != state["scope"]:
                    raise Failure("scope_changed")
                state = cast(State, {**state, **turn.checkpoint})
                for e in state["events"]:
                    if e["outcome"] == "started":
                        e["outcome"] = "interrupted"
                state["events"].append(
                    dict(
                        stage="recovery",
                        name="resume",
                        outcome="ok",
                        attempt=job.attempt,
                    )
                )
                if state["refs"]:
                    assessment(state, db, turn, self.cfg)
            return state

    def save(self, s: State, phase: str, terminal: bool = False) -> None:
        with self.lease() as (db, job, turn):
            if time() >= s["deadline"]:
                raise Failure("agent_timeout")
            job.done = s["calls"]
            job.total = s["settings"]["tools"]
            job.state = phase
            job.due = job.lease_until = now() + timedelta(seconds=LEASE)
            turn.checkpoint = {
                k: v
                for k, v in s.items()
                if k not in ("question", "context", "draft", "action", "final")
            }
            db.flush()
            if terminal:
                for ref in s["refs"]:
                    snap, _ = pinned(db, turn)
                    resolve(db, self.cfg, snap, ref)
                if time() >= s["deadline"] or job.lease_until <= now():
                    raise Failure("agent_timeout")
                turn.result = s["final"]
                db.flush()
                attempt = db.get_one(Attempt, (job.repo_id, job.id, job.attempt))
                attempt.timings_ms = {
                    "workflow": (now() - attempt.started_at).total_seconds() * 1000
                }
                job.snapshot_id = turn.snapshot_id
                finish(db, job, "completed")

    def plan(self, s: State) -> State:
        s["rounds"] += 1
        if s["rounds"] > 12:
            s["reason"] = "iteration_limit"
            s["action"] = None
        else:
            s["action"] = choose(s)
            if s["calls"] >= min(s["settings"]["tools"], self.cfg.ai_tools):
                s["action"] = None
                if not s["context"] or s["reason"]:
                    s["reason"] = "tool_limit"
        if s["action"] is None and not s["context"]:
            s["reason"] = s["reason"] or "missing_evidence"
        return s

    def gather(self, s: State) -> State:
        action = s["action"]
        assert action
        stamp = digest(action.model_dump_json())
        if any(e.get("key") == stamp and e["outcome"] == "ok" for e in s["events"]):
            raise Failure("repeated_tool")
        s["calls"] += 1
        event: Record = dict(
            stage="tool",
            name=action.name,
            key=stamp,
            outcome="started",
            attempt=self.job.attempt,
        )
        if action.name == "search_code":
            event["mode"] = action.mode
        s["events"].append(event)
        self.save(s, "gathering")
        start = monotonic()
        vector = None
        cfg = self.cfg
        try:
            if action.name == "search_code" and action.mode != "keyword":
                with self.lease() as (db, _, turn):
                    _, index = pinned(db, turn)
                vector = query_vector(index, Local(cfg.embed_timeout), action.query)
            with self.lease() as (db, _, turn):
                output = perform(db, cfg, turn, action, vector)
            event["outcome"] = "ok"
            refs = output.get("refs", [])
            event["count"] = (
                len(refs) if "refs" in output else len(output.get("edges", []))
            )
            if action.name == "inspect_snapshot":
                event["documents"] = output["documents"]
            if "edges" in output:
                for edge in output["edges"]:
                    if edge not in s["links"]:
                        s["links"].append(edge)
                s["neighbors"].extend(output["neighbors"])
                event["truncated"] = output["truncated"]
                event["path"] = output["path"]
            seen = {(r["file_id"], r["start_line"], r["end_line"]) for r in s["refs"]}
            for ref in refs:
                key = ref["file_id"], ref["start_line"], ref["end_line"]
                if key in seen or not ref["path"].startswith(s["settings"]["prefix"]):
                    continue
                seen.add(key)
                ref["id"] = "E" + str(s["settings"]["next_id"])
                s["settings"]["next_id"] += 1
                s["refs"].append(ref)
        except (HTTPException, ValidationError, Failure) as err:
            event["outcome"] = err.code if isinstance(err, Failure) else "tool_rejected"
        event["ms"] = round((monotonic() - start) * 1000, 2)
        self.save(s, "assessing")
        return s

    def assess(self, s: State) -> State:
        with self.lease() as (db, _, turn):
            assessment(s, db, turn, self.cfg)
        self.save(s, "assessing")
        return s

    def generate(self, s: State) -> State:
        if s["generations"] >= 2:
            raise Failure("generation_limit")
        s["generations"] += 1
        event: Record = dict(
            stage="model", name="generate", outcome="started", attempt=self.job.attempt
        )
        s["events"].append(event)
        self.save(s, "generating")

        def check() -> None:
            if time() >= s["deadline"]:
                raise Failure("agent_timeout")
            with self.lease():
                pass

        check()
        external = s["settings"]["external"]
        provider: Provider = self.provider or (
            External(self.cfg, self.job.repo_id, external)
            if external
            else LocalGenerator()
        )
        start = monotonic()
        try:
            result = provider.generate(
                s["question"],
                s["context"],
                s["objective"] == "investigate",
                min(self.cfg.ai_timeout, max(1, s["deadline"] - time())),
                check,
            )
            event.update(result.usage)
            event["outcome"] = "received"
            s["draft"] = result.text
        except Failure as err:
            event["outcome"] = err.code
            event["ms"] = round((monotonic() - start) * 1000, 2)
            self.save(s, "generating")
            raise Failure(err.code, err.transient and s["generations"] < 2) from err
        event["ms"] = round((monotonic() - start) * 1000, 2)
        return s

    def publish(self, s: State) -> State:
        output: Record = {}
        issue = s["objective"] == "investigate"
        if not s["reason"] and s["settings"]["strategy"] != "retrieval":
            try:
                output = validate(s["draft"], s["context"], issue)
                s["events"][-1]["outcome"] = "validated"
            except Failure as err:
                s["reason"] = err.code
                s["events"][-1]["outcome"] = err.code
        if s["reason"]:
            s["status"] = "abstained"
        elif not output:
            s["status"] = "retrieved"
        else:
            s["status"] = "investigated" if issue else "answered"
        error_length = s["settings"].get("error_length", 0)
        error = s["question"][-error_length:] if error_length else ""
        s["final"] = dict(
            status=s["status"],
            reason=s["reason"],
            answer=output,
            context=list(s["context"]),
            candidates=s["hypotheses"] if issue else [],
            branches=failure_branches(s["refs"], s["context"], error) if issue else [],
            uncertainty="Static source only. Generated interpretations and suggested changes require verification. No code was executed.",
        )
        self.save(s, "finalizing", True)
        return s


def branch(s: State) -> str:
    if s["action"]:
        return "gather"
    if s["reason"] or s["settings"]["strategy"] == "retrieval":
        return "publish"
    return "generate"


def execute_agent(
    engine: Engine, cfg: Settings, job: Job, provider: Provider | None = None
) -> None:
    runner = Execution(engine, cfg, job, provider)
    graph = StateGraph(State)
    graph.add_node("plan", RunnableLambda(runner.plan))
    graph.add_node("gather", RunnableLambda(runner.gather))
    graph.add_node("assess", RunnableLambda(runner.assess))
    graph.add_node("generate", RunnableLambda(runner.generate))
    graph.add_node("publish", RunnableLambda(runner.publish))
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", branch, ["gather", "generate", "publish"])
    graph.add_edge("gather", "assess")
    graph.add_edge("assess", "plan")
    graph.add_edge("generate", "publish")
    graph.add_edge("publish", END)
    with tracing_context(enabled=False):
        graph.compile().invoke(runner.initial(), {"recursion_limit": 45})
