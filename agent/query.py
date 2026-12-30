"""Small, deliberately bounded English query grammar for offline demonstrations."""

import re
from dataclasses import dataclass

from census import AREA, SEX


class Clarify(ValueError):
    pass


def contains(text, word):
    return re.search(r"(?<!\w)" + re.escape(word.lower()) + r"(?!\w)", text)


METRICS = [
    ("child sex ratio", r"child(?:ren)? sex ratio|csr"),
    ("sex ratio", r"sex ratio|gender ratio"),
    ("density", r"(?:population )?density|people per sq(?:uare)? (?:km|kilometre)"),
    ("work participation rate", r"work(?:er)? participation(?: rate)?|wpr"),
    ("literacy rate", r"literacy(?: rates?)?"),
    ("literates", r"literates?|people who can read and write"),
    ("scheduled caste population", r"scheduled castes?|sc"),
    ("scheduled tribe population", r"scheduled tribes?|st"),
    ("decadal growth", r"(?:decadal )?(?:population )?growth(?: rate)?|decadal change"),
    ("population share", r"(?:population )?share|proportion|percentage|percent"),
    ("child population", r"children|child(?:ren)? population|0[ –-]6"),
    ("workers", r"workers?|working population"),
    (
        "population",
        r"population|populous|populated|people|inhabitants|residents|persons|live[ds]?|men|women|males?|females?",
    ),
]


@dataclass
class Query:
    metric: str
    locations: list[tuple[str, str]]  # (tenant, code), wildcard indicates all districts
    years: list[int]
    sexes: list[str]
    areas: list[str]
    order: str = ""
    limit: int = 0
    combine: bool = False
    operation: str = ""
    per_state: bool = False
    paired: bool = False


def parse(text, tools, selected=None, previous=None):
    text = (
        text.lower()
        .strip()
        .replace("%", " percent ")
        .replace("bangalore urban", "bangalore")
    )
    if any(c.isalpha() and not c.isascii() for c in text):
        raise Clarify("Please use English Census names for every place.")
    if re.search(r"\b(boys?|girls?)\b", text) and not re.search("child|0[– -]6", text):
        raise Clarify("What age range? Child population covers ages 0–6.")
    if re.search("higher .*than|lower .*than|more .*than|less .*than", text):
        raise Clarify("Please ask for a direct comparison or a ranked list.")
    if "ratio" in text and not re.search("(sex|gender) ratio", text):
        raise Clarify(
            "Specify sex ratio (females per 1,000 males) or ask for the separate counts."
        )
    if (
        "district" in text
        and re.search(r"\b(these|those) districts\b", text)
        and previous
    ):
        text = re.sub(r"\b(these|those) districts\b", "", text)
    explicit_pair = re.split(r"\b(?:vs|versus)\b", text)
    paired = len(explicit_pair) == 2 and all(
        re.search(r"\b(?:fe)?male\b", x) for x in explicit_pair
    )
    text = re.sub(r"\b(gender|sex) gap\b", "gender gap", text)
    index = tools.read("INDEX.json")
    units = tools.read("ontology.json")
    if selected and selected not in index:
        raise Clarify("Unknown state.")
    locations = []
    rest = text
    for state, names in index.items():
        if not any(contains(text, n) for n in names):
            continue
        if selected and state != selected:
            raise Clarify(
                "Switch the state selector to All states to compare across states."
            )
        meta = tools.read(f"tenants/{state}/ontology.json")
        mapping = {v: k for k, v in meta["places"].items()}
        mapping.update(
            {a: k for k, names in meta["aliases_by_code"].items() for a in names}
        )
        mapping.update({a: meta["code"] for a in meta["aliases"]})
        codes = []
        for name in sorted(mapping, key=len, reverse=True):
            if contains(rest, name):
                codes.append(mapping[name])
                rest = re.sub(
                    r"(?<!\w)" + re.escape(name.lower()) + r"(?!\w)", " ", rest
                )
        districts = [c for c in dict.fromkeys(codes) if c != meta["code"]]
        locations.extend((state, c) for c in districts or [meta["code"]])
    if re.search(
        r"\b(?:city|village|taluk|tehsil|town|municipality|forecast|projected|current|now|today|latest|average|median|per capita|why|causes?|predict|estimate|religion|unemployment|non[- ]?workers?|main|marginal|national|india|households?|gdp|income|illiter\w*)\b",
        rest,
    ):
        raise Clarify(
            "This request falls outside the indexed historical state and district tables."
        )
    rest = re.sub(
        r"\b(?:aged? |ages? )?0\s*[-–]\s*6(?: years?)?\b", " child population ", rest
    )
    operation = ""
    if "gender gap" in rest or ("gap" in rest and "male" in rest and "female" in rest):
        operation = "gap"
    if "gender gap" in rest:
        rest = rest.replace("gender gap", "male and female")
    rest = re.sub(
        r"\b(?:percentage|percent) of (?:people|persons|population) (?:who (?:are|were) )?literate\b",
        "literacy rate",
        rest,
    )
    rest = re.sub(
        r"\b(?:percentage|percent) (?:of )?(?:the )?literacy\b", "literacy", rest
    )
    years = sorted(set(map(int, re.findall(r"\b\d{4}\b", rest))))
    if (
        re.search(
            r"\b(increase|decrease|improvement|improved|gain|change|increased)\b", rest
        )
        and "decadal change" not in rest
    ):
        if years != [2001, 2011] or operation:
            raise Clarify("Specify both years for change, or ask for decadal growth.")
        operation = "change"
        rest = re.sub(r"\b(improvement|improved|gain)\b", "increase", rest)
    if set(years) - {2001, 2011}:
        raise Clarify("Only 2011 and selected 2001 indicators are indexed.")
    if re.search(
        r"\d", re.sub(r"\b(?:top|bottom)\s+\d{1,3}\b|\b(?:2001|2011)\b", "", rest)
    ):
        raise Clarify(
            "Unsupported number or age group. Child population covers ages 0–6."
        )
    order = (
        "high"
        if re.search(
            r"\b(top|highest|most|largest|max(?:imum)?|highest-ranked)\b", rest
        )
        else "low"
        if re.search(r"\b(lowest|bottom|least|smallest|min(?:imum)?)\b", rest)
        else ""
    )
    match = re.search(r"\b(?:top|bottom)\s+(\d{1,3})\b", rest)
    limit = int(match[1]) if match else (1 if order else 0)
    if match and not limit:
        raise Clarify("Choose at least one result.")
    if not order and re.search(r"\b(rank|ranking|ranked)\b", rest):
        order, limit = "high", 999
    per_state = "each state" in rest or "per state" in rest
    district = bool(re.search(r"\bdistricts?\b", rest))
    all_states = bool(re.search(r"\b(?:all|states|which state|three states)\b", rest))
    if not locations and selected and all_states and not district:
        raise Clarify("Switch to All states for a state comparison.")
    if not locations:
        if previous and not all_states and not (district and order):
            locations = previous.locations
            if selected and any(state != selected for state, _ in locations):
                raise Clarify("Choose a district in the selected state.")
        elif selected:
            locations = [
                (selected, tools.read(f"tenants/{selected}/ontology.json")["code"])
            ]
        elif all_states or district and order:
            locations = [
                (s, tools.read(f"tenants/{s}/ontology.json")["code"]) for s in index
            ]
        elif previous:
            locations = previous.locations
        else:
            raise Clarify("Please name a state or district, or say “all states”.")
    if len({len(c) for _, c in locations}) > 1:
        raise Clarify("Compare states with states or districts with districts.")
    if (
        district or order and len(locations) == 1 and len(locations[0][1]) == 2
    ) and all(len(c) == 2 for _, c in locations):
        if not order and not re.search(
            r"\b(districts|district-wise|district wise|each district)\b", rest
        ):
            raise Clarify("Please specify the district name.")
        locations = [(s, "*") for s, _ in locations]
    males = bool(re.search(r"\b(males?|men|boys?)\b", rest))
    females = bool(re.search(r"\b(females?|women|girls?)\b", rest))
    sexes = [s for s, flag in zip(SEX[1:], [males, females]) if flag]
    areas = [a for a in AREA[1:] if contains(rest, a)]
    matched = []
    cleaned = rest
    for metric, pattern in METRICS:
        cleaned, n = re.subn(r"\b(?:" + pattern + r")\b", " ", cleaned)
        if n:
            matched.append(metric)
    if matched == ["literates", "population share"]:
        matched = ["literacy rate"]
    if (
        len(matched) > 1
        and matched[-1] == "population"
        and not re.search(
            r"\b(?:and|vs|versus)\s+(?:\w+ )?population\b|\bpopulation\s+(?:and|vs|versus)\s+(?:literacy|density|sex|workers)",
            rest,
        )
    ):
        matched.pop()
    if len(matched) > 1:
        raise Clarify("Ask for one indicator at a time so the units stay clear.")
    if (
        previous
        and matched == ["population"]
        and (males or females)
        and not re.search(r"\b(population|people|persons)\b", rest)
        and previous.metric
        in ("literacy rate", "workers", "literates", "work participation rate")
    ):
        matched = []
    if not matched and not previous:
        raise Clarify(
            "Please specify a supported indicator, for example population or literacy rate."
        )
    metric = matched[0] if matched else previous.metric
    if metric not in units:
        raise Clarify("Unknown indicator.")
    if metric == "decadal growth" and years == [2001, 2011]:
        years = [2011]
    if operation == "change" and metric == "decadal growth":
        operation = ""
    if metric == "population share" and not areas:
        raise Clarify("Specify the rural or urban share of the population.")
    if metric == "literates" and re.search(r"\b(rate|percent|percentage)\b", rest):
        metric = "literacy rate"
    if (
        len(locations) == 1
        and re.search(r"\b(compare|vs|versus|between|difference)\b", rest)
        and not any(len(x) > 1 for x in (years, areas, sexes))
        and locations[0][1] != "*"
    ):
        raise Clarify("Please specify both supported places or dimensions to compare.")
    if paired and (
        len(locations) != 2 or len(sexes) != 2 or len(areas) > 1 or len(years) > 1
    ):
        raise Clarify("Use one place per sex for a paired comparison.")
    if not paired and len(locations) > 1 and len(sexes) > 1 and " vs " in rest:
        raise Clarify("Specify which sex applies to each place.")
    # Reject unmatched place names or unsupported qualifiers, even in a follow-up.
    fillers = """a an the of for in to by at during from on as per with and or vs versus between than how much many what which who is are was were has have had did does do give me show tell list find get can you please provide calculate report compare comparison compared difference gap higher lower more less over change increased increase decrease total sum combined together overall both all three two each across states state district districts wise rank ranking ranked top bottom most least high low largest smallest highest lowest maximum minimum first rural urban men women males male females female boys girls census year data figures number counts count rate rates amount population about that those there its their it live lived living reside residing recorded according size only breakdown split absolute point points percentage same also then now s compared against among record records where had out ratio""".split()
    unknown = set(re.findall("[a-z]+", cleaned)) - set(fillers)
    if unknown:
        raise Clarify(
            "Unrecognized place or qualifier: "
            + ", ".join(sorted(unknown))
            + ". Try a supported indicator and a Census district or state."
        )
    if not matched and previous:
        if not years:
            years = previous.years
        if not sexes and "total" not in rest:
            sexes = previous.sexes
        if not areas and "total" not in rest:
            areas = previous.areas
        if not order and locations == previous.locations:
            order, limit = previous.order, previous.limit
            per_state = previous.per_state
            operation = previous.operation
    if paired:
        # Bind each qualifier to the place in its own clause.
        parts = [
            parse(
                clause
                if "literacy" in clause or "population" in clause
                else clause + " " + metric,
                tools,
                selected,
            )
            for clause in [part.replace("compare ", "") for part in explicit_pair]
        ]
        if any(
            len(p.locations) != 1 or len(p.sexes) != 1 or p.metric != metric
            for p in parts
        ):
            raise Clarify("Specify two places measuring the same indicator.")
        locations = [p.locations[0] for p in parts]
        sexes = [p.sexes[0] for p in parts]
    if order and not operation and any(len(x) > 1 for x in (years, sexes, areas)):
        raise Clarify(
            "Choose one scope for ranking, or ask for a change or gender gap."
        )
    if operation == "gap" and (len(sexes) != 2 or len(years) > 1 or len(areas) > 1):
        raise Clarify("Choose one year and residence for the gender gap.")
    if operation == "change" and (
        len(sexes) > 1 or len(areas) > 1 or years != [2001, 2011]
    ):
        raise Clarify("Choose one sex and residence to compare 2001 with 2011.")
    if (
        not matched
        and not re.search(r"\d|rural|urban|female|male|total", rest)
        and text == rest
    ):
        raise Clarify("Please specify a place or indicator.")
    combine = bool(re.search(r"\b(combined|sum|together)\b", rest))
    if combine and (
        units[metric] != "people"
        or "*" in [c for _, c in locations]
        or len({len(c) for _, c in locations}) > 1
    ):
        raise Clarify(
            "Only combine counts for separate named places at the same level."
        )
    return Query(
        metric,
        locations,
        years or [2011],
        sexes or ["persons"],
        areas or ["total"],
        order,
        limit,
        combine,
        operation,
        per_state,
        paired,
    )
