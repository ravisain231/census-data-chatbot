"""Resolve citations against the on-disk Markdown, including report highlights."""

import re
from functools import lru_cache

from pydantic import BaseModel

from census import ROOT, Evidence, Fact
from ingest import pdf_page

REPORTS = {
    "mp": ("Madhya Pradesh", "1F0KbrRPDNPdmROzU3fqVW8Xoew5Gqa-M"),
    "odisha": ("Odisha", "1tgBPO1zXO9EYexnlx8JOSMr52Zx9784V"),
    "karnataka": ("Karnataka", "1sWvgsa04CnwEFUjoV7az_iUyIBdo3l8F"),
}


class Citation(BaseModel):
    title: str
    page: int
    url: str
    snippet: str
    line: int
    column: int | None = None


@lru_cache(maxsize=3)
def source(doc):
    if doc not in REPORTS:
        raise ValueError("Unknown report")
    return (ROOT / "sources" / (doc + ".md")).read_text(encoding="utf8").splitlines()


def clean(text):
    return (
        re.sub(r"\s+", " ", re.sub(r"<[^>]*>|\*", "", text)).strip().removeprefix("- ")
    )


def cite(doc, page, line, snippet, column=None):
    title, file = REPORTS[doc]
    return Citation(
        title=title,
        page=page,
        line=line,
        column=column,
        snippet=snippet,
        url=f"https://drive.google.com/file/d/{file}/view#page={page}",
    )


def cell(e: Evidence):
    line = source(e.document)[e.line - 1]
    cells = [clean(t) for t in line.strip("| ").split("|")]
    if cells[e.column - 1] != e.raw:
        raise ValueError("Index no longer matches report")
    return cite(e.document, e.pdf_page, e.line, " | ".join(cells), e.column)


def fact_citations(fact: Fact):
    return [cell(e) for e in fact.evidence]


def highlights(doc, topic):
    """Extract short complete sentences from the executive summary pages."""
    marker = -1
    candidates = []
    patterns = {
        "literacy": r"literacy rate|literates",
        "workers": r"workers|work participation",
        "population": r"population",
        "sex ratio": r"sex ratio",
        "growth": r"growth rate|net addition",
        "density": r"density",
        "scheduled caste": r"scheduled caste",
        "scheduled tribe": r"scheduled tribe",
        "households": r"households",
    }
    topics = [topic] if topic else ["population", "growth", "literacy", "workers"]
    for i, line in enumerate(source(doc), 1):
        match = re.match(r"<!-- page (\d+)", line)
        if match:
            marker = int(match[1])
        stop = {"odisha": 10, "mp": 16, "karnataka": 14}[doc]
        if not 7 <= marker <= stop or line.startswith(("#", "|", "!", "<")):
            continue
        text = re.sub(r"^\d+\.\s*", "", clean(line))
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
            if not 42 <= len(sentence) <= 350 or not re.search(r"\d", sentence):
                continue
            if doc == "mp" and "madhya pradesh" not in sentence.lower():
                continue
            if (
                "defined as" in sentence
                or "households" in sentence.lower()
                and topic != "households"
            ):
                continue
            if not sentence.endswith((".", "%")):
                continue
            candidates.append((sentence, marker, i))
    used = set()
    for key in topics:
        for text, page, i in candidates:
            if text not in used and re.search(patterns[key], text, re.I):
                yield cite(doc, pdf_page(doc, page), i, text)
                used.add(text)
                if len(used) == 4:
                    return
                if not topic:
                    break


def graph_evidence(fact):
    """Read the matching yearly data point in Odisha's literacy graphs 18–20."""
    if (fact.state, fact.code, fact.metric) != ("odisha", "21", "literacy rate"):
        return None
    expected = {"persons": 82, "male": 84, "female": 86}[fact.sex]
    column = {"total": 2, "rural": 3, "urban": 4}[fact.residence]
    marker = None
    in_graph = False
    for i, line in enumerate(source("odisha"), 1):
        match = re.match(r"<!-- page (\d+)", line)
        if match:
            marker = int(match[1])
            if marker > expected:
                break
        if marker != expected or not line.startswith("|"):
            continue
        fields = [clean(t) for t in line.strip("| ").split("|")]
        if fields[0] == "Census Year":
            in_graph = (
                len(fields) == 5
                and "gap" in fields[-1].lower()
                and fact.residence in fields[column - 1].lower()
            )
        elif in_graph and fields[0] == str(fact.year):
            return Evidence(
                document="odisha",
                page=marker,
                pdf_page=pdf_page("odisha", marker),
                line=i,
                column=column,
                raw=fields[column - 1],
            )
    return None
