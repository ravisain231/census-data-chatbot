"""Exercise the running Compose stack with the real model. Run with python smoke.py."""

from uuid import uuid4

import httpx

from agent.service import Reply, Turn


def verify(client, session, question, kind, *, code=False):
    request = Turn(session=session, question=question)
    response = client.post("/chat", json=request.model_dump(mode="json"))
    response.raise_for_status()
    reply = Reply.model_validate(response.json())
    assert reply.kind == kind, (question, reply.kind, reply.title)
    assert any(e["call"] == "Qwen3 · choose tool" for e in reply.events), reply.events
    assert not any(e["call"] == "Fallback" or "fallback" in e for e in reply.events), (
        reply.events
    )
    if code:
        assert any(
            e.get("code") and e["stdout"].strip() and not e["stderr"]
            for e in reply.events
        ), reply.events
    if kind != "clarify":
        assert reply.claims and all(
            s.page > 0 and s.snippet for claim in reply.claims for s in claim.sources
        )
    print(f"{kind:10} {question} → {reply.title}", flush=True)
    return reply


def check(client):
    sid = uuid4()
    result = verify(
        client, sid, "What was the literacy rate in Cuttack in 2011?", "lookup"
    )
    assert result.rows[0].result == "85.5%"
    result = verify(
        client, sid, "Summarize the key findings in this district report.", "summarize"
    )
    assert "Cuttack" in result.title and len(result.claims) == 4
    sid = uuid4()
    result = verify(client, sid, "Cuttack and Puri population", "lookup", code=True)
    assert "925,740" in result.title
    result = verify(
        client,
        sid,
        "Show me a chart comparing population growth across these districts.",
        "chart",
        code=True,
    )
    assert [r.value for r in result.rows] == [13.0, 12.1]
    sid = uuid4()
    verify(client, sid, "Odisha population", "lookup")
    result = verify(
        client,
        sid,
        "Build a table summarizing the urban vs rural breakdown from this report.",
        "table",
        code=True,
    )
    assert {r.value for r in result.rows} == {34970562, 7003656}
    result = verify(
        client,
        sid,
        "Anything that looks inconsistent in the population numbers across these tables?",
        "audit",
    )
    assert len(result.claims[0].sources) == 3
    result = verify(
        client, uuid4(), "Check Odisha urban literacy for inconsistencies", "conflict"
    )
    assert [s.page for s in result.claims[0].sources] == [82, 83]
    result = verify(
        client, uuid4(), "Which district had the highest gender ratio?", "lookup"
    )
    assert "Udupi" in result.rows[0].label and result.rows[0].value == 1094
    result = verify(client, uuid4(), "Summarize the Odisha report", "summarize")
    assert len(result.claims) >= 3
    result = verify(client, uuid4(), "Population of Odisha in 2021", "clarify")
    assert not result.rows and not result.claims


if __name__ == "__main__":
    with httpx.Client(
        base_url="http://127.0.0.1:8000", trust_env=False, timeout=125
    ) as client:
        check(client)
    print("Live model checks passed.")
