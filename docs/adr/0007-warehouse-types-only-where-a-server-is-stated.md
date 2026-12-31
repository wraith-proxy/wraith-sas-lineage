# Warehouse types only where a person states where a library lives

No SAS source says which warehouse a table is in. Contracts wrote no
`physicalType` (#189), because a reader casts to it as written, so
`modelgen schema` refused every one. `sas-map --servers` takes a CSV that maps
a libref to one ODCS `servers` entry, `*` for the rest. A contract of a mapped
library has the entry, and a `physicalType` on each column with a kind.
Without the option nothing changes. A column with no kind gets no type, and
the reader refuses it by name: a guess would be cast to.

## Considered Options

- YAML for the file: rejected. What a BigQuery or DuckDB server needs is flat
  text, `owners.csv` and `params.csv` set the pattern, and a CSV opens in a
  spreadsheet. A server type that needs nested fields, such as roles, would
  reopen this.
- Types in every contract for one assumed warehouse: rejected. It states what
  nobody said.

## Consequences

`servers.py` holds the supported server types and the type of each kind. A SAS
number is `FLOAT64` or `DOUBLE`, never a decimal or integer. A SAS datetime
has no time zone, so it is `DATETIME` on BigQuery, not `TIMESTAMP`.
