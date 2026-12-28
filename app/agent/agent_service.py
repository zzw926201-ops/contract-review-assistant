# app/agent/agent_service.py
"""合同审查 Agent 服务：create_agent + InMemorySaver 多轮记忆 + 工具调用轨迹提取"""

import json
from typing import Any, Dict, List

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver

from app.agent.tools import AGENT_TOOLS, init_services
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

        init_services(contract_service, review_service)

        self.llm = ChatOpenAI(
            api_key=config.DEEPSEEK_API_KEY,
            base_url=config.BASE_URL,
            model=config.DEEPSEEK_MODEL,
            temperature=config.DEFAULT_TEMPERATURE if temperature is None else temperature,
        )
        self.checkpointer = InMemorySaver()
        self.agent = create_agent(
            model=self.llm,
            tools=AGENT_TOOLS,
            system_prompt=AGENT_SYSTEM_PROMPT,
            checkpointer=self.checkpointer,
        )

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

    def _history_length(self, session_config: Dict[str, Any]) -> int:
        """获取当前 thread 已保存的消息数，用于只提取本轮新增轨迹"""
        try:
            state = self.agent.get_state(session_config)
            values = getattr(state, "values", None) or {}
            return len(values.get("messages") or [])
        except Exception:
            return 0

    def chat(self, session_id: str, message: str) -> Dict[str, Any]:
        session_config = {"configurable": {"thread_id": session_id}}
        prev_count = self._history_length(session_config)

        result = self.agent.invoke(
            {"messages": [{"role": "user", "content": message}]},
            config=session_config,
        )

        messages = result["messages"]
        reply = self._content_to_text(messages[-1].content)
        new_messages = messages[prev_count:] if prev_count <= len(messages) else messages
        trace = self._extract_trace(new_messages)

        return {
            "reply": reply,
            "trace": trace,
            "session_id": session_id,
        }
