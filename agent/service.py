"""One session-aware turn. The model selects a tool, the host checks all evidence."""

import json
import re
from dataclasses import asdict, replace
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import httpx
from pydantic import BaseModel, Field

from agent.answer import answer, collect
from agent.documents import Citation, fact_citations, graph_evidence, highlights
from agent.execution import Program, execute
from agent.query import Clarify, Query, parse
from agent.tools import Tools
from census import Fact, Key, resolve


class Turn(BaseModel):
    session: UUID
    question: str = Field(min_length=1, max_length=500)
    state: Literal["karnataka", "mp", "odisha"] | None = None


class Claim(BaseModel):
    text: str
    sources: list[Citation] = Field(min_length=1)


class Row(BaseModel):
    label: str
    value: float
    result: str
    sources: list[int] = Field(min_length=1)


class Reply(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex)
    kind: str = "lookup"
    title: str = ""
    unit: str = ""
    claims: list[Claim] = Field(default_factory=list)
    rows: list[Row] = Field(default_factory=list)
    events: list[dict] = Field(default_factory=list)
    scope: Query | None = None


def normalize(question, action, prior):
    text = question.lower()
    text = re.sub(
        r"\b(build|create|draw|plot|chart|graph|bar|line|make|generate|table|tabular|format|render|visualize|summarizing|as a|turn|into|using|please|display|these|those|this|that|it|same|again|instead|results?|from this report|findings)\b",
        " ",
        text,
    )
    text = re.sub(r"\bcomparing\b", "compare", text)
    if action == "audit":
        text = re.sub(
            r"\b(anything|looks?|inconsistent|inconsistencies|inconsistency|check|graph|statement|values|with|audit|numbers|across|tables|conflicts?|any|there|discrepancies|for|are|disagree|agree|between|do|different)\b",
            " ",
            text,
        )
        if not re.search("population|literacy|density|sex ratio|workers", text):
            text += " population"
    if action == "summarize":
        text = re.sub(
            r"\b(summari[sz]e|summary|executive|key|highlights?|profile|section|overview|document|give|brief|main|tell|about|report|district|data)\b",
            " ",
            text,
        )
        text = re.sub(
            r"\b(literacy|rate|workers|population|sex ratio|growth|density|scheduled caste|scheduled tribe|households|work participation|literates)\b",
            " ",
            text,
        )
        text += " population"
    if (
        action == "table"
        and "breakdown" in text
        and not re.search("literacy|workers|population|growth|ratio", text)
    ):
        text += " population"
    if (
        action in ("chart", "table")
        and prior
        and not re.sub(
            r"\b(a|an|the|of|in|as|me|show|for|to|report|and|now)\b|[?.!, ]", "", text
        )
    ):
        return ""
    return " ".join(text.split())


def choose(req, model, history, r):
    q = req.question.lower()
    forced = None
    for kind, pattern in [
        (
            "audit",
            r"\b(audit|inconsisten\w*|conflicts?|discrepanc\w*|disagree|agree)\b",
        ),
        ("chart", r"\b(chart|graph|plot|visuali[sz]e)\b"),
        ("table", r"\b(table|tabular)\b"),
        (
            "summarize",
            r"\b(summari[sz]e|summary|overview|highlights|profile|key findings)\b",
        ),
    ]:
        if re.search(pattern, q):
            forced = kind
            break
    decision = "lookup"
    if model:
        try:
            decision = model.route(req.question, history).tool
            r.events.append(
                dict(
                    call="Qwen3 · choose tool",
                    input=req.question,
                    history=history,
                    returned=decision,
                )
            )
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
            r.events.append(
                dict(call="Qwen3", error=type(exc).__name__, fallback="local rules")
            )
    else:
        r.events.append(dict(call="Local rules", reason="No model URL configured"))
    # An explicit user request takes priority over the small model's classification.
    if forced and forced != decision:
        r.events.append(dict(call="Output format check", requested=forced))
    if (
        not forced
        and decision in ("summarize", "audit")
        and not re.search(
            r"\b(report|overview|findings|issues|explain|mismatch|document)\b", q
        )
    ):
        return "lookup"
    if (
        not forced
        and decision in ("chart", "table")
        and not re.search("visual|format|diagram|breakdown|side by side", q)
    ):
        return "lookup"
    return forced or decision


def summarize(req, q, tools, r):
    if len(q.locations) != 1 or q.locations[0][1] == "*":
        raise Clarify("Choose one state report or name one district to summarize.")
    doc, code = q.locations[0]
    topic = next(
        (
            x
            for x in (
                "scheduled caste",
                "scheduled tribe",
                "literacy",
                "workers",
                "growth",
                "density",
                "sex ratio",
                "households",
                "population",
            )
            if x in req.question.lower()
        ),
        None,
    )
    meta = tools.read(f"tenants/{doc}/ontology.json")
    name = meta["places"][code]
    if q.years != [2011] or q.areas != ["total"] or q.sexes != ["persons"]:
        raise Clarify(
            "For a filtered comparison, ask for a specific measure instead of a report summary."
        )
    r.title = f"{name} · " + (topic or "Report highlights").capitalize()
    if len(code) == 2:
        r.claims = [Claim(text=c.snippet, sources=[c]) for c in highlights(doc, topic)]
        if r.claims:
            return
    measures = {
        "literacy": ["literacy rate", "literates"],
        "workers": ["workers", "work participation rate"],
        "population": ["population", "decadal growth", "density"],
        "growth": ["decadal growth"],
        "scheduled caste": ["scheduled caste population"],
        "scheduled tribe": ["scheduled tribe population"],
    }
    if topic == "households":
        raise Clarify("I couldn't find a supported household summary here.")
    for metric in measures.get(
        topic,
        [topic]
        if topic
        else ["population", "decadal growth", "literacy rate", "sex ratio"],
    ):
        scope = replace(q, metric=metric, order="", operation="", combine=False)
        item = answer(scope, tools)
        if not item.get("table"):
            raise Clarify("The profile contains inconsistent evidence.")
        row = item["table"][0]
        r.claims.append(
            Claim(
                text=f"{item['summary']} · {row['result']}",
                sources=fact_citations(Fact.model_validate(item["records"][0])),
            )
        )


def audit(q, tools, r):
    rows = collect(q, tools)
    for _, fact in rows:
        if extra := graph_evidence(fact):
            fact.evidence.append(extra)
            fact.issue = (
                fact.issue
                or resolve(Key.model_validate(fact.model_dump()), fact.evidence).issue
            )
            tools.trace.append(
                f"Read Odisha graph · page {extra.pdf_page} · {extra.raw}"
            )
    repeated = [(name, f) for name, f in rows if len(f.evidence) > 1]
    r.title = f"{q.metric.capitalize()} · evidence check"
    if not repeated and not any(f.issue for _, f in rows):
        raise Clarify("This scope has no repeated indexed observation to compare.")
    for name, f in rows:
        if f.issue or len(f.evidence) > 1:
            status = (
                "Conflict. Review the source values."
                if f.issue
                else "The indexed values agree."
            )
            if not f.issue and len(set(e.raw for e in f.evidence)) > 1:
                status = "The number formats differ. They give the same value."
            r.claims.append(
                Claim(
                    text=f"{name} · {f.year}, {f.sex}, {f.residence} · {status} "
                    + " / ".join(e.raw for e in f.evidence),
                    sources=fact_citations(f),
                )
            )
    if any(f.issue for _, f in rows):
        r.kind = "conflict"
        r.title += " · conflicting values"


def present(q, tools, r):
    item = answer(q, tools)
    r.title = item["summary"]
    if item["kind"] == "CONFLICT":
        r.kind = "conflict"
    r.unit = item.get("unit", "")
    for fact in map(Fact.model_validate, item["records"]):
        meta = tools.read(f"tenants/{fact.state}/ontology.json")
        name = meta["places"][fact.code]
        r.claims.append(
            Claim(
                text=f"{name} · {fact.metric} · {fact.year} · {fact.sex} · {fact.residence}",
                sources=fact_citations(fact),
            )
        )
    for row in item.get("table", []):
        label = " · ".join(str(row[k]) for k in ("place", "year", "sex", "residence"))
        r.rows.append(
            Row(
                label=label,
                value=row["value"],
                result=row["result"],
                sources=[i + 1 for i in row["refs"]],
            )
        )


def generate(r, model):
    pairs = [(x.label, x.value) for x in r.rows]
    mode = "descending" if r.kind == "chart" and not r.scope.order else "keep"
    if r.kind == "lookup":
        mode = "difference"
    error = ""
    for attempt in range(2 if model else 0):
        try:
            code = model.program(mode, error)
            program = Program(code="print(len(rows))\n" + code, rows=pairs)
            out = execute(program, mode)
            error = code + " → " + out.stderr if out.stderr else ""
            r.events.append(
                dict(
                    call="Qwen3 → run_python",
                    attempt=attempt + 1,
                    code=program.code,
                    input=pairs[:3],
                    stdout=out.stdout,
                    stderr=out.stderr,
                    returned=out.scalar if out.scalar is not None else out.pairs[:3],
                )
            )
            if not error:
                if mode == "difference":
                    return
                by_label = {x.label: x for x in r.rows}
                r.rows = [
                    by_label[k].model_copy(update={"value": v}) for k, v in out.pairs
                ]
                return
        except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError) as exc:
            error = type(exc).__name__
            r.events.append(dict(call="run_python", error=error))
            if isinstance(exc, httpx.HTTPError):
                break
    r.events.append(
        dict(
            call="Fallback",
            reason=error or "Model unavailable",
            returned="original verified rows",
        )
    )


def run(req, root, model=None):
    session = Path(root) / str(req.session)
    session.mkdir(exist_ok=True, parents=True)
    r = Reply()
    folder = session / r.id
    folder.mkdir()
    log = session / "history.jsonl"
    history = []
    prior = None
    if log.exists():
        for ln in log.read_text().splitlines()[-8:]:
            turn = json.loads(ln)
            if turn["state"] != req.state:
                history = []
                prior = None
                continue
            history.extend(
                [
                    {"role": "user", "content": turn["question"][:150]},
                    {"role": "assistant", "content": turn["answer"][:160]},
                ]
            )
            if turn["scope"]:
                prior = Reply.model_validate({"scope": turn["scope"]}).scope
    tools = Tools(folder)
    tools.selected = req.state
    try:
        action = choose(req, model, history[-4:], r)
        r.kind = action
        text = normalize(req.question, action, prior)
        if not text and not prior:
            raise Clarify("Name a state or district and a measure first.")
        if (
            action == "audit"
            and prior is None
            and not req.state
            and text.strip(" ?.") == "population"
        ):
            text += " all states"
        if (
            prior
            and prior.order
            and re.search(r"\b(these|those) districts\b", req.question, re.I)
        ):
            old = answer(prior, tools)
            chosen = [old["records"][row["refs"][0]] for row in old.get("table", [])]
            if chosen:
                prior = replace(
                    prior,
                    locations=[(f["state"], f["code"]) for f in chosen],
                    order="",
                    limit=0,
                    operation="",
                )
        q = parse(text, tools, req.state, prior) if text else prior
        r.scope = q
        if action == "summarize":
            summarize(req, q, tools, r)
        elif action == "audit":
            audit(q, tools, r)
        else:
            present(q, tools, r)
        r.events.append(
            dict(
                call=action,
                input=asdict(q),
                files=tools.trace,
                returned=r.title,
                rows=len(r.rows),
                evidence=len(r.claims),
            )
        )
        if r.kind == "lookup" and "Absolute difference" in r.title and model:
            generate(r, model)
        if r.kind in ("chart", "table") and r.rows:
            generate(r, model)
            (folder / "artifact.json").write_text(
                json.dumps([x.model_dump() for x in r.rows], ensure_ascii=False)
            )
        if r.kind == "conflict":
            r.scope = None
    except Clarify as exc:
        r.kind = "clarify"
        r.title = str(exc)
        r.scope = None
        r.rows = []
        r.claims = []
        r.events.append(dict(call="Scope check", files=tools.trace, returned=r.title))
    except (OSError, ValueError, KeyError, RuntimeError, IndexError, TypeError) as exc:
        r.kind = "error"
        r.title = "I couldn't validate the source data. Check the report index."
        r.events.append(dict(call="Verification", error=type(exc).__name__))
        r.scope = None
        r.rows = []
        r.claims = []
    (folder / "turn.json").write_text(r.model_dump_json(indent=2))
    note = dict(
        id=r.id,
        question=req.question,
        state=req.state,
        answer=r.title,
        scope=asdict(r.scope) if r.scope else None,
    )
    with log.open("a", encoding="utf8") as stream:
        stream.write(json.dumps(note) + "\n")
    return r
