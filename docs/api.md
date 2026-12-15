# Contents

* [cli](#sas_lineage.viewer.cli)
  * [main](#sas_lineage.viewer.cli.main)
* [data](#sas_lineage.viewer.data)
  * [severity](#sas_lineage.viewer.data.severity)
  * [\_Facets](#sas_lineage.viewer.data._Facets)
    * [described](#sas_lineage.viewer.data._Facets.described)
  * [build\_viewer\_data](#sas_lineage.viewer.data.build_viewer_data)
* [ids](#sas_lineage.ids)
  * [table\_id](#sas_lineage.ids.table_id)
  * [hop\_id](#sas_lineage.ids.hop_id)
  * [lineage\_chain\_id](#sas_lineage.ids.lineage_chain_id)
  * [statement\_id](#sas_lineage.ids.statement_id)
* [cli](#sas_lineage.parser.cli)
  * [main](#sas_lineage.parser.cli.main)
* [flow\_inventory](#sas_lineage.parser.flow_inventory)
  * [FlowInventoryError](#sas_lineage.parser.flow_inventory.FlowInventoryError)
* [log\_resolver](#sas_lineage.parser.log_resolver)
  * [LogResolver](#sas_lineage.parser.log_resolver.LogResolver)
    * [load\_code\_macros](#sas_lineage.parser.log_resolver.LogResolver.load_code_macros)
    * [apply\_lets](#sas_lineage.parser.log_resolver.LogResolver.apply_lets)
    * [define\_relay](#sas_lineage.parser.log_resolver.LogResolver.define_relay)
    * [relay\_map](#sas_lineage.parser.log_resolver.LogResolver.relay_map)
    * [through\_relay](#sas_lineage.parser.log_resolver.LogResolver.through_relay)
    * [scd2\_target](#sas_lineage.parser.log_resolver.LogResolver.scd2_target)
    * [is\_scd2\_scratch](#sas_lineage.parser.log_resolver.LogResolver.is_scd2_scratch)
    * [note\_columns](#sas_lineage.parser.log_resolver.LogResolver.note_columns)
    * [assume\_columns](#sas_lineage.parser.log_resolver.LogResolver.assume_columns)
    * [columns\_of](#sas_lineage.parser.log_resolver.LogResolver.columns_of)
    * [columns\_inferred](#sas_lineage.parser.log_resolver.LogResolver.columns_inferred)
    * [declared\_columns](#sas_lineage.parser.log_resolver.LogResolver.declared_columns)
    * [unknown\_tables](#sas_lineage.parser.log_resolver.LogResolver.unknown_tables)
    * [define\_keyed](#sas_lineage.parser.log_resolver.LogResolver.define_keyed)
    * [run\_timestamps](#sas_lineage.parser.log_resolver.LogResolver.run_timestamps)
    * [log\_step\_count](#sas_lineage.parser.log_resolver.LogResolver.log_step_count)
    * [mprint\_statements](#sas_lineage.parser.log_resolver.LogResolver.mprint_statements)
    * [executed\_code](#sas_lineage.parser.log_resolver.LogResolver.executed_code)
    * [row\_counts](#sas_lineage.parser.log_resolver.LogResolver.row_counts)
    * [datatype](#sas_lineage.parser.log_resolver.LogResolver.datatype)
    * [resolve](#sas_lineage.parser.log_resolver.LogResolver.resolve)
  * [unquote\_macro](#sas_lineage.parser.log_resolver.unquote_macro)
* [builder](#sas_lineage.parser.builder)
  * [ProvenanceBuilder](#sas_lineage.parser.builder.ProvenanceBuilder)
    * [with\_default\_extractors](#sas_lineage.parser.builder.ProvenanceBuilder.with_default_extractors)
    * [step\_edges](#sas_lineage.parser.builder.ProvenanceBuilder.step_edges)
  * [Block](#sas_lineage.parser.builder.Block)
* [sql\_tokeniser](#sas_lineage.parser.sql_tokeniser)
  * [Token](#sas_lineage.parser.sql_tokeniser.Token)
    * [kind](#sas_lineage.parser.sql_tokeniser.Token.kind)
    * [value](#sas_lineage.parser.sql_tokeniser.Token.value)
  * [blank\_comments](#sas_lineage.parser.sql_tokeniser.blank_comments)
  * [scan\_tokens](#sas_lineage.parser.sql_tokeniser.scan_tokens)
  * [statement\_end](#sas_lineage.parser.sql_tokeniser.statement_end)
  * [qualified\_column\_refs](#sas_lineage.parser.sql_tokeniser.qualified_column_refs)
  * [subquery\_spans](#sas_lineage.parser.sql_tokeniser.subquery_spans)
  * [inline\_views](#sas_lineage.parser.sql_tokeniser.inline_views)
  * [split\_set\_operations](#sas_lineage.parser.sql_tokeniser.split_set_operations)
  * [extract\_sql\_tables](#sas_lineage.parser.sql_tokeniser.extract_sql_tables)
  * [extract\_scoped\_tables](#sas_lineage.parser.sql_tokeniser.extract_scoped_tables)
* [data\_step](#sas_lineage.parser.extractors.data_step)
  * [DataStepExtractor](#sas_lineage.parser.extractors.data_step.DataStepExtractor)
  * [\_Origin](#sas_lineage.parser.extractors.data_step._Origin)
    * [holds](#sas_lineage.parser.extractors.data_step._Origin.holds)
    * [passthrough](#sas_lineage.parser.extractors.data_step._Origin.passthrough)
* [proc\_sort](#sas_lineage.parser.extractors.proc_sort)
  * [ProcSortExtractor](#sas_lineage.parser.extractors.proc_sort.ProcSortExtractor)
* [macro\_call](#sas_lineage.parser.extractors.macro_call)
  * [MacroCallExtractor](#sas_lineage.parser.extractors.macro_call.MacroCallExtractor)
* [rsubmit](#sas_lineage.parser.extractors.rsubmit)
  * [RsubmitExtractor](#sas_lineage.parser.extractors.rsubmit.RsubmitExtractor)
* [scd2](#sas_lineage.parser.extractors.scd2)
  * [Scd2Extractor](#sas_lineage.parser.extractors.scd2.Scd2Extractor)
* [file\_reader](#sas_lineage.parser.extractors.file_reader)
  * [FileReaderExtractor](#sas_lineage.parser.extractors.file_reader.FileReaderExtractor)
* [data\_step\_body](#sas_lineage.parser.extractors.data_step_body)
  * [Origin](#sas_lineage.parser.extractors.data_step_body.Origin)
    * [holds](#sas_lineage.parser.extractors.data_step_body.Origin.holds)
    * [lists\_every\_input](#sas_lineage.parser.extractors.data_step_body.Origin.lists_every_input)
  * [StepBody](#sas_lineage.parser.extractors.data_step_body.StepBody)
    * [created](#sas_lineage.parser.extractors.data_step_body.StepBody.created)
    * [sources](#sas_lineage.parser.extractors.data_step_body.StepBody.sources)
* [proc\_generic](#sas_lineage.parser.extractors.proc_generic)
  * [GenericProcExtractor](#sas_lineage.parser.extractors.proc_generic.GenericProcExtractor)
* [skg](#sas_lineage.parser.extractors.skg)
  * [keyed\_pass](#sas_lineage.parser.extractors.skg.keyed_pass)
* [proc\_sql](#sas_lineage.parser.extractors.proc_sql)
  * [View](#sas_lineage.parser.extractors.proc_sql.View)
  * [Views](#sas_lineage.parser.extractors.proc_sql.Views)
  * [ProcSqlExtractor](#sas_lineage.parser.extractors.proc_sql.ProcSqlExtractor)
* [libname](#sas_lineage.parser.extractors.libname)
  * [LibnameExtractor](#sas_lineage.parser.extractors.libname.LibnameExtractor)
* [data\_step\_statements](#sas_lineage.parser.extractors.data_step_statements)
  * [Statement](#sas_lineage.parser.extractors.data_step_statements.Statement)
  * [split](#sas_lineage.parser.extractors.data_step_statements.split)
* [proc\_append](#sas_lineage.parser.extractors.proc_append)
  * [ProcAppendExtractor](#sas_lineage.parser.extractors.proc_append.ProcAppendExtractor)
* [\_factory](#sas_lineage.parser.extractors._factory)
  * [flag\_macro](#sas_lineage.parser.extractors._factory.flag_macro)
  * [whole\_block](#sas_lineage.parser.extractors._factory.whole_block)
* [extractor](#sas_lineage.parser.extractor)
  * [ExtractResult](#sas_lineage.parser.extractor.ExtractResult)
  * [StepExtractor](#sas_lineage.parser.extractor.StepExtractor)
    * [can\_extract](#sas_lineage.parser.extractor.StepExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractor.StepExtractor.extract)
* [freshness](#sas_lineage.parser.freshness)
  * [infer\_from\_name](#sas_lineage.parser.freshness.infer_from_name)
  * [infer\_from\_log\_timestamps](#sas_lineage.parser.freshness.infer_from_log_timestamps)
* [di\_headers](#sas_lineage.parser.di_headers)
  * [UserRegion](#sas_lineage.parser.di_headers.UserRegion)
  * [io\_query\_aliases](#sas_lineage.parser.di_headers.io_query_aliases)
  * [harvest\_di\_headers](#sas_lineage.parser.di_headers.harvest_di_headers)
* [metadata\_steps](#sas_lineage.parser.metadata_steps)
  * [read\_table\_columns](#sas_lineage.parser.metadata_steps.read_table_columns)
  * [read\_steps](#sas_lineage.parser.metadata_steps.read_steps)
* [metadata\_run](#sas_lineage.parser.metadata_run)
  * [MetadataRunError](#sas_lineage.parser.metadata_run.MetadataRunError)
  * [JobTables](#sas_lineage.parser.metadata_run.JobTables)
    * [add](#sas_lineage.parser.metadata_run.JobTables.add)
  * [ExistingJob](#sas_lineage.parser.metadata_run.ExistingJob)
  * [join\_flow](#sas_lineage.parser.metadata_run.join_flow)
* [table\_identity](#sas_lineage.parser.table_identity)
  * [Library](#sas_lineage.parser.table_identity.Library)
  * [MetaIdLedger](#sas_lineage.parser.table_identity.MetaIdLedger)
  * [find\_libref\_aliases](#sas_lineage.parser.table_identity.find_libref_aliases)
  * [LibrefScope](#sas_lineage.parser.table_identity.LibrefScope)
  * [TableMint](#sas_lineage.parser.table_identity.TableMint)
    * [file](#sas_lineage.parser.table_identity.TableMint.file)
* [reconciler](#sas_lineage.parser.reconciler)
  * [reconcile](#sas_lineage.parser.reconciler.reconcile)
* [edge\_merge](#sas_lineage.parser.edge_merge)
  * [CustomUse](#sas_lineage.parser.edge_merge.CustomUse)
  * [mint\_hop\_ids](#sas_lineage.parser.edge_merge.mint_hop_ids)
  * [fold\_flags](#sas_lineage.parser.edge_merge.fold_flags)
  * [reconcile\_declared\_edges](#sas_lineage.parser.edge_merge.reconcile_declared_edges)
  * [merge\_log\_edges](#sas_lineage.parser.edge_merge.merge_log_edges)
  * [merge\_metadata\_edges](#sas_lineage.parser.edge_merge.merge_metadata_edges)
  * [stitch\_chains](#sas_lineage.parser.edge_merge.stitch_chains)
  * [resolve\_temporary\_tables](#sas_lineage.parser.edge_merge.resolve_temporary_tables)
* [walker](#sas_lineage.parser.walker)
  * [JobPair](#sas_lineage.parser.walker.JobPair)
    * [log\_path](#sas_lineage.parser.walker.JobPair.log_path)
  * [walk\_pairs](#sas_lineage.parser.walker.walk_pairs)
  * [duplicate\_jobs](#sas_lineage.parser.walker.duplicate_jobs)
* [app](#sas_lineage.web_ui.app)
  * [create\_app](#sas_lineage.web_ui.app.create_app)
  * [main](#sas_lineage.web_ui.app.main)
* [db](#sas_lineage.web_ui.db)
  * [find\_columns](#sas_lineage.web_ui.db.find_columns)
* [models](#sas_lineage.models)
  * [Layer](#sas_lineage.models.Layer)
  * [StepType](#sas_lineage.models.StepType)
  * [UnmappableReason](#sas_lineage.models.UnmappableReason)
  * [NoStatementReason](#sas_lineage.models.NoStatementReason)
  * [FlagReason](#sas_lineage.models.FlagReason)
  * [Evidence](#sas_lineage.models.Evidence)
  * [Frequency](#sas_lineage.models.Frequency)
  * [Table](#sas_lineage.models.Table)
  * [LibrefAlias](#sas_lineage.models.LibrefAlias)
  * [Column](#sas_lineage.models.Column)
    * [ordinal](#sas_lineage.models.Column.ordinal)
  * [Flow](#sas_lineage.models.Flow)
  * [Trigger](#sas_lineage.models.Trigger)
  * [Job](#sas_lineage.models.Job)
  * [Span](#sas_lineage.models.Span)
  * [StatementLocation](#sas_lineage.models.StatementLocation)
  * [Statement](#sas_lineage.models.Statement)
  * [LineageChain](#sas_lineage.models.LineageChain)
  * [StatementDraft](#sas_lineage.models.StatementDraft)
  * [TableLineage](#sas_lineage.models.TableLineage)
  * [QualityRule](#sas_lineage.models.QualityRule)
  * [Flag](#sas_lineage.models.Flag)
  * [ReconciliationResult](#sas_lineage.models.ReconciliationResult)
  * [MetadataRunMeta](#sas_lineage.models.MetadataRunMeta)
  * [ProvenanceMeta](#sas_lineage.models.ProvenanceMeta)
  * [Provenance](#sas_lineage.models.Provenance)
* [invariants](#sas_lineage.invariants)
  * [Violation](#sas_lineage.invariants.Violation)
  * [check\_all](#sas_lineage.invariants.check_all)
  * [check\_openlineage](#sas_lineage.invariants.check_openlineage)
  * [to\_flags](#sas_lineage.invariants.to_flags)
* [flag\_refs](#sas_lineage.flag_refs)
  * [StepRef](#sas_lineage.flag_refs.StepRef)
* [cli](#sas_lineage.openlineage.cli)
  * [main](#sas_lineage.openlineage.cli.main)
* [wraith\_facets](#sas_lineage.openlineage.wraith_facets)
  * [FlagRouter](#sas_lineage.openlineage.wraith_facets.FlagRouter)
  * [statements\_facet](#sas_lineage.openlineage.wraith_facets.statements_facet)
  * [DatasetFacets](#sas_lineage.openlineage.wraith_facets.DatasetFacets)
    * [for\_table](#sas_lineage.openlineage.wraith_facets.DatasetFacets.for_table)
* [events](#sas_lineage.openlineage.events)
  * [build\_job\_events](#sas_lineage.openlineage.events.build_job_events)
* [column\_lineage](#sas_lineage.openlineage.column_lineage)
  * [build\_facets](#sas_lineage.openlineage.column_lineage.build_facets)
* [loader](#sas_lineage.schema_mapper.loader)
  * [ProvenanceLoader](#sas_lineage.schema_mapper.loader.ProvenanceLoader)
    * [connect](#sas_lineage.schema_mapper.loader.ProvenanceLoader.connect)
    * [close](#sas_lineage.schema_mapper.loader.ProvenanceLoader.close)
    * [load](#sas_lineage.schema_mapper.loader.ProvenanceLoader.load)
* [cli](#sas_lineage.schema_mapper.cli)
  * [main](#sas_lineage.schema_mapper.cli.main)
* [odcs](#sas_lineage.schema_mapper.odcs)
  * [TableScope](#sas_lineage.schema_mapper.odcs.TableScope)
  * [table\_scopes](#sas_lineage.schema_mapper.odcs.table_scopes)
  * [route\_flag](#sas_lineage.schema_mapper.odcs.route_flag)
  * [generate\_contract](#sas_lineage.schema_mapper.odcs.generate_contract)
* [enrich](#sas_lineage.schema_mapper.enrich)
  * [load\_owners](#sas_lineage.schema_mapper.enrich.load_owners)
  * [load\_quality\_rules](#sas_lineage.schema_mapper.enrich.load_quality_rules)

<a id="sas_lineage.viewer.cli"></a>

# cli

CLI entry point: OpenLineage JSON to the viewer's data file.

<a id="sas_lineage.viewer.cli.main"></a>

#### main

```python
@click.command()
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="OpenLineage events file written by sas-openlineage.",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Viewer data JSON to write.",
)
def main(input_path: Path, output: Path) -> None
```

Write the search index and reach lists the viewer page loads.

<a id="sas_lineage.viewer.data"></a>

# data

Shape OpenLineage JobEvents into the viewer's static data file.

<a id="sas_lineage.viewer.data.severity"></a>

#### severity

```python
def severity(reason: str | None) -> str
```

Viewer severity of a flag reason; unknown or missing is a warning.

<a id="sas_lineage.viewer.data._Facets"></a>

## \_Facets

```python
class _Facets()
```

Collects flags and per-dataset field facts from the event facets.

<a id="sas_lineage.viewer.data._Facets.described"></a>

#### described

```python
def described(ds: dict) -> None
```

Take only the ordinals and types of a read table's fields.

<a id="sas_lineage.viewer.data.build_viewer_data"></a>

#### build\_viewer\_data

```python
def build_viewer_data(events: list[dict], max_depth: int = MAX_DEPTH) -> dict
```

Return nodes, edges, a search index and per-node reach lists.

Reach lists hold [node id, hops] up to max_depth each way, so the page
only filters by the chosen depth.

<a id="sas_lineage.ids"></a>

# ids

Content-hashed stable IDs: re-runs produce diffable output.

<a id="sas_lineage.ids.table_id"></a>

#### table\_id

```python
def table_id(libref: str, name: str, job: str = "") -> str
```

A WORK table lives for one SAS session, so `job` scopes its id.

<a id="sas_lineage.ids.hop_id"></a>

#### hop\_id

```python
def hop_id(job_id: str,
           target_col_id: str,
           source_col_id: str,
           writer: int | None = None) -> str
```

One column hop: the edge merge key (job, target, source).

`writer` is the write-order position of the step, given only when more
than one step writes the target column.

<a id="sas_lineage.ids.lineage_chain_id"></a>

#### lineage\_chain\_id

```python
def lineage_chain_id(hop: str, mart_col_id: str, chain_order: int) -> str
```

A stitched row: the hop it was built from, seen from one terminal.

<a id="sas_lineage.ids.statement_id"></a>

#### statement\_id

```python
def statement_id(job_id: str, path: str | None, start_line: int,
                 text: str) -> str
```

A Statement: its job, file place and verbatim text.

The place tells apart identical text written twice in one job.

<a id="sas_lineage.parser.cli"></a>

# cli

CLI entry point for the SAS Parser (Tool 1).

<a id="sas_lineage.parser.cli.main"></a>

#### main

```python
@click.command()
@click.option(
    "--code-dir",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Root directory containing all deployed .sas files.",
)
@click.option(
    "--log-dir",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Root directory containing verbose .log files from SAS execution.",
)
@click.option(
    "--metadata-run",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="A promoted metadata run folder (<run_id>/), never a .partial one.",
)
@click.option(
    "--flow-inventory",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help=("Flow inventory (.xlsx or .csv: FlowName, JobName, TableName, "
          "Usage). Fills each job's flows; jobs match code files by stem."),
)
@click.option(
    "--estate",
    default="sas-estate",
    show_default=True,
    help="Estate name to embed in provenance.json metadata.",
)
@click.option(
    "--output",
    default="provenance.json",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for provenance.json.",
)
@click.option(
    "--report",
    default="parse_report.json",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Output path for parse_report.json.",
)
@click.option(
    "--excel",
    multiple=True,
    type=click.Path(exists=True, path_type=Path),
    help="Manual mapping .xlsx (source, target, job), or a folder of them; "
    "repeat the option for more. Each is reconciled on its own.",
)
def main(code_dir: Path | None, log_dir: Path | None,
         metadata_run: Path | None, flow_inventory: Path | None, estate: str,
         output: Path, report: Path, excel: tuple[Path, ...]) -> None
```

Extract lineage from SAS code and logs, emit provenance.json.

<a id="sas_lineage.parser.flow_inventory"></a>

# flow\_inventory

Read a flow inventory: which jobs belong to which flows.

<a id="sas_lineage.parser.flow_inventory.FlowInventoryError"></a>

## FlowInventoryError

```python
class FlowInventoryError(Exception)
```

The inventory file cannot be used; no provenance.json is written.

<a id="sas_lineage.parser.log_resolver"></a>

# log\_resolver

Resolve macro variables from verbose execution logs.

Strategy: logs emitted with MPRINT/SYMBOLGEN/MLOGIC options contain
fully-resolved macro variable values. We prefer log-resolved values
over code literals where they conflict, per the plan. Where no log is
available, %LET / %SYSLPUT statements in the code itself are read as a
best-effort fallback (log always wins on conflict).

Exception: a name the code reassigns step by step (DI's SYSLAST,
_INPUT, _OUTPUT) resolves to its value at that point in the code, fed in
order by apply_lets; a log or whole-file value is a single flat value
and wrong for all but one step.

<a id="sas_lineage.parser.log_resolver.LogResolver"></a>

## LogResolver

```python
class LogResolver()
```

Extracts macro variable resolutions from a SAS log file.

<a id="sas_lineage.parser.log_resolver.LogResolver.load_code_macros"></a>

#### load\_code\_macros

```python
def load_code_macros(code: str) -> None
```

Seed %LET / %SYSLPUT literals from code as a fallback.

Only fills names the log did not already resolve. Log wins.

<a id="sas_lineage.parser.log_resolver.LogResolver.apply_lets"></a>

#### apply\_lets

```python
def apply_lets(code: str) -> None
```

Replay the %LETs in a block, in order, into the current scope.

<a id="sas_lineage.parser.log_resolver.LogResolver.define_relay"></a>

#### define\_relay

```python
def define_relay(view: tuple[str, str], source: tuple[str, str],
                 computed: set[str], mapping: dict[str, list[str]]) -> None
```

Record that ``view`` relays ``source``, bar its computed columns.

``mapping`` is each view column -> the source columns it reads.

<a id="sas_lineage.parser.log_resolver.LogResolver.relay_map"></a>

#### relay\_map

```python
def relay_map(
    view: tuple[str,
                str]) -> tuple[tuple[str, str], dict[str, list[str]]] | None
```

A relay view's source table and column map, if it is one.

<a id="sas_lineage.parser.log_resolver.LogResolver.through_relay"></a>

#### through\_relay

```python
def through_relay(table: tuple[str, str],
                  column: str) -> tuple[str, str] | None
```

Where a read of ``table.column`` really comes from.

``table`` itself unless it is a relay view; a relay's own computed
column has no source table (None).

<a id="sas_lineage.parser.log_resolver.LogResolver.scd2_target"></a>

#### scd2\_target

```python
def scd2_target() -> tuple[str, str] | None
```

The loader target while inside a hand-written SCD2 step.

<a id="sas_lineage.parser.log_resolver.LogResolver.is_scd2_scratch"></a>

#### is\_scd2\_scratch

```python
def is_scd2_scratch(libref: str, name: str) -> bool
```

A work table the SCD2 loader stages through (etls_*).

<a id="sas_lineage.parser.log_resolver.LogResolver.note_columns"></a>

#### note\_columns

```python
def note_columns(table: tuple[str, str],
                 names: list[str],
                 *,
                 inferred: bool = False) -> None
```

Record the columns a step gave ``table``, in order.

``inferred`` marks a partial view, an INSERT's column list: it
adds to what is known instead of replacing it, and never shrinks
a shape a full write declared.

<a id="sas_lineage.parser.log_resolver.LogResolver.assume_columns"></a>

#### assume\_columns

```python
def assume_columns(table: tuple[str, str], names: list[str], *,
                   inferred: bool) -> None
```

Other jobs' columns for ``table``, until this job writes it.

<a id="sas_lineage.parser.log_resolver.LogResolver.columns_of"></a>

#### columns\_of

```python
def columns_of(table: tuple[str, str]) -> list[str]
```

The columns this job noted for ``table``, else those assumed.

A read this job's own steps cannot answer is remembered, so the
builder can give the job what other jobs declared (see
``unknown_tables``).

<a id="sas_lineage.parser.log_resolver.LogResolver.columns_inferred"></a>

#### columns\_inferred

```python
def columns_inferred(table: tuple[str, str]) -> bool
```

Whether ``columns_of(table)`` rests only on INSERT lists.

<a id="sas_lineage.parser.log_resolver.LogResolver.declared_columns"></a>

#### declared\_columns

```python
def declared_columns() -> dict[tuple[str, str], tuple[list[str], bool]]
```

Each table's columns as this job wrote them; inferred or not.

<a id="sas_lineage.parser.log_resolver.LogResolver.unknown_tables"></a>

#### unknown\_tables

```python
def unknown_tables() -> set[tuple[str, str]]
```

Tables read before any step of this job noted their columns.

<a id="sas_lineage.parser.log_resolver.LogResolver.define_keyed"></a>

#### define\_keyed

```python
def define_keyed(table: tuple[str, str], source: tuple[str, str],
                 keys: dict[str, tuple[str, str]]) -> None
```

Record a Surrogate Key Generator's key-join work table.

``table`` carries every column of ``source`` plus the ``keys``
(column -> table it was read from); the generator's DATA step
collapses it into the step's output.

<a id="sas_lineage.parser.log_resolver.LogResolver.run_timestamps"></a>

#### run\_timestamps

```python
def run_timestamps() -> list[datetime]
```

Return run timestamps found in the log (for cadence inference).

<a id="sas_lineage.parser.log_resolver.LogResolver.log_step_count"></a>

#### log\_step\_count

```python
def log_step_count() -> int
```

Number of DATA/PROC step-completion NOTEs seen in the log.

<a id="sas_lineage.parser.log_resolver.LogResolver.mprint_statements"></a>

#### mprint\_statements

```python
def mprint_statements() -> list[str]
```

Return fully-resolved statement text captured from MPRINT lines.

<a id="sas_lineage.parser.log_resolver.LogResolver.executed_code"></a>

#### executed\_code

```python
def executed_code() -> str
```

Reassemble MPRINT fragments into a parseable code stream.

MPRINT lines are post-macro-expansion executed statements; joined
one per line they feed straight back through the block splitter.

<a id="sas_lineage.parser.log_resolver.LogResolver.row_counts"></a>

#### row\_counts

```python
def row_counts() -> dict[str, int]
```

Table name (upper) → last observed row count from log NOTEs.

<a id="sas_lineage.parser.log_resolver.LogResolver.datatype"></a>

#### datatype

```python
def datatype(column_name: str) -> str | None
```

Return the logged SAS datatype (CHAR/NUM) for a column, if known.

<a id="sas_lineage.parser.log_resolver.LogResolver.resolve"></a>

#### resolve

```python
def resolve(value: str) -> tuple[str, bool]
```

Replace &macvar references in value using log-resolved table.

Returns (resolved_value, fully_resolved).
fully_resolved is False if any &macvar remains after substitution.

<a id="sas_lineage.parser.log_resolver.unquote_macro"></a>

#### unquote\_macro

```python
def unquote_macro(value: str) -> str
```

Drop macro quoting functions: %nrquote(X) is X to the parser.

<a id="sas_lineage.parser.builder"></a>

# builder

ProvenanceBuilder: orchestrates Walker + extractors → Provenance.

Usage:
    builder = ProvenanceBuilder(code_dir, log_dir, estate="acme-sales")
    provenance = builder.build()
    provenance.to_json()

<a id="sas_lineage.parser.builder.ProvenanceBuilder"></a>

## ProvenanceBuilder

```python
class ProvenanceBuilder()
```

Orchestrate extractors over a SAS code dir into a Provenance.

<a id="sas_lineage.parser.builder.ProvenanceBuilder.with_default_extractors"></a>

#### with\_default\_extractors

```python
@classmethod
def with_default_extractors(
        cls,
        code_dir: Path | None,
        log_dir: Path | None,
        estate: str,
        metadata_run: Path | None = None,
        flow_inventory: Path | None = None) -> ProvenanceBuilder
```

A builder with every shipped extractor, in dispatch order.

<a id="sas_lineage.parser.builder.ProvenanceBuilder.step_edges"></a>

#### step\_edges

```python
@property
def step_edges() -> list[LineageChain]
```

Column hops as extracted, one per step, before stitching.

<a id="sas_lineage.parser.builder.Block"></a>

## Block

```python
class Block(NamedTuple)
```

One step's code, and where it starts in the source it was cut from.

`text` has comments blanked, so `source[start : start + len(text)]` is
the same span in the original, comments intact.

<a id="sas_lineage.parser.sql_tokeniser"></a>

# sql\_tokeniser

Stdlib PROC SQL tokeniser.

A flat regex cannot see paren depth, string literals, or comma-joins, so the
FROM/JOIN table list, subquery boundaries and select-list commas were all
mis-split (F2/F3/F5). This does a single left-to-right scan that skips string
literals and tracks paren depth, then walks the tokens with a depth-keyed
context stack to harvest table references. Comma-joins and tables nested
inside subqueries are included (each FROM at any depth opens its own context,
so nested FROMs are harvested without explicit recursion).

Ported idiomatically from DATALineage/R/proc_sql.R.

<a id="sas_lineage.parser.sql_tokeniser.Token"></a>

## Token

```python
class Token(NamedTuple)
```

<a id="sas_lineage.parser.sql_tokeniser.Token.kind"></a>

#### kind

ident | open | close | comma | semi

<a id="sas_lineage.parser.sql_tokeniser.Token.value"></a>

#### value

lowercased for idents/macros; literal for punctuation

<a id="sas_lineage.parser.sql_tokeniser.blank_comments"></a>

#### blank\_comments

```python
def blank_comments(text: str,
                   *,
                   statement_start: bool = False,
                   macro_call_ends_statement: bool = False) -> str
```

Same-length copy of ``text`` with every SAS comment blanked.

The one comment rule. ``/* */`` comments are recognised anywhere outside
a string (an unterminated one runs to the end); ``* ...;`` and
``%* ...;`` comments only where a statement starts: after a ``;``, and
at the start of ``text`` when ``statement_start`` (the caller holds
whole statements). ``%*`` is also a comment at the start of a line.
Comments keep their newlines, so offsets and line numbers are unchanged.

The default treats ``text`` as a fragment, where a leading ``*`` is
``select *`` or multiplication. ``macro_call_ends_statement`` also
starts a statement after a statement that is only a macro call (no
``;`` needed), not after one inside an open statement; only whole SAS
source (the builder) may assume that.

<a id="sas_lineage.parser.sql_tokeniser.scan_tokens"></a>

#### scan\_tokens

```python
def scan_tokens(buffer: str, *, statement_start: bool = False) -> list[Token]
```

Single L→R scan: skip strings and comments (see ``blank_comments``),
track paren depth, emit tokens.

<a id="sas_lineage.parser.sql_tokeniser.statement_end"></a>

#### statement\_end

```python
def statement_end(text: str) -> int
```

Offset of the depth-0 ``;`` that ends the statement, else the length.

``text`` begins inside the statement. A ``;`` in a string or a
parenthesis does not end it.

<a id="sas_lineage.parser.sql_tokeniser.qualified_column_refs"></a>

#### qualified\_column\_refs

```python
def qualified_column_refs(buffer: str) -> dict[str, set[str]]
```

Map lowercase column name → qualifier aliases seen as ``alias.col``.

FROM-clause ``lib.table`` refs also land here (they are dotted idents
too); callers only consult specific column names, so the collision is
harmless unless a column shares its name with a table.

<a id="sas_lineage.parser.sql_tokeniser.subquery_spans"></a>

#### subquery\_spans

```python
def subquery_spans(text: str) -> list[tuple[int, int]]
```

Outermost ``(select ...)`` spans of ``text``, as the offsets of the
text between the parentheses.

<a id="sas_lineage.parser.sql_tokeniser.inline_views"></a>

#### inline\_views

```python
def inline_views(text: str) -> list[tuple[int, int, str]]
```

Each ``(select ...) [as] alias`` the outermost FROM list of
``text`` names, as (start, end, alias) with the offsets of the query
between the parentheses.

A subquery elsewhere (a WHERE ``in (select ...)``) is not a view.

<a id="sas_lineage.parser.sql_tokeniser.split_set_operations"></a>

#### split\_set\_operations

```python
def split_set_operations(query: str) -> list[str]
```

The SELECT branches of ``query``, split at depth-0 UNION,
INTERSECT and EXCEPT (with their ALL / CORRESPONDING modifiers).

<a id="sas_lineage.parser.sql_tokeniser.extract_sql_tables"></a>

#### extract\_sql\_tables

```python
def extract_sql_tables(buffer: str) -> list[TableRef]
```

Harvest every FROM/JOIN table ref: comma-joins and nested included.

<a id="sas_lineage.parser.sql_tokeniser.extract_scoped_tables"></a>

#### extract\_scoped\_tables

```python
def extract_scoped_tables(buffer: str,
                          *,
                          group: bool = False,
                          outer: bool = True) -> list[tuple[TableRef, bool]]
```

Each FROM/JOIN table ref, flagged True when the outermost query
(not a parenthesised subquery) names it.

``group``: ``buffer`` is the inside of a join group, one table list;
only its own refs are returned, as its subqueries are harvested by
the enclosing scan.

<a id="sas_lineage.parser.extractors.data_step"></a>

# data\_step

DATA step extractor.

Identifies output dataset, source datasets (SET/MERGE/MODIFY/UPDATE),
and captures assignment/CASE expressions as transformation logic.

Hard cases flagged (not dropped):
  - Unresolved macros in dataset names -> macro_unresolved
  - Dynamic column names (&var-based output) -> dynamic_column_name
  - Hand-written logic with no clear attribution -> hand_written_code

<a id="sas_lineage.parser.extractors.data_step.DataStepExtractor"></a>

## DataStepExtractor

```python
class DataStepExtractor()
```

Extracts column-level lineage from a DATA step block.

<a id="sas_lineage.parser.extractors.data_step._Origin"></a>

## \_Origin

```python
class _Origin()
```

Which input table a column read in the step comes from, and its
name there: RENAME= gives the step a new name for an input column.

<a id="sas_lineage.parser.extractors.data_step._Origin.holds"></a>

#### holds

```python
def holds(column: str) -> bool
```

A source's KEEP or RENAME list, or a lookup, names the column:
an input supplies it.

<a id="sas_lineage.parser.extractors.data_step._Origin.passthrough"></a>

#### passthrough

```python
def passthrough() -> list[str]
```

Columns a target without its own KEEP takes from its source.

<a id="sas_lineage.parser.extractors.proc_sort"></a>

# proc\_sort

PROC SORT extractor: a pure reorder/dedupe, so every column passes through.

Columns are those earlier steps of the job wrote to the input table, or
failing that those other jobs declared for it. If none are known, or
they rest only on INSERT column lists, the step is flagged.

<a id="sas_lineage.parser.extractors.proc_sort.ProcSortExtractor"></a>

## ProcSortExtractor

```python
class ProcSortExtractor()
```

Same-name column edges from PROC SORT's data= to its out= table.

<a id="sas_lineage.parser.extractors.macro_call"></a>

# macro\_call

Unknown-macro-call extractor.

A user macro call (%load_sales(...)) can hide an entire transform the parser
cannot see into. SCD2 calls are handled by the SCD2 extractor; SAS
macro-language statements (%let, %if, %do, ...) and common utility functions
are control flow, not lineage. Everything else is flagged for human review
rather than silently dropped.

<a id="sas_lineage.parser.extractors.macro_call.MacroCallExtractor"></a>

## MacroCallExtractor

```python
class MacroCallExtractor()
```

Flags macro invocations that are neither SCD2 nor SAS built-ins.

<a id="sas_lineage.parser.extractors.rsubmit"></a>

# rsubmit

RSUBMIT extractor.

Tags remote execution blocks. Per the plan we *parse the contents* (so remote
lineage is not lost) but mark the execution context: every table discovered
inside the block is flagged is_remote, and a remote_execution flag is raised.

<a id="sas_lineage.parser.extractors.rsubmit.RsubmitExtractor"></a>

## RsubmitExtractor

```python
class RsubmitExtractor()
```

Detects RSUBMIT blocks, parses inner steps, tags them remote.

<a id="sas_lineage.parser.extractors.scd2"></a>

# scd2

SCD Type 2 extractor.

DI Studio generates SCD2 loader macro calls (%di_scd2_load(...)). The internal
column mapping is opaque from code alone, so we capture it as a known transform
type: emit the source/target tables found in the macro arguments, and raise a
flag so a human confirms the column-level detail.

<a id="sas_lineage.parser.extractors.scd2.Scd2Extractor"></a>

## Scd2Extractor

```python
class Scd2Extractor()
```

Detects DI Studio SCD Type 2 macro blocks.

<a id="sas_lineage.parser.extractors.file_reader"></a>

# file\_reader

File Reader extractor: a DATA step that reads a flat file with INFILE.

The file is the source dataset (libref FILE, name = the resolved path, so
the dynamic ``&RUN_DATE`` is the day the log ran); each INPUT column maps
to the same-named column of the file. An unresolved path is flagged and
no column edge is drawn.

<a id="sas_lineage.parser.extractors.file_reader.FileReaderExtractor"></a>

## FileReaderExtractor

```python
class FileReaderExtractor()
```

Column edges from a flat file to the DATA step's output table.

<a id="sas_lineage.parser.extractors.data_step_body"></a>

# data\_step\_body

What a DATA step's own statements do to its variables.

The body is walked statement by statement, keeping the IF/ELSE, DO,
SELECT and %IF structure: each assignment is recorded with the conditions
it runs under, and each read with whether an earlier write on every path
has already replaced the input's value.

A created variable is one the step makes itself: RETAIN'd or summed, or
written before any statement can see an input value, or absent from an
input whose columns are all listed. It is never a source column; a column
built from it traces through it to the input columns that built it. When
unsure, a name is an input column.

<a id="sas_lineage.parser.extractors.data_step_body.Origin"></a>

## Origin

```python
class Origin(Protocol)
```

<a id="sas_lineage.parser.extractors.data_step_body.Origin.holds"></a>

#### holds

```python
def holds(column: str) -> bool
```

An input or lookup is known to supply the column.

<a id="sas_lineage.parser.extractors.data_step_body.Origin.lists_every_input"></a>

#### lists\_every\_input

```python
def lists_every_input() -> bool
```

Every input's columns are known.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody"></a>

## StepBody

```python
class StepBody()
```

The assignments of one DATA step and what each one reads.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.created"></a>

#### created

```python
def created(origin: Origin) -> set[str]
```

Variables the step makes itself; see the module docstring.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.sources"></a>

#### sources

```python
def sources(a: Assignment, created: set[str]) -> tuple[str, ...]
```

The input columns an assignment's expression draws on. A
created variable's own previous value is never one of them.

<a id="sas_lineage.parser.extractors.proc_generic"></a>

# proc\_generic

Generic PROC extractor: everything that is not PROC SQL.

PROC SORT/FORMAT/TRANSPOSE/SUMMARY etc. are not column-traced, but they must
not be silently dropped (flag-never-drop). Captures the input (data=) and
output (out=) datasets at table level; flags the column gap for any PROC other
than SORT (a pure reorder that preserves columns unchanged).

<a id="sas_lineage.parser.extractors.proc_generic.GenericProcExtractor"></a>

## GenericProcExtractor

```python
class GenericProcExtractor()
```

Captures non-SQL PROC steps at table level; flags untraced columns.

<a id="sas_lineage.parser.extractors.skg"></a>

# skg

Surrogate Key Generator extractor.

DI's generator joins the incoming table to the key table in PROC SQL
(``create table work.etls_keyed``, see ``ProcSqlExtractor``) and then
copies it through a DATA step that mints the missing keys. The step's real
lineage is the collapse of the two: every incoming column passes through,
and the key column comes from the key table (the dimension it maintains).

<a id="sas_lineage.parser.extractors.skg.keyed_pass"></a>

#### keyed\_pass

```python
def keyed_pass(code_block: str, resolver: LogResolver)
```

``(output, key-join table)`` for a generator's DATA step, else None.

<a id="sas_lineage.parser.extractors.proc_sql"></a>

# proc\_sql

PROC SQL extractor.

Handles CREATE TABLE ... AS SELECT patterns. Emits the output table, source
tables, the output columns (one per SELECT-list item), the source columns they
derive from, and a column-level lineage edge per derivation carrying the
verbatim expression as transformation_logic.

Unresolvable items (macros in the target or an expression) are flagged, never
dropped. `SELECT *` is left to schema enrichment downstream. No columns are
invented.

<a id="sas_lineage.parser.extractors.proc_sql.View"></a>

## View

```python
class View(NamedTuple)
```

A query's output: its named columns, and the candidate sources its
``*`` items expand to (tables and views; their columns are unnamed).

<a id="sas_lineage.parser.extractors.proc_sql.Views"></a>

## Views

```python
class Views(dict[str, View])
```

The inline views of one FROM clause, by alias, and the real
tables that clause names beside them.

<a id="sas_lineage.parser.extractors.proc_sql.ProcSqlExtractor"></a>

## ProcSqlExtractor

```python
class ProcSqlExtractor()
```

Extracts column-level lineage from PROC SQL CREATE TABLE statements.

<a id="sas_lineage.parser.extractors.libname"></a>

# libname

LIBNAME reader: discovers library definitions and infers layer/path.

Not a step extractor: libraries are not datasets. The builder reads them in
its scope phase, before any table is minted.

<a id="sas_lineage.parser.extractors.libname.LibnameExtractor"></a>

## LibnameExtractor

```python
class LibnameExtractor()
```

Extracts LIBNAME statements from a code block.

<a id="sas_lineage.parser.extractors.data_step_statements"></a>

# data\_step\_statements

DATA step statements, split and typed.

A DATA step is a bounded grammar: `;`-ended statements from the DATA
statement to `run;`. Comments and quoted literals are masked first, with
positions kept so the original text can be sliced back; the masked text is
split on `;`, and each statement is typed by its leading keyword from one
closed table. A statement no row describes is UNKNOWN: reported, never
guessed.

<a id="sas_lineage.parser.extractors.data_step_statements.Statement"></a>

## Statement

```python
@dataclass(frozen=True)
class Statement()
```

One typed statement. `expr` is the masked text it reads (a right-
hand side, condition, loop control or argument list); `logic` keeps an
assignment's original text; `then` is the statement an IF, ELSE, WHEN
or OTHERWISE guards.

<a id="sas_lineage.parser.extractors.data_step_statements.split"></a>

#### split

```python
def split(code: str) -> list[Statement]
```

Every statement of a step, typed, in order.

<a id="sas_lineage.parser.extractors.proc_append"></a>

# proc\_append

PROC APPEND extractor: the DI Table Loader's load statement.

``proc append base=LIB.T data=&etls_lastTable (keep=A B C) force;`` copies
the kept columns of the loader's input, same names, into the target. With
no KEEP= list the columns are unknown here: the step is flagged, not
guessed.

<a id="sas_lineage.parser.extractors.proc_append.ProcAppendExtractor"></a>

## ProcAppendExtractor

```python
class ProcAppendExtractor()
```

Column edges for PROC APPEND, from its KEEP= list.

<a id="sas_lineage.parser.extractors._factory"></a>

# \_factory

Shared Column factory and macro flagging for extractors.

Tables are minted by `resolver.mint` (see `parser.table_identity`).

<a id="sas_lineage.parser.extractors._factory.flag_macro"></a>

#### flag\_macro

```python
def flag_macro(text: str, resolver: LogResolver, ref_id: str,
               flags: list[Flag]) -> None
```

Flag an unresolved macro, distinguishing DI autogen column names.

Resolves first (log, then code %LET fallback); a name resolved there
raises no flag. DI autogen column macros (&input_N_col_name) get the
DYNAMIC_COLUMN_NAME reason; anything else MACRO_UNRESOLVED.

<a id="sas_lineage.parser.extractors._factory.whole_block"></a>

#### whole\_block

```python
def whole_block(code_block: str,
                tables: list[Table],
                columns: list[Column],
                lineage: list[LineageChain],
                flags: list[Flag],
                outputs: list[Table] | None = None) -> ExtractResult
```

A result whose hops all take the whole block as their Statement.

<a id="sas_lineage.parser.extractor"></a>

# extractor

StepExtractor Protocol: the interface all extractors must satisfy.

Each extractor handles one step type (DATA, PROC SQL, RSUBMIT, etc.)
and converts a raw code block + optional log block into typed model objects.

<a id="sas_lineage.parser.extractor.ExtractResult"></a>

## ExtractResult

```python
@dataclass
class ExtractResult()
```

What an extractor found. Unpacks as (tables, columns, lineage,
flags); `statements` rides along for extractors that own Statements,
`outputs` for the tables the step writes, even when no edge shows it.

<a id="sas_lineage.parser.extractor.StepExtractor"></a>

## StepExtractor

```python
class StepExtractor(Protocol)
```

Interface for all step-type extractors.

<a id="sas_lineage.parser.extractor.StepExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Return True if this extractor handles the given code block.

<a id="sas_lineage.parser.extractor.StepExtractor.extract"></a>

#### extract

```python
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Parse code_block and return discovered entities.

Tables and Columns emitted here are incomplete candidates;
the builder deduplicates and links them into the Provenance.

<a id="sas_lineage.parser.freshness"></a>

# freshness

Freshness / SLA inference (single source of truth).

Strategy: job name tokens first, then log cadence from run timestamps. The
parser owns this because only the parser sees the logs; the inferred frequency
travels in provenance.json and Tool 2 merely carries it into the contract.
Calendar exceptions (bank holidays) noted as best-effort only.

<a id="sas_lineage.parser.freshness.infer_from_name"></a>

#### infer\_from\_name

```python
def infer_from_name(job_name: str) -> tuple[str | None, list[str]]
```

Return (frequency_label, evidence) from job name tokens.

<a id="sas_lineage.parser.freshness.infer_from_log_timestamps"></a>

#### infer\_from\_log\_timestamps

```python
def infer_from_log_timestamps(
        timestamps: list[datetime]) -> tuple[str | None, list[str]]
```

Infer run cadence from a list of log execution timestamps.

Requires at least 3 timestamps for a confident inference.
Returns (frequency_label, evidence).

<a id="sas_lineage.parser.di_headers"></a>

# di\_headers

DI Studio artefact harvester: builder pre-pass over RAW code.

DI-generated jobs open every transformation step with a boxed comment
carrying the step name, transform type, and Source/Target table lines
annotated with metadata-repository object IDs. Headers are comments, so
this runs on raw code before the splitter's comment stripping deletes
them (see .claude/knowledge/gotchas.md).

Each header also owns the text span down to the next header. Where DI
emitted a mapping tab, that span carries `_OUTPUT{n}_col{N}_*` %LET
families: per-target-column name, type, derivation expression (`_exp`)
and input column list. Inputs are unqualified (no `_input_table`
variable exists — unfixed in DI since at least 2012), so column edges
are only attributed when the header names exactly one source table;
with several source tables every mapped column gets a `multi_source`
flag instead, for the SQL fallback to resolve.

<a id="sas_lineage.parser.di_headers.UserRegion"></a>

## UserRegion

```python
class UserRegion(NamedTuple)
```

A user-written step's code between DI's markers, as a Statement
owning the hops its header assignments declare. Offsets are the raw
code's.

<a id="sas_lineage.parser.di_headers.io_query_aliases"></a>

#### io\_query\_aliases

```python
def io_query_aliases(sources: list[Table],
                     targets: list[Table]) -> dict[str, str]
```

DI's generated `_INPUT`/`_OUTPUT` macro variables as Query aliases
naming the step's tables (`_INPUTn` too, when there are several).

<a id="sas_lineage.parser.di_headers.harvest_di_headers"></a>

#### harvest\_di\_headers

```python
def harvest_di_headers(code: str,
                       job_id: str,
                       mint: TableMint | None = None) -> DiHarvest
```

Extract DI tables, table edges, and mapped column edges.

A comment block counts as a step header only if it carries a Step:
line. A malformed header/mapping line simply does not match and
contributes nothing — the executable code below is still parsed by
the ordinary extractors, so no lineage is lost, only the metadata.

<a id="sas_lineage.parser.metadata_steps"></a>

# metadata\_steps

Steps, tables and column maps from a metadata run's response XML.

Pure parsing: no ids are minted here. A table's libref is not in the
response, so it is looked up in the existing output by direction.

<a id="sas_lineage.parser.metadata_steps.read_table_columns"></a>

#### read\_table\_columns

```python
def read_table_columns(
        run_dir: Path
) -> dict[tuple[str, str], dict[str, tuple[int, str | None]]]
```

(libref, table) -> column name -> (1-based ordinal, SAS type).

All names upper-case. The ordinal is the `<Column>` document order of a
tables response in the run folder, the type CHAR or NUM (None if the
response gives none). A run without a tables response gives {}.

<a id="sas_lineage.parser.metadata_steps.read_steps"></a>

#### read\_steps

```python
def read_steps(run_dir: Path) -> dict[str, list[MetaStep]]
```

Job meta id -> its steps in the order the response lists them.

<a id="sas_lineage.parser.metadata_run"></a>

# metadata\_run

Read a promoted metadata run folder (spec `68` section 2).

Only a promoted `<run_id>/` folder is accepted: the folder rename is the
completeness signal, so a loose response has no way to prove it is whole.

<a id="sas_lineage.parser.metadata_run.MetadataRunError"></a>

## MetadataRunError

```python
class MetadataRunError(Exception)
```

The run folder cannot be used; no provenance.json is written.

<a id="sas_lineage.parser.metadata_run.JobTables"></a>

## JobTables

```python
@dataclass
class JobTables()
```

The (libref, name) tables one source says a job reads and writes.

<a id="sas_lineage.parser.metadata_run.JobTables.add"></a>

#### add

```python
def add(direction: str, libref: str, name: str) -> bool
```

Union one row in; False when the direction is unknown.

<a id="sas_lineage.parser.metadata_run.ExistingJob"></a>

## ExistingJob

```python
@dataclass
class ExistingJob(JobTables)
```

What the copy of the existing output says about one job.

<a id="sas_lineage.parser.metadata_run.join_flow"></a>

#### join\_flow

```python
def join_flow(job_flows: list[str], all_flows: list[str],
              flow_name: str) -> None
```

Put a job in a flow: each list keeps first-seen order, no repeats.

<a id="sas_lineage.parser.table_identity"></a>

# table\_identity

Table identity: libref scope and the single place table ids are minted.

Local tables keep `table_id(libref, name)`. A table behind a remote libref
hashes its physical identity instead, `server.remote_libref` (the remote
libref after `slibref=` alias resolution, ADR 0001), so one `libref.name`
on two servers gets two ids. Ids are minted here once, at extraction, and
never re-keyed: column ids and typed Flag refs embed them.

Lookup order for a libref: the job's own LIBNAME, then any job's LIBNAME
(estate-wide), then metadata library rows.

<a id="sas_lineage.parser.table_identity.Library"></a>

## Library

```python
@dataclass(frozen=True)
class Library()
```

A libref definition (not a dataset).

<a id="sas_lineage.parser.table_identity.MetaIdLedger"></a>

## MetaIdLedger

```python
class MetaIdLedger()
```

Metadata object ids are attributes; a name and an id pair once.

One table with two object ids, or one object id on two tables, is a
`meta_id_conflict` Flag on the table seen second. The first id wins.

<a id="sas_lineage.parser.table_identity.find_libref_aliases"></a>

#### find\_libref\_aliases

```python
def find_libref_aliases(
        tables: Iterable[Table]) -> tuple[list[LibrefAlias], list[Flag]]
```

Same dataset name on one local path under different librefs.

<a id="sas_lineage.parser.table_identity.LibrefScope"></a>

## LibrefScope

```python
@dataclass
class LibrefScope()
```

Every libref definition the run knows, by source.

<a id="sas_lineage.parser.table_identity.TableMint"></a>

## TableMint

```python
class TableMint()
```

Mints Tables for one job, resolving librefs through the scope.

<a id="sas_lineage.parser.table_identity.TableMint.file"></a>

#### file

```python
def file(path: str) -> Table
```

A flat file read by INFILE: libref FILE, name = resolved path.

<a id="sas_lineage.parser.reconciler"></a>

# reconciler

Reconciler: compares parser output against manual Excel mappings.

Excel never overwrites parser output. Mismatches are flagged for human
review. No workbook outranks another: each is reconciled against the
parser on its own, and workbooks that disagree with each other are
reported separately.

<a id="sas_lineage.parser.reconciler.reconcile"></a>

#### reconcile

```python
def reconcile(
    parser_hops: Iterable[tuple[str, str, str]],
    excel_paths: Iterable[Path],
    known_jobs: Iterable[str] = ()
) -> ReconciliationResult
```

Compare parser (job, source, target) column hops to Excel mappings.

excel_paths: .xlsx files and folders of them. Each workbook's mapping
sheet is the first whose headers hold source, target and job. The
workbook belongs to the jobs named in its job column that are known
(a parser hop's job or one of known_jobs); only those jobs are
compared. Per (job, target):

- mismatches: both sides know the target but disagree on its sources;
  "renamed source" when the differing sources sit in the same tables,
  else "different rule".
- parser_only: the parser builds a target the workbook has no row for.
- excel_only: the workbook lists a target the parser did not build.

Each entry names every workbook and sheet that raised it.
workbook_conflicts lists (job, target) pairs two workbooks give
different sources. A workbook with no mapping sheet or no known job
lands in unmatched_workbooks. Nothing here raises on bad data.

A workbook row with no source (a generated column) or a FILE: source
(the parser models no file columns) names a target but no pair, so it
is never compared.

<a id="sas_lineage.parser.edge_merge"></a>

# edge\_merge

Edge merge: reconcile code, log and metadata edges into one per hop.

Pure: no file I/O. Edges are keyed per job, so one source can only
confirm that job's own edges. `evidence` holds the winning source and
`confirmed_by` the other sources that agree; a source that derives the hop
differently is flagged (`step_disagreement`) instead of confirming it.

<a id="sas_lineage.parser.edge_merge.CustomUse"></a>

## CustomUse

```python
@dataclass(frozen=True)
class CustomUse()
```

A custom transform step and the columns metadata says it writes.

<a id="sas_lineage.parser.edge_merge.mint_hop_ids"></a>

#### mint\_hop\_ids

```python
def mint_hop_ids(edges: list[LineageChain]) -> None
```

Give every unminted edge the hop id of its merge key.

A target written by more than one step is keyed by the writing step's
position in write order, so each step's hop stays separate while the
nth writer of one source still joins the nth writer of another.
Declared (`_OUTPUT_col` macro) edges describe the same writer as their
code twin and do not count as writers.

<a id="sas_lineage.parser.edge_merge.fold_flags"></a>

#### fold\_flags

```python
def fold_flags(flags: Sequence[Flag]) -> list[Flag]
```

One flag per (ref, reason): the identity a flag id is hashed from.

Separate passes can raise the same finding on one ref (a hop that
disagrees with both the mapping macros and the metadata query).
Their contexts are joined, each comparison in its own words, and
their distinct snippets joined within the snippet limit, all in
the order the flags were raised.

<a id="sas_lineage.parser.edge_merge.reconcile_declared_edges"></a>

#### reconcile\_declared\_edges

```python
def reconcile_declared_edges(
        edges: list[LineageChain]) -> tuple[list[LineageChain], list[Flag]]
```

Collapse a declared (`_OUTPUT_col` macro) edge and its code twin.

A user-written step is described twice: by the DI mapping macros and
by its own DATA-step code. Same hop, one edge: the declared one is
kept and the twin, when it agrees, joins `confirmed_by`. If the two
expressions differ (ignoring blanks and case) the hop is flagged,
because one of them is wrong.

<a id="sas_lineage.parser.edge_merge.merge_log_edges"></a>

#### merge\_log\_edges

```python
def merge_log_edges(
        edges: list[LineageChain], log_edges: list[LineageChain]
) -> tuple[list[LineageChain], list[Flag]]
```

Reconcile MPRINT-derived hops against code-derived ones.

A hop seen in both is confirmed executed (`confirmed_by`, the static
evidence stays); a hop only the log saw (code inside user-written
macros the static parse cannot open) is appended as a log-only edge.
Code-only hops keep their static evidence; the intended-vs-executed
report surfaces them.

<a id="sas_lineage.parser.edge_merge.merge_metadata_edges"></a>

#### merge\_metadata\_edges

```python
def merge_metadata_edges(
    edges: list[LineageChain],
    metadata_edges: list[LineageChain],
    custom_uses: Sequence[CustomUse] = ()
) -> tuple[list[LineageChain], list[Flag]]
```

Reconcile metadata-derived hops against code- and log-derived ones.

Precedence per hop follows its own transform: a standard transform
makes metadata primary, a custom one (either edge's) makes the code
edge primary and metadata a check. The primary keeps
`evidence`; sources that agree join `confirmed_by`, a source that
derives the hop differently is flagged. A metadata-only hop is added
as is.

<a id="sas_lineage.parser.edge_merge.stitch_chains"></a>

#### stitch\_chains

```python
def stitch_chains(
        edges: list[LineageChain],
        intermediate: set[str]) -> tuple[list[LineageChain], list[Flag]]
```

Turn step hops into per-job provenance chains.

Within each job, every column the job writes that is not intermediate
is a terminal. From it we walk upstream through intermediate (WORK)
columns only, stopping at the persistent columns the job reads, and
emit one row per hop with `mart_column_id` fixed to the terminal and
`chain_order` the distance from it (1 = the hop producing it). Chains
never cross jobs: a table one job writes and another reads is where
they meet. A hop that reaches no terminal (a WORK column nothing
persists, or a self-loop column) gets no row and is Flagged on its
target column with the hop id in `context`.

<a id="sas_lineage.parser.edge_merge.resolve_temporary_tables"></a>

#### resolve\_temporary\_tables

```python
def resolve_temporary_tables(
        edges: list[LineageChain], intermediate: set[str],
        table_of: dict[str, str], wanted: set[str],
        written_by_step: set[str]) -> tuple[dict[str, list[str]], list[Flag]]
```

The real tables behind each temporary table in `wanted`.

Each temporary table's columns are walked upstream within their own
job; the persistent tables the walk reads are its real sources, sorted.
A column several steps write gives the union of their sources and is
Flagged. A table that resolves to nothing is always Flagged, never
guessed: `literal_only_temp_table` when a step writes it (an edge
targets it, or `written_by_step` names it) yet reaches no real table;
`unreached_temp_table` when nothing in the run writes it.

<a id="sas_lineage.parser.walker"></a>

# walker

Walk the deployed code directory and pair each job with its log.

<a id="sas_lineage.parser.walker.JobPair"></a>

## JobPair

```python
@dataclass
class JobPair()
```

<a id="sas_lineage.parser.walker.JobPair.log_path"></a>

#### log\_path

None when log is missing

<a id="sas_lineage.parser.walker.walk_pairs"></a>

#### walk\_pairs

```python
def walk_pairs(code_dir: Path, log_dir: Path | None) -> Iterator[JobPair]
```

Yield one JobPair per .sas file found under code_dir.

<a id="sas_lineage.parser.walker.duplicate_jobs"></a>

#### duplicate\_jobs

```python
def duplicate_jobs(pairs: list[JobPair]) -> dict[str, list[Path]]
```

Job id -> code paths, for ids that more than one file gives.

Both files run; the later one in walk order is the one the
provenance keeps.

<a id="sas_lineage.web_ui.app"></a>

# app

Flask web UI for lineage exploration: sparse by design.

Six views backed by flat SQL queries. No heavy JS framework.
Markdown and mermaid diagrams rendered server-side.

<a id="sas_lineage.web_ui.app.create_app"></a>

#### create\_app

```python
def create_app(db_path: Path | None = None) -> Flask
```

Create the Flask app. DB_PATH env var or arg sets the database.

<a id="sas_lineage.web_ui.app.main"></a>

#### main

```python
@click.command()
@click.option(
    "--db",
    default=None,
    type=click.Path(path_type=Path),
    help="Path to lineage.db (default: DB_PATH env or ./lineage.db).",
)
@click.option(
    "--port",
    default=None,
    type=int,
    help="Port to serve on (default: FLASK_PORT env or 5000).",
)
def main(db: Path | None, port: int | None) -> None
```

Serve the lineage explorer web UI.

<a id="sas_lineage.web_ui.db"></a>

# db

SQLite/Turso connection helper for the web UI.

<a id="sas_lineage.web_ui.db.find_columns"></a>

#### find\_columns

```python
def find_columns(conn: sqlite3.Connection, name: str) -> list[dict]
```

Match columns by name or ``table.name``, case-insensitive.

<a id="sas_lineage.models"></a>

# models

Canonical data model: mirrors provenance.json and the Turso schema.

<a id="sas_lineage.models.Layer"></a>

## Layer

```python
class Layer(StrEnum)
```

Data layer classification for SAS tables.

<a id="sas_lineage.models.StepType"></a>

## StepType

```python
class StepType(StrEnum)
```

SAS step type that produced a lineage hop.

<a id="sas_lineage.models.UnmappableReason"></a>

## UnmappableReason

```python
class UnmappableReason(StrEnum)
```

Reason a column or step could not be fully resolved.

<a id="sas_lineage.models.NoStatementReason"></a>

## NoStatementReason

```python
class NoStatementReason(StrEnum)
```

Why a hop has no Statement; not an UnmappableReason, which drops it
from OpenLineage. These hops are still emitted.

<a id="sas_lineage.models.FlagReason"></a>

## FlagReason

```python
class FlagReason(StrEnum)
```

Every reason a Flag can carry: UnmappableReason plus metadata ones.

<a id="sas_lineage.models.Evidence"></a>

## Evidence

```python
class Evidence(StrEnum)
```

Where a lineage edge was derived from.

<a id="sas_lineage.models.Frequency"></a>

## Frequency

```python
class Frequency(StrEnum)
```

Inferred run cadence for a SAS job.

<a id="sas_lineage.models.Table"></a>

## Table

```python
@dataclass
class Table()
```

A SAS dataset (libref.name) discovered during parsing.

<a id="sas_lineage.models.LibrefAlias"></a>

## LibrefAlias

```python
@dataclass
class LibrefAlias()
```

Two local tables behind different librefs on one resolved path.

<a id="sas_lineage.models.Column"></a>

## Column

```python
@dataclass
class Column()
```

A column within a discovered SAS table.

<a id="sas_lineage.models.Column.ordinal"></a>

#### ordinal

1-based metadata column order; None when unknown.

<a id="sas_lineage.models.Flow"></a>

## Flow

```python
@dataclass
class Flow()
```

A DI flow named by the metadata run's existing output.

<a id="sas_lineage.models.Trigger"></a>

## Trigger

```python
@dataclass
class Trigger()
```

What starts a job: type is time, file or dependency; raw text kept.

<a id="sas_lineage.models.Job"></a>

## Job

```python
@dataclass
class Job()
```

A SAS program (file stem) processed by the parser.

<a id="sas_lineage.models.Span"></a>

## Span

```python
@dataclass
class Span()
```

A character range of a step's code block: where a Statement sits.

Offsets are relative to the block the extractor was given.

<a id="sas_lineage.models.StatementLocation"></a>

## StatementLocation

```python
@dataclass
class StatementLocation()
```

Where a Statement sits: a file, with its line span.

<a id="sas_lineage.models.Statement"></a>

## Statement

```python
@dataclass
class Statement()
```

The whole DATA step or SQL statement that produced a hop, verbatim.

<a id="sas_lineage.models.LineageChain"></a>

## LineageChain

```python
@dataclass
class LineageChain()
```

One hop in the column-level lineage chain from source to MART.

<a id="sas_lineage.models.StatementDraft"></a>

## StatementDraft

```python
@dataclass
class StatementDraft()
```

A Statement an extractor found, before the builder gives it an id.

It owns the edges it produced: the builder mints the Statement from
`span` and stamps its id on each of them.

<a id="sas_lineage.models.TableLineage"></a>

## TableLineage

```python
@dataclass
class TableLineage()
```

A table-level edge (source table → target table) within one step.

Carries DI-header and SYSLAST derived flow so user-written steps with
no column mapping still contribute lineage.

<a id="sas_lineage.models.QualityRule"></a>

## QualityRule

```python
@dataclass
class QualityRule()
```

A data quality check extracted from a SAS job.

<a id="sas_lineage.models.Flag"></a>

## Flag

```python
@dataclass
class Flag()
```

An item that could not be fully parsed and needs human review.

<a id="sas_lineage.models.ReconciliationResult"></a>

## ReconciliationResult

```python
@dataclass
class ReconciliationResult()
```

Summary of parser output vs Excel mapping reconciliation.

<a id="sas_lineage.models.MetadataRunMeta"></a>

## MetadataRunMeta

```python
@dataclass
class MetadataRunMeta()
```

The metadata run behind this output; null when there was none.

<a id="sas_lineage.models.ProvenanceMeta"></a>

## ProvenanceMeta

```python
@dataclass
class ProvenanceMeta()
```

Metadata header written into every provenance.json output.

<a id="sas_lineage.models.Provenance"></a>

## Provenance

```python
@dataclass
class Provenance()
```

Root container for all lineage data emitted by the parser.

<a id="sas_lineage.invariants"></a>

# invariants

Invariants every provenance (and its OpenLineage events) must satisfy.

Pure checks over the `provenance.json` dict. The test suite runs them over
every provenance it builds; `sas-parse` runs them on its own output and
turns each violation into a Flag, never a crash. The checks are written
independently of the extractors so they can disagree with them.

<a id="sas_lineage.invariants.Violation"></a>

## Violation

```python
@dataclass(frozen=True)
class Violation()
```

One broken invariant, pinned to the flag ref it is reported on.

<a id="sas_lineage.invariants.check_all"></a>

#### check\_all

```python
def check_all(p: dict) -> list[Violation]
```

Every invariant; events are built only from a consistent provenance.

<a id="sas_lineage.invariants.check_openlineage"></a>

#### check\_openlineage

```python
def check_openlineage(p: dict, events: list[dict]) -> list[Violation]
```

Each job's persistent stitched tables appear in its event.

<a id="sas_lineage.invariants.to_flags"></a>

#### to\_flags

```python
def to_flags(violations: list[Violation]) -> list[Flag]
```

One Flag per ref, as a flag id is (ref, reason).

<a id="sas_lineage.flag_refs"></a>

# flag\_refs

Build and parse every Flag `ref_id`; the one home of the ref format.

A ref is `<kind>:<id>`, split on the first colon and matched exactly.
Producers pass facts (an id, a `StepRef`) and get the string back;
consumers parse it back to facts. Nothing else writes or slices a ref.

<a id="sas_lineage.flag_refs.StepRef"></a>

## StepRef

```python
@dataclass(frozen=True)
class StepRef()
```

A step of a job: a code step by position, or a metadata step by Id.

The two never alias: DI steps and code blocks are not 1:1.

<a id="sas_lineage.openlineage.cli"></a>

# cli

CLI entry point: provenance.json to OpenLineage JobEvents.

<a id="sas_lineage.openlineage.cli.main"></a>

#### main

```python
@click.command()
@click.option(
    "--input",
    "input_path",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Path to provenance.json (output from sas-parse).",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(path_type=Path),
    help="A .json file (array of events) or a directory (file per job).",
)
def main(input_path: Path, output: Path) -> None
```

Write one static OpenLineage JobEvent per SAS job.

<a id="sas_lineage.openlineage.wraith_facets"></a>

# wraith\_facets

wraith_job and wraith_dataset facets: provenance OpenLineage lacks.

<a id="sas_lineage.openlineage.wraith_facets.FlagRouter"></a>

## FlagRouter

```python
class FlagRouter()
```

Index the flags by the job, table and column they land on.

<a id="sas_lineage.openlineage.wraith_facets.statements_facet"></a>

#### statements\_facet

```python
def statements_facet(provenance: dict, job: dict) -> dict | None
```

The job's Statements, each stored once; None when it has none.

Transformations point at them by `statementId`, so the long text stays
out of the column lineage. Each Query alias also names its table as
SAS does, since a table id means nothing outside the provenance.

<a id="sas_lineage.openlineage.wraith_facets.DatasetFacets"></a>

## DatasetFacets

```python
class DatasetFacets()
```

The wraith_dataset facet of any table, as seen from one job.

<a id="sas_lineage.openlineage.wraith_facets.DatasetFacets.for_table"></a>

#### for\_table

```python
def for_table(table_id: str, written: bool = False) -> dict
```

``written``: list every column, generated ones with no evidence.

<a id="sas_lineage.openlineage.events"></a>

# events

Static OpenLineage JobEvents from provenance.json (ADR 0002).

<a id="sas_lineage.openlineage.events.build_job_events"></a>

#### build\_job\_events

```python
def build_job_events(provenance: dict) -> list[dict]
```

One JobEvent per job, with no run.

<a id="sas_lineage.openlineage.column_lineage"></a>

# column\_lineage

The OpenLineage ``columnLineage`` output-dataset facet (spec 68 §5).

<a id="sas_lineage.openlineage.column_lineage.build_facets"></a>

#### build\_facets

```python
def build_facets(provenance: dict, namespace: str,
                 producer: str) -> dict[str, dict[str, dict]]
```

Facet per (job id, output dataset name), from stitched chains.

<a id="sas_lineage.schema_mapper.loader"></a>

# loader

Load provenance.json into a SQLite/Turso database.

Rebuilds the database from schema/turso.sql on every load.

<a id="sas_lineage.schema_mapper.loader.ProvenanceLoader"></a>

## ProvenanceLoader

```python
class ProvenanceLoader()
```

Load provenance.json entities into a SQLite/Turso database.

The database is a derived cache: it is rebuilt from the DDL into a temp
file and swapped over ``db_path`` on ``close()``, so there are no
migrations, orphan rows or stale CHECK lists.

<a id="sas_lineage.schema_mapper.loader.ProvenanceLoader.connect"></a>

#### connect

```python
def connect() -> None
```

Start a fresh database from the DDL (raises if it is missing).

<a id="sas_lineage.schema_mapper.loader.ProvenanceLoader.close"></a>

#### close

```python
def close() -> None
```

Swap the rebuilt database into place.

<a id="sas_lineage.schema_mapper.loader.ProvenanceLoader.load"></a>

#### load

```python
def load(provenance: Path | dict) -> None
```

Insert all entities, by column name.

Accepts a path to provenance.json or an already-parsed (and possibly
enriched) dict. On failure the previous database is left untouched.

<a id="sas_lineage.schema_mapper.cli"></a>

# cli

CLI entry point for the Schema Mapper (Tool 2).

<a id="sas_lineage.schema_mapper.cli.main"></a>

#### main

```python
@click.command()
@click.option(
    "--provenance",
    required=True,
    type=click.Path(exists=True, path_type=Path),
    help="Path to provenance.json (output from sas-parse).",
)
@click.option(
    "--db",
    default="lineage.db",
    show_default=True,
    type=click.Path(path_type=Path),
    help="SQLite database output path for lineage queries.",
)
@click.option(
    "--contracts-dir",
    default="contracts",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Directory for generated ODCS YAML contracts.",
)
@click.option(
    "--gaps",
    default="mapping_gaps.json",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path for the gaps report.",
)
@click.option(
    "--diff",
    default="lineage_diff.json",
    show_default=True,
    type=click.Path(path_type=Path),
    help="Path for the intended-vs-executed lineage diff report.",
)
@click.option(
    "--owners",
    default=None,
    type=click.Path(exists=True, path_type=Path),
    help="Optional owner/domain CSV (job,owner,domain).",
)
@click.option(
    "--params",
    default=None,
    type=click.Path(exists=True, path_type=Path),
    help="Optional quality CSV (job,rule_name,rule_definition,column_id).",
)
def main(provenance: Path, db: Path, contracts_dir: Path, gaps: Path,
         diff: Path, owners: Path | None, params: Path | None) -> None
```

Load provenance into a database and generate ODCS data contracts.

<a id="sas_lineage.schema_mapper.odcs"></a>

# odcs

ODCS contract generator: one contract per data product (table at layer).

Emits best-effort contracts even for flagged/incomplete columns. Flags are
carried into the contract so the UI and humans can see them.

<a id="sas_lineage.schema_mapper.odcs.TableScope"></a>

## TableScope

```python
@dataclass(frozen=True)
class TableScope()
```

What writes one table: its jobs (id -> flow id) and its edge ids
(id -> writing job id). Routes job, step, flow and edge Flags.

<a id="sas_lineage.schema_mapper.odcs.table_scopes"></a>

#### table\_scopes

```python
def table_scopes(data: dict) -> dict[str, TableScope]
```

Scope of every table, from the lineage chain of a provenance doc.

<a id="sas_lineage.schema_mapper.odcs.route_flag"></a>

#### route\_flag

```python
def route_flag(flag: dict, table_id: str, column_ids: set[str],
               scope: TableScope) -> dict | None
```

The flag as it appears on this table's contract, or None if it
belongs elsewhere. Job-keyed flags carry a `jobRef`.

<a id="sas_lineage.schema_mapper.odcs.generate_contract"></a>

#### generate\_contract

```python
def generate_contract(table: dict,
                      columns: list[dict],
                      job: dict | None,
                      quality_rules: list[dict],
                      flags: list[dict],
                      output_dir: Path,
                      scope: TableScope | None = None) -> Path
```

Generate one ODCS YAML contract for a table.

<a id="sas_lineage.schema_mapper.enrich"></a>

# enrich

Manual Tool 2 inputs: owner/domain and the quality-rule parameters table.

Both are CSV, keyed by job name (the clean, readable form the plan calls for).
Neither overwrites parser output. They add the human-supplied facts the parser
cannot know.

  owners.csv   : job,owner,domain
  params.csv   : job,rule_name,rule_definition,column_id   (column_id optional)

<a id="sas_lineage.schema_mapper.enrich.load_owners"></a>

#### load\_owners

```python
def load_owners(path: Path) -> dict[str, dict[str, str | None]]
```

Return {job_name: {"owner": ..., "domain": ...}} from a CSV.

<a id="sas_lineage.schema_mapper.enrich.load_quality_rules"></a>

#### load\_quality\_rules

```python
def load_quality_rules(path: Path, jobs: list[dict]) -> list[dict]
```

Build quality_rule dicts from a CSV, keyed to jobs by name.
