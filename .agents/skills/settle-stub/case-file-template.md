# Case file: <name>

State: open
Round: 0
Failed in a row: 0
Passwords: none here. Blank any you meet; add none.
Data: every row below is invented. No real data, no rows from `sas_check/`.

## Stub header

Copy the Stub's comment lines here, unchanged. They hold the reason, the
SAS file and lines, what it reads and writes, and the SAS itself.

## Inputs and outputs

One line per table. Columns and types as far as known.

| Table | Read or written | How SQL reads it | Columns |
|---|---|---|---|

## Current SQL

```sql
```

## Translator notes

One line per SAS statement: what it does, and the SAS rule the SQL relies on.

## Example rows

Invented rows that every attack may reuse, as DuckDB `create table` and
`insert` statements.

## Trap checklist

The challenger marks each line `applies` or `not in this SAS: <why>`, then
`tried in attack <n>`. The translator's ruling checks every
`not in this SAS` reason.

Rulings on an attack: `succeeded`, `failed: <reason>` or `open: <reason>`.
States: `open`, `waiting for SAS output`, `unproven`, `stub`, `proven`.

- missing values
- blanks
- sort order
- ties
- many-to-many `merge`
- `retain`
- `first.` and `last.`
- dates
- lengths
- dividing by zero
- `where=` against `if`
- rounding

## Attacks

One block per attack, written by the challenger and ruled on by the
translator. Layout in `challenger.md`.

## SAS to run

None yet. When documentation does not settle a point: a small SAS program on
invented rows that ends with a `proc print` of its result.

## SAS output

None yet. A person pastes what the program above printed.
