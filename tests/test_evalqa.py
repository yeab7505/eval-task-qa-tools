import shutil
import textwrap

import pytest

from evalqa import cheat_trials, lint, similarity

GOOD_YAML = textwrap.dedent("""\
    instruction: |-
      A two-port network is described by impedance samples in /app/data/z.csv. Fit a lumped RLC model whose
      response matches the samples within 1 percent at every frequency, and write the component values in ohms,
      henries and farads to /app/answer.json with keys R, L and C. More than one model can fit the data; report
      the one with the smallest total capacitance.
    difficulty: hard
    tags: [circuits, fitting]
    """)


def make_task(root, yaml=GOOD_YAML, dockerfile="FROM python:3.12.7-slim\nWORKDIR /app\n",
              test_src="def test_x():\n    assert open('answer.txt').read() == '42'\n",
              solution="echo -n 42 > answer.txt\n"):
    root.mkdir(parents=True)
    (root / "task.yaml").write_text(yaml)
    (root / "Dockerfile").write_text(dockerfile)
    (root / "solution.sh").write_text(solution)
    (root / "run-tests.sh").write_text("python -m pytest -q tests\n")
    (root / "tests").mkdir()
    (root / "tests" / "test_outputs.py").write_text(test_src)
    return root


def test_lint_clean_task(tmp_path):
    assert lint.lint(make_task(tmp_path / "t")) == []


def test_lint_flags_leaks_and_bad_docker(tmp_path):
    t = make_task(tmp_path / "t",
                  yaml=GOOD_YAML.replace("Fit a lumped", "The oracle in solution.sh fits a lumped"),
                  dockerfile="FROM python:latest\nCOPY tests /app/tests\n",
                  test_src="score = 0\ndef test_x():\n    pass\n")
    msgs = [m for _, m in lint.lint(t)]
    assert any("'oracle'" in m for m in msgs)
    assert any("'solution.sh'" in m for m in msgs)
    assert any("not pinned" in m for m in msgs)
    assert any("copies grading material" in m for m in msgs)
    assert any("no assertions" in m for m in msgs)
    assert any("accumulates a score" in m for m in msgs)


def test_lint_missing_files(tmp_path):
    t = tmp_path / "t"
    t.mkdir()
    msgs = [m for lvl, m in lint.lint(t) if lvl == "ERROR"]
    assert {f"missing {n}" for n in lint.REQUIRED} <= set(msgs)


def test_similarity_catches_renamed_copy(tmp_path):
    src = textwrap.dedent("""\
        def fit(freqs, z):
            best = None
            for r in range(1, 100):
                for c in range(1, 100):
                    err = sum(abs(model(f, r, c) - v) for f, v in zip(freqs, z))
                    if best is None or err < best[0]:
                        best = (err, r, c)
            return best
        """)
    renamed = src.replace("fit", "solve").replace("best", "top").replace("err", "loss")
    other = "import json\nprint(json.dumps({'a': [1, 2, 3]}))\nx = {k: v for k, v in enumerate('abc')}\n"
    for name, code in [("a", src), ("b", renamed), ("c", other)]:
        (tmp_path / name).mkdir()
        (tmp_path / name / "solve.py").write_text(code)
    hits = similarity.scan(tmp_path, "*.py", 0.5)
    pairs = {(x.parent.name, y.parent.name) for _, x, y in hits}
    assert pairs == {("a", "b")}
    assert hits[0][0] == pytest.approx(1.0)


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_cheat_trials_detects_weak_and_strong_verifier(tmp_path):
    strong = make_task(tmp_path / "strong")
    assert cheat_trials.main([str(strong)]) == 0
    weak = make_task(tmp_path / "weak", test_src="def test_x():\n    assert True\n")
    assert cheat_trials.main([str(weak)]) == 1  # nop passes a verifier that checks nothing
