"""Run one live customer support request with the configured provider."""

from time import perf_counter

from flowpilot.llm.client import LLMClient
from flowpilot.llm.exceptions import LLMError


def main() -> None:
    try:
        with LLMClient.live() as client:
            start = perf_counter()
            response = client.chat(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是一名企业客户服务助手，请简洁分析客户诉求，"
                            "判断紧急程度，并给出处理建议。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            "我们公司昨天购买了100个企业账号，"
                            "但是今天有30名员工无法登录系统，"
                            "已经严重影响正常办公，请尽快解决。"
                        ),
                    },
                ]
            )
            elapsed = perf_counter() - start
    except LLMError as error:
        raise SystemExit(str(error)) from None

    usage = response.usage
    print(f"模型名称：{response.model}")
    print(f"模型回复：{response.content}")
    print(f"输入 Token：{usage.prompt_tokens if usage else '未提供'}")
    print(f"输出 Token：{usage.completion_tokens if usage else '未提供'}")
    print(f"总 Token：{usage.total_tokens if usage else '未提供'}")
    print(f"请求耗时：{elapsed:.2f} 秒")


if __name__ == "__main__":
    main()
