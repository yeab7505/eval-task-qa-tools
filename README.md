# eval-task-qa-tools

Small, dependency-free checks for people who build evaluation tasks for AI agents (Terminal-Bench style:
an instruction, a Docker environment, an oracle `solution.sh`, and a `tests/` verifier).

A task is only worth something if the oracle passes **and** wrong answers fail. Most rejected tasks fail on
mechanical problems a script can catch before a reviewer ever opens them. These three tools do that.

| Tool | Catches |
|---|---|
| `evalqa.lint` | Missing files, instructions that leak the grading setup (test names, "oracle", "solution.sh"), unpinned base images, `COPY tests/` or the solution into the image, tests with no assertions, partial-credit scoring, skipped checks |
| `evalqa.cheat_trials` | Verifiers that can be gamed: runs the oracle (must pass), a do-nothing solver (must fail) and any cheat solvers you write (constant output, the naive textbook method, the example copied from the instruction), each in a fresh copy of the task, optionally inside Docker with `--network none` |
| `evalqa.similarity` | Two tasks that are one task in disguise: token 5-gram Jaccard similarity across task folders, with identifiers and literals normalised so renamed variables do not hide a copy |

## Install

Python 3.10+, standard library only. Tests need `pytest`.

```bash
git clone https://github.com/yeab7505/eval-task-qa-tools.git
cd eval-task-qa-tools
pip install -e .
```

## Use

```bash
# 1. lint every task in a folder (exit 1 on any ERROR)
python -m evalqa.lint tasks/*/

# 2. prove the verifier rejects wrong answers
python -m evalqa.cheat_trials tasks/rlc-fit --cheat cheats/constant.sh --cheat cheats/naive_lstsq.sh
python -m evalqa.cheat_trials tasks/rlc-fit --docker my-task-image:1.0 --workdir /app

# 3. find near-duplicate solutions across tasks (exit 1 if any pair is at or above the threshold)
python -m evalqa.similarity tasks/ --glob "*.py" --threshold 0.5
```

Example cheat-trial output for a verifier that only checks that the output file exists:

```
  OK   oracle               tests PASS (expected PASS)
  BAD  nop                  tests PASS (expected FAIL)
1 trial(s) with the wrong outcome: the verifier can be gamed
```

## Why these checks

- **A do-nothing run must fail.** If an empty or constant answer passes, the task measures nothing.
- **The naive method must fail when the task claims to be hard.** Write the shortcut a model would try as a
  cheat script. If it passes, the task is easier than it looks.
- **Graders must be binary.** Partial credit and skipped checks let a wrong answer score.
- **Nothing graded may ship in the image or the instruction.** Agents read every file they can reach.
- **Near-duplicate tasks inflate a benchmark.** Two solutions that share most of their code test one skill twice.

## Tests

```bash
pip install pytest
pytest
```

## License

MIT
