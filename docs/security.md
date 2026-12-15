# 👻 Security Statement

wraith-sas-lineage reads source code and log files. It does not read row data.

---

## What it reads and writes

```mermaid
flowchart LR
    IN[".sas, logs, metadata XML/CSV,\ninventory and mapping spreadsheets"] --> TOOL["wraith-sas-lineage"]
    TOOL --> OUT["provenance.json, OpenLineage, viewer data,\nlineage.db, contracts, reports"]
    ROWS["Row data"] -.->|never accessed| TOOL
```

It never opens a database or SAS connection. Everything stays in local files.

---

## Credentials

wraith-sas-lineage requires no credentials. It operates entirely on local files: `.sas` source code, execution log files, and the local SQLite database.

No tokens, API keys, or service accounts are required or consumed.

---

## The outputs are sensitive

`provenance.json`, the OpenLineage events and the viewer data contain **whole
statements of your SAS code, verbatim**, with table and column names, paths
and flag snippets. A password or token written into the code can be copied
into them. Treat every output as you treat the source, and do not publish or
commit it.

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
