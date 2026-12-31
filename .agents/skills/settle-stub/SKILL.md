---
name: settle-stub
description: Settle one Stub in a dbt project made by sas-dbt. A translator writes the SQL, a challenger attacks it with runnable DuckDB examples, and the result is an unproven model that a normal build refuses, or a Stub that stays a Stub. Only real SAS output a person supplies makes it proven. Use when asked to settle, translate or replace a Stub.
---

# Settle a Stub

A **Stub** is a model in `models/stubs/` whose only statement is `select error('Stub: ...')`. Its header holds the SAS that could not be translated. This skill turns one Stub into SQL and tries to break it. A Stub and an unproven model fail a normal `dbt build` and what reads them is skipped; only a proven model builds.

Agents share the same beliefs about SAS, so they cannot prove anything about it. **Proven** means the final table matched real SAS output that a person put in `sas_check/expected/`. This skill never writes there. It runs no SAS.

## Words

- **Case file**: `case_files/<name>.md` in the dbt project, from [case-file-template.md](case-file-template.md). The only memory between turns.
- **Turn**: one agent, one job, from the case file alone.
- **Attack**: the challenger's try at showing the SQL differs from SAS.
- **Round**: one attack and one ruling. At most five.
- **Ruling**: the translator's verdict on an attack: `succeeded`, `failed` or `open`.

Run `dbt` from the project folder. Where the project uses uv, put `uv run` before `dbt`, `python3` and `sas-dbt`. Run a DuckDB example with `python3 -c` and the `duckdb` package, or the `duckdb` command line. Without uv, install `dbt-duckdb`, which brings `duckdb`.

## How turns run

With subagents: start a new subagent for every turn. Give it two paths: its instructions ([translator.md](translator.md) or [challenger.md](challenger.md)) and the case file. If it cannot edit files, append its text to the case file yourself.

Without subagents: you play each side in turn, reading that side's instructions and the case file from disk again before each turn, as if a stranger wrote the rest.

## After a ruling, look here

The case file keeps `State`, `Round` (rulings so far) and `Failed in a row`. After each ruling: `Round` + 1; `succeeded` mends the SQL (below) in the same turn and sets `Failed in a row` to 0; `failed` adds 1; `open` leaves it, and the translator writes `SAS to run` for the person (step 5). A ruling made from pasted SAS output does not add to `Round`.

**A mend** is any change to the SQL, after a `succeeded` attack or a failing `matches_sas`. In that turn the translator runs every earlier example in the case file on the new SQL, and sets each trap the change could touch back to untried; "no trap" is an answer that needs a reason. A trap ticked against the old SQL proves nothing about the new.

Unproven needs: `Failed in a row` 2+; every trap tried, or ruled out with a reason the translator checked against the SAS this turn. An `open` attack may remain: step 5 has written it into `SAS to run`, and the model stays refused by a normal build. Take the first row that fits.

| State | Case now | Next | By |
|---|---|---|---|
| no case file | | step 2, step 3; `State` `open`, `Round` 0, `Failed in a row` 0 | skill, translator |
| `open` | SAS output pasted for an `open` attack | rule it from the output (`succeeded` or `failed`), then look again | translator |
| `open` | unproven needs met, with or without an `open` attack left | step 5 for each `open` attack, then step 6; `State` `unproven` | skill |
| `open` | `Round` 5, `Failed in a row` under 2, an `open` attack left | `State` `waiting for SAS output` | skill |
| `open` | `Round` 5, none `open` | step 7; `State` `stub` | skill |
| `open` | `Round` under 5 | next round, step 4; with `Failed in a row` 2+ the challenger attacks a trap left | challenger, translator |
| `waiting for SAS output` | no output under `SAS output` | stop; give the person the case file path | skill |
| `waiting for SAS output` | output pasted | rule every `open` attack from it, then `State` `open` and look again | translator |
| `unproven` | no file in `sas_check/expected/` | stop | skill |
| `unproven` | SAS output pasted for an `open` attack | rule it from the output; a `succeeded` ruling mends the SQL in the guard; `State` `open` and look again | translator |
| `unproven` | file there, `matches_sas` passes, no `open` attack left | step 8; `State` `proven` | skill |
| `unproven` | file there, `matches_sas` did not run or says `not checked` | stop; tell the person why and what to do | skill |
| `unproven` | file there, `matches_sas` fails | no attack, link or quote: the difference is the proof, ruling `succeeded`; mend the SQL; `State` `open`, `Round` 0, `Failed in a row` 0 | translator |
| `stub` | person asks for more | `State` `open`, `Round` 0, `Failed in a row` 0: five more rounds | skill |
| `stub`, `proven` | otherwise | stop; tell the person | skill |

## Steps

### 1. Pick one Stub

One Stub per run: `models/stubs/<name>.sql`. The case file's `State` says which table row to start from.

### 2. Make the case file

Copy the template to `case_files/<name>.md`. Fill in:

- the Stub's header, unchanged (the SAS is in it),
- what it reads and writes, with column names of each input,
- how SQL reads each input: `Reads: x (model y)` is `{{ ref('y') }}`; `x (source)` is `{{ ref('stg_<library>__<table>s') }}`, so look for that file in `models/staging/`.

Column names come from the header line of each CSV in `sas_check/input/`.

`work.x (a working table with no model of its own, ...)` has no `ref`: the translator builds it in a `with` part from the tables that the cited SAS lines read. A `(source)` read has no staging view until step 6, so write its `ref` anyway. A source missing from `models/staging/<library>/_<library>__sources.yml` is added there in step 6.

Passwords are blanked in the Stub already. Add none. Example rows are invented. Copy nothing from `sas_check/` into the case file.

### 3. First draft

Turn: translator. Follow [translator.md](translator.md). It writes SQL in the case file under `Current SQL`.

Done when the case file holds SQL and notes on each SAS statement.

### 4. One round

1. Turn: challenger. Follow [challenger.md](challenger.md). It adds one attack to the case file.
2. Turn: translator. It rules on the attack.
3. Update the counts and look in the table.

**An attack succeeds** only when all of these hold. The case file shows the example, the output of running it, and a quoted sentence from the linked page.

- The example runs on DuckDB and prints the model's output.
- The challenger wrote the rows SAS gives, by a rule of SAS, and they differ from that output.
- The rule links to a page of SAS documentation, and the quoted sentence is on that page.

**An attack fails** when the translator runs the example and one of these holds: it does not run; the output equals the SAS rows; the link or quote is missing or does not say it.

**An attack is `open`** when documentation does not settle the point, or the page cannot be opened. A guess about SAS, by either side, is `open`, never `failed`. Check a link by opening the page with whatever fetches pages in your tool, and finding the quoted sentence on it. If the challenger's tool cannot open pages, whoever runs the skill opens the page and writes a `Link check:` line under the attack with the link and the sentence found; the translator rules from that.

A trap marked `not in this SAS` is not an attack and never counts as failed.

### 5. SAS to run

Write a short SAS program into the case file under `SAS to run`. It uses invented rows, and ends with a `proc print` of the result. Tell the person the case file path and ask for the printed output; the rounds go on meanwhile. When they paste it under `SAS output`, it outranks every page of documentation, and the translator rules each `open` attack from it: `succeeded` if the output agrees with the attack, `failed` if not.

### 6. Write the unproven model

Do these in order.

1. Make sure every `(source)` read of the Stub is declared in the library's `_<library>__sources.yml` and has a view. `sas-dbt` writes a view only for a table that a translated model reads. The view is `models/staging/<library>/stg_<library>__<table>s.sql`: lower case, with an `s` added unless the table name ends in one. If missing, write it from this template; `sas-dbt` leaves it alone later.

```sql
{% set relation = source('<library>', '<table>') %}

with source as (

    select * from {{ relation }}

),

renamed as (

    select {{ trim_text_columns(relation) }}
    from source

)

select * from renamed
```

2. Write `models/marts/<name>.sql` from this template. `<header>` is the Stub's comment lines, copied unchanged: they are safe in Jinja already. Put other SAS text in `--` comment lines of the header. Write a `{` from SAS in SQL as `{{ '{' }}`.

```sql
{{ config(materialized='table', tags=['ai_written'], meta={'written_by': 'ai', 'case_file': 'case_files/<name>.md', 'state': 'unproven'}) }}

<header>

{% if var('allow_unproven', false) %}
<sql>
{% else %}
select error('Unproven: written by AI, not matched to SAS output; see case_files/<name>.md') as unproven
{% endif %}
```

3. Write `models/marts/_<name>__settled.yml`, one file for this model, with its description and test.

```yaml
version: 2
models:
- name: <name>
  description: Settled from a Stub by the settle-stub skill; see its case file.
  data_tests:
  - matches_sas:
      name: matches_sas_<name>
      arguments:
        sas_name: <name>
      config:
        enabled: "{{ target.type == 'duckdb' }}"
```

4. Delete `models/stubs/<name>.sql` and `models/stubs/<name>.yml`. dbt stops on two models of one name, and the Stub's `.yml` would tag the new model as a Stub.
5. Run `dbt parse`. Done when it passes. Then run `dbt build --select <name>`: it must fail with `Unproven:`.
6. Set `State` to `unproven` and write in the case file what is still doubtful.

To undo a settled model, delete its `.sql` and its `_<name>__settled.yml`, and run `sas-dbt` again: the Stub comes back. While the model exists, `sas-dbt` writes neither the Stub's `.sql` nor its `.yml`, and never touches a file it did not write.

Tell the person: to prove it, run the SAS, put the final table in `sas_check/expected/<name>.csv`, and ask again.

### 7. It stays a Stub

Leave `models/stubs/<name>.sql` as it is. Set `State` to `stub`. Write in the case file what was learnt: every attack and ruling, SQL that survived, and what blocks it. Tell the person.

### 8. Proven

Needs `sas_check/expected/<name>.csv` written by a person from real SAS output. Every `open` attack in the case file must have been ruled from SAS output first. Never create or edit it; passing examples of its own prove nothing.

1. Run `dbt build --select <name> --vars 'allow_unproven: true'`.
2. Done when `matches_sas_<name>` passed and the output does not say `not checked`. If it failed, the last `unproven` row of the table applies: a failing difference needs no attack, link or quote.
3. If it passed: remove the `{% if %}`, the `{% else %}` branch and `{% endif %}`, so the SQL stands alone. Keep the tag, `meta` and the case file link. Change `'state'` to `'proven'` and write the same in the case file with the date.
