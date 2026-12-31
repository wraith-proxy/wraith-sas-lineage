# Settle a Gap, from Gap to rule

One run of the `settle-gap` skill on a public borrowed program,
`random_projections.sas` in `tests/fixtures/borrowed/sas-lexer/`.

**The yes and the no in this trial are invented for the demonstration.** No
person was asked. The answers are in `gap_answers.json` in this folder, and
`tests/test_parser/test_settle_gap.py` runs them.

## The Gaps

Before the rule below, the run had two Gaps, both on a table with no known
column:

| Table | Why |
|---|---|
| `WORK.NAMES` | `proc contents with out= writes a table of its own` |
| `WORK.RANDOM_FEATURES` | `no reader for proc score` |

`sas-parse --show-gap` on the first one prints:

```
   57  proc contents
   58  		data=&ds.(drop=id) /* do not use id variable in calculation */
   59  		out=names(keep=name)
   60  		noprint;
   61  	run;
```

The run does not know `&ds`, so it also says that an answer on this step
depends on the job's macro code, and the fingerprint covers all of it.

## Accepted

Proposal: `WORK.NAMES.name` is made by the step. `proc contents` writes one
row for each column of its input, so `name` holds column names, not the
values of any column. The line is `out=names(keep=name)`.

Invented answer: yes. The run with the file has `WORK.NAMES.name`, made in
this job and marked as confirmed by a person, and no Gap on `WORK.NAMES`.

## Rejected

Proposal: `WORK.RANDOM_FEATURES.id` comes from `L.ORIGINAL_FEATURES.id`,
because of the line `id id;` of `proc score`.

Invented answer: no. `out=random_features(keep=random_feature:)` drops `id`.
The Gap stays and says that a proposal was turned down.

## The rule

The pattern: `proc contents ... out=T(keep=columns)` describes a table. The
columns that `keep=` lists are made by the step and come from no column.

It is written as an invented job in `tests/test_parser/test_proc_contents.py`
and as a rule in the tool. Without `keep=` the tool claims no column.

With the rule, the Gap on `WORK.NAMES` is gone without an answer, and the run
says of the accepted answer: `the run has no such Gap any more`. The answer
on `proc score` still applies: that Gap stays.
