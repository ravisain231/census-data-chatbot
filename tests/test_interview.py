"""Interviewer regression cases, including the two original passing controls."""

import json

import pytest

from agent.answer import ask
from agent.tools import Tools


@pytest.fixture
def chat(tmp_path):
    def run(prompt, prior=None, selected=None):
        prev = None
        if prior:
            _, prev = ask(prior, selected=selected, tools=Tools(tmp_path))
            assert prev
        result, _ = ask(prompt, previous=prev, selected=selected, tools=Tools(tmp_path))
        return result

    return run


def single(result):
    assert result["kind"] == "FACT", result
    (row,) = result["table"]
    return row


def test_preserve_district(chat):
    row = single(chat("What about rural?", "Cuttack population", "odisha"))
    assert (row["place"], row["result"]) == ("Cuttack, Odisha", "1,888,423 people")


def test_preserve_time_and_residence(chat):
    row = single(
        chat("And males?", "Rural female literacy rate in Madhya Pradesh in 2001")
    )
    assert (row["residence"], row["year"], row["sex"], row["result"]) == (
        "rural",
        2001,
        "male",
        "71.7%",
    )


def test_percent_symbol(chat):
    assert (
        single(chat("What % of the population of Odisha was rural?"))["result"]
        == "83.3%"
    )


@pytest.mark.parametrize(
    "prompt,place,value",
    [
        (
            "Which district in Karnataka has the highest gender gap in literacy?",
            "Raichur",
            "21.74",
        ),
        (
            "Which district in Odisha had the largest increase in literacy from 2001 to 2011?",
            "Malkangiri",
            "18.0",
        ),
    ],
)
def test_rank_computed_measure(chat, prompt, place, value):
    r = chat(prompt)
    assert r.get("table") and place in r["table"][0]["place"], r["summary"]
    assert value in (r["summary"] + " " + r["table"][0]["result"])


def test_per_state(chat):
    rows = chat("Top 1 district in each state by population").get("table", [])
    assert {r["place"].split(",")[0] for r in rows} == {"Bangalore", "Indore", "Ganjam"}


def test_rank_all(chat):
    rows = chat("Rank Odisha districts by population").get("table", [])
    assert len(rows) == 30
    values = [int(r["result"].split()[0].replace(",", "")) for r in rows]
    assert values == sorted(values, reverse=True)


def test_paired_dimensions(chat):
    r = chat("Compare male literacy in Odisha vs female literacy in Karnataka")
    assert {(v["place"], v["sex"]) for v in r.get("table", [])} == {
        ("Odisha", "male"),
        ("Karnataka", "female"),
    }
    assert "13.52" in r["summary"]


def test_name(chat):
    assert (
        single(chat("Khargone (West Nimar) population"))["result"] == "1,873,046 people"
    )


def test_no_unqualified_males_for_boys(chat):
    r = chat("Population of boys in Odisha")
    assert not any(v["result"] == "21,212,136 people" for v in r.get("table", []))


def test_in_index_control(chat):
    assert (
        single(chat("What was the literacy rate in Cuttack in 2011?"))["result"]
        == "85.5%"
    )


def test_negative_control(chat):
    assert chat("Population of Odisha in 2021")["kind"] == "MISSING_DATA"


def test_trace_matches_disk(tmp_path):
    tools = Tools(tmp_path)
    result, _ = ask("Odisha population", tools=tools)
    saved = json.loads((tmp_path / (tools.id + ".json")).read_text())
    assert saved["finding"]["trace"] == result["trace"]
