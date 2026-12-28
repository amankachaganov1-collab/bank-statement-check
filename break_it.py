"""Break the code on purpose, one line at a time, and see whether the tests notice: python break_it.py"""
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SRC = Path(__file__).parent
F = "statement_check.py"
MUTANTS = {
    "strange amount read": (F, r'(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}', r'[\d,]+\.\d{2}'),
    "brackets are not minus": (F, 'text.startswith("(") and text.endswith(")") or ', ""),
    "refund is revenue": (F, '    ("money back", r"\\brefund\\b|\\breversal\\b|\\bchargeback won\\b|\\breturned (?:check|item) credit\\b"),\n', ""),
    "own money is revenue": (F, "        else:\n            r.not_revenue[what]", "        else:\n            r.revenue += row.amount\n            r.not_revenue[what]"),
    "unknown is revenue": (F, 'if re.search(REVENUE, text, re.I) else "unknown"', 'if True else "unknown"'),
    "row math skipped": (F, "if balance + row.amount != row.balance:", "if False:"),
    "one error blames every row": (F, "        balance = row.balance\n", "        balance += row.amount\n"),
    "closing balance skipped": (F, "if balance != s.closing:", "if False:"),
    "row outside the month": (F, "if not s.start <= row.day <= s.end:", "if False:"),
    "missing days accepted": (F, "if b.start != a.end + timedelta(days=1):", "if False:"),
    "missing page accepted": (F, "elif a.closing != b.opening:", "elif False:"),
    "months not sorted": (F, "sorted(statements, key=lambda s: s.start)", "list(statements)"),
    "bad rows still counted": (F, "    if r.problems:\n        return r  #", "    if False:\n        return r  #"),
    "revenue of the whole period": (F, "months = len(statements)", "months = 1"),
    "model revenue trusted": (F, "elif not low <= said <= high:", "elif False:"),
    "missing revenue accepted": (F, 'r.problems.append("the model gave no monthly revenue")', "pass"),
    "unknown money accepted": (F, "    if r.unknown:\n", "    if False:\n"),
    "bounced not compared": (F, 'if model.get("bounced") != bounced:', "if False:"),
    "money back counted as bounced": (F, " and row.amount <= 0)", ")"),
    "below zero not shown": (F, "    if below:\n", "    if False:\n"),
    "advances not compared": (F, 'if model.get("open_advances") != len(advances):', "if False:"),
    "every repeated debit is an advance": (F, "if re.search(FINANCING, a[0])]", "if True]"),
    "reference numbers split a payee": (F, r're.sub(r"[\d#*]+", " ", text)', "text"),
    "three times is enough": (F, "at_least: int = 4", "at_least: int = 3"),
    "any gap is regular": (F, " and max(gaps) <= 8", ""),
    "no statements is fine": (F, 'r.problems.append("no statements were read")', "pass"),
}
def run(item):
    name, change = item
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(SRC, work, ignore=shutil.ignore_patterns("__pycache__", ".github"))
        if change:
            file, old, new = change
            text = (work / file).read_text(encoding="utf-8")
            assert text.count(old) == 1, f"{name}: {text.count(old)} matches"
            (work / file).write_text(text.replace(old, new), encoding="utf-8")
        done = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "test_statement_check.py"],
            cwd=work, capture_output=True, text=True, timeout=60,
        )
        return name, done.returncode, (done.stdout.strip().splitlines() or [done.stderr[-200:]])[-1]


if __name__ == "__main__":
    missed = []
    with ThreadPoolExecutor(8) as pool:
        for name, code, last in pool.map(run, [("ORIGINAL", None), *MUTANTS.items()]):
            fine = (code == 0) == (name == "ORIGINAL")
            missed += [] if fine else [name]
            print(f"{'ok    ' if fine else 'MISSED'} {name}: {last}")
    sys.exit(1 if missed else 0)
