"""Ask: questions in plain English, answered by a model that writes the SQL."""

import os

import streamlit as st

import agent
from ui import common as C

LIMIT = int(os.environ.get("FACILITY_ASK_LIMIT", "20"))

st.title("Ask in plain English")

if not C.anthropic_key_available():
    st.info(
        "Asking in plain English needs an Anthropic API key, and this copy of the "
        "dashboard has none. Every answer is a SQL query, so you can get the same "
        "answers on the SQL page, starting from its examples. To ask in plain "
        "English, run the dashboard on your own machine with your own key: see "
        f"the [contributor guide]({C.DOCS_URL}/CONTRIBUTING.md)."
    )
    st.stop()

st.markdown(
    "The model writes SQL; the database produces every number. Each answer shows "
    "the queries it ran, so you can check them. The model reads the guide on the "
    "*Data dictionary* page and is told to say when a count is unreliable."
)


@st.cache_resource(show_spinner=False)
def client():
    return agent.build_client()


def show_queries(queries):
    if not queries:
        return
    label = f"SQL run ({len(queries)} quer{'y' if len(queries) == 1 else 'ies'})"
    with st.expander(label):
        for i, q in enumerate(queries, 1):
            st.code(q["sql"], language="sql")
            if q["error"]:
                st.warning(
                    f"Query {i} failed, and the model then rewrote it: {q['error']}"
                )
            elif q["df"] is not None and len(q["df"]):
                C.show_result(q["df"], f"answer_{id(q)}_{i}")


st.session_state.setdefault("messages", [])  # what the model sees
st.session_state.setdefault("turns", [])  # what is shown: (role, text, queries)
asked = sum(1 for role, *_ in st.session_state.turns if role == "user")

if not st.session_state.turns:
    st.markdown("**Try one of these**")
    starters = [
        "Which states have the most facilities?",
        "How many CHCs are there in Odisha, and how does that compare with the audit?",
        "Public vs private split in Bihar",
        "Which facilities in Dhamtari do two or more sources list?",
        "What did the CAG audit find at the district hospital of Balod?",
        "Blood banks vs blood storage units by state",
    ]
    cols = st.columns(3)
    for i, starter in enumerate(starters):
        if cols[i % 3].button(starter, key=f"starter_{i}", width="stretch"):
            st.session_state["pending"] = starter
            st.rerun()

for role, text, queries in st.session_state.turns:
    with st.chat_message(role):
        st.markdown(text)
        show_queries(queries)

if asked >= LIMIT:
    st.info(
        f"That is {LIMIT} questions this session, the limit on this copy. Reload "
        "the page to start again, or use the SQL page."
    )
    st.stop()

prompt = st.chat_input("e.g. how many 24x7 facilities are in Bihar?")
prompt = st.session_state.pop("pending", None) or prompt
if prompt:
    st.session_state.turns.append(("user", prompt, []))
    with st.chat_message("user"):
        st.markdown(prompt)
    messages = st.session_state.messages + [{"role": "user", "content": prompt}]
    with st.chat_message("assistant"):
        with st.spinner("Querying…"):
            try:
                text, messages, queries = agent.answer(client(), messages)
            except Exception as e:
                text, queries = f"**The request failed:** {e}", []
                messages = st.session_state.messages
        st.markdown(text)
        show_queries(queries)
    st.session_state.messages = messages
    st.session_state.turns.append(("assistant", text, queries))
    st.caption(f"{LIMIT - asked - 1} questions left in this session.")
