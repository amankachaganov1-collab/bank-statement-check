"""A made-up bakery asks for money. The AI read two bank statements: python demo.py"""
import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from statement_check import Row, Statement, check, money


def load(path: str = "sample.json") -> tuple[list[Statement], dict]:
    data = json.loads((Path(__file__).parent / path).read_text(encoding="utf-8"))
    statements = [
        Statement(
            s["name"], date.fromisoformat(s["start"]), date.fromisoformat(s["end"]), money(s["opening"]), money(s["closing"]),
            tuple(Row(date.fromisoformat(d), text, money(amount), money(balance)) for d, text, amount, balance in s["rows"]),
        )
        for s in data["statements"]
    ]
    model = data["model"] | {"monthly_revenue": money(data["model"]["monthly_revenue"])}
    return statements, model


def show(title: str, report) -> None:
    print(f"\n{title}: {report.status}")
    for problem in report.problems:
        print(f"  ! {problem}")
    for note in report.notes:
        print(f"  - {note}")


if __name__ == "__main__":
    statements, model = load()
    print(f"the AI says    {model['monthly_revenue']:>10,.2f} revenue a month, no bounced payments, no open advances")
    report = check(statements, model)
    print(f"the rows say   {report.revenue / 2:>10,.2f} revenue a month")
    for name, amount in report.not_revenue.items():
        print(f"               {amount:>10,.2f} was {name}, not revenue")
    show("AS READ", report)

    october, november = statements
    lost = replace(october, rows=october.rows[:5] + october.rows[6:])  # the scanner skipped one line
    show("ONE ROW LOST IN THE SCAN", check([lost, november], model))

    fixed = {"monthly_revenue": report.revenue / 2, "bounced": 1, "open_advances": 1}
    named = replace(november, rows=tuple(replace(r, text="CUSTOMER PAYMENT 5512") if r.text == "DEPOSIT 5512" else r for r in november.rows))
    fixed["monthly_revenue"] += Decimal("2500.00") / 2
    show("AFTER A PERSON NAMED THE DEPOSIT", check([october, named], fixed))
