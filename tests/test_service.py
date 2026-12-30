import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import api
from agent.documents import clean, source
from agent.execution import Program, execute
from agent.model import Call
from agent.service import Turn, run


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "model", None)
    monkeypatch.setattr(api, "root", tmp_path)
    return TestClient(api.app)


def turn(client, sid, question, state=None):
    response = client.post(
        "/chat", json={"session": sid, "question": question, "state": state}
    )
    assert response.status_code == 200
    return response.json()


def test_api_history_and_geography(client, tmp_path):
    sid = str(uuid4())
    first = turn(client, sid, "What was the literacy rate in Cuttack in 2011?")
    assert first["rows"][0]["result"] == "85.5%"
    excerpt = first["claims"][0]["sources"][0]
    assert excerpt["page"] == 82 and "Cuttack" in excerpt["snippet"]
    profile = turn(client, sid, "Summarize the key findings in this district report.")
    assert "Cuttack" in profile["title"] and len(profile["claims"]) == 4
    assert turn(client, str(uuid4()), "What about rural?")["kind"] == "clarify"
    assert turn(client, sid, "What about rural?", "mp")["kind"] == "clarify"
    assert (tmp_path / sid / "history.jsonl").exists()
    assert (
        client.post("/chat", json={"session": "invalid", "question": "x"}).status_code
        == 422
    )


@pytest.mark.parametrize("state", ["Odisha", "Karnataka", "Madhya Pradesh"])
def test_report_summary(client, state):
    r = turn(client, str(uuid4()), f"Summarize the {state} report")
    assert len(r["claims"]) >= 3 and r["kind"] == "summarize"
    for c in r["claims"]:
        s = c["sources"][0]
        assert s["title"] == state and s["page"] > 0 and s["snippet"] == c["text"]
        doc = {"Odisha": "odisha", "Karnataka": "karnataka", "Madhya Pradesh": "mp"}[
            state
        ]
        assert s["snippet"] in clean(source(doc)[s["line"] - 1])


def test_report_section(client):
    r = turn(
        client, str(uuid4()), "Summarize the literacy section of the Karnataka report"
    )
    assert r["kind"] == "summarize" and "literacy" in r["claims"][0]["text"].lower()


def test_audit_and_refusal(client):
    sid = str(uuid4())
    turn(client, sid, "Odisha population")
    r = turn(
        client,
        sid,
        "Anything that looks inconsistent in the population numbers across these tables?",
    )
    assert r["kind"] == "audit" and len(r["claims"][0]["sources"]) == 3
    assert "same value" in r["claims"][0]["text"]
    conflict = turn(client, sid, "Check Odisha urban literacy for inconsistencies")
    assert conflict["kind"] == "conflict" and not conflict["rows"]
    assert [s["page"] for s in conflict["claims"][0]["sources"]] == [82, 83]
    assert "85.7 / 85.8" in conflict["claims"][0]["text"]
    refused = turn(client, sid, "Odisha population in 2021")
    assert refused["kind"] == "clarify" and not refused["claims"]


def test_ranking_preserves_candidates(client):
    r = turn(client, str(uuid4()), "Which district had the highest gender ratio?")
    row = r["rows"][0]
    assert "Udupi" in row["label"] and len(r["claims"]) == 110
    assert "Udupi" in r["claims"][row["sources"][0] - 1]["text"]


class Scripted:
    def __init__(self):
        self.history = []
        self.errors = []

    def route(self, question, history):
        self.history = history
        return Call(tool="chart" if "chart" in question else "lookup")

    def program(self, mode, error):
        if mode == "difference":
            return "abs(rows[0][1]-rows[1][1])"
        self.errors.append(error)
        return "1/0" if not error else "sorted(rows,key=lambda x:x[1],reverse=True)"


def test_tool_retry_and_artifact(tmp_path):
    model = Scripted()
    sid = uuid4()
    run(Turn(session=sid, question="Cuttack and Puri population"), tmp_path, model)
    r = run(
        Turn(
            session=sid,
            question="Show me a chart comparing population growth across these districts.",
        ),
        tmp_path,
        model,
    )
    assert r.kind == "chart" and [x.value for x in r.rows] == [13.0, 12.1]
    assert len(model.errors) == 2 and "ZeroDivisionError" in model.errors[1]
    assert "Cuttack" in model.history[0]["content"]
    assert r.events[-1]["stdout"].strip() == "2"
    stored = tmp_path / str(sid) / r.id
    assert json.loads((stored / "artifact.json").read_text())[0]["value"] == 13
    assert json.loads((stored / "turn.json").read_text()) == r.model_dump(mode="json")


def test_table_context(client):
    sid = str(uuid4())
    turn(client, sid, "Odisha population")
    r = turn(
        client,
        sid,
        "Build a table summarizing the urban vs rural breakdown from this report.",
    )
    assert r["kind"] == "table" and {x["value"] for x in r["rows"]} == {
        34970562,
        7003656,
    }


@pytest.mark.parametrize(
    "code",
    [
        "import os",
        "open('file')",
        "while True: pass",
        "[('A',2)]",
        "1/0",
        "invalid syntax !",
        "print('x'*5000)",
    ],
)
def test_execution_errors(code):
    r = execute(Program(code=code, rows=[("A", 1)]), "keep")
    assert r.stderr and not r.pairs


def test_execution_valid():
    r = execute(
        Program(
            code="print('done')\nabs(rows[0][1]-rows[1][1])", rows=[("A", 1), ("B", 4)]
        ),
        "difference",
    )
    assert r.stdout.strip() == "done" and not r.stderr and r.scalar == 3


def test_no_invented_chart_values(tmp_path):
    model = Scripted()
    model.program = lambda mode, error: "[('X',999)]"
    r = run(
        Turn(session=uuid4(), question="chart population in Odisha"), tmp_path, model
    )
    assert r.events[-1]["call"] == "Fallback"
    assert r.rows[0].value == 41974218


def test_reformat_previous_artifact(client):
    sid = str(uuid4())
    chart = turn(client, sid, "Chart population growth in Cuttack and Puri")
    table = turn(client, sid, "Now make it a table.")
    assert chart["kind"] == "chart" and table["kind"] == "table"
    assert table["scope"] == chart["scope"]
    assert table["rows"] == chart["rows"]
    assert (
        turn(client, sid, "What is the population of Odisha now?")["kind"] == "clarify"
    )
