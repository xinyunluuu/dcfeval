"""Replay the exact control workbooks against the release verifier after paid trials."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import subprocess
import tomllib

from controls import ROOT, h, load, save


def main():
    controls = ROOT / "controls"
    previous = load(controls / "preflight.json")
    old_scores = load(controls / "results.json")
    release = ROOT / "regrade-final"
    manifests = load(release / "preflight.json")
    output = controls / "final"
    output.mkdir(exist_ok=True)
    specs = {}
    for name, control in previous["comparison"].items():
        path = controls / (name + ".xlsx")
        assert h(path) == control["file_sha256"]
        task = name.rsplit("-", 1)[0]
        config_path = release / "DCFEval" / task / "task.toml"
        tag = tomllib.loads(config_path.read_text())["verifier"]["environment"]["docker_image"]
        image = subprocess.check_output(["docker", "image", "inspect", tag, "--format", "{{.Id}}"], text=True).strip()
        assert image == manifests["images"][task][-1]
        specs[name] = {"file_sha256": h(path), "old_image": control["verifier_image"],
                       "new_image": image, "expected": control["expected_reward"]}
    audit = {"source_manifest": h(controls / "preflight.json"),
             "verifier_manifest": h(release / "preflight.json"),
             "independent_variable": "final published verifier instead of initial verifier",
             "field_by_field": {**previous["common_fields"], "token_limits": 0,
                                "temperature": None, "judge_model": None,
                                "logging": "scorecard and reward per unchanged workbook"},
             "cases": specs}
    save(output / "preflight.json", audit)

    def replay(item):
        name, spec = item
        folder = output / name
        folder.mkdir(exist_ok=True)
        subprocess.run(["docker", "run", "--rm", "--pull", "never", "--network", "none",
                        "--entrypoint", "/bin/bash",
                        "-v", str(controls / (name + ".xlsx")) + ":/app/output.xlsx:ro",
                        "-v", str(folder) + ":/logs/verifier",
                        spec["new_image"], "/tests/test.sh"], check=True)
        observed = load(folder / "scorecard.json")
        result = {k: observed[k] for k in ("total", "reward", "axes")}
        result["expected"] = spec["expected"]
        return name, result
    with ThreadPoolExecutor(max_workers=2) as pool:
        final = dict(pool.map(replay, specs.items()))
    save(output / "results.json", final)
    assert final == old_scores
    print("Final verifier preserved every score and pass/fail for all", len(final), "controls.")


if __name__ == "__main__":
    main()
