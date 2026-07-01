"""
LangGraph MCP Agent — Streamlit chat app
=========================================

A ReAct (Reasoning + Acting) agent built with LangChain + LangGraph that talks
to a Couchbase database through the Model Context Protocol (MCP).

The agent is created with `langgraph.prebuilt.create_react_agent`. Its tools are
NOT hand-written — they are discovered dynamically from an MCP server
(`mcp-server-couchbase`) via `langchain-mcp-adapters`. This means the same code
would work against any MCP server just by changing the connection config.

Run locally:
    streamlit run app.py
"""

import asyncio
import os

import streamlit as st
from dotenv import load_dotenv
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

load_dotenv()

# --------------------------------------------------------------------------- #
# Page setup
# --------------------------------------------------------------------------- #
st.set_page_config(
    page_title="LangGraph MCP Agent · Couchbase",
    page_icon="🪷",
    layout="wide",
)

st.title("🪷 LangGraph ReAct Agent — Couchbase via MCP")
st.caption(
    "A LangChain + LangGraph ReAct agent that reasons over a Couchbase database "
    "using tools served through the Model Context Protocol (MCP)."
)


# --------------------------------------------------------------------------- #
# Sidebar — configuration
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.header("⚙️ Configuration")

    st.subheader("LLM")
    openai_api_key = st.text_input(
        "OpenAI API Key",
        value=os.getenv("OPENAI_API_KEY", ""),
        type="password",
        help="Used by the ReAct agent as its reasoning engine.",
    )
    model_name = st.selectbox(
        "Model",
        ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1"],
        index=0,
    )

    st.divider()
    st.subheader("Couchbase (MCP server)")
    cb_connection_string = st.text_input(
        "Connection string",
        value=os.getenv("CB_CONNECTION_STRING", "couchbases://cb.example.cloud.couchbase.com"),
        help="e.g. couchbases://cb.<id>.cloud.couchbase.com for Capella.",
    )
    cb_username = st.text_input("Username", value=os.getenv("CB_USERNAME", ""))
    cb_password = st.text_input(
        "Password", value=os.getenv("CB_PASSWORD", ""), type="password"
    )
    cb_bucket = st.text_input("Bucket name", value=os.getenv("CB_BUCKET_NAME", ""))
    read_only = st.toggle(
        "Read-only query mode",
        value=True,
        help="Blocks the agent from running mutating N1QL statements. Recommended.",
    )

    st.divider()
    st.caption(
        "The Couchbase MCP server is launched over stdio. Install it with "
        "`pip install mcp-server-couchbase` or point `CB_MCP_COMMAND` at your own."
    )


# --------------------------------------------------------------------------- #
# Agent construction
# --------------------------------------------------------------------------- #
def build_mcp_config() -> dict:
    """Config for the Couchbase MCP server, launched over stdio."""
    command = os.getenv("CB_MCP_COMMAND", "mcp-server-couchbase")
    return {
        "couchbase": {
            "command": command,
            "args": [],
            "transport": "stdio",
            "env": {
                "CB_CONNECTION_STRING": cb_connection_string,
                "CB_USERNAME": cb_username,
                "CB_PASSWORD": cb_password,
                "CB_BUCKET_NAME": cb_bucket,
                "READ_ONLY_QUERY_MODE": "true" if read_only else "false",
            },
        }
    }


async def create_agent():
    """Discover MCP tools and wire them into a LangGraph ReAct agent."""
    llm = ChatOpenAI(model=model_name, temperature=0, api_key=openai_api_key)
    client = MultiServerMCPClient(build_mcp_config())
    tools = await client.get_tools()
    agent = create_react_agent(llm, tools)
    return agent, tools


async def run_agent(agent, question: str) -> str:
    result = await agent.ainvoke({"messages": [{"role": "user", "content": question}]})
    return result["messages"][-1].content


# --------------------------------------------------------------------------- #
# Chat UI
# --------------------------------------------------------------------------- #
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask a question about your Couchbase data…")

if prompt:
    if not openai_api_key:
        st.error("Please provide an OpenAI API key in the sidebar.")
        st.stop()

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Reasoning + querying Couchbase via MCP…"):
            try:
                agent, tools = asyncio.run(create_agent())
                with st.sidebar:
                    st.success(f"Loaded {len(tools)} MCP tools: "
                               + ", ".join(t.name for t in tools))
                answer = asyncio.run(run_agent(agent, prompt))
            except Exception as exc:  # noqa: BLE001
                answer = f"⚠️ Error: {exc}"
            st.markdown(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer})
