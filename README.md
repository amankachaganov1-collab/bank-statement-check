# bank-statement-check

An AI reads a bakery's bank statements and reports $61,353.70 of revenue a month. The rows support $40,483.70.

```
python demo.py
```

```
the AI says     61,353.70 revenue a month, no bounced payments, no open advances
the rows say    40,483.70 revenue a month
                30,000.00 was funding, not revenue
                 8,000.00 was own transfer, not revenue
                 1,240.00 was money back, not revenue

AS READ: REVIEW
  ! the model says 61,353.70 a month, the rows support 40,483.70 to 41,733.70
  ! 2,500.00 came in without a clear source
  ! the model counts 0 bounced payments, the rows show 1
  ! the model counts 0 open advances, the rows show 1
  - 1,150.00 left 6 times to 'northline capital ach': an advance is being paid back

ONE ROW LOST IN THE SCAN: REVIEW
  ! October row 6: the balance is off by 30,000.00, so a row is missing or misread

AFTER A PERSON NAMED THE DEPOSIT: NUMBERS ADD UP
  - 1,150.00 left 6 times to 'northline capital ach': an advance is being paid back
```

Python 3.11+, standard library only, no API key. The bakery, its bank rows and the AI's answer are made up.

## The idea

A bank prints the balance after every row. That is a free check on the reader: if one row is lost or misread, the next
balance does not fit. So the order is:

1. **Recount the rows.** Opening balance, every row, closing balance, and the next month opens where the last one closed. If
   anything is off, the report names the row and calculates nothing.
2. **Name every deposit.** Sales are revenue. Funding, own transfers and refunds are not. A deposit nobody can name stays
   unknown and goes to a person.
3. **Compare the AI's numbers with the rows:** monthly revenue, bounced payments, open advances.
4. **Show regular debits.** The same amount to the same name four times, at most eight days apart, is often an advance that
   is still being paid back.

The check never says "approve". It says whether the numbers add up. A person decides about money.

## Limits

- It starts after the rows are read from the PDF. It does not read PDFs.
- The words for sales, funding and transfers are a short English list. Real banks need a longer one per bank.
- It knows only the exact same amount as a regular debit. An advance paid as a share of daily sales is not found.
- If two mistakes cancel out in the same row, the balance still fits. A changed description is not seen either.
- I have not worked as an underwriter. The rules come from arithmetic and reading, not from a lender's policy.

## Tests

```
pip install pytest
python -m pytest
python break_it.py
```

40 tests. `break_it.py` breaks the code in 26 ways, one at a time, to see whether the tests notice. They catch all 26.

Built with an AI coding agent. MIT license.