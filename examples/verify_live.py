"""Opt-in provider check using only synthetic inputs. Never prints response text."""

import argparse
import json
import logging
import os
from pathlib import Path

from flowpilot.llm.client import LLMClient
from flowpilot.llm.exceptions import LLMError
from flowpilot.support import TicketRun


def reserve() -> None:
    folder = Path(".flowpilot/live-0.1")
    folder.mkdir(parents=True, exist_ok=True)
    for slot in range(6):
        try:
            (folder / str(slot)).touch(exist_ok=False)
            return
        except FileExistsError:
            continue
    raise LLMError("Verification request budget exhausted.")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--invoice",
        action="store_true",
        help="Run only the synthetic invoice tool workflow",
    )
    options = parser.parse_args()
    logging.disable(logging.CRITICAL)
    os.environ.update(LANGSMITH_TRACING="false", LANGCHAIN_TRACING_V2="false")
    with LLMClient.live(reserve=reserve, deepseek_only=True) as client:
        try:
            if not options.invoice:
                client.chat([{"role": "user", "content": "Reply with OK."}])
            ticket = (
                "如何申请企业发票？"
                if options.invoice
                else "30 名员工无法登录系统，请协助处理。"
            )
            state = TicketRun(client).start(ticket)
            print("Review status:", state["status"])
            print("Tool calls:", sum(m["role"] == "tool" for m in state["messages"]))
            if state["status"] != "pending":
                raise SystemExit("No supported draft.")
        finally:
            print(
                json.dumps(client.metrics, ensure_ascii=True).replace(
                    client.config.api_key, "***"
                )
            )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        causes = []
        while error is not None and len(causes) < 8:
            causes.append(type(error).__name__)
            error = error.__cause__ or error.__context__
        raise SystemExit(" / ".join(causes)) from None
