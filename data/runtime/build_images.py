"""Build Docker images from the exact published Harbor task directories."""
from pathlib import Path
import argparse
import subprocess
import tomllib

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--task-set", default="evaluation/regrade-final/DCFEval",
                    choices=["DCFEval", "evaluation/regrade-final/DCFEval"])
parser.add_argument("--build-base", action="store_true")
args = parser.parse_args()
if args.build_base:
    subprocess.run(["docker", "build", "-t", "dcf-harbor-runtime:ab-20261128-1",
                    str(root / "data" / "runtime")], check=True)
for task in sorted((root / args.task_set).iterdir()):
    config = tomllib.loads((task / "task.toml").read_text())
    for tag, directory in [(config["environment"]["docker_image"], "environment"),
                           (config["verifier"]["environment"]["docker_image"], "tests")]:
        subprocess.run(["docker", "build", "--network", "none", "--pull=false",
                        "-t", tag, str(task / directory)], check=True)
