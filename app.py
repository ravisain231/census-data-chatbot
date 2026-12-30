"""Census Desk. Chat session and input adapted from streamlit/chatbot-template."""

import os

import streamlit as st
from dotenv import load_dotenv

from agent.answer import OpenAIProvider, ask
from census import UNITS

load_dotenv()
st.set_page_config(page_title="Census Desk · India 2011", page_icon="📖")
STATES = {
    "All states": None,
    "Karnataka": "karnataka",
    "Madhya Pradesh": "mp",
    "Odisha": "odisha",
}
DOCS = {
    "karnataka": ("Karnataka", "1sWvgsa04CnwEFUjoV7az_iUyIBdo3l8F"),
    "mp": ("Madhya Pradesh", "1F0KbrRPDNPdmROzU3fqVW8Xoew5Gqa-M"),
    "odisha": ("Odisha", "1tgBPO1zXO9EYexnlx8JOSMr52Zx9784V"),
}


def reset():
    st.session_state.messages = []
    st.session_state.previous = None


def display(result):
    if result["kind"] == "MISSING_DATA":
        st.info(result["summary"])
    elif result["kind"] == "CONFLICT":
        st.warning(result["summary"])
    else:
        st.markdown("**" + result["summary"] + "**")
        rows = result["table"]
        if len(rows) == 1:
            r = rows[0]
            st.metric(
                f"{r['place']}  ·  {r['year']}  ·  {r['sex']}  ·  {r['residence']}",
                r["result"],
            )
        else:
            st.dataframe(rows, hide_index=True, width="stretch")
        st.caption(
            f"{result['kind']}    /    {result['compared']} records checked    /    Primary Census Abstract"
        )
    if result["records"]:
        with st.expander("Source evidence"):
            for f in result["records"]:
                st.markdown(
                    f"**{DOCS[f['state']][0]} · code {f['code']}** · {f['metric']} · {f['year']} · {f['sex']} · {f['residence']}"
                )
                for e in f["evidence"]:
                    name, file = DOCS[e["document"]]
                    st.markdown(
                        f"[{name} · PDF p. {e['pdf_page']}](https://drive.google.com/file/d/{file}/view#page={e['pdf_page']})  ·  `{e['raw']}`  ·  {e['document']}.md line {e['line']}, column {e['column']} (marker {e['page']})"
                    )
    with st.expander("Agent activity"):
        st.code("\n".join(result["trace"]), language=None, wrap_lines=True)


if "messages" not in st.session_state:
    reset()
with st.sidebar:
    st.markdown("### Census Desk")
    st.caption("INDIA   /   PRIMARY CENSUS ABSTRACT")
    state = st.selectbox("Geography", list(STATES), on_change=reset)
    st.button(
        "New conversation", on_click=reset, width="stretch", icon=":material/add:"
    )
    st.divider()
    st.markdown("**Coverage**")
    st.write("3 states · 110 districts")
    st.caption(
        "2011 boundaries. Selected rates, shares, ratios and density also cover 2001."
    )
    with st.expander("13 indicators"):
        for name, unit in UNITS.items():
            st.caption(f"{name.capitalize()} · {unit}")
    ai = False
    if os.getenv("OPENAI_API_KEY"):
        ai = st.toggle(
            "AI question suggestions",
            value=False,
            help="When local parsing fails, send the question and requested context to OpenAI for a suggested rephrasing.",
        )
    st.caption("Optional model enabled" if ai else "Local mode · No API key required")
    st.caption("Findings are saved locally. New conversation clears the chat view.")

st.caption("CENSUS OF INDIA     /     2011")
st.title("Explore the census")
prompt = None
if not st.session_state.messages:
    st.write(
        "Look up a district, compare states or rank districts. Open any answer to inspect its sources."
    )
    place = state if STATES[state] else "Karnataka"
    examples = [
        "Compare the population of Karnataka and Odisha"
        if not STATES[state]
        else f"Rural and urban population of {place}",
        f"Top 5 districts in {place} by female literacy rate",
        f"Compare the sex ratio in {place} in 2001 and 2011",
    ]
    for example in examples:
        if st.button(example, icon=":material/north_east:", width="stretch"):
            prompt = example

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            st.text(message["content"])
        else:
            display(message["content"])

typed = st.chat_input("Ask about population, literacy, workers…", max_chars=500)
if typed or prompt:
    prompt = typed or prompt
    with st.spinner("Checking the tables…"):
        result, query = ask(
            prompt,
            STATES[state],
            st.session_state.previous,
            provider=OpenAIProvider() if ai else None,
        )
    if query:
        st.session_state.previous = query
    st.session_state.messages.extend(
        [{"role": "user", "content": prompt}, {"role": "assistant", "content": result}]
    )
    st.rerun()
