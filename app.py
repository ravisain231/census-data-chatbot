"""Census Desk • grouped questions, verified records and source locations."""

import os

import streamlit as st
from dotenv import load_dotenv

from agent.answer import OpenAIProvider, ask
from census import UNITS

load_dotenv()
st.set_page_config(
    page_title="Census Desk · India 2011",
    page_icon="📖",
    initial_sidebar_state="collapsed",
)
REGIONS = {
    "All states": None,
    "Karnataka": "karnataka",
    "Madhya Pradesh": "mp",
    "Odisha": "odisha",
}
REPORTS = {
    "mp": ("Madhya Pradesh", "1F0KbrRPDNPdmROzU3fqVW8Xoew5Gqa-M"),
    "odisha": ("Odisha", "1tgBPO1zXO9EYexnlx8JOSMr52Zx9784V"),
    "karnataka": ("Karnataka", "1sWvgsa04CnwEFUjoV7az_iUyIBdo3l8F"),
}
session = st.session_state
session.setdefault("turns", [])
session.setdefault("context", None)


def clear():
    session.turns.clear()
    session.context = None


def submit(example=None):
    session.pending = example or session.question


def show_sources(records):
    with st.expander("Source evidence"):
        for record in records:
            state = REPORTS[record["state"]][0]
            st.markdown(
                f"**{state} · {record['code']}**  \n{record['metric']} · {record['year']} · {record['sex']} · {record['residence']}"
            )
            for cell in record["evidence"]:
                name, doc = REPORTS[cell["document"]]
                link = f"https://drive.google.com/file/d/{doc}/view#page={cell['pdf_page']}"
                st.markdown(
                    f"[{name} · PDF p. {cell['pdf_page']}]({link}) · `{cell['raw']}`"
                )
                st.caption(
                    f"{cell['document']}.md · line {cell['line']}, column {cell['column']} · marker {cell['page']}"
                )


def show_finding(finding):
    kind = finding["kind"]
    if kind == "MISSING_DATA":
        st.info(finding["summary"])
    elif kind == "CONFLICT":
        st.warning(finding["summary"])
    else:
        st.markdown(f"**{finding['summary']}**")
        rows = finding["table"]
        dimensions = ["year", "sex", "residence"]
        shared = [key for key in dimensions if len({r[key] for r in rows}) == 1]
        caption = " · ".join(str(rows[0][key]) for key in shared)
        if len(rows) == 1:
            st.metric(rows[0]["place"] + " · " + caption, rows[0]["result"])
        else:
            if caption:
                st.caption(caption)
            compact = [
                {
                    "Place": " · ".join(
                        [r["place"]]
                        + [str(r[k]) for k in dimensions if k not in shared]
                    ),
                    "Value": r["result"],
                }
                for r in rows
            ]
            if len(rows) <= 10:
                st.table(compact, hide_index=True)
            else:
                st.dataframe(compact, hide_index=True, width="stretch")
        n = finding["compared"]
        st.caption(f"{kind.title()} · {n} {'record' if n == 1 else 'records'} checked")
    if finding["records"]:
        show_sources(finding["records"])
    with st.expander("Agent activity"):
        st.code("\n".join(finding["trace"]), language=None, wrap_lines=True)


st.html("""<style>
[data-testid="stMainBlockContainer"] {padding-top:4rem;max-width:48rem;}
[data-testid="stTable"] td {white-space:normal;overflow-wrap:anywhere;}
[data-testid="stTable"] td:last-child {font-weight:600;color:#006958}
[data-testid="stMetricValue"] {white-space:normal;overflow-wrap:anywhere;font-size:1.55rem;}
@media(max-width:600px) {
[data-testid="stMainBlockContainer"] {padding:3.6rem 1rem 5rem;}
h1 {font-size:1.85rem !important;}
[data-testid="stMetricValue"] {font-size:1.18rem;}
[data-testid="stTable"] td {padding:.45rem;font-size:.87rem;}
}
</style>""")
st.caption("INDIA  /  2011     ·     PRIMARY CENSUS ABSTRACT")
st.title("Census Desk", anchor=False)
with st.container(horizontal=True, vertical_alignment="bottom"):
    geography = st.selectbox(
        "Geography", list(REGIONS), on_change=clear, width="stretch"
    )
    st.button("New chat", icon=":material/add:", on_click=clear)
with st.expander("Coverage and settings"):
    st.write("3 states · 110 districts · 13 indicators")
    st.caption(
        "2011 boundaries. Selected rates, shares, ratios and density are also available for 2001."
    )
    st.write(" · ".join(name.capitalize() for name in sorted(UNITS)))
    ai = False
    if os.environ.get("OPENAI_API_KEY"):
        ai = st.toggle(
            "AI question suggestions",
            help="When local parsing fails, send the question and requested context to OpenAI for a suggested rephrasing.",
        )
    st.caption(
        "Optional suggestions enabled" if ai else "Local mode · No API key needed"
    )
    st.caption(
        "New chat clears the view. Saved findings remain in the project workspace."
    )

if request := session.pop("pending", None):
    with st.spinner("Checking the census tables…"):
        finding, context = ask(
            request,
            REGIONS[geography],
            session.context,
            provider=OpenAIProvider() if ai else None,
        )
        session.turns.append((request, finding))
        if context is not None:
            session.context = context

if not session.turns:
    st.write("Ask about a state or district, or try one of these questions.")
    region = geography if REGIONS[geography] else "Karnataka"
    examples = [
        "Compare the population of Karnataka and Odisha"
        if not REGIONS[geography]
        else f"Rural and urban population of {region}",
        f"Top 5 districts in {region} by female literacy rate",
        f"Compare the sex ratio in {region} in 2001 and 2011",
    ]
    for question in examples:
        st.button(
            question,
            icon=":material/north_east:",
            on_click=submit,
            args=(question,),
            width="stretch",
        )
else:
    for question, finding in session.turns:
        st.chat_message("user", avatar=":material/person:").text(question)
        with st.container(border=True):
            show_finding(finding)

st.chat_input("Ask about the census…", key="question", on_submit=submit, max_chars=500)
