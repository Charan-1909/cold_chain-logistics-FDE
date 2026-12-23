import logging
import os
import sys
from pathlib import Path
from typing import Annotated, TypedDict

from dotenv import load_dotenv
from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

logger = logging.getLogger(__name__)

# ==========================================
# 1. SETUP & PATH RESOLUTION
# ==========================================
script_dir = Path(__file__).resolve().parent
project_root = script_dir.parents[0]

if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

load_dotenv(project_root / ".env")

from src.agent_tools import (
    fetch_corridor_conditions,
    query_telemetry_db,
    search_compliance_sop,
)


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]


# ==========================================
# 2. FACTORY INITIALIZATION: AGENT REASONER LLM
# ==========================================
raw_llm_setting = os.getenv("AGENT_LLM") or os.getenv("Agent_llm") or "DEEPSEEK"
AGENT_LLM_SETTING = raw_llm_setting.strip().upper()

if AGENT_LLM_SETTING == "OPENAI":
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not openai_key:
        raise RuntimeError("OPENAI_API_KEY is not set in environment or .env.")
    openai_model = os.getenv("OPENAI_MODEL", "gpt-4o").strip()
    print(f"🤖 Brain Mode: Utilizing Cloud OpenAI Reasoner ({openai_model})...")
    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(model=openai_model, api_key=openai_key, temperature=0)

elif AGENT_LLM_SETTING == "DEEPSEEK":
    deepseek_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not deepseek_key:
        raise RuntimeError("DEEPSEEK_API_KEY is not set in environment or .env.")
    deepseek_model = os.getenv("DEEPSEEK_MODEL", "deepseek-flash").strip()
    deepseek_base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").strip()
    print(f"🐳 Brain Mode: Utilizing DeepSeek Cloud Reasoner ({deepseek_model})...")
    from langchain_openai import ChatOpenAI

    llm = ChatOpenAI(
        model=deepseek_model,
        api_key=deepseek_key,
        base_url=deepseek_base_url,
        temperature=0,
        max_tokens=2048,
    )

elif AGENT_LLM_SETTING == "OLLAMA":
    ollama_model = os.getenv("OLLAMA_MODEL", "qwen2.5:7b").strip()
    ollama_base_url = os.getenv(
        "OLLAMA_BASE_URL",
        os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434"),
    ).strip()
    print(f"🤗 Brain Mode: Local Ollama ({ollama_model}) @ {ollama_base_url}...")
    from langchain_ollama import ChatOllama

    llm = ChatOllama(
        model=ollama_model,
        base_url=ollama_base_url,
        temperature=0,
        num_predict=1024,
    )

else:
    raise ValueError(
        f"Unsupported AGENT_LLM='{AGENT_LLM_SETTING}'. Expected OPENAI, DEEPSEEK, or OLLAMA."
    )

fde_tools = [query_telemetry_db, fetch_corridor_conditions, search_compliance_sop]
llm_with_tools = llm.bind_tools(fde_tools)


# ==========================================
# 3. GRAPH ARCHITECTURE ASSEMBLY
# ==========================================
def reasoning_node(state: AgentState):
    messages = state["messages"]
    if messages and messages[-1].type == "tool":
        tool_msg = messages[-1]
        logger.info("Tool output received: name=%s", getattr(tool_msg, "name", "unknown"))

    response = llm_with_tools.invoke(messages)
    if getattr(response, "tool_calls", None):
        for call in response.tool_calls:
            logger.info(
                "Tool call requested: name=%s args=%s",
                call.get("name"),
                call.get("args"),
            )
    return {"messages": [response]}


print("⚙️ Compiling LangGraph FDE Orchestrator...")
graph_builder = StateGraph(AgentState)
graph_builder.add_node("reasoner", reasoning_node)
graph_builder.add_node("tools", ToolNode(fde_tools))

graph_builder.add_edge(START, "reasoner")
graph_builder.add_conditional_edges("reasoner", tools_condition)
graph_builder.add_edge("tools", "reasoner")

fde_agent = graph_builder.compile(checkpointer=MemorySaver())


# ==========================================
# 4. CHAT LOOP TESTING PANEL
# ==========================================
def load_system_prompt() -> SystemMessage:
    prompt_path = project_root / "src" / "prompts" / "system_prompt.txt"
    try:
        system_instructions = prompt_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        print(f"Warning: Could not find {prompt_path}; using fallback prompt.")
        system_instructions = "You are a helpful cold-chain logistics AI assistant."
    return SystemMessage(content=system_instructions)


if __name__ == "__main__":
    print("\n" + "=" * 55)
    print("🚀 FDE Supply Chain Orchestrator State Machine Online")
    print(
        f"   Configured Execution: [LLM: {AGENT_LLM_SETTING}] -> "
        f"[Embeddings: {os.getenv('EMBEDDINGS_MODEL') or os.getenv('Embeddings_model', 'LOCAL')}]"
    )
    print("=" * 55 + "\n")

    thread_config = {"configurable": {"thread_id": "production_test_1"}}
    existing_state = fde_agent.get_state(thread_config)
    if not existing_state.values.get("messages"):
        fde_agent.invoke({"messages": [load_system_prompt()]}, config=thread_config)

    while True:
        user_input = input("\nDispatcher > ").strip()
        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            break

        events = fde_agent.stream(
            {"messages": [("user", user_input)]},
            config=thread_config,
            stream_mode="updates",
        )
        for event in events:
            for node_name, node_state in event.items():
                if node_name == "tools":
                    print("   [System] 🔄 Retrieving external data elements via ToolNode...")
                elif node_name == "reasoner":
                    latest_msg = node_state["messages"][-1]
                    if latest_msg.content:
                        print(f"\n🤖 FDE Agent:\n{latest_msg.content}")