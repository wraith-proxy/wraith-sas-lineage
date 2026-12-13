# In-code values of step-scoped macro variables beat the log

A **step-scoped macro variable** (SYSLAST, `_INPUT`, `_OUTPUT`) is one the
generated DI code reassigns at each step boundary. Its value at a given
step is the one the code assigns at that point. The log records one flat
value per name for the whole run, so it is right for at most one step.
For these names the in-code value overrides the log. The rule "log always
wins" still holds for every other name.

The override lives in `LogResolver`. `apply_lets` replays the `%LET`s of
each `globals_` block in order into an in-scope table, and `resolve`
reads that table before the log's table. `load_code_macros` still seeds
the flat table from code, but only through `setdefault`, so the log keeps
priority there.

## Considered Options

- Log always wins for every name: rejected because SYSLAST would resolve
  to the run's last value for every step, and lineage would point at the
  wrong input or output for all but one.
- Per-step values taken from the log: rejected because the log's
  resolution store is keyed by name alone, so there is no step key to
  match against.

## Consequences

The override applies to every name a `globals_` block `%LET`s, not only
the three named above; the names are the ones where it matters. A
reassignment inside a step block is not replayed by `apply_lets`. SYSLAST
chains are instead harvested from the DI headers by `_harvest_syslast`.
