# 👻 Architecture

One parser writes `provenance.json`. Everything that reads lineage reads that
file and never goes back to the code.

`sas-dbt` is the other way in. It reads the same code with a translator and
writes a dbt project. The two share one reader for hand-written code
([below](#where-sas-parse-and-sas-dbt-meet)).

```mermaid
flowchart TD
    CODE[".sas files"] --> PARSE["sas-parse"]
    LOGS["logs"] --> PARSE
    META["metadata run"] --> PARSE
    INV["flow inventory"] --> PARSE
    XLS["mapping workbooks"] -.->|compare only| PARSE
    PARSE --> PROV["provenance.json"]
    PROV --> OL["sas-openlineage"] --> EVENTS["OpenLineage JobEvents"]
    PROV --> TR["sas-trace"] --> XLSX["trace workbook"]
    EVENTS --> VD["sas-viewer-data"] --> VIEW["lineage viewer"]
    PROV --> MAP["sas-map"]
    MAP --> ODCS["ODCS contracts"]
    MAP --> DB["lineage.db"] --> UI["sas-ui"]
```

---

## Inside the parser

1. **Walk.** Each `.sas` file is paired with its log. The file name is the job
   name.
2. **Scope librefs.** Every job's `LIBNAME` statements are read before any
   table is named, so a libref means the same thing across jobs.
3. **Split and extract.** Code is split at step boundaries and every extractor
   that recognises a block runs on it: flat file reads, surrogate keys, DATA,
   PROC SQL, PROC APPEND, PROC SORT, other PROCs, RSUBMIT, SCD2 and unknown
   macros. A job that reads a table whose columns another job declares is run
   again with that knowledge.
4. **Merge.** Metadata run and flow inventory add jobs, flows, triggers and
   tables.
5. **Stitch.** Hops through temporary tables are joined into chains between
   real tables. Query aliases are resolved to the tables they name.
6. **Check.** Consistency checks run on the result; failures become flags.

### Where values come from

A macro variable is taken from the log first and from `%LET` in the code
otherwise. The exception is variables that DI Studio reassigns at every step,
where the code is right and the log's single value is not
([ADR 0003](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0003-in-code-values-beat-log-for-step-scoped-macro-vars.md)).
The values at a place in a program are not read from its top each time:
`macro_text.Replay` keeps what reading up to the end of a statement leaves and
reads on from there.

A column's type, format, length and label have one owner, `parser/column_types.py`.
The readers of the DI column macros, the logs and the metadata run say what they
saw of a column, and when the parse ends the module settles each fact from the
surest source that states it, and keeps where the format, length and label came from.
The order is in
[ADR 0006](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0006-order-of-evidence-for-what-a-column-is.md).
What is seen on a second object made for a column is kept with the first.
The same step then sets the column's kind, from the type and the format, by
the one table of formats in `parser/column_kinds.py`.

Constraints belong to a table, not to one column, so `parser/constraints.py`
owns them. It reads each program's statements in order, and at the end of the
parse sets `nullable` and `primary_key_position` from what every program
leaves declared.

What a table is and what one row stands for are worked out from each
program's statements (`parser/statement_walk.py`). `parser/descriptions.py`
chooses the description, and `parser/grain.py` alone owns the grain.

### Stable ids

Ids are `<prefix>_<first 12 of sha256>` of the upper-cased name, so reruns can
be compared
([ADR 0001](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0001-name-hashed-identity-over-metadata-ids.md)).

The same input gives the same output on every run, under any Python hash
seed. Nothing that is written or picked may take its order from a set: keep
the input order (`dict.fromkeys`), or state the rule for the pick.

### Answers to Gaps

`parser/gap_answers.py` puts a person's answers in after the Gaps are made;
`parser/given_answers.py` puts macro values and column lists in before a run.
An answer is matched to a Gap by job, table, column, reason and macro, and
holds only while its fingerprint does. Accepted hops join the other edges
and are stitched again, so they pass through WORK tables and every check as
any hop does. A macro value an answer gives (the count of a `%do`) goes in
before the job is read, where the code gives none. No AI service is called: a skill may propose an answer, and
only a file a person agreed to reaches the run.

---

## The translator and `sas-dbt`

```mermaid
flowchart TD
    CODE[".sas files"] --> PREP["DI clean-up, macros worked out"]
    PREP --> READ["one reader per construct"]
    READ --> STEPS["steps and Stubs, in memory"]
    STEPS --> JOIN["several programs joined"]
    JOIN --> FOLD["fold into models"]
    FOLD --> PARTS["writer parts"]
    PARTS --> FMT["SQLFluff"] --> PROJ["dbt project and report.md"]
    LOGS["logs"] -.->|check only| STEPS
    STEPS --> UR["user reader of sas-parse"] --> PROV["provenance.json"]
```

Four layers. Each one knows only the layer before it.

1. **Readers.** `translator/program.py` turns a file into a `Program`.
   `sas-lexer` makes the tokens (`translator/tokens.py` is the only module
   that imports it). Macro code is worked out first (`macros.py`, `shared.py`
   for macros in other files). The statements are split into blocks, and
   each block goes to the readers in `translator/readers/`, one module per
   construct: DATA step, PROC SQL, SORT, MEANS, FREQ, RANK, TRANSPOSE,
   APPEND, DATASETS, IMPORT, FORMAT, REPORT. Every reader that is not sure
   says so by raising `Refused`; the block becomes a Stub. Every statement
   ends in a step, a Stub or an untranslated entry, so nothing is lost.
   For lineage only, the output tables of UNIVARIATE, FREQ, TABULATE,
   CONTENTS, COMPARE, CORR and ODS OUTPUT are Stubs that
   `parser/report_tables.py` lists and traces from the columns in
   `parser/report_columns.py`. The statistics procedures and PROC
   FORMAT CNTLOUT= are Stubs too: `parser/procedure_tables.py` holds each
   as data (which option names a table, and what its columns are made of),
   and one reader lists them.
2. **Steps.** `translator/steps.py` is plain data: a `Step` has an output
   table, its inputs, one `sqlglot` `SELECT` tree, a load mode, its place in
   the source and its flags. A `Stub` has the same names and the reason, and
   no tree. Nothing here knows dbt.
3. **SQL builders.** What turns SAS into a tree sits beside the readers:
   `sas_sql_text.py` (SAS words and literals as plain SQL, before `sqlglot`
   sees them), `sas_rows.py` (the places where SAS gives other rows than
   SQL: missing values, trailing blanks, sort order), `sas_functions.py`,
   the `data_step_*` modules (a DATA step run the way SAS runs it for one
   row), `proc_sql_*`, `formats.py`, `dataset_options.py` and
   `history_load.py`. Where a rewrite changes the rows, a comment says so.
4. **dbt writers.** `dbt_project/join.py` settles several programs.
   `fold.py` makes one model per target and puts working tables in it as
   CTEs. Each module in `dbt_project/parts/` has a `files(plan)` that returns
   `{path: text}`; `writer.py` merges them in name order, and YAML files
   that two parts write are merged by key. A new file is a new part, or a
   new file under `templates/`. `formatting.py` runs SQLFluff over the
   models. `rerun.py` keeps the record that lets a rerun leave your edits
   alone.

Each program is read in a separate process with a time limit
(`translator/safe.py`). A program that fails, hangs or kills its process
becomes a Stub for each table a plain scan of its text finds written, and the
run goes on.

### Where `sas-parse` and `sas-dbt` meet

`parser/user_reader.py` is the reader of hand-written code in `sas-parse`:
User programs, and the text between DI's User Written markers. It calls the
translator's `read_program` and turns each step into tables, columns and
hops (`parser/user_lineage.py` walks the tree). Where a `*` copies a table
whose columns are not known, the walk lists the columns the step names: those
in the tree, and from `names_read` (`parser/stub_trace.py`) the ones the tree
has lost, such as a `by`. The dbt SQL does not change.

In a hop from a DATA step, the transformation logic is the text of the SAS\nstatement that makes the value and the Statement chain names the lines the\nvalue rests on, on both readers. Where a declared mapping gives only the\nexpression, the two are compared as expressions.\n\nA DATA step is followed first (`parser/pdv`, ADR 0009, brought into these
shapes by `parser/pdv_step.py`). Where that knows every statement, its result
is the step's: the columns, what each is made from and the Statements. Else
the whole step is read as the rest of this section says, never half and half,
and `parse_report.json` counts why under `data_steps`. That is also so where
the step holds macro code that is not worked out, and where an input's columns
are not known and the translator made SQL for the step (ADR 0009). A step that
writes no row
is read that way too; where the translator cannot read it (a `stop`), its
table gets its columns with no source, as no value reaches them.

The steps are walked in program order. A step that is not translated is read
for its columns when the walk reaches it (`read_stub`, given by
`stub_reader.py`), so a later `*` knows them. They are not known where no reading
lists them all, and then the copy has a Gap for its table.

A table has that Gap by default. `StepWrite.unlisted` says why, and a reading
empties it only where it shows that every column is listed, so a form no
reader knows never looks complete. `gap_finder` is the one place that turns
it into the Gap. Every reader of a table whose write stays unlisted takes
its columns as not known, unless the file reader knows every name.

Lineage asks less than dbt: which columns an expression reads, not what it
computes. So `sas-parse` calls `read_program` with `for_lineage`. A PROC SQL
statement, DATA step or PROC MEANS that is refused is then read a second time
by the same readers, inside `translator/refused.py`'s `for_columns`. In that
reading a reason that concerns only the value (`refuse`) no longer stops the
step, and a reason that leaves the columns unknown (`raise Refused`) still
does. `translator/column_text.py` holds the looser token passes of that
reading: they give every call a name `sqlglot` cannot mistake for its own,
take a word such as `all` or `from` for a column where a value has to stand,
and keep the SAS text of each expression for the hop. Where the code does not
settle which columns are read, the value is marked `unsettled` with the
reason, and the column gets a flag. The tree of such a reading is never SQL
to run, and `sas-dbt` never asks for it: there the step stays a Stub.

The row counter `_n_`, a row order the program does not settle, a
`descending` or `notsorted` `by`, a many-to-many merge and `proc append`
with `force` stop a model and not the lineage. A column a DATA step takes
from other rows is flagged as depending on the order of the rows. So is
each plain copy, except the `by` keys, where that order decides which row it
comes from: a many-to-many merge, `proc sort nodupkey`, or a filter on what
other rows hold. A filter on `_n_` flags every plain copy, `by` keys too. A
column made only from `_n_` is flagged as generated and has no source.
A row order is a Flag and never a Gap, for the sources are all known.

In PROC MEANS or SUMMARY a quantile, `range`, `skew` and the other statistics
of one variable that have no SQL here read that variable. With `autoname`,
only a quantile is named (its keyword is the suffix); for the others the
name is not settled, so the step stays a Stub.

So do these, which the lineage reading takes and `sas-dbt` still refuses.
`except all` and `intersect all` of PROC SQL give the columns of the first
query. PROC MEANS and SUMMARY take `id`, `descending`, numbered lists,
`_numeric_`, `_character_`, and the `levels` and `ways` options.

PROC TRANSPOSE names its columns by the values of the data, so for lineage
alone `translator/transpose_columns.py` works them out where
`translator/held.py` knows the rows: typed into the program, and carried by
steps that are followed in full. Those are a DATA step or PROC SQL query
that only copies, and a PROC SORT with `by` alone, which gives the new
order. Any other form or option, a later statement that does more than read
the table, or `options obs=` leaves the table unknown. It gives no columns
for a form whose names are not certain, such as a missing or negative ID
value, or two ID variables with no `delimiter=`. An input that may hold
`_NAME_` gets no value column from PROC TRANSPOSE without `id`.
The macro statements that only log or set things (`%put`, `%sysexec` and the
like) are passed over, the macro functions that give back their text (`%str`,
`%upcase` and the like) leave that text, and `%eval`, `%length`, `%index` and
`%substr` are worked out on constant text; any other macro word of SAS still
stops the step. `select` is read as the `if` chain it stands for, a sum after
an `in` list is read, and `substr(x, 1, 1) = y` gives `x` both its old value
and `y`. `call symput` changes no variable; `call scan` and `call catx` give
theirs a source; a routine that is not known leaves each variable it names
with its own value and a flag.
A variable declared before the `set` (`length`, `attrib`, `format`) keeps
the table's column, an array named like a function is the array, `update`
reads both its tables, and values inserted into a made table are generated.
A step refused only for running values it writes (`total + x`,
`total = max(total, x)`) is read once more: each such value comes from its
own expression and is flagged as depending on the order of the rows.

A DATA step is first followed statement by statement (`parser/pdv`). There a
hash object holds every value ever put into it, by `dataset:`, `add`,
`replace` or `ref`, a key used to look up is no source of what is found, and a
table it writes has the columns of `definedata`.

A file that a hand-written program includes is read where the `%include`
stands, as SAS does, so it sees what the program set before it and what it
sets holds after it. The Statement of its steps is cut from the file itself.
In generated code, a file that holds steps is read as its own part of the job.

Which columns `set ... key=` reads by
is not said in the step, so a column only its table is known to hold gets a
Gap where another input's columns are not listed. A prefix list (`sev:`)
gives a Gap, not a column.

A step that both readings refuse, and that `parser/pdv` does not follow, is a
Stub in the lineage too. It still gives its tables, and its plain column copies are traced and flagged
(`parser/stub_trace.py`). The trace reads the text the macro reader filled,
unless macro code (`%name`, `&name`) is left. It also follows a DATA
step statement by statement where it can: assignments, sums, `if` and `else`,
`do` blocks, the `set` options `end=`, `nobs=` and `indsname=` (their
variables come from no column), and the `infile` and `input` of a step that
reads a file and makes values from its fields. What a condition reads is a
source of each value set under it, and a value kept from row to row has
every source the step can give it. With an `output` in the step a column has
what it held at each one, else what it holds at the end. A step that writes
several tables is followed once for each, an `output` of another table doing
nothing. A `%if` that was not worked out may stand
in such a step where its branches hold only assignments, `if ... then`,
`else` and `do` ... `end`: the columns it may assign, and those read from
them, get a Gap and no source, and the others keep their hops. Any other
statement, there or in the step, `return` among them, ends the trace, as
does macro code left inside a statement (a `%if` half way through one), and `sas-dbt` still writes
a Stub. A Stub keeps a Gap for its
table unless every column is listed: by the step's own `keep`, from inputs
whose columns are all known, or by the file reader
(`ExtractResult.complete`: every variable of the table is read from the
file, so a computed one that is not traced keeps the Gap). A MODIFY adds no column, so it keeps none. A
`drop=` or `keep=` list that only the type or order of the columns decides
keeps the Gap and lists no doubtful column. A traced hop says no expression,
so it disagrees with no mapping or metadata, and where one of those gives a
column's sources, a value kept from row to row adds no Gap to them.
Where hidden code cannot place a
name, a later reading that finds it in exactly one input, with the columns of
every input known, takes that Gap away (`placed_names`). An expression that cannot be read puts only the
variable it sets in doubt. If the tracing of a step fails in a way nobody
foresaw, the step gets a flag with the error's name and the run goes on
(`flag_failure` in `parser/user_reader.py`).

A block has one owner (`parser/ownership.py`). Hand-written blocks go to the
user reader. DI-generated blocks keep the extractors above, and their lineage
is unchanged. For a DI job, `translator/di_lineage.py` holds what the
translator read for a generated step against what `sas-parse` gives. If they
differ, the `sas-parse` hop stands and the step gets a `lineage-differs`
flag.

A macro value that a macro not supplied may have changed is used, and each
column hop it leads to gets a Gap beside it. The doubt is kept where the value
is filled in, and all readers ask the same rule which columns it reaches
(`parser/doubted_statements.py`). A value that only chooses rows (WHERE, ON,
HAVING, BY, an IF that keeps or deletes a row) leaves only the job's flag:
where each value comes from stays the same.

A macro value that is not known costs the same, where it can only be one
value: inside the quotes of an expression, or with a comparison or arithmetic
operator directly before it and an operator, a closing bracket, a comma, AND,
OR, AS, THEN or the end of the clause directly after it
(`translator/one_value.py`). The step then has a flag that names the variable.
Anywhere else, as in a list of names, a whole clause or a table name, the Gap
on the step stays.

A macro function built into SAS works on text before the step runs, so it
reads no column. Where the macro reading cannot work one out, the reading for
lineage puts a literal that holds the call in its place
(`translator/stand_in.py`), and the step keeps its hops. If the function gives
text and is given words or a macro reference, its result may be a column name:
each column hop it leads to gets a Gap beside it. Where the result is a table
or column name, or a part of one, a marker name stands for it. A marker is
never put out (`parser/stand_in_gate.py` is the one way out): the reader
leaves out what it names, leaves a Gap that names the function, and keeps the
other hops. A table of no known name that a `set`, `merge` or union reads may
give any column, so each gets the Gap beside its hops; in a join, the columns
with no alias or with its alias; where it only chooses rows, a Flag says it
and there is no Gap. A `drop` list with such a name may
leave any column out, so each column gets a Gap. A written table with such a
name has no table to hold a Gap, so a Flag says it. DI code is read as
written, so its readers put the markers in themselves. The reading for SQL
refuses all of these.

So the lineage in the viewer and the SQL in the dbt project come from the
same readers of the same code.

### Steps live beside `provenance.json`

Steps are a second model of the code, not a field of `provenance.json`. They
are never written to a file. `sas-dbt` writes no `provenance.json`, and
`sas-parse` has no step in its output. The reasons are in
[ADR 0004](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0004-steps-held-beside-provenance-json.md).

### `sas-lexer`

The lexer is a dependency, not a part of this repository. Why it was chosen,
and its licence, are in
[ADR 0005](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0005-sas-lexer-as-the-tokeniser.md).

---

## Modules

All under `src/sas_lineage/`.

| Module | Does |
|---|---|
| `models.py`, `ids.py` | Data model and stable ids |
| `parser/builder.py` | Runs the pipeline above |
| `parser/assembly.py` | The Provenance under construction: its stores and add rules |
| `parser/job_reading.py` | One job pair read into one `JobRun`: code, log, blocks, User code, Statements |
| `parser/stub_reader.py` | What one job's User code says of the Stubs, and the hops it draws |
| `parser/cli.py` | The `sas-parse` command |
| `parser/blocks.py` | A job's code cut into its steps |
| `parser/macro_text.py` | What the macro processor makes of code before SAS reads it |
| `parser/as_written.py`, `unnamed_tables.py` | Table names written into the program, so every reader sees the same ones |
| `parser/unsettled_names.py` | Writes whose table name does not settle |
| `parser/table_identity.py`, `user_library.py`, `work_alias.py` | Libref scope, table ids, the USER library, a libref on the WORK directory |
| `parser/sql_passthrough.py`, `sql_writes.py` | Pass-through SQL; SQL statements that write without a query |
| `parser/pdv/`, `pdv_step.py` | One DATA step followed as SAS runs it (ADR 0009) |
| `parser/procedure_step.py` | A parsed procedure step and the table it reports; shared by the two procedure readers |
| `parser/procedure_tables.py` | Output tables of the statistics procedures and PROC FORMAT CNTLOUT= |
| `parser/report_tables.py`, `report_columns.py` | Output tables of the reporting procedures; the columns of UNIVARIATE's and FREQ's |
| `parser/unmade_tables.py`, `model_reads.py`, `score_names.py` | `ods output` names a step does not make; columns a model procedure reads; PROC SCORE's columns |
| `parser/exports.py` | The tables a step writes to a file |
| `parser/known_shape.py` | Every column of each table a job reads |
| `parser/log_counts.py`, `log_listing.py` | Column counts and PROC CONTENTS listings in a log |
| `parser/typed_values.py` | The values a program types into a table |
| `parser/inheritance.py` | What a copied column gets from its source |
| `parser/family_members.py` | Names given to the columns of a Column family |
| `parser/user_attributes.py` | What a hand-written step does to type, length, format and label |
| `parser/write_order.py` | Which writes of a column each hop's step reads |
| `parser/freshness.py` | Freshness and SLA inference |
| `parser/gap_notes.py` | What is filed about a job's code, for the Gaps |
| `parser/gap_answers.py`, `given_answers.py` | A person's answers to Gaps: read, checked and put into the run |
| `parser/doubted_statements.py`, `doubted_names.py` | Which columns a doubtful macro value reaches |
| `parser/unread.py`, `unread_feeds.py` | Code the DI reader takes nothing from; which columns of hand-written code a table of unknown name may feed |
| `parser/endsas.py`, `failed_program.py` | Where ENDSAS stops a program; a program the tool fails on |
| `parser/stand_in_gate.py` | Nothing that holds a stand-in name is put out |
| `parser/patterns.py` | SAS Perl regex patterns as Python `re` |
| `parser/metadata_jobs.py` | Adds the jobs of the metadata run |
| `parser/column_types.py` | What was seen of each column's type, format, length and label |
| `parser/column_kinds.py` | What a column means, from its type and format |
| `parser/constraints.py` | `not null` and primary key constraints |
| `parser/descriptions.py`, `grain.py` | What a table is, and what one row stands for |
| `parser/statement_walk.py` | A program's statements in order, for those two |
| `parser/walker.py`, `log_resolver.py` | Pairs files; reads logs |
| `parser/extractor.py`, `extractors/` | The extractor interface and one per step type |
| `parser/sql_tokeniser.py` | Depth- and quote-aware SQL scanning |
| `parser/di_headers.py`, `edge_merge.py` | DI Studio mapping macros; stitching |
| `parser/stored_attributes.py`, `di_attributes.py` | Type, length and format stated by SAS text and by DI code |
| `parser/metadata_run.py`, `metadata_steps.py` | Metadata run folders |
| `parser/columns_export.py` | Reads the `--columns` export |
| `parser/grid.py` | Reads a delimited or XLSX file as rows of text, for the columns export and the flow inventory |
| `parser/flow_inventory.py`, `reconciler.py` | Spreadsheet inputs |
| `parser/step_writes.py`, `gap_finder.py` | What each step writes and could not explain; the Gaps that follow |
| `trace.py` | Walks a column's trail back to its sources, past a Gap by table |
| `invariants.py` | Consistency checks |
| `openlineage/`, `viewer/` | JobEvents and viewer data |
| `trace_export/` | The trail of each final column as an Excel workbook (`sas-trace`) |
| `schema_mapper/`, `web_ui/` | SQLite, ODCS, Flask explorer |
| `parser/user_reader.py`, `user_lineage.py`, `ownership.py`, `stub_trace.py` | Lineage for hand-written code, from the translator's steps |
| `translator/` | `sas-dbt`'s reader: tokens, macros, statements, one reader per construct, the SQL builders |
| `dbt_project/` | `sas-dbt`: the command, folding into models, writer parts, reruns |

---

## Decisions

- **Flag, never drop.** A silent gap makes a lineage graph wrong, so each
  missing hop is a Gap in its own list, never a made-up row of
  `lineage_chain`.
- **One seam.** `provenance.json` keeps every consumer independent of SAS.
- **Static OpenLineage events.** wraith reads code and never watches a run
  ([ADR 0002](https://git.thomaspeoples.com/thomaspeoples/wraith-sas-lineage/src/branch/main/docs/adr/0002-static-openlineage-jobevents-with-sas-native-names.md)).

## Conditions

In both readers, a condition that chooses the value of a column is a source
of that column: IF/ELSE, SELECT/WHEN, `ifn`, `ifc` and CASE WHEN. A
condition that only chooses rows is not: WHERE, HAVING, ON, a subsetting IF,
`if ... then delete` or `output`, and BY. `first.K` and `last.K` count as K.

In a DATA step that is followed, a RETURN that can be passed over writes the
row, so its condition is a source of what every later statement sets. With an
OUTPUT statement it writes none: the condition chooses rows, unless that way
has written a row first. A value kept from row to row (RETAIN, a sum, an
array that is `_temporary_` or has initial values), and a value that either
of two tables may give, marks every column made from it as depending on the
rows. A step over 100,000 statements and array elements, or with more than
10,000 array elements, is left to the other readers.

What decides how often a DO loop runs (its bounds, WHILE, UNTIL and the
condition of a LEAVE) is a source of its index and of every variable set in
it: `do until (last.K)` gives K. END= gives nothing, as it is no column. The
key of a hash look-up is no source, as ON is none: it chooses the row. So the
return code of a method lists nothing, and what FIND brings into a variable
comes from the column of the table.
