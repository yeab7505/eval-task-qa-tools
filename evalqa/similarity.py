"""Cross-task code similarity: flag solution/test files that are near-copies of each other.

Two benchmark tasks whose oracle solutions share most of their code are one task in disguise. This compares
every pair of files across task folders with token 5-gram Jaccard similarity (robust to renamed variables via
identifier normalisation) and reports pairs above a threshold.

Usage:
    python -m evalqa.similarity TASKS_DIR [--glob "solution*"] [--threshold 0.5]
"""
import argparse
import io
import itertools
import keyword
import sys
import tokenize
from pathlib import Path

N = 5


def tokens(src: str) -> list[str]:
    """Python-aware tokens with identifiers and literals normalised; falls back to whitespace split."""
    out = []
    try:
        for t in tokenize.generate_tokens(io.StringIO(src).readline):
            if t.type in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
                          tokenize.ENDMARKER):
                continue
            if t.type == tokenize.NAME and not keyword.iskeyword(t.string):
                out.append("ID")
            elif t.type in (tokenize.NUMBER, tokenize.STRING):
                out.append("LIT")
            else:
                out.append(t.string)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        out = src.split()
    return out


def shingles(toks: list[str], n: int = N) -> set[tuple]:
    return {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def scan(root: Path, pattern: str, threshold: float):
    """Yield (score, file_a, file_b) for pairs in different task folders scoring >= threshold, highest first."""
    files = [p for p in sorted(root.glob(f"*/**/{pattern}")) if p.is_file()]
    sig = {p: shingles(tokens(p.read_text(encoding="utf-8", errors="replace"))) for p in files}
    task = lambda p: p.relative_to(root).parts[0]
    hits = [(jaccard(sig[a], sig[b]), a, b) for a, b in itertools.combinations(files, 2) if task(a) != task(b)]
    return sorted((h for h in hits if h[0] >= threshold), key=lambda h: -h[0])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("tasks_dir", type=Path)
    ap.add_argument("--glob", default="*.py", help="file pattern inside each task folder (default *.py)")
    ap.add_argument("--threshold", type=float, default=0.5)
    a = ap.parse_args(argv)
    hits = scan(a.tasks_dir, a.glob, a.threshold)
    for s, x, y in hits:
        print(f"{s:6.1%}  {x.relative_to(a.tasks_dir)}  <->  {y.relative_to(a.tasks_dir)}")
    print(f"{len(hits)} pair(s) at or above {a.threshold:.0%}")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
