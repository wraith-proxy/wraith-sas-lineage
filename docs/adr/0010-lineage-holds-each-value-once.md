# Lineage holds each value once; sas-dbt keeps the whole expression

The DATA step reader that makes SQL serves both `sas-parse` and `sas-dbt`.
It pasted each held value into every use, so a value assigned from itself
doubled at each line (#442). On the lineage path a value is now held once,
and each use points to it with only what lineage reads: its columns, the
markers of what is unsettled or read by row, its windows and subqueries. A
hop shows its Statement as written and its Statement chain, never an
inlined formula. `sas-dbt` keeps the whole expression, because the SQL it
writes must state it, and keeps the #442 guard.

## Consequences

The two sides of one reader now differ on purpose: a fix to one is not a
fix to the other. A hop's transformation logic is the Statement's text, not
the formula SQL would compute.
