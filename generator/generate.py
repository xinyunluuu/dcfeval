#!/usr/bin/env python3
"""Unified dispatcher for the three DCF task families.

The family implementations remain separate because their business mechanisms
are different. This entry point gives every release the same unattended
interface and records which family produced each task.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "generator" / "build.py"

TASK_FAMILIES = {
    "parametric_dcf": {
        "tasks": [
            "q01-ms24",
            "q02-ms24",
            "q03-ms24",
            "q06-dis24",
            "q07-dis24",
            "q08-dis25",
            "q09-int25",
            "q11-int25",
        ],
        "generator": "generator/spec.py via generator/build.py",
        "seed_effect": "budget and policy draws within the frozen business specification",
    },
    "operating_evidence": {
        "tasks": ["q04-ms24", "q10-int25"],
        "generator": "generator/operating_evidence.py via generator/build.py",
        "seed_effect": "operating ledgers, bounded choices, and equipment evidence",
    },
    "specialized_deterministic": {
        "tasks": ["q05-disney", "intel-altera-v2"],
        "generator": "frozen specialist builders via generator/build.py",
        "seed_effect": "the task is deterministic for this release seed",
    },
}


def task_family_index():
    return {
        task: family
        for family, spec in TASK_FAMILIES.items()
        for task in spec["tasks"]
    }


def write_manifest(output_root: Path, seed: int) -> None:
    task_ids = sorted(path.name for path in (output_root / "DCFEval").iterdir() if path.is_dir())
    expected = sorted(task_family_index())
    if task_ids != expected:
        raise RuntimeError(f"generated task set mismatch: {task_ids} != {expected}")

    manifest = {
        "schema_version": "1.0",
        "entrypoint": "generator/generate.py",
        "seed": seed,
        "task_count": len(task_ids),
        "task_ids": task_ids,
        "families": TASK_FAMILIES,
        "family_by_task": task_family_index(),
        "dependencies": {
            "python": "generator/requirements.txt",
            "packages": (ROOT / "generator" / "requirements.txt").read_text().splitlines(),
        },
        "generation_contract": {
            "unattended_instance_generation": True,
            "manual_per_instance_edits": False,
            "new_seed_generates": [
                "materials and normalized source indexes",
                "instruction.md",
                "private truth and verifier inputs",
                "Oracle reference workbooks",
                "Harbor task configuration",
            ],
            "specialist_family_policy": "Q05 and Q12 use deterministic release fixtures and are dispatched by the same entrypoint.",
        },
    }
    (output_root / "generation_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )

    generation = output_root / "generation.json"
    if generation.exists():
        data = json.loads(generation.read_text())
        data["entrypoint"] = "generator/generate.py"
        data["task_families"] = manifest["families"]
        data["family_by_task"] = manifest["family_by_task"]
        data["unattended_instance_generation"] = True
        generation.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=260511)
    parser.add_argument("--output-root", type=Path, default=ROOT)
    args = parser.parse_args()

    output_root = args.output_root.resolve()
    command = [
        sys.executable,
        str(BUILD),
        "--seed",
        str(args.seed),
        "--output-root",
        str(output_root),
    ]
    subprocess.run(command, cwd=ROOT, check=True)
    write_manifest(output_root, args.seed)
    print(output_root / "generation_manifest.json")


if __name__ == "__main__":
    main()
