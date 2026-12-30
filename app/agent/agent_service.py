# app/agent/agent_service.py
"""合同审查 Agent 服务：按账号隔离工具 + 多轮记忆 + 工具调用轨迹提取

记忆策略：
- 进程内使用 LangGraph InMemorySaver 保存每个会话 thread 状态；
- 调用方（/api/agent/chat）把 SQLite 中的历史消息作为 history 传入：
  当线程在内存中尚无状态（例如后端重启后）时，自动用历史消息重新播种上下文，
  从而实现同一账号用历史问答继续追问。
"""

import json
from typing import Any, Dict, List, Optional

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

from app.agent.tools import build_agent_tools, init_services
from app.config import config
from app.prompts.agent_prompts import AGENT_SYSTEM_PROMPT


class AgentService:
    """合同审查 Agent 服务：封装 create_agent + 轨迹提取"""

    def __init__(
        self,
        contract_service=None,
        review_service=None,
        temperature: float | None = None,
    ):
        # 未传入服务时按项目配置自行创建（便于 test_agent.py 独立运行）
        if contract_service is None:
            try:
                from app.services.contract_service import ContractService

                contract_service = ContractService()
            except Exception as e:  # pragma: no cover
                print(f"⚠️ Agent 合同服务初始化失败: {e}")
        if review_service is None and config.validate():
            try:
                from app.services.review_service import ReviewService

                review_service = ReviewService(
                    api_key=config.DEEPSEEK_API_KEY,
                    base_url=config.BASE_URL,
                    model=config.DEEPSEEK_MODEL,
                )
            except Exception as e:  # pragma: no cover
                print(f"⚠️ Agent 审查服务初始化失败: {e}")

        self.contract_service = contract_service
        self.review_service = review_service
        init_services(contract_service, review_service)

        self.llm = ChatOpenAI(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.BASE_URL,
            model=config.DEEPSEEK_MODEL,
            temperature=config.DEFAULT_TEMPERATURE if temperature is None else temperature,
        )
        self.checkpointer = InMemorySaver()
        # 每个账号一个绑定了 owner 过滤的 Agent（工具闭包携带 owner_id）
        self._agents: Dict[str, Any] = {}
        # 兼容旧代码：不绑定账号的 Agent
        self.agent = self._get_agent(None)

    def _get_agent(self, owner_id: Optional[str]):
        key = owner_id if owner_id is not None else "__all__"
        agent = self._agents.get(key)
        if agent is None:
            tools = build_agent_tools(
                self.contract_service,
                self.review_service,
                owner_id=owner_id,
            )
            agent = create_agent(
                model=self.llm,
                tools=tools,
                system_prompt=AGENT_SYSTEM_PROMPT,
                checkpointer=self.checkpointer,
            )
            self._agents[key] = agent
            if owner_id is None and getattr(self, "agent", None) is None:
                self.agent = agent
        return agent

    @staticmethod
    def _content_to_text(content: Any) -> str:
        """把消息 content（字符串或内容块列表）统一转成可读文本"""
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts = []
            for block in content:
                if isinstance(block, dict):
                    parts.append(str(block.get("text", block)))
                else:
                    parts.append(str(block))
            return "\n".join(parts)
        try:
            return json.dumps(content, ensure_ascii=False)
        except Exception:
            return str(content)

    def _extract_trace(self, messages: List[Any]) -> List[Dict[str, Any]]:
        """从 Agent 返回的消息里提取工具调用轨迹"""
        trace = []
        for msg in messages:
            msg_type = getattr(msg, "type", "")

            if msg_type == "ai" and getattr(msg, "tool_calls", None):
                for tc in msg.tool_calls:
                    trace.append(
                        {
                            "step": "tool_call",
                            "tool": tc.get("name", ""),
                            "args": tc.get("args", {}),
                        }
                    )

            elif msg_type == "tool":
                content = self._content_to_text(getattr(msg, "content", ""))
                trace.append(
                    {
                        "step": "tool_result",
                        "tool": getattr(msg, "name", ""),
                        "content": content[:300],
                    }
                )

        return trace

    def _history_length(self, agent, session_config: Dict[str, Any]) -> int:
        """获取当前 thread 已保存的消息数，用于只提取本轮新增轨迹"""
        try:
            state = agent.get_state(session_config)
            values = getattr(state, "values", None) or {}
            return len(values.get("messages") or [])
        except Exception:
            return 0

    def delete_session(self, session_id: str) -> None:
        """删除会话时清理内存中的对话状态"""
        try:
            self.checkpointer.delete_thread(session_id)
        except Exception:
            pass

    def chat(
        self,
        session_id: str,
        message: str,
        user_id: Optional[str] = None,
        history: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        agent = self._get_agent(user_id)
        session_config = {"configurable": {"thread_id": session_id}}
        prev_count = self._history_length(agent, session_config)

        messages_input: List[Dict[str, str]] = []
        # 内存中无该会话状态（首次对话 / 后端重启后）→ 用数据库历史消息播种上下文
        if prev_count == 0 and history:
            for item in history:
                role = item.get("role")
                content = item.get("content") or ""
                if role in ("user", "assistant") and content:
                    messages_input.append({"role": role, "content": content})
        messages_input.append({"role": "user", "content": message})

        result = agent.invoke({"messages": messages_input}, config=session_config)

        messages = result["messages"]
        reply = self._content_to_text(messages[-1].content)
        new_messages = messages[prev_count:] if prev_count <= len(messages) else messages
        trace = self._extract_trace(new_messages)

        return {
            "reply": reply,
            "trace": trace,
            "session_id": session_id,
        }
