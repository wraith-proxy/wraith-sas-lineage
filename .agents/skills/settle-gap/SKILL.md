---
name: settle-gap
description: Settle one Gap left by sas-parse. The agent proposes the missing hops, each with the line of SAS that shows it, a macro value the code does not say or the columns of an imported table, a person says yes or no, and the answer is kept in a local file that later runs read. Then the pattern is written as an invented job and a test, so a rule in the tool can replace the answer. Use when asked to settle, answer or close a Gap.
---

# Settle a Gap

A **Gap** is a place where `sas-parse` could not say where a column comes from. You propose the hops, a macro value or a column list. The person decides. You never answer for the person, and a run never calls an AI.

Give every command below the same inputs as a real run (`--code-dir`, `--macro-dir`, `--log-dir` and so on). Where the project uses uv, put `uv run` before `sas-parse`.

The answers file quotes the SAS of the estate. Keep it local and gitignored, for example `gap_answers.json` next to the code.

## Steps

Take one Gap at a time.

1. **Show it.** The Gap ids are in `provenance.json` under `gaps`.

   ```bash
   sas-parse --code-dir code --show-gap gap_1a2b3c4d5e6f
   ```

   It writes no file. It prints the reason, the step or call with its line numbers, the macros it calls, the macro values, the columns of the tables around it, and the keys and fingerprint of an answer. If it says the answer depends on the job's macro code because a variable is not known, tell the person: any change to that macro code will ask the question again.

2. **Propose** the hops from the printed code only. Each hop is a source table and column, or `made_in_step` for a value the step makes from nothing, with one whole line of that code. Where the Gap's `column` is null, each hop also names its target column in `to`: the cited line or a later step that reads the table must name it, or the step must copy the source table whole. A source column that the cited line names may be used even where `--show-gap` does not list it. Where a macro leaves a column as it was, give the column itself as its source. Say what you are not sure of. Propose nothing the code does not show. If it shows nothing, say so and stop.

3. **Ask** the person: yes or no. Show the hops and their lines. Ask for no name and store none. No answer means nothing is written.

4. **Write** the answer into the answers file, with today's date. Copy the keys and fingerprint. A yes is `accepted` with the hops. A no is `rejected` with no `hops`.

   ```json
   {"answers": [{
     "job": "load_price", "table": "MART.PRICE", "column": "region",
     "reason": "macro_not_supplied", "macro": "add_region",
     "verdict": "accepted",
     "hops": [{"table": "WORK.REGION", "column": "region_name",
               "line": "            from=work.region);"}],
     "fingerprint": "<copied>", "date": "2026-12-22"}]}
   ```

5. **Run** with the file and read what it says.

   ```bash
   sas-parse --code-dir code --gap-answers gap_answers.json
   ```

   After a yes, no line names the answer. The Gap of an answered column is gone; a Gap with no column stays and says which columns are answered. After a no, the Gap stays and says a proposal was turned down. A line saying the answer was refused or stale means it was not used: fix the proposal and ask again.

6. **Make it a rule.** Describe the pattern in general terms: which SAS statement, and what it does to which columns. Write it as an invented job of the bus estate, with a test that states by hand the hops a run should find, and offer both for a fixed rule in the tool. Never copy names, code or values of a real estate into the job, the test, a commit or a ticket. Once the rule finds every hop of the answer, the run says the answer is not needed, and it can be deleted.

## A macro value or a loop count

A Gap that says a `%do` loop runs as often as a macro variable says, which is not known, takes a value and no hops. Read the loop and the code that sets the variable. Propose the value only with its source: what a log, a listing, a table the person can look at or the person's own word shows. Never guess one. With no source, say so and stop. Ask the person yes or no, showing the value and the source. A `no` is `rejected`, with the same keys.

```json
{"answers": [{
  "job": "load_shop", "macro_variable": "nshops", "value": "2",
  "source": "the log of the last run: NOTE: ... 2 observations read",
  "verdict": "accepted",
  "fingerprint": "<from the Gap's context>", "date": "2026-12-28"}]}
```

Give one answer per variable the Gap names. The value is used only where the code does not give one. The hops the loop then makes are `person_confirmed`, and the Gap is gone. A changed loop makes the answer stale. Step 6 applies here too.

Any other macro value, as for a `%if` that is not worked out, takes the same answer. `--show-gap` then says "An answer may give a macro value" and prints the fingerprint for it, which may differ from the one among the keys. The source may also be the program's public repository. The value holds for the whole job.

## The columns of an imported table

Where `--show-gap` says "An answer may give the columns of", the table comes from a file that is not read. Propose every column of the table, as the import leaves it, only with its source: the file's header row, its documentation or the person's own word. Ask yes or no.

```json
{"answers": [{
  "job": "load_shop", "table": "WORK.PICKS", "columns": ["shop", "amount"],
  "source": "the header row of the picks workbook",
  "verdict": "accepted",
  "fingerprint": "<from the keys of --show-gap>", "date": "2026-12-29"}]}
```

One answer may open the Gap of another: run again with `--show-gap` and `--gap-answers` together. If an answer is refused, the run says why; do not work round it.

A `no_statement` Gap and a Gap with no code in a `.sas` file cannot be answered.

A worked example on a public program is in `tests/fixtures/settle_gap/TRIAL.md` of this repository.
