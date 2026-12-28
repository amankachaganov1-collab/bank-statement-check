from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from demo import load
from statement_check import Row, Statement, check, kind, money, repeated_debits

GOOD = {"monthly_revenue": D("300.00"), "bounced": 0, "open_advances": 0}


def month(rows, opening="100.00", start=date(2026, 10, 1), end=date(2026, 10, 31), name="October"):
    """rows: (day, text, amount). Balances are filled in the way a bank does it."""
    balance, out = D(opening), []
    for day, text, amount in rows:
        balance += D(amount)
        out.append(Row(start + timedelta(days=day - 1), text, D(amount), balance))
    return Statement(name, start, end, D(opening), balance, tuple(out))


SALE = (2, "CARD SETTLEMENT 1", "300.00")


@pytest.mark.parametrize("text, amount", [("1,250.00", "1250.00"), ("(1,250.00)", "-1250.00"), ("-35.00", "-35.00"), ("$8.10", "8.10"), ("1250.00", "1250.00")])
def test_money(text, amount):
    assert money(text) == D(amount)


@pytest.mark.parametrize("text", ["1.250,00", "1,25.00", "12", "", "l,250.00", "1,250.0", "1 250.00"])
def test_unclear_money_is_an_error(text):
    with pytest.raises(ValueError):
        money(text)


@pytest.mark.parametrize("text, what", [
    ("CARD SETTLEMENT 7781", "revenue"), ("CUSTOMER PAYMENT ACME", "revenue"), ("TRANSFER FROM SAVINGS 0042", "own transfer"),
    ("NORTHLINE CAPITAL ADVANCE PROCEEDS", "funding"), ("REFUND OVEN PARTS", "money back"), ("DEPOSIT 5512", "unknown"),
    ("REFUND CARD SETTLEMENT 9", "money back"),
])
def test_kind(text, what):
    assert kind(text) == what


def test_numbers_that_add_up():
    report = check([month([SALE])], GOOD)
    assert (report.status, report.problems, report.revenue) == ("NUMBERS ADD UP", [], D("300.00"))


def test_no_statements():
    assert check([], GOOD).problems == ["no statements were read"]


def test_a_lost_row_stops_everything():
    s = month([SALE, (3, "RENT", "-50.00"), (4, "CARD SETTLEMENT 2", "80.00")])
    report = check([replace(s, rows=(s.rows[0], s.rows[2]))], GOOD)
    assert report.problems == ["October row 2: the balance is off by -50.00, so a row is missing or misread"]
    assert report.revenue == 0


def test_a_lost_last_row_is_seen_in_the_closing_balance():
    s = month([SALE, (3, "RENT", "-50.00")])
    assert check([replace(s, rows=s.rows[:1])], GOOD).problems == ["October: ends at 400.00, the bank says 350.00"]


def test_one_misread_row_is_named_once():
    s = month([SALE, (3, "RENT", "-50.00"), (4, "CARD SETTLEMENT 2", "80.00")])
    wrong = replace(s.rows[1], amount=D("-60.00"))
    assert len(check([replace(s, rows=(s.rows[0], wrong, s.rows[2]))], GOOD).problems) == 1


def test_a_row_from_another_month():
    s = month([SALE])
    odd = replace(s, rows=(replace(s.rows[0], day=date(2026, 9, 2)),))
    assert "outside the statement" in check([odd], GOOD).problems[0]


def november(opening, rows=((2, "CARD SETTLEMENT 3", "300.00"),), start=date(2026, 11, 1)):
    return month(rows, opening, start, date(2026, 11, 30), "November")


def test_months_in_any_order():
    assert check([november("400.00"), month([SALE])], GOOD).status == "NUMBERS ADD UP"


def test_a_missing_page_between_months():
    assert check([month([SALE]), november("390.00")], GOOD).problems == ["October closes at 400.00, November opens at 390.00"]
    gap = november("400.00", start=date(2026, 11, 3))
    assert check([month([SALE]), gap], GOOD).problems == ["October and November: the dates do not follow each other"]


@pytest.mark.parametrize("text", ["TRANSFER FROM SAVINGS", "LOAN PROCEEDS", "REFUND"])
def test_money_that_is_not_revenue(text):
    report = check([month([SALE, (3, text, "500.00")])], GOOD | {"monthly_revenue": D("800.00")})
    assert report.problems == ["the model says 800.00 a month, the rows support 300.00"]
    assert sum(report.not_revenue.values()) == D("500.00")


def test_an_unknown_deposit_waits_for_a_person_even_if_the_model_fits():
    rows = [SALE, (3, "DEPOSIT 5512", "40.00")]
    for said in ("300.00", "340.00"):
        assert check([month(rows)], GOOD | {"monthly_revenue": D(said)}).problems == ["40.00 came in without a clear source"]
    assert "300.00 to 340.00" in check([month(rows)], GOOD | {"monthly_revenue": D("341.00")}).problems[0]


@pytest.mark.parametrize("missing", list(GOOD))
def test_a_number_the_model_skipped(missing):
    assert len(check([month([SALE])], {k: v for k, v in GOOD.items() if k != missing}).problems) == 1


def test_bounced_payments():
    rows = [SALE, (3, "NSF FEE", "-35.00"), (4, "NSF FEE REVERSAL", "35.00")]
    assert check([month(rows)], GOOD).problems == ["the model counts 0 bounced payments, the rows show 1"]
    assert check([month(rows)], GOOD | {"bounced": 1}).status == "NUMBERS ADD UP"


def test_days_below_zero():
    rows = [(1, "RENT", "-150.00"), (1, "FEE", "-1.00"), SALE]
    assert check([month(rows)], GOOD).notes == ["the balance was below zero on 1 days"]


def weekly(text, times, step=7):
    return [SALE] + [(2 + step * i, f"{text} {1100 + i}", "-20.00") for i in range(times)]


def test_an_open_advance():
    s = month(weekly("NORTHLINE CAPITAL ACH", 4))
    report = check([s], GOOD)
    assert report.problems == ["the model counts 0 open advances, the rows show 1"]
    assert report.notes == ["20.00 left 4 times to 'northline capital ach': an advance is being paid back"]
    assert check([s], GOOD | {"open_advances": 1}).status == "NUMBERS ADD UP"


def test_a_repeated_debit_without_a_clear_name():
    report = check([month(weekly("ACH BLUE RIVER", 4))], GOOD)
    assert report.status == "NUMBERS ADD UP"
    assert report.notes == ["20.00 left 4 times to 'ach blue river': a person should name it"]


def test_what_is_not_a_repeated_debit():
    assert repeated_debits(list(month(weekly("SHOP", 3)).rows)) == []
    assert repeated_debits(list(month(weekly("SHOP", 4, step=9)).rows)) == []
    same_day = [(2, "SHOP", "-20.00")] * 5
    assert repeated_debits(list(month(same_day).rows)) == []


def test_the_sample():
    statements, model = load()
    report = check(statements, model)
    assert report.revenue == D("80967.40")
    assert report.not_revenue == {"funding": D("30000.00"), "own transfer": D("8000.00"), "money back": D("1240.00")}
    assert len(report.problems) == 4
