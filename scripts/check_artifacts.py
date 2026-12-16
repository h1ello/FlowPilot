"""Inspect only the two build outputs for this project's current version."""

import tarfile
import tomllib
import zipfile
from pathlib import Path, PurePosixPath


def verify(names: list[str]) -> None:
    for item in names:
        path = PurePosixPath(item)
        if (
            path.name.startswith(".env")
            and path.name != ".env.example"
            or ".flowpilot" in path.parts
            or path.suffix in {".db", ".pem", ".key", ".sqlite", ".sqlite3"}
        ):
            raise ValueError(f"Unexpected private file in distribution: {path.name}")
    for asset in (
        "flowpilot/ui/index.html",
        "flowpilot/ui/app.js",
        "flowpilot/ui/app.css",
        "flowpilot/kb/KB-101.md",
        "LICENSE",
    ):
        if not any(name.endswith(asset) for name in names):
            raise ValueError(f"Missing asset: {asset}")


if __name__ == "__main__":
    project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf8"))[
        "project"
    ]
    version = project["version"]
    with zipfile.ZipFile(f"dist/flowpilot-{version}-py3-none-any.whl") as wheel:
        verify(wheel.namelist())
    with tarfile.open(f"dist/flowpilot-{version}.tar.gz") as source:
        verify(source.getnames())
    print(f"Verified {version} source and wheel contents.")
