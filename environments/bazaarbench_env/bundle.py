"""Copy the environment and everything it needs into one folder that can be published.

    python environments/bazaarbench_env/bundle.py ~/bazaarbench-hub

BazaarBench is not on a package index, so the published package carries its code and tasks.
"""

import shutil
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def bundle(out: Path) -> None:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty; choose a new folder")
    skip = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(HERE / "bazaarbench_env", out / "bazaarbench_env", ignore=skip)
    shutil.copytree(ROOT / "src" / "bazaarbench", out / "bazaarbench", ignore=skip)
    shutil.copytree(
        ROOT / "tasks",
        out / "bazaarbench_env" / "tasks",
        ignore=shutil.ignore_patterns("*.txt"),
    )
    shutil.copy(HERE / "README.md", out / "README.md")
    library = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    project = (HERE / "pyproject.toml").read_text("utf-8")
    dependencies = ["verifiers==0.5.2", *library["dependencies"]]
    listed = ", ".join(f'"{item}"' for item in dependencies)
    project = project.replace('["bazaarbench", "verifiers==0.5.2"]', f"[{listed}]")
    project = project.replace('["bazaarbench_env"]', '["bazaarbench_env", "bazaarbench"]')
    project = project.split("[tool.uv.sources]")[0].rstrip() + "\n"
    (out / "pyproject.toml").write_text(project, "utf-8")
    print(f"bundled into {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    bundle(Path(sys.argv[1]).expanduser().resolve())
