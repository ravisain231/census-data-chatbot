"""Run the same deterministic evidence path for both question modes."""

import json
from itertools import product

from agent.query import Clarify, parse
from agent.tools import Tools
from census import UNITS, Fact, Key, resolve


def format_value(value, unit):
    return f"{value:,}" + ("%" if unit == "%" else " " + unit)


def collect(q, tools):
    rows = []
    for i, (state, code) in enumerate(q.locations):
        base = f"tenants/{state}/"
        path = base + tools.read(base + "INDEX.json")[q.metric]
        meta = tools.read(base + "ontology.json")
        for year, sex, area in product(
            q.years, [q.sexes[i]] if q.paired else q.sexes, q.areas
        ):
            raw = tools.lookup(path, code, year, sex, area)
            facts = [
                Fact.model_validate(x)
                for x in raw
                if code != "*" or x["code"] != meta["code"]
            ]
            expected = set(meta["places"]) - {meta["code"]} if code == "*" else {code}
            if {f.code for f in facts} != expected or len(facts) != len(expected):
                raise Clarify(
                    f"No complete data for {q.metric}, {year}, {sex}, {area} in {meta['name']}."
                )
            for f in facts:
                key = Key.model_validate(f.model_dump())
                if (f.state, f.metric, f.year, f.sex, f.residence, f.unit) != (
                    state,
                    q.metric,
                    year,
                    sex,
                    area,
                    UNITS[q.metric],
                ):
                    raise Clarify("The fact does not match the requested scope.")
                checked = resolve(key, f.evidence)
                if checked.issue or f.value != checked.value:
                    f.issue = (
                        f.issue or checked.issue or "Stored value differs from evidence"
                    )
                place = meta["places"][f.code]
                if f.code != meta["code"]:
                    place += ", " + meta["name"]
                rows.append((place, f))
    return rows


def answer(q, tools):
    rows = collect(q, tools)
    errors = [(name, f) for name, f in rows if f.issue]
    if errors:
        return dict(
            kind="CONFLICT",
            summary="Review required. " + errors[0][0] + " · " + errors[0][1].issue,
            records=[f.model_dump(mode="json") for _, f in errors],
        )
    unit = UNITS[q.metric]
    title = q.metric.capitalize()
    if q.metric == "decadal growth":
        title += " (2001–2011)"
    records = [f.model_dump(mode="json") for _, f in rows]
    data = []
    for i, (name, f) in enumerate(rows):
        data.append(
            dict(
                place=name,
                year=f.year,
                sex=f.sex,
                residence=f.residence,
                value=f.value,
                refs=[i],
                group=f.state,
            )
        )
    if q.operation:
        field = "sex" if q.operation == "gap" else "year"
        pair = ["male", "female"] if field == "sex" else [2001, 2011]
        data.sort(key=lambda r: (r["place"], pair.index(r[field])))
        if len(data) % 2 or any(
            [a[field], b[field]] != pair or a["place"] != b["place"]
            for a, b in zip(data[::2], data[1::2])
        ):
            raise Clarify("Cannot form complete pairs for this calculation.")
        derived = []
        for a, b in zip(data[::2], data[1::2]):
            change = b["value"] - a["value"]
            d = {
                **a,
                "value": abs(change) if field == "sex" else change,
                "refs": a["refs"] + b["refs"],
            }
            d[field] = "gender gap" if field == "sex" else "2001–2011"
            derived.append(d)
        data = derived
        title += " · " + (
            "Absolute gender gap" if field == "sex" else "Change from 2001 to 2011"
        )
        if unit == "%":
            unit = "percentage points"
    count = len(data)
    if q.order:
        # Order after computing each district's statistic, including cutoff ties.
        groups = {}
        for row in data:
            groups.setdefault(row["group"] if q.per_state else "all", []).append(row)
        data = []
        for group in groups.values():
            group.sort(key=lambda r: r["value"], reverse=q.order == "high")
            cutoff = group[min(q.limit, len(group)) - 1]["value"]
            data.extend(
                r for i, r in enumerate(group) if i < q.limit or r["value"] == cutoff
            )
    kind = "DERIVED" if q.operation else ("COMPARISON" if count > 1 else "FACT")
    summary = title
    if q.combine:
        if (
            q.order
            or len(q.locations) < 2
            or count != len(q.locations)
            or q.operation
            or q.paired
        ):
            raise Clarify(
                "Choose two or more named places with one shared year, sex and residence."
            )
        kind = "DERIVED"
        summary += " · Combined " + format_value(sum(r["value"] for r in data), unit)
    elif q.order:
        summary += (
            (" · Highest" if q.order == "high" else " · Lowest")
            + (" in each state" if q.per_state else "")
            + f" among {count} records, including ties"
        )
    elif q.operation and len(data) == 1:
        summary += " · " + format_value(data[0]["value"], unit)
    elif len(data) == 2 and not q.operation:
        delta = abs(data[0]["value"] - data[1]["value"])
        summary += " · Absolute difference " + format_value(
            delta, "percentage points" if unit == "%" else unit
        )
    for row in data:
        row["result"] = format_value(row["value"], unit)
        row["value"] = float(row["value"])
        row.pop("group")
    return dict(
        kind=kind,
        summary=summary,
        table=data,
        records=records,
        compared=count,
        unit=unit,
    )


def ask(question, selected=None, previous=None, tools=None):
    tools = tools or Tools()
    tools.selected = selected
    tools.write(
        json.dumps({"status": "pending", "question": question, "selected": selected})
    )
    query = None
    try:
        query = parse(question, tools, selected, previous)
        result = answer(query, tools)
    except Clarify as exc:
        result = dict(kind="MISSING_DATA", summary=str(exc), records=[])
        query = None
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        tools.trace.append("Data error: " + type(exc).__name__)
        result = dict(
            kind="ERROR",
            summary="I could not validate the source data. Please check the index.",
            records=[],
        )
        query = None
    tools.edit(json.dumps({**result, "trace": tools.trace}))
    result["trace"] = tools.trace
    return result, query
