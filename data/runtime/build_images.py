"""Build Docker images from a published or generated Harbor task directory."""
from pathlib import Path
import argparse
import subprocess
import tomllib

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--task-set", type=Path, default=Path("evaluation/regrade-final/DCFEval"),
                    help="Task directory. Relative paths are resolved from the repository root.")
parser.add_argument("--build-base", action="store_true")
args = parser.parse_args()
task_root = root / args.task_set
task_configs = sorted(task_root.glob("*/task.toml"))
if not task_configs:
    parser.error(f"no Harbor tasks found in {task_root}")

if args.build_base:
    subprocess.run(["docker", "build", "-t", "dcf-harbor-runtime:ab-20261128-1",
                    str(root / "data" / "runtime")], check=True)
for task_config in task_configs:
    task = task_config.parent
    config = tomllib.loads(task_config.read_text())
    for tag, directory in [(config["environment"]["docker_image"], "environment"),
                           (config["verifier"]["environment"]["docker_image"], "tests")]:
        subprocess.run(["docker", "build", "--network", "none", "--pull=false",
                        "-t", tag, str(task / directory)], check=True)
