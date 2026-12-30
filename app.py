"""Streamlit client. Compose uses FastAPI. A standalone run can use the same handler."""

import os
from uuid import uuid4

import httpx
import streamlit as st

from agent.service import Reply, Turn

st.set_page_config(
    page_title="Census Desk", page_icon="📖", initial_sidebar_state="collapsed"
)
session = st.session_state
regions = {
    "All states": None,
    "Karnataka": "karnataka",
    "Madhya Pradesh": "mp",
    "Odisha": "odisha",
}


def clear():
    session.turns = []
    session.chat_id = str(uuid4())


if "turns" not in session:
    clear()


def submit(example=None):
    session.pending = example or session.question


def send(req):
    if url := os.environ.get("API_URL"):
        res = httpx.post(
            url + "/chat",
            json=req.model_dump(mode="json"),
            timeout=125,
            trust_env=False,
        )
        res.raise_for_status()
        return Reply.model_validate(res.json())
    from api import chat

    return chat(req)


def evidence(reply, indices):
    for i in dict.fromkeys(indices):
        claim = reply.claims[i - 1]
        st.markdown(f"**[{i}] {claim.text}**")
        for c in claim.sources:
            col = f" · column {c.column}" if c.column else ""
            st.markdown(
                f"[{c.title} · PDF p. {c.page}]({c.url}) · Markdown line {c.line}{col}"
            )
            st.text(c.snippet)


def show(reply):
    if reply.kind in ("clarify", "error"):
        st.info(reply.title)
    elif reply.kind == "conflict":
        st.warning(reply.title)
    else:
        st.markdown(f"**{reply.title}**")
    refs = []
    if reply.rows:
        table = []
        for row in reply.rows:
            refs.extend(row.sources)
            table.append(
                {
                    "Place and scope": row.label,
                    "Value": row.result,
                    "Source": " ".join(f"[{n}]" for n in row.sources),
                }
            )
        if reply.kind == "chart":
            parts = [row.label.split(" · ") for row in reply.rows]
            varying = [j for j in range(4) if j == 0 or len({p[j] for p in parts}) > 1]
            points = [
                {
                    "Place": " · ".join(p[j] for j in varying),
                    "Value": row.value,
                    "Source": entry["Source"],
                }
                for p, row, entry in zip(parts, reply.rows, table)
            ]
            st.vega_lite_chart(
                {
                    "data": {"values": points},
                    "height": max(180, 90 + 35 * len(points)),
                    "mark": {"type": "bar", "color": "#006958", "cornerRadiusEnd": 3},
                    "encoding": {
                        "y": {
                            "field": "Place",
                            "type": "nominal",
                            "sort": None,
                            "title": None,
                            "axis": {"labelLimit": 245, "labelFontSize": 13},
                        },
                        "x": {
                            "field": "Value",
                            "type": "quantitative",
                            "title": reply.unit,
                            "axis": {"tickCount": 6},
                        },
                        "tooltip": [
                            {"field": "Place"},
                            {"field": "Value"},
                            {"field": "Source"},
                        ],
                    },
                },
                width="stretch",
            )
        if len(table) == 1 and reply.kind == "lookup":
            st.metric(
                table[0]["Place and scope"] + " " + table[0]["Source"],
                table[0]["Value"],
            )
        elif len(table) <= 10:
            st.table(table, hide_index=True)
        else:
            st.dataframe(table, hide_index=True, width="stretch")
    else:
        for i, claim in enumerate(reply.claims, 1):
            st.write(f"{claim.text} [{i}]")
            refs.append(i)
    if refs:
        with st.expander("Source evidence"):
            evidence(reply, refs)
            if len(set(refs)) < len(reply.claims):
                st.caption(
                    f"Ranking checked {len(reply.claims)} source records. The full comparison is saved with the turn."
                )
                st.download_button(
                    "All ranking evidence",
                    reply.model_dump_json(indent=2),
                    file_name="evidence.json",
                    key=reply.id,
                    mime="application/json",
                )
    if any(e.get("call") == "Fallback" or "fallback" in e for e in reply.events):
        st.caption(
            "Used verified local results after model output was unavailable or invalid."
        )
    with st.expander("Agent activity"):
        st.caption(f"Saved turn · {reply.id}")
        for event in reply.events:
            st.markdown(f"**{event['call']}**")
            if "code" in event:
                st.code(event["code"], language="python")
            st.json(
                {k: v for k, v in event.items() if k not in {"call", "code"}},
                expanded=1,
            )


st.html("""<style>
[data-testid="stMainBlockContainer"] {padding-top:3.4rem;max-width:54rem}
[data-testid="stTable"] td {white-space:normal;overflow-wrap:anywhere}
[data-testid="stTable"] td:nth-child(2) {font-weight:600;color:#006958}
[data-testid="stMetricValue"] {font-size:1.65rem}
@media(max-width:600px){[data-testid="stMainBlockContainer"] {padding:3rem 1rem 5rem}h1 {font-size:1.85rem!important}}
</style>""")
st.caption("INDIA  /  2011     ·     PRIMARY CENSUS ABSTRACT")
st.title("Census Desk", anchor=False)
with st.container(horizontal=True, vertical_alignment="bottom"):
    state = st.selectbox("Geography", list(regions), on_change=clear, width="stretch")
    st.button("New chat", on_click=clear, icon=":material/add:")
region = "Odisha" if state == "All states" else state
if request := session.pop("pending", None):
    with st.spinner("Reading the Census reports…"):
        try:
            result = send(
                Turn(session=session.chat_id, question=request, state=regions[state])
            )
            session.turns.append((request, result))
        except (httpx.HTTPError, ValueError):
            st.error(
                "The API could not complete that turn. Check the service and try again."
            )
if not session.turns:
    st.write("Ask about a state or district, summarize a report, or compare figures.")
    examples = [
        f"Summarize the {region} report",
        f"Top 5 districts in {region} by female literacy rate",
        "Chart population growth in Cuttack and Puri"
        if region == "Odisha"
        else f"Chart rural and urban population of {region}",
        f"Build a table of rural and urban population in {region}",
        f"Check {region} population for inconsistencies",
    ]
    for text in examples:
        st.button(
            text,
            on_click=submit,
            args=(text,),
            width="stretch",
            icon=":material/north_east:",
        )
    st.caption(
        "2011 boundaries · selected 2001 indicators · English questions. New chat resets context. Local session files remain on disk."
    )
for question, result in session.turns:
    st.chat_message("user", avatar=":material/person:").text(question)
    with st.container(border=True):
        show(result)
st.chat_input("Ask about the census…", key="question", on_submit=submit, max_chars=500)
