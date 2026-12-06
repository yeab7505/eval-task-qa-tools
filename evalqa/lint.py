"""Pre-upload linter for a Terminal-Bench-style task folder.

Checks the cheap, mechanical things reviewers reject tasks for, before a human looks:
  - required files exist (task.yaml, Dockerfile, solution.sh, run-tests.sh, tests/);
  - task.yaml has an instruction and the expected keys;
  - the instruction does not leak test or solution details (test file names, "oracle", "solution.sh", answers);
  - the Dockerfile pins its base image and does not copy tests/ or the solution into the image;
  - tests do not award partial credit (no score accumulation, no pytest.skip used as a pass).

Usage:
    python -m evalqa.lint TASK_DIR [TASK_DIR ...]
Exit code 1 if any ERROR is found. WARN lines are advisory.
"""
import argparse
import re
import sys
from pathlib import Path

REQUIRED = ["task.yaml", "Dockerfile", "solution.sh", "run-tests.sh", "tests"]
YAML_KEYS = ["instruction", "difficulty", "tags"]
LEAK_WORDS = re.compile(r"\b(oracle|solution\.sh|run-tests\.sh|test_outputs|hidden test|expected value|pytest)\b", re.I)


def instruction_text(yaml_text: str) -> str:
    """Return the instruction block of task.yaml (block scalar or single line) without needing PyYAML."""
    m = re.search(r"^instruction:\s*[|>]-?\s*\n((?:[ \t]+.*\n?|\n)+)", yaml_text, re.M)
    if m:
        return m.group(1)
    m = re.search(r"^instruction:\s*(.+)$", yaml_text, re.M)
    return m.group(1) if m else ""


def lint(task: Path) -> list[tuple[str, str]]:
    out = []
    err = lambda msg: out.append(("ERROR", msg))
    warn = lambda msg: out.append(("WARN", msg))

    for name in REQUIRED:
        if not (task / name).exists():
            err(f"missing {name}")

    y = task / "task.yaml"
    if y.exists():
        text = y.read_text(encoding="utf-8")
        for k in YAML_KEYS:
            if not re.search(rf"^{k}:", text, re.M):
                (err if k == "instruction" else warn)(f"task.yaml has no '{k}' key")
        instr = instruction_text(text)
        if len(instr.split()) < 30:
            warn("instruction is under 30 words: is the task fully specified?")
        for m in sorted({m.group(0).lower() for m in LEAK_WORDS.finditer(instr)}):
            err(f"instruction mentions '{m}': possible leak of the grading setup")
        tests = task / "tests"
        if tests.is_dir():
            for f in tests.rglob("*.py"):
                if f.stem in instr:
                    err(f"instruction names test file '{f.stem}'")

    d = task / "Dockerfile"
    if d.exists():
        df = d.read_text(encoding="utf-8")
        base = re.search(r"^FROM\s+(\S+)", df, re.M | re.I)
        if not base:
            err("Dockerfile has no FROM line")
        elif ":" not in base.group(1).split("/")[-1] or base.group(1).endswith(":latest"):
            warn(f"base image '{base.group(1)}' is not pinned to a version tag or digest")
        for m in re.finditer(r"^(COPY|ADD)\s+(.+)$", df, re.M | re.I):
            src = m.group(2)
            if re.search(r"\btests?\b|solution", src):
                err(f"Dockerfile copies grading material into the image: '{m.group(0).strip()}'")
            if re.match(r"\.\s", src):
                warn("Dockerfile copies the whole build context ('COPY . ...'): check tests/solution are excluded")

    tests = task / "tests"
    if tests.is_dir():
        for f in tests.rglob("*.py"):
            src = f.read_text(encoding="utf-8", errors="replace")
            if re.search(r"\b(score|points|partial)\s*(\+=|=)", src):
                warn(f"{f.relative_to(task)} accumulates a score: tests should be binary pass/fail")
            if re.search(r"pytest\.skip\(|@pytest\.mark\.skip", src):
                warn(f"{f.relative_to(task)} skips tests: a skipped check can turn a wrong answer into a pass")
            if not re.search(r"\bassert\b|pytest\.raises|pytest\.fail", src):
                err(f"{f.relative_to(task)} contains no assertions")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tasks", nargs="+", type=Path)
    a = ap.parse_args(argv)
    bad = 0
    for t in a.tasks:
        findings = lint(t)
        print(f"== {t}: {'clean' if not findings else ''}")
        for level, msg in findings:
            print(f"  {level:5s} {msg}")
        bad += any(level == "ERROR" for level, _ in findings)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
