"""Rebuild the file index using only the supplied PCA Markdown tables."""

import json
import re
from collections import defaultdict
from decimal import Decimal

from census import AREA, KNOWLEDGE, ROOT, SEX, UNITS, Evidence, Key, resolve, rounded

STATES = {
    "mp": ("23", "Madhya Pradesh", ["mp"], 50),
    "karnataka": ("29", "Karnataka", ["ka"], 30),
    "odisha": ("21", "Odisha", ["orissa"], 30),
}
ALIASES = {
    "Bangalore": [
        "bengaluru",
    ],
    "Bangalore Rural": ["bengaluru rural"],
    "Mysore": ["mysuru"],
    "Belgaum": ["belagavi"],
    "Gulbarga": ["kalaburagi"],
    "Khargone (West Nimar)": ["khargone"],
    "Khandwa (East Nimar)": ["khandwa"],
    "Baleshwar": ["balasore"],
    "Anugul": ["angul"],
    "Khordha": ["khurda"],
    "Shimoga": ["shivamogga"],
    "Bellary": ["ballari"],
    "Tumkur": ["tumakuru"],
    "Bijapur": ["vijayapura"],
}


def columns(n, density):
    def group(metric, sex="persons", years=(2011,), areas=AREA):
        return [(metric, y, sex, a) for y in years for a in areas]

    both = (2001, 2011)
    if n <= 3:
        return group("population", SEX[n - 1]) + group("decadal growth", SEX[n - 1])
    if n == density:
        return group("density", years=both, areas=["total"])
    if n in (4, 5):
        return group("population share", years=both, areas=AREA[1:])
    if n in (6, 10):
        return group("sex ratio" if n == 6 else "child sex ratio", years=both)
    if 7 <= n <= 9:
        return group("child population", SEX[n - 7])
    if n in (11, 12, 15, 16):
        metric = "scheduled " + ("caste" if n < 15 else "tribe") + " population"
        return (
            group(metric) if n % 2 else group(metric, "male") + group(metric, "female")
        )
    if 19 <= n <= 24:
        sex = SEX[(n - 19) % 3]
        return group("literates" if n < 22 else "workers", sex) + group(
            "literacy rate" if n < 22 else "work participation rate", sex, both
        )
    return []


def pdf_page(doc, page):
    # The converters used a zero-based sequence and, for Karnataka, reapplied
    # the skip list despite retaining the map/graph pages in the actual PDF.
    skipped = (
        [1, 13, 19, 21, 24, 28, 31, 33, 37, 43, 48, 51, 56]
        if doc == "karnataka"
        else []
    )
    return page + 1 - sum(p <= page for p in skipped)


def tables(doc):
    lines = (ROOT / "sources" / f"{doc}.md").read_text(encoding="utf8").splitlines()
    markers = [
        (i, int(m[1]))
        for i, line_text in enumerate(lines)
        if (m := re.match(r"<!-- page (\d+) -->", line_text))
    ]
    for (start, page), (end, _) in zip(markers, markers[1:] + [(len(lines), 0)]):
        title = " ".join(lines[start + 1 : start + 5]).lower()
        m = re.match(r"^[#* ]*statement\s*[–:-]?\s*(\d+)\b", title)
        national = doc == "karnataka" and page == 20
        if not m and not national:
            continue
        n = 0 if national else int(m[1])
        if n > 24:
            continue
        rows = []
        for line in range(start + 1, end):
            s = lines[line]
            if not s.startswith("|"):
                continue
            cells = [
                c.strip() for c in re.sub(r"<[^>]*>|\*", "", s).strip("| ").split("|")
            ]
            if cells and re.fullmatch(r"\d{2,3}|-", cells[0]):
                rows.append((line + 1, cells))
        yield page, n, title, rows


def extract():
    groups = defaultdict(list)
    index = {}
    for doc, (state_code, name, aliases, count) in STATES.items():
        places = {}
        statements = {}
        for page, n, title, rows in tables(doc):
            if n == 0:
                for line, (code, _, *cells) in rows:
                    for state, (c, *_) in STATES.items():
                        if code == c:
                            for j, sex in enumerate(SEX):
                                key = Key(
                                    state=state,
                                    code=c,
                                    metric="population",
                                    year=2011,
                                    sex=sex,
                                    residence="total",
                                    unit="people",
                                )
                                groups[key].append(
                                    Evidence(
                                        document=doc,
                                        page=page,
                                        pdf_page=pdf_page(doc, page),
                                        line=line,
                                        column=j + 3,
                                        raw=cells[j],
                                    )
                                )
                continue
            if n in (4, 5) and "density" in title:
                statements["density"] = n
            cols = columns(n, statements.get("density"))
            if not cols:
                continue
            if len(rows) != count + 1:
                raise ValueError((doc, page, len(rows)))
            for line, (code, label, *cells) in rows:
                if code == "-":
                    code = state_code
                if n == 1:
                    places[code] = name if code == state_code else label
                if code not in places or len(cells) < len(cols):
                    raise ValueError((doc, page, line, cells))
                for j, (metric, y, sex, area) in enumerate(cols):
                    if cells[j] in ("-", "–", "NA", "N.A.", ""):
                        continue
                    key = Key(
                        state=doc,
                        code=code,
                        metric=metric,
                        year=y,
                        sex=sex,
                        residence=area,
                        unit=UNITS[metric],
                    )
                    groups[key].append(
                        Evidence(
                            document=doc,
                            page=page,
                            pdf_page=pdf_page(doc, page),
                            line=line,
                            column=j + 3,
                            raw=cells[j],
                        )
                    )
        if len(places) != count + 1 or "density" not in statements:
            raise ValueError(doc)
        index[doc] = dict(
            name=name,
            code=state_code,
            aliases=aliases,
            places=places,
            aliases_by_code={c: ALIASES[v] for c, v in places.items() if v in ALIASES},
            density_statement=statements["density"],
        )
    return index, {k: resolve(k, ev) for k, ev in groups.items()}


def validate(facts):
    errors = {}
    for k, f in facts.items():

        def get(k=k, **kwargs):
            if "metric" in kwargs:
                kwargs["unit"] = UNITS[kwargs["metric"]]
            other = facts.get(k.model_copy(update=kwargs))
            return other.value if other else None

        if f.value is None:
            continue
        if k.unit == "people":
            for dim, values in [("sex", SEX), ("residence", AREA)]:
                if getattr(k, dim) != values[0]:
                    continue
                parts = [get(**{dim: v}) for v in values[1:]]
                if None not in parts and sum(parts) != f.value:
                    for v in values:
                        errors[k.model_copy(update={dim: v})] = (
                            f"{dim} components disagree with total"
                        )
        if k.year != 2011:
            continue
        if k.metric in ("literacy rate", "work participation rate", "population share"):
            num = get(
                metric={
                    "literacy rate": "literates",
                    "work participation rate": "workers",
                    "population share": "population",
                }[k.metric]
            )
            den = get(
                metric="population",
                residence="total" if k.metric == "population share" else k.residence,
            )
            if k.metric == "literacy rate":
                child = get(metric="child population")
                den = den - child if child is not None and den is not None else None
            multiplier = 100
        elif k.metric in ("sex ratio", "child sex ratio"):
            metric = "population" if k.metric == "sex ratio" else "child population"
            num = get(metric=metric, sex="female")
            den = get(metric=metric, sex="male")
            multiplier = 1000
        else:
            continue
        if (
            num is not None
            and den
            and not rounded(num * Decimal(multiplier) / den, f.value)
        ):
            errors[k] = f"Check published value against {num} × {multiplier} / {den}"
    for k, reason in errors.items():
        facts[k].issue = reason
        facts[k].value = None


def dump(path, obj):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )


def build():
    index, facts = extract()
    validate(facts)
    routes = {}
    for state, meta in index.items():
        base = KNOWLEDGE / "tenants" / state
        folder = base / "facts"
        folder.mkdir(parents=True, exist_ok=True)
        routes[state] = [
            meta["name"],
            *meta["aliases"],
            *list(meta["places"].values())[1:],
            *sum(meta["aliases_by_code"].values(), []),
        ]
        dump(base / "ontology.json", meta)
        files = {}
        for metric in UNITS:
            file = "facts/" + metric.replace(" ", "_") + ".jsonl"
            files[metric] = file
            with (base / file).open("w", encoding="utf8") as out:
                for k, f in facts.items():
                    if k.state == state and k.metric == metric:
                        print(f.model_dump_json(), file=out)
        dump(base / "INDEX.json", files)
    dump(KNOWLEDGE / "INDEX.json", routes)
    dump(KNOWLEDGE / "ontology.json", UNITS)
    issues = [f for f in facts.values() if f.issue]
    print(
        f"{len(facts)} facts, {sum(len(f.evidence) - 1 for f in facts.values())} extra observations, {len(issues)} flagged"
    )
    for f in issues[:12]:
        print(f.state, f.code, f.metric, f.sex, f.residence, f.issue)
    return facts


if __name__ == "__main__":
    build()
