"""Paired regression evaluation. No model or paid calls."""

from collections import Counter

from census import resolve
from ingest import extract, validate


def benchmark():
    _, facts = extract()
    validate(facts)
    tally = Counter()
    # Compare equivalent published counts with different representations.
    for key, fact in facts.items():
        if len(fact.evidence) < 2:
            continue
        tally["repeated_keys"] += 1
        tally["raw_mismatches"] += len({e.raw for e in fact.evidence}) > 1
        tally["unresolved"] += bool(fact.issue)
        if key.unit == "people" and fact.value is not None:
            changed = fact.evidence[-1].model_copy(update={"raw": str(fact.value + 1)})
            tally["injected"] += 1
            tally["detected"] += bool(resolve(key, [*fact.evidence, changed]).issue)
    return dict(tally)


if __name__ == "__main__":
    print(benchmark())
