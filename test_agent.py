# test_agent.py —— 合同审查 Agent 独立测试（真实调用 config 中的 DeepSeek 配置）
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.agent.agent_service import AgentService
from app.config import config


if __name__ == "__main__":
    if not config.validate():
        raise SystemExit("DEEPSEEK_API_KEY 未配置，请检查项目根目录 .env")

    print(f"模型：{config.DEEPSEEK_MODEL}  base_url：{config.BASE_URL}")
    service = AgentService()

    session_id = "test_agent_contract_001"
    queries = [
        "现在有哪些已上传的合同？",
        "帮我看看采购合同_示例.txt 里关于付款和违约责任的条款",
        "检索“违约金过高”相关的法规依据",
        "采购合同_示例.txt 的审查结果里有哪些高风险点？",
        "计算 100000*0.0005*30 等于多少？",
        "请对采购合同_示例.txt（合同ID 7734c6560627）进行全面审查并生成审查报告",
    ]

    for q in queries:
        print("\n" + "=" * 60)
        print("用户：", q)
        result = service.chat(session_id=session_id, message=q)
        print("Agent：", result["reply"])
        print("工具轨迹：")
        for item in result["trace"]:
            if item["step"] == "tool_call":
                print(f"  - 调用 {item['tool']} 参数 {item['args']}")
            else:
                print(f"    -> 结果 {item['content'][:160]}")
