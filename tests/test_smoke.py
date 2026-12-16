import subprocess
import sys

import flowpilot


def test_import() -> None:
    assert flowpilot.__name__ == "flowpilot"


def test_module_cli() -> None:
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "flowpilot"],
        capture_output=True,
        encoding="utf-8",
        check=True,
        timeout=10,
    )
    assert result.stdout.strip() == "FlowPilot 启动成功了✌️ ✌️ ✌️"
