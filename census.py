"""Census measures and deterministic evidence resolution."""

import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict

ROOT = Path(__file__).resolve().parent
KNOWLEDGE = ROOT / "knowledge"
SEX = ["persons", "male", "female"]
AREA = ["total", "rural", "urban"]
UNITS = {
    **dict.fromkeys(
        [
            "population",
            "child population",
            "literates",
            "workers",
            "scheduled caste population",
            "scheduled tribe population",
        ],
        "people",
    ),
    **dict.fromkeys(
        [
            "literacy rate",
            "population share",
            "work participation rate",
            "decadal growth",
        ],
        "%",
    ),
    "density": "people/km²",
    "sex ratio": "females per 1,000 males",
    "child sex ratio": "girls per 1,000 boys",
}


def number(s):
    if not re.fullmatch(
        r"-?(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d+)?", s
    ):
        raise ValueError(f"Invalid number {s!r}")
    return Decimal(s.replace(",", ""))


def rounded(value, published):
    return value.quantize(published, rounding=ROUND_HALF_UP) == published


class Key(BaseModel):
    model_config = ConfigDict(frozen=True)
    state: str
    code: str
    metric: str
    year: int
    sex: str
    residence: str
    unit: str


class Evidence(BaseModel):
    document: str
    page: int
    pdf_page: int
    line: int
    raw: str
    column: int


class Fact(Key):
    model_config = ConfigDict(frozen=False)
    evidence: list[Evidence]
    value: Decimal | None
    issue: str = ""


def resolve(key, evidence):
    """Only compare measurements grouped by the entire immutable Key."""
    values = [number(e.raw) for e in evidence]
    best = min(values, key=lambda v: v.as_tuple().exponent)
    issue = ""
    if key.unit != UNITS[key.metric]:
        raise ValueError("Incompatible unit")
    if (
        key.unit == "%"
        and key.metric != "decadal growth"
        and any(not 0 <= v <= 100 for v in values)
    ):
        issue = "Percentage out of range"
    elif key.unit != "%" and any(v < 0 or v != int(v) for v in values):
        issue = "Invalid count or ratio"
    elif not all(v == best or key.unit == "%" and rounded(best, v) for v in values):
        issue = "Conflicting source values"
    return Fact(
        **key.model_dump(),
        evidence=evidence,
        value=None if issue else best,
        issue=issue,
    )
