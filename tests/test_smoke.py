import subprocess
import sys

import flowpilot


def test_import() -> None:
    assert flowpilot.__name__ == "flowpilot"


def test_module_cli() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "flowpilot"],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    assert result.stdout.strip() == "FlowPilot is installed."
