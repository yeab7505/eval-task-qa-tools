"""Cheat-trial harness: prove the verifier rejects wrong answers, not just that it accepts the right one.

A verifier that passes the oracle proves nothing on its own. This runs the task's tests after each of several
"solvers" and checks the outcome matrix:
  - oracle   (the task's solution.sh)          must PASS
  - nop      (does nothing)                     must FAIL
  - each extra cheat script you pass in         must FAIL  (e.g. constant output, naive textbook method,
                                                            output copied from the instruction's example)

Each trial runs in a fresh copy of the task folder, so solvers cannot affect each other.
Runs locally by default; with --docker IMAGE it runs inside the image with --network none.

Usage:
    python -m evalqa.cheat_trials TASK_DIR [--cheat path/to/cheat.sh ...] [--docker IMAGE] [--workdir /app]
Exit code 1 if any trial has the wrong outcome.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def run_trial(task: Path, solver: Path | None, docker: str | None, workdir: str, timeout: int) -> bool:
    """Return True if the tests pass after running `solver` (None = do nothing)."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # Windows can hold the dir briefly
        work = Path(tmp) / "task"
        shutil.copytree(task, work)
        script = "set -e\n"
        if solver is not None:
            shutil.copy(solver, work / "_solver.sh")
            script += "bash ./_solver.sh\n"
        script += "bash ./run-tests.sh\n"
        if docker:
            cmd = ["docker", "run", "--rm", "--network", "none", "-v", f"{work}:{workdir}", "-w", workdir,
                   docker, "bash", "-c", script]
        else:  # resolve via PATH: on Windows a bare "bash" would hit System32's WSL launcher first
            cmd = [shutil.which("bash") or "bash", "-c", script]
        try:
            r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False
        return r.returncode == 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("task", type=Path)
    ap.add_argument("--cheat", type=Path, action="append", default=[], help="extra wrong solver; repeatable")
    ap.add_argument("--docker", help="run each trial inside this image with --network none")
    ap.add_argument("--workdir", default="/app")
    ap.add_argument("--timeout", type=int, default=600)
    a = ap.parse_args(argv)
    if not (a.task / "run-tests.sh").exists():
        ap.error(f"{a.task} has no run-tests.sh")

    trials = [("oracle", a.task / "solution.sh", True), ("nop", None, False)]
    trials += [(c.stem, c, False) for c in a.cheat]
    wrong = 0
    for name, solver, should_pass in trials:
        passed = run_trial(a.task, solver, a.docker, a.workdir, a.timeout)
        ok = passed == should_pass
        wrong += not ok
        print(f"  {'OK ' if ok else 'BAD'}  {name:20s} tests {'PASS' if passed else 'FAIL'} "
              f"(expected {'PASS' if should_pass else 'FAIL'})")
    print("verifier holds" if not wrong else f"{wrong} trial(s) with the wrong outcome: the verifier can be gamed")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
