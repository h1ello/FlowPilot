"""Run the installation check or review a fictional ticket."""

import argparse
import json
import sys
from contextlib import nullcontext


def main() -> None:
    if (
        sys.platform == "win32"
        and sys.stdout is sys.__stdout__
        and not sys.stdout.isatty()
    ):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="flowpilot")
    commands = parser.add_subparsers(dest="command")
    serve = commands.add_parser("serve", help="Start the local ticket workbench")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--data-dir", default=".flowpilot")
    serve.add_argument("--team", action="store_true", help="Require team credentials")
    listener = commands.add_parser("feishu-listen", help="Receive group mentions")
    listener.add_argument("--data-dir", required=True)
    listener.add_argument("--tenant", required=True)
    member = commands.add_parser("member", help="Create or update a local account")
    member.add_argument("tenant")
    member.add_argument("name")
    member.add_argument("role", choices=("operator", "reviewer"))
    member.add_argument("--data-dir", default=".flowpilot")
    evaluation = commands.add_parser(
        "eval", help="Run offline workflow regression cases"
    )
    evaluation.add_argument("--format", choices=["json", "markdown"], default="json")
    benchmark = commands.add_parser(
        "holdout", help="Measure retrieval on independent documents"
    )
    benchmark.add_argument(
        "--mode", choices=["bm25", "vector", "hybrid", "all"], default="bm25"
    )
    for operation in ("recover", "prune"):
        maintenance = commands.add_parser(operation, help="Local workspace maintenance")
        maintenance.add_argument("--data-dir", default=".flowpilot")
        maintenance.add_argument("--tenant")
        if operation == "prune":
            maintenance.add_argument("--days", type=int, required=True)
            maintenance.add_argument("--apply", action="store_true")
    backup = commands.add_parser("backup", help="Snapshot a stopped workspace")
    backup.add_argument("--data-dir", default=".flowpilot")
    backup.add_argument("--tenant")
    backup.add_argument("--destination", required=True)
    backup.add_argument(
        "--offline", action="store_true", help="Confirm all writers stopped"
    )
    verify = commands.add_parser("verify-backup", help="Check a workspace snapshot")
    verify.add_argument("--snapshot", required=True)
    restore = commands.add_parser("restore-backup", help="Restore into a new workspace")
    restore.add_argument("--snapshot", required=True)
    restore.add_argument("--destination", required=True)
    demo = commands.add_parser("demo", help="Review a fictional support reply")
    demo.add_argument("--ticket", default="30 名员工无法登录系统，已影响正常办公。")
    demo.add_argument("--live", action="store_true", help="Send to configured LLM")
    demo.add_argument("--decision", choices=["approve", "reject"])
    args = parser.parse_args()
    if args.command == "feishu-listen":
        from pathlib import Path

        from flowpilot.feishu import listen

        try:
            listen(Path(args.data_dir), args.tenant)
        except ImportError:
            parser.error(
                "Install the feishu extra: python -m pip install -e '.[feishu]'"
            )
        except KeyboardInterrupt:
            return
        except Exception as error:
            parser.error(
                f"Feishu listener failed ({type(error).__name__}). Check team, "
                "connector settings and network."
            )
        return
    if args.command in {"backup", "verify-backup", "restore-backup"}:
        import sqlite3
        from pathlib import Path

        from flowpilot.identity import tenant_dir
        from flowpilot.snapshot import backup, restore, verify

        try:
            if args.command == "backup":
                if not args.offline:
                    parser.error("Stop every writer and pass --offline to confirm.")
                root = Path(args.data_dir)
                if args.tenant:
                    root = tenant_dir(root, args.tenant)
                report = backup(root, Path(args.destination))
            elif args.command == "verify-backup":
                report = verify(Path(args.snapshot))
            else:
                report = restore(Path(args.snapshot), Path(args.destination))
        except ValueError as exc:
            if isinstance(exc, json.JSONDecodeError):
                parser.error("Invalid snapshot manifest.")
            parser.error(str(exc))
        except (sqlite3.Error, OSError):
            parser.error("Snapshot I/O or database check failed.")
        print(json.dumps(report, ensure_ascii=False))
        return
    if args.command in {"recover", "prune"}:
        from pathlib import Path

        from flowpilot.delivery import recover
        from flowpilot.identity import tenant_dir
        from flowpilot.retention import prune
        from flowpilot.store import Store

        root = Path(args.data_dir)
        if (root / "members.db").exists() and not args.tenant:
            parser.error("Specify --tenant for team maintenance.")
        try:
            if args.tenant:
                root = tenant_dir(root, args.tenant)
            if not (root / "tickets.db").is_file():
                parser.error("Workspace does not exist.")
            store = Store(root)
            report = (
                recover(store)
                if args.command == "recover"
                else prune(store, args.days, apply=args.apply)
            )
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(report))
        return
    if args.command == "member":
        from getpass import getpass
        from pathlib import Path

        from flowpilot.identity import Principal, provision

        if not sys.stdin.isatty():
            parser.error("Use an interactive terminal to set the password.")
        password = getpass("New password: ")
        if password != getpass("Confirm password: "):
            parser.error("Passwords do not match.")
        try:
            provision(
                Path(args.data_dir),
                Principal(args.tenant, args.name, args.role),
                password,
            )
        except ValueError as exc:
            parser.error(str(exc))
        print("Account saved.")
        return
    if args.command == "holdout":
        from flowpilot.holdout import holdout_report

        result = (
            {mode: holdout_report(mode) for mode in ("bm25", "vector", "hybrid")}
            if args.mode == "all"
            else holdout_report(args.mode)
        )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    if args.command == "serve":
        from pathlib import Path

        import uvicorn

        from flowpilot.web import create_app

        root = Path(args.data_dir)
        if args.team and not (root / "members.db").is_file():
            parser.error("Create a reviewer with the member command first.")
        uvicorn.run(create_app(root, team=args.team), host="127.0.0.1", port=args.port)
        return
    if args.command == "demo" and args.live and args.decision is not None:
        parser.error("Review a live draft interactively before deciding.")
    if args.command is None:
        print("FlowPilot 启动成功了✌️ ✌️ ✌️")
        return
    if args.command == "eval":
        from flowpilot.evaluation import markdown, timed_report

        report = timed_report()
        print(
            markdown(report)
            if args.format == "markdown"
            else json.dumps(report, indent=2)
        )
        if (
            report["passed"] != report["cases"]
            or report["retrieval"]["recall_at_3"] < 0.9
        ):
            raise SystemExit(1)
        return

    from flowpilot.agent import StepLimitError
    from flowpilot.llm.client import LLMClient
    from flowpilot.llm.exceptions import LLMError
    from flowpilot.support import DemoModel, TicketRun

    try:
        with LLMClient.live() if args.live else nullcontext(DemoModel()) as model:
            run = TicketRun(model)
            state = run.start(args.ticket)
    except (LLMError, ValueError, StepLimitError) as error:
        raise SystemExit(str(error)) from None

    print("Model:", "live" if args.live else "offline fixture")
    print("Ticket:", args.ticket)
    for message in state["messages"]:
        for call in message.get("tool_calls", []):
            print("Tool:", call["function"]["name"])
    if state["status"] == "pending":
        print("Draft:", state["draft"])
        decision = args.decision
        if decision is None and sys.stdin.isatty():
            decision = input("Type approve to add to the simulated outbox: ").strip()
        if decision is not None:
            state = run.decide(decision == "approve")
    print("Status:", state["status"])
    print("Simulated outbox:", len(run.outbox))


if __name__ == "__main__":
    main()
