"""An AI read the bank statements. Recount every number it gives before a person decides about money."""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

# First match wins. A deposit that matches nothing is unknown, never revenue.
NOT_REVENUE = [
    ("own transfer", r"\btransfer from\b|\bxfer from\b|\bowner (?:deposit|contribution)\b"),
    ("funding", r"\b(?:advance|loan|funding|capital) (?:proceeds|deposit|disbursement)\b|\bfunding\b"),
    ("money back", r"\brefund\b|\breversal\b|\bchargeback won\b|\breturned (?:check|item) credit\b"),
]
REVENUE = r"\b(?:card settlement|pos settlement|customer payment|invoice \w+|check deposit|cash deposit)\b"
BOUNCED = r"\bnsf\b|\b(?:in|non-?)sufficient funds\b"
FINANCING = r"\b(?:advance|funding|capital|loan)\b"


@dataclass(frozen=True)
class Row:
    day: date
    text: str
    amount: Decimal  # money in is positive, money out is negative
    balance: Decimal  # printed on the statement after this row


@dataclass(frozen=True)
class Statement:
    name: str
    start: date
    end: date
    opening: Decimal
    closing: Decimal
    rows: tuple[Row, ...]


@dataclass
class Report:
    problems: list[str] = field(default_factory=list)  # a person must look before any number is used
    notes: list[str] = field(default_factory=list)  # true facts the decision needs
    revenue: Decimal = Decimal(0)
    unknown: Decimal = Decimal(0)
    not_revenue: dict[str, Decimal] = field(default_factory=dict)

    @property
    def status(self) -> str:
        return "REVIEW" if self.problems else "NUMBERS ADD UP"


def money(value: str) -> Decimal:
    """'1,250.00' and '(1,250.00)' are read. Anything unusual is an error, not a guess."""
    text = value.strip().replace("$", "")
    negative = text.startswith("(") and text.endswith(")") or text.startswith("-")
    text = text.strip("()-")
    if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2}", text):
        raise ValueError(f"{value!r} is not a clear amount")
    amount = Decimal(text.replace(",", ""))
    return -amount if negative else amount


def kind(text: str) -> str:
    for name, pattern in NOT_REVENUE:
        if re.search(pattern, text, re.I):
            return name
    return "revenue" if re.search(REVENUE, text, re.I) else "unknown"


def recount(s: Statement) -> list[str]:
    """The bank printed a balance after every row, so a lost or misread row has nowhere to hide."""
    problems, balance = [], s.opening
    for n, row in enumerate(s.rows, 1):
        if not s.start <= row.day <= s.end:
            problems.append(f"{s.name} row {n}: {row.day} is outside the statement")
        if balance + row.amount != row.balance:
            gap = row.balance - balance - row.amount
            problems.append(f"{s.name} row {n}: the balance is off by {gap:,.2f}, so a row is missing or misread")
        balance = row.balance
    if balance != s.closing:
        problems.append(f"{s.name}: ends at {balance:,.2f}, the bank says {s.closing:,.2f}")
    return problems


def joined(statements: list[Statement]) -> list[str]:
    problems = []
    for a, b in zip(statements, statements[1:]):
        if b.start != a.end + timedelta(days=1):
            problems.append(f"{a.name} and {b.name}: the dates do not follow each other")
        elif a.closing != b.opening:
            problems.append(f"{a.name} closes at {a.closing:,.2f}, {b.name} opens at {b.opening:,.2f}")
    return problems


def payee(text: str) -> str:
    return " ".join(re.sub(r"[\d#*]+", " ", text).split()).casefold()


def repeated_debits(rows: list[Row], at_least: int = 4) -> list[tuple[str, Decimal, int]]:
    """The same amount to the same name again and again: usually an advance that is still being paid."""
    seen: dict[tuple[str, Decimal], set[date]] = defaultdict(set)
    for row in rows:
        if row.amount < 0:
            seen[payee(row.text), -row.amount].add(row.day)
    out = []
    for (name, amount), days in seen.items():
        ordered = sorted(days)
        gaps = [(b - a).days for a, b in zip(ordered, ordered[1:])]
        if len(ordered) >= at_least and max(gaps) <= 8:
            out.append((name, amount, len(ordered)))
    return sorted(out)


def check(statements: list[Statement], model: dict) -> Report:
    """model: what the AI said, e.g. {"monthly_revenue": Decimal, "bounced": int, "open_advances": int}."""
    r = Report()
    if not statements:
        r.problems.append("no statements were read")
        return r
    statements = sorted(statements, key=lambda s: s.start)
    for s in statements:
        r.problems += recount(s)
    r.problems += joined(statements)
    if r.problems:
        return r  # the rows are not trustworthy, so nothing is calculated from them

    rows = [row for s in statements for row in s.rows]
    for row in rows:
        if row.amount <= 0:
            continue
        what = kind(row.text)
        if what == "revenue":
            r.revenue += row.amount
        elif what == "unknown":
            r.unknown += row.amount
        else:
            r.not_revenue[what] = r.not_revenue.get(what, Decimal(0)) + row.amount

    months = len(statements)
    low, high = r.revenue / months, (r.revenue + r.unknown) / months
    said = model.get("monthly_revenue")
    if said is None:
        r.problems.append("the model gave no monthly revenue")
    elif not low <= said <= high:
        r.problems.append(f"the model says {said:,.2f} a month, the rows support {span(low, high)}")
    if r.unknown:
        r.problems.append(f"{r.unknown:,.2f} came in without a clear source")

    bounced = sum(1 for row in rows if re.search(BOUNCED, row.text, re.I) and row.amount <= 0)
    if model.get("bounced") != bounced:
        r.problems.append(f"the model counts {model.get('bounced')} bounced payments, the rows show {bounced}")
    below = sorted({row.day for row in rows if row.balance < 0})
    if below:
        r.notes.append(f"the balance was below zero on {len(below)} days")

    repeated = repeated_debits(rows)
    advances = [a for a in repeated if re.search(FINANCING, a[0])]
    if model.get("open_advances") != len(advances):
        r.problems.append(f"the model counts {model.get('open_advances')} open advances, the rows show {len(advances)}")
    for name, amount, times in repeated:
        what = "an advance is being paid back" if (name, amount, times) in advances else "a person should name it"
        r.notes.append(f"{amount:,.2f} left {times} times to '{name}': {what}")
    return r


def span(low: Decimal, high: Decimal) -> str:
    return f"{low:,.2f}" if low == high else f"{low:,.2f} to {high:,.2f}"
