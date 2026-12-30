import json

import pytest
from streamlit.testing.v1 import AppTest

from agent.answer import ask
from agent.tools import Tools
from census import ROOT


@pytest.mark.parametrize(
    "question,expected",
    [
        ("population of Karnataka", "61,095,297 people"),
        ("What was Odisha’s urban population in 2011?", "7,003,656 people"),
        ("population density of MP", "236 people/km²"),
        ("literacy rate in Karnataka", "75.36%"),
        ("What was the literacy rate of Odisha in 2001?", "63.1%"),
        ("Sex ratio of MP", "931 females per 1,000 males"),
        ("Population of Bangalore Rural", "990,923 people"),
        ("population of Bengaluru", "9,621,551 people"),
        ("How many children aged 0-6 in Odisha?", "5,273,194 people"),
        ("Female literacy rate of Odisha", "64.0%"),
        ("total workers in Karnataka", "27,872,597 people"),
        ("SC population of Karnataka", "10,474,992 people"),
        ("Scheduled tribe population in MP", "15,316,784 people"),
        ("Urban population share of Karnataka", "38.67%"),
        ("Which district in Karnataka has the highest female literacy rate?", "84.13%"),
        ("Work participation rate of Odisha", "41.8%"),
        ("Child sex ratio of Karnataka", "948 girls per 1,000 boys"),
        ("Decadal growth in Madhya Pradesh", "20.3%"),
    ],
)
def test_answers(question, expected, tmp_path):
    result, _ = ask(question, tools=Tools(tmp_path))
    assert result["table"][0]["result"] == expected
    saved = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert (
        saved["status"] == "complete"
        and saved["finding"]["records"] == result["records"]
    )


@pytest.mark.parametrize(
    "q",
    [
        "population 2021 Odisha",
        "literacy rate in London",
        "Pune population in Karnataka",
        "Odisha population in 2001",
        "wages in MP",
        "Population of Bengaluru city",
        "India population",
        "Population aged 8-12 in Karnataka",
        "GDP and population of MP",
        "What was the average literacy rate of MP and Karnataka?",
        "population MP vs Delhi",
        "Population of Mysuru and Odisha",
    ],
)
def test_unsupported(q, tmp_path):
    assert ask(q, tools=Tools(tmp_path))[0]["kind"] == "MISSING_DATA"


def test_scope_and_followup(tmp_path):
    r, q = ask("Odisha population", tools=Tools(tmp_path))
    assert len(r["records"][0]["evidence"]) == 3
    assert not any("tenants/mp" in s or "tenants/karnataka" in s for s in r["trace"])
    assert sum("facts/" in s for s in r["trace"]) == 1
    assert (
        ask("What about rural?", previous=q, tools=Tools(tmp_path))[0]["table"][0][
            "result"
        ]
        == "34,970,562 people"
    )
    assert (
        ask("MP population", selected="odisha", tools=Tools(tmp_path))[0]["kind"]
        == "MISSING_DATA"
    )


def test_derived(tmp_path):
    for q, expected in [
        ("compare Karnataka and Odisha population", "19,121,079"),
        ("gender gap in literacy rate of Karnataka", "14.39 percentage points"),
        ("combined population of all states", "175,696,324"),
    ]:
        assert expected in ask(q, tools=Tools(tmp_path))[0]["summary"]


def test_conflicting_read(tmp_path):
    tools = Tools(tmp_path)
    original = tools.bash

    def injected(*args):
        rows = original(*args)
        rows[0]["evidence"][0]["raw"] = "41,974,219"
        return rows

    tools.bash = injected
    r, _ = ask("Odisha population", tools=tools)
    assert r["kind"] == "CONFLICT" and "table" not in r


def test_tools(tmp_path):
    t = Tools(tmp_path)
    assert set(t.registry) == {"Read", "Write", "Edit", "Bash"}
    with pytest.raises(ValueError):
        t.read("../.env")
    with pytest.raises(ValueError):
        t.bash(
            "tenants/mp/facts/population.jsonl", "23;echo bad", 2011, "persons", "total"
        )
    with pytest.raises(ValueError):
        t.bash("/etc/passwd", "23", 2011, "persons", "total")
    assert not t.approve(t.registry["Write"], {})
    t.write('{"status":"pending"}')
    with pytest.raises(FileExistsError):
        t.write("{}")
    t.edit("{}")
    with pytest.raises(ValueError):
        t.edit("{}")


def test_model_loop_offline(tmp_path):
    class Fake:
        model = "scripted"

        def respond(self, messages, tools):
            assert len(tools) == 4
            if messages[-1]["role"] == "user":
                msg = {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "id": "1",
                            "type": "function",
                            "function": {
                                "name": "Read",
                                "arguments": '{"path":"INDEX.json"}',
                            },
                        }
                    ],
                }
            else:
                assert "Odisha" in messages[-1]["content"]
                msg = {"content": '{"question":"Population of Odisha"}'}
            return {"choices": [{"message": msg}]}

    r, _ = ask("Odisha headcount", provider=Fake(), tools=Tools(tmp_path))
    assert "If this matches" in r["summary"] and not r["records"]


def test_ui():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=15).run()
    assert not app.exception
    app.chat_input[0].set_value("Compare Karnataka and Odisha population").run()
    assert not app.exception and len(app.dataframe[0].value) == 2
    app.chat_input[0].set_value("literacy rate of Odisha").run()
    assert app.metric[0].value == "72.9%"
    app.selectbox[0].select("Karnataka").run()
    assert not app.chat_message
    app.chat_input[0].set_value("population").run()
    assert app.metric[0].value == "61,095,297 people"


def test_cutoff_tie(tmp_path):
    r, _ = ask(
        "Top 6 districts in Odisha by work participation rate", tools=Tools(tmp_path)
    )
    assert len(r["table"]) == 7
    assert {row["place"] for row in r["table"][-2:]} == {
        "Nuapada, Odisha",
        "Nabarangapur, Odisha",
    }


def test_urban_and_rural_bangalore_are_distinct(tmp_path):
    district, _ = ask("Bangalore Rural population", tools=Tools(tmp_path))
    subset, _ = ask("rural population of Bangalore", tools=Tools(tmp_path))
    assert district["records"][0]["code"] == "583"
    assert subset["records"][0]["code"] == "572"
    assert subset["records"][0]["residence"] == "rural"


def test_current_baseline_is_rejected(tmp_path):
    r, _ = ask("How many people live in Karnataka today?", tools=Tools(tmp_path))
    assert r["kind"] == "MISSING_DATA"


def test_model_respects_selected_files(tmp_path):
    t = Tools(tmp_path)
    t.selected = "odisha"
    assert not t.approve(t.registry["Read"], {"path": "tenants/mp/ontology.json"})
    assert not t.approve(t.registry["Bash"], {"path": "tenants/mp/facts/workers.jsonl"})
    assert t.approve(t.registry["Read"], {"path": "tenants/odisha/INDEX.json"})
