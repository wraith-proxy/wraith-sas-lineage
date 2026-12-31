# 👻 Security Statement

wraith-sas-lineage reads source code and log files. It does not read row data.
`sas-dbt` writes a dbt project from that code. Nothing leaves your machine.

---

## What it reads and writes

```mermaid
flowchart LR
    IN[".sas, logs, metadata XML/CSV,\ninventory and mapping spreadsheets"] --> TOOL["wraith-sas-lineage"]
    TOOL --> OUT["provenance.json, OpenLineage, viewer data,\nlineage.db, contracts, reports"]
    ROWS["Row data"] -.->|never accessed| TOOL
```

It never opens a database or SAS connection. Everything stays in local files.
That holds for `sas-parse` and `sas-dbt`: neither opens a network connection
or calls an AI service.

Things you run afterwards are your own. `dbt` may send anonymous usage
statistics unless you set `DBT_SEND_ANONYMOUS_USAGE_STATS=false`. A build on
BigQuery sends the SQL and the data to Google. An agent tool that runs the
`settle-stub` skill sends the Stub, which holds your SAS, to that tool's
service.

---

## Credentials

wraith-sas-lineage requires no credentials. It operates entirely on local files: `.sas` source code, execution log files, and the local SQLite database.

No tokens, API keys, or service accounts are required or consumed.

---

## Passwords are blanked

`sas-parse` and `sas-dbt` use one blanking function on everything they write
or print. A password value is replaced by `XXXX`. Quotes stay, so a blanked
string is still a string, and the rest of the statement stays the real code.

- **`sas-parse`**: `provenance.json`, the report and the screen. What is built
  from `provenance.json` (OpenLineage events, viewer data, `lineage.db`,
  contracts, the gaps report, the `sas-trace` workbook) holds only what is in
  it.
- **`sas-dbt`**: each file in the project, `report.md`, and the screen.

A `provenance.json` written by version 1.3.0 or earlier is not blanked. Run
`sas-parse` again, and build the other files again from the new one.

**Where a password stands.** A password word is `password`, `passwd`, `pwd`,
`pswd`, `passphrase` anywhere in a name, `pw` or `pass` alone or with a prefix
such as `db`, `ora`, `user`, `email` or `new`, `identified by`, and
`pwencode`. It counts inside a quoted text too. They blank:

- the first thing after it, where `=`, `=>` or a quoted key stands between
  (`name: value` needs a long name or a quoted key);
- the first thing after `identified by`, `pwencode(`, `pwencode in=` or a
  command flag;
- `%let` of such a name, the whole value;
- encoded values such as `{SAS002}...`;
- a password written inside a web address, between the user name and the `@`.

A value written after the word with only a space between is otherwise not
blanked: `select pwd from t` is code.

Both tools also blank a password where its name is not beside it. They learn
the values the code states, and blank each one wherever it may be inside a
quoted string, in either case. A password made only of digits does not match
inside a longer number. They learn:

- a quoted value after a name that ends in `password`, `passwd`, `pwd`, `pswd`
  or `passphrase` (digits may follow);
- in a `libname`, `filename`, `connect`, `signon` or `rsubmit` statement, the
  value, quoted or not, after such a name or a `pw` or `pass` name;
- the value of a macro variable, in the code or the log, whose name holds one
  of those words anywhere or is a `pw` or `pass` name;
- by the same rule for names, an argument given by name in a macro call
  (`%go(pw=value)`), a default in `%macro go(pw=value)`, and a parameter value
  an `mlogic` log states.

The code read includes the shared macro and `%include` files a program uses.
With `--metadata-run`, `sas-parse` also reads the job's stored code and mapping
expressions.
An `%include` is followed only if the
file it names lies in the program's own folder, the `--code-dir` folder or a
`--macro-dir` folder. `sas-parse` may also read a `--macro-dir` file by its
file name, where the path is of another machine or holds a macro variable;
where a path holds macro code, it learns passwords from every `.sas`, `.inc`
and `.txt` file in those folders. A shared file that cannot be opened is passed over without
a message, so a password stated only there is not learned.

How far a learned password reaches differs:

- **`sas-parse`** is per job: a password stated anywhere that belongs to a job
  (its code, shared files, log, stored code or mapping expressions) is blanked
  in all of them. Stated in one job and repeated bare in another, it stays in
  the other.
- **`sas-dbt`** is per run: the report, shared models and YAML mix programs, so
  a password any program states is blanked in all of them.

`sas-dbt` also blanks a learned value without quotes in two places:

- in the text it shows from a log, before that text is cut short;
- in the value of a dbt variable, in `dbt_project.yml` and in the `var(...)`
  default of the SQL, also where the password is only a part of the value. A
  number that holds one becomes `XXXX` whole. A model that used the number
  bare then does not build until you give it a value.

A value passed by position (`%go(value)`) has no name and is learned only
where the macro's parameter is used as a password (below). A password used as
part of a table, file or format name or a path stays. Outside the two places
above, one that the code uses as a bare word or number stays, unless it stands
in a macro statement or call, or quotes round about make it look like part of
a string (see below).

The rule that a name must end in the word is for code: `password_status = x`
there teaches nothing, but `%let password_status = x` does. Outside the
statements listed, as in data set options, a `pw` or `pass` name or a value
without quotes teaches nothing. A value under four characters is not learned.
Where the first thing after a password word is, or holds, a macro reference
or macro function (`password=&k`, `-password &k`, `https://u:&k@host`,
`Pwd={&k}`, `pw=%upcase(&k)x`), in any statement, all it can stand for is
learned. Here a space alone between is enough, and the word must end the name.
Learned are the written value, each value a `%let` or the log gives each
variable in it, followed through other variables, and the text inside and on
both sides of any macro function. `&&stem&i` brings every variable whose name
starts with `stem`. A macro parameter brings what each call of its own macro
gives it, by name or by place, and its default, where the code of the macro is
read. So `keep pwd &names` learns what `&names` holds. Not learned: a value
made by `call symput`, `%sysfunc` and the like (only the text written inside
them), and a value returned by a macro call that stands as the password. A
value under four characters is never learned.

Both tools blank a text whole and cut it short afterwards, for a snippet or
a message. So a cut cannot leave the start of a password behind.

It works by pattern. A password in a shape the patterns do not know stays.
Look at the output before you share it.

It can blank too much. A column that happens to be called `pass` has its value
blanked in the code, and so does a quoted string that happens to hold a learned
password. A table name can be blanked the same way, and then the dbt model that
reads it does not build. The tools do not try to tell which quote opens a
string: a learned value is blanked whenever the same kind of quote stands
somewhere before it and somewhere after it, whenever a quote stands next to it,
and whenever the text holds an odd number of one kind of quote. So a column or
variable name, or a bare use, that equals a password is blanked too when it
sits between two strings or beside a stray quote.

**Log-derived text** in `sas-dbt` is blanked too. When a log is given
(`--log-dir`), the flags and the evidence added to Stubs say what the log
resolved a macro variable to. A variable whose name looks secret (a password
word, or `secret`, `token`, `key`, `credential`) is shown as `XXXX`. Any value
that is a secret in the code or the log is replaced with `XXXX` wherever it
appears in that text.

**Typed-in data is not blanked.** Rows typed into a program (`datalines`)
are copied into a model or a seed. A column whose name sounds personal (name,
mail, phone, birth, address, postcode and similar) is flagged
`personal-data`. The values stay in the project. Remove them or do not
commit the project.

`sas_check/` can hold real data, because you put SAS's tables there. It is
in the project's `.gitignore`. The DuckDB file `dev.duckdb` is too.

---

## A SAS log can hold passwords

`mprint` writes the statements that ran, with macro variables resolved.
`symbolgen` writes the value of each macro variable. A password that a
program sets in a macro variable, or writes in a `libname` or connection
statement, can be in the log in plain text.

Keep logs out of git, and do not share a folder of logs. The tools blank what
they write, never the log itself. `sas-dbt` reads a log only to check the macro work,
and blanks what it shows from it, as above. A value from a log is never
written into a model's SQL. It can appear as evidence in a Stub's reason.

---

## The outputs are sensitive

`provenance.json`, the OpenLineage events and the viewer data contain **whole
statements of your SAS code, verbatim**, with table and column names, paths
and flag snippets. Passwords are blanked by pattern, as above, but a token, a
key or a password in an unknown shape can be copied into them. Look at an
output before you share it, and do not publish or commit it.

---

## Secrets in SAS code

The pre-commit configuration includes `detect-secrets` to block accidental credential commits. If it flags a false positive, update `.secrets.baseline` rather than disabling the hook:

```bash
detect-secrets scan > .secrets.baseline
```

---

## The web UI

`sas-ui` has no write endpoints and no authentication. It is a Flask
development server, bound to your own machine. Never expose it to a network or
put it behind a public proxy.

---

## Reporting vulnerabilities

Email `hello@thomaspeoples.com`. Please do not open a public issue.
