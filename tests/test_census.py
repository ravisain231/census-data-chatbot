from decimal import Decimal

import pytest

from census import KNOWLEDGE, ROOT, Evidence, Fact, Key, number, resolve
from evaluate import benchmark
from ingest import extract, validate


def test_published_evidence_and_index():
    index, facts = extract()
    validate(facts)
    assert sum(len(t["places"]) - 1 for t in index.values()) == 110
    assert len(facts) == 13221
    originals = {
        k: (ROOT / "sources" / f"{k}.md").read_text().splitlines() for k in index
    }
    for f in facts.values():
        assert not f.issue
        for e in f.evidence:
            cell = originals[e.document][e.line - 1].split("|")[e.column]
            assert e.raw == cell.replace("<b>", "").replace("</b>", "").strip()
    stored = [
        Fact.model_validate_json(line)
        for path in KNOWLEDGE.rglob("*.jsonl")
        for line in path.read_text().splitlines()
    ]
    assert len(stored) == len(facts)
    for f in stored:
        assert facts[Key.model_validate(f.model_dump())] == f


def test_totals_and_conflict_injection():
    _, facts = extract()
    key = Key(
        state="odisha",
        code="21",
        year=2011,
        metric="population",
        unit="people",
        sex="persons",
        residence="total",
    )
    f = facts[key]
    assert f.value == 41974218
    assert {(e.document, e.pdf_page) for e in f.evidence} == {
        ("odisha", 13),
        ("odisha", 40),
        ("karnataka", 18),
    }
    f.value += 1
    validate(facts)
    assert f.issue and f.value is None
    assert facts[key.model_copy(update={"residence": "rural"})].issue


def test_literacy_excludes_under_seven():
    _, facts = extract()
    k = Key(
        state="karnataka",
        code="29",
        year=2011,
        metric="literacy rate",
        unit="%",
        sex="persons",
        residence="total",
    )
    assert facts[k].value == Decimal("75.36")
    facts[k].value = Decimal("66.53")
    validate(facts)
    assert facts[k].issue


@pytest.mark.parametrize("raw", ["123,4", "1,234,56", "10.2.3", "1e10", "N/A", "-", ""])
def test_bad_number(raw):
    with pytest.raises(ValueError):
        number(raw)


@pytest.mark.parametrize(
    "a,b,ok",
    [
        ("75.4", "75.36", True),
        ("75.4", "75.34", False),
        ("72.90", "72.9", True),
        ("101", "101", False),
        ("-1", "-1", False),
    ],
)
def test_precision(a, b, ok):
    k = Key(
        state="mp",
        code="23",
        year=2011,
        metric="literacy rate",
        unit="%",
        sex="persons",
        residence="total",
    )
    rows = [
        Evidence(document="mp", line=1, page=1, pdf_page=2, column=1, raw=x)
        for x in [a, b]
    ]
    assert (resolve(k, rows).value is not None) == ok


def test_benchmark():
    scores = benchmark()
    assert scores["injected"] == scores["detected"] > 0
    assert scores["raw_mismatches"] > scores["unresolved"] == 0


def test_independent_geographic_rollup():
    index, facts = extract()
    for tenant, meta in index.items():
        for sex in ("persons", "male", "female"):
            for area in ("total", "rural", "urban"):
                k = Key(
                    state=tenant,
                    code=meta["code"],
                    year=2011,
                    metric="population",
                    unit="people",
                    sex=sex,
                    residence=area,
                )
                assert facts[k].value == sum(
                    facts[k.model_copy(update={"code": code})].value
                    for code in meta["places"]
                    if code != meta["code"]
                )
