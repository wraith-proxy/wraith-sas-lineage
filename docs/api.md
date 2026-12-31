# Contents

* [provenance\_input](#sas_lineage.provenance_input)
  * [unreadable](#sas_lineage.provenance_input.unreadable)
  * [require\_fed\_by](#sas_lineage.provenance_input.require_fed_by)
* [cli](#sas_lineage.trace_export.cli)
  * [Refused](#sas_lineage.trace_export.cli.Refused)
  * [main](#sas_lineage.trace_export.cli.main)
* [workbook](#sas_lineage.trace_export.workbook)
  * [write\_workbook](#sas_lineage.trace_export.workbook.write_workbook)
* [rows](#sas_lineage.trace_export.rows)
  * [UnknownName](#sas_lineage.trace_export.rows.UnknownName)
  * [Export](#sas_lineage.trace_export.rows.Export)
    * [\_\_init\_\_](#sas_lineage.trace_export.rows.Export.__init__)
    * [left\_out](#sas_lineage.trace_export.rows.Export.left_out)
    * [finals](#sas_lineage.trace_export.rows.Export.finals)
    * [hop\_rows](#sas_lineage.trace_export.rows.Export.hop_rows)
    * [final\_row](#sas_lineage.trace_export.rows.Export.final_row)
    * [sheets](#sas_lineage.trace_export.rows.Export.sheets)
  * [no\_statement](#sas_lineage.trace_export.rows.no_statement)
* [macro\_words](#sas_lineage.macro_words)
  * [nothing\_supplied](#sas_lineage.macro_words.nothing_supplied)
  * [is\_sas\_own](#sas_lineage.macro_words.is_sas_own)
* [secrets](#sas_lineage.secrets)
  * [Place](#sas_lineage.secrets.Place)
  * [places](#sas_lineage.secrets.places)
  * [secret\_name](#sas_lineage.secrets.secret_name)
  * [blank](#sas_lineage.secrets.blank)
  * [blank\_all](#sas_lineage.secrets.blank_all)
  * [Argument](#sas_lineage.secrets.Argument)
  * [closing](#sas_lineage.secrets.closing)
  * [\_Variables](#sas_lineage.secrets._Variables)
    * [\_\_init\_\_](#sas_lineage.secrets._Variables.__init__)
    * [values](#sas_lineage.secrets._Variables.values)
    * [starting](#sas_lineage.secrets._Variables.starting)
    * [named](#sas_lineage.secrets._Variables.named)
  * [KnownPasswords](#sas_lineage.secrets.KnownPasswords)
    * [\_\_init\_\_](#sas_lineage.secrets.KnownPasswords.__init__)
    * [learn](#sas_lineage.secrets.KnownPasswords.learn)
    * [together](#sas_lineage.secrets.KnownPasswords.together)
    * [blank](#sas_lineage.secrets.KnownPasswords.blank)
    * [scrub](#sas_lineage.secrets.KnownPasswords.scrub)
    * [blank\_value](#sas_lineage.secrets.KnownPasswords.blank_value)
    * [changes\_code](#sas_lineage.secrets.KnownPasswords.changes_code)
  * [in\_force](#sas_lineage.secrets.in_force)
  * [passwords\_in\_force](#sas_lineage.secrets.passwords_in_force)
  * [cut](#sas_lineage.secrets.cut)
  * [blanked\_in\_code](#sas_lineage.secrets.blanked_in_code)
* [cli](#sas_lineage.viewer.cli)
  * [main](#sas_lineage.viewer.cli.main)
* [working](#sas_lineage.viewer.working)
  * [WorkTrails](#sas_lineage.viewer.working.WorkTrails)
    * [\_\_init\_\_](#sas_lineage.viewer.working.WorkTrails.__init__)
* [data](#sas_lineage.viewer.data)
  * [severity](#sas_lineage.viewer.data.severity)
  * [\_Facets](#sas_lineage.viewer.data._Facets)
    * [\_\_init\_\_](#sas_lineage.viewer.data._Facets.__init__)
    * [work](#sas_lineage.viewer.data._Facets.work)
    * [flag](#sas_lineage.viewer.data._Facets.flag)
    * [field](#sas_lineage.viewer.data._Facets.field)
    * [job](#sas_lineage.viewer.data._Facets.job)
    * [gap](#sas_lineage.viewer.data._Facets.gap)
    * [described](#sas_lineage.viewer.data._Facets.described)
    * [dataset](#sas_lineage.viewer.data._Facets.dataset)
  * [build\_viewer\_data](#sas_lineage.viewer.data.build_viewer_data)
* [join](#sas_lineage.dbt_project.join)
  * [Added](#sas_lineage.dbt_project.join.Added)
    * [place](#sas_lineage.dbt_project.join.Added.place)
  * [WritersStub](#sas_lineage.dbt_project.join.WritersStub)
    * [place](#sas_lineage.dbt_project.join.WritersStub.place)
  * [Note](#sas_lineage.dbt_project.join.Note)
  * [Joined](#sas_lineage.dbt_project.join.Joined)
  * [join](#sas_lineage.dbt_project.join.join)
* [cli](#sas_lineage.dbt_project.cli)
  * [main](#sas_lineage.dbt_project.cli.main)
  * [say](#sas_lineage.dbt_project.cli.say)
  * [quiet](#sas_lineage.dbt_project.cli.quiet)
  * [convert](#sas_lineage.dbt_project.cli.convert)
* [passwords](#sas_lineage.dbt_project.passwords)
  * [learn](#sas_lineage.dbt_project.passwords.learn)
* [history](#sas_lineage.dbt_project.history)
  * [build](#sas_lineage.dbt_project.history.build)
* [text](#sas_lineage.dbt_project.text)
  * [origin](#sas_lineage.dbt_project.text.origin)
  * [fault](#sas_lineage.dbt_project.text.fault)
* [readme](#sas_lineage.dbt_project.parts.readme)
  * [files](#sas_lineage.dbt_project.parts.readme.files)
* [warehouses](#sas_lineage.dbt_project.parts.warehouses)
  * [files](#sas_lineage.dbt_project.parts.warehouses.files)
  * [to\_macros](#sas_lineage.dbt_project.parts.warehouses.to_macros)
  * [moved](#sas_lineage.dbt_project.parts.warehouses.moved)
  * [printed](#sas_lineage.dbt_project.parts.warehouses.printed)
  * [differences](#sas_lineage.dbt_project.parts.warehouses.differences)
* [static](#sas_lineage.dbt_project.parts.static)
  * [files](#sas_lineage.dbt_project.parts.static.files)
* [staging](#sas_lineage.dbt_project.parts.staging)
  * [files](#sas_lineage.dbt_project.parts.staging.files)
* [report](#sas_lineage.dbt_project.parts.report)
  * [counts](#sas_lineage.dbt_project.parts.report.counts)
  * [files](#sas_lineage.dbt_project.parts.report.files)
  * [render](#sas_lineage.dbt_project.parts.report.render)
  * [date\_columns](#sas_lineage.dbt_project.parts.report.date_columns)
  * [rerun\_lines](#sas_lineage.dbt_project.parts.report.rerun_lines)
* [marts](#sas_lineage.dbt_project.parts.marts)
  * [files](#sas_lineage.dbt_project.parts.marts.files)
* [unique\_by](#sas_lineage.dbt_project.parts.unique_by)
  * [files](#sas_lineage.dbt_project.parts.unique_by.files)
* [formats](#sas_lineage.dbt_project.parts.formats)
  * [files](#sas_lineage.dbt_project.parts.formats.files)
* [stubs](#sas_lineage.dbt_project.parts.stubs)
  * [files](#sas_lineage.dbt_project.parts.stubs.files)
  * [needed\_by](#sas_lineage.dbt_project.parts.stubs.needed_by)
  * [waits\_for](#sas_lineage.dbt_project.parts.stubs.waits_for)
* [carried](#sas_lineage.dbt_project.parts.carried)
  * [files](#sas_lineage.dbt_project.parts.carried.files)
* [settings](#sas_lineage.dbt_project.parts.settings)
  * [files](#sas_lineage.dbt_project.parts.settings.files)
* [variables](#sas_lineage.dbt_project.parts.variables)
  * [files](#sas_lineage.dbt_project.parts.variables.files)
* [seeds](#sas_lineage.dbt_project.parts.seeds)
  * [files](#sas_lineage.dbt_project.parts.seeds.files)
* [shared\_macros](#sas_lineage.dbt_project.parts.shared_macros)
  * [files](#sas_lineage.dbt_project.parts.shared_macros.files)
* [sas\_check](#sas_lineage.dbt_project.parts.sas_check)
  * [sas\_name](#sas_lineage.dbt_project.parts.sas_check.sas_name)
  * [files](#sas_lineage.dbt_project.parts.sas_check.files)
* [formatting](#sas_lineage.dbt_project.formatting)
  * [format\_models](#sas_lineage.dbt_project.formatting.format_models)
* [rerun](#sas_lineage.dbt_project.rerun)
  * [Kept](#sas_lineage.dbt_project.rerun.Kept)
  * [Settled](#sas_lineage.dbt_project.rerun.Settled)
    * [count](#sas_lineage.dbt_project.rerun.Settled.count)
    * [kept](#sas_lineage.dbt_project.rerun.Settled.kept)
  * [Record](#sas_lineage.dbt_project.rerun.Record)
    * [ours](#sas_lineage.dbt_project.rerun.Record.ours)
    * [knows](#sas_lineage.dbt_project.rerun.Record.knows)
  * [digest](#sas_lineage.dbt_project.rerun.digest)
  * [put](#sas_lineage.dbt_project.rerun.put)
  * [settle](#sas_lineage.dbt_project.rerun.settle)
  * [report\_name](#sas_lineage.dbt_project.rerun.report_name)
  * [\_Run](#sas_lineage.dbt_project.rerun._Run)
    * [\_\_init\_\_](#sas_lineage.dbt_project.rerun._Run.__init__)
    * [go](#sas_lineage.dbt_project.rerun._Run.go)
* [targets](#sas_lineage.dbt_project.targets)
  * [run\_outputs](#sas_lineage.dbt_project.targets.run_outputs)
  * [notes](#sas_lineage.dbt_project.targets.notes)
* [variables](#sas_lineage.dbt_project.variables)
  * [substitute](#sas_lineage.dbt_project.variables.substitute)
* [describe](#sas_lineage.dbt_project.describe)
  * [candidates](#sas_lineage.dbt_project.describe.candidates)
* [fold](#sas_lineage.dbt_project.fold)
  * [Import](#sas_lineage.dbt_project.fold.Import)
  * [Cte](#sas_lineage.dbt_project.fold.Cte)
  * [Model](#sas_lineage.dbt_project.fold.Model)
  * [Kind](#sas_lineage.dbt_project.fold.Kind)
  * [Fate](#sas_lineage.dbt_project.fold.Fate)
  * [Staging](#sas_lineage.dbt_project.fold.Staging)
    * [viewed](#sas_lineage.dbt_project.fold.Staging.viewed)
    * [identifier](#sas_lineage.dbt_project.fold.Staging.identifier)
  * [Plan](#sas_lineage.dbt_project.fold.Plan)
    * [settle](#sas_lineage.dbt_project.fold.Plan.settle)
    * [checkpoint](#sas_lineage.dbt_project.fold.Plan.checkpoint)
    * [rollback](#sas_lineage.dbt_project.fold.Plan.rollback)
    * [models](#sas_lineage.dbt_project.fold.Plan.models)
    * [stubs](#sas_lineage.dbt_project.fold.Plan.stubs)
    * [skipped](#sas_lineage.dbt_project.fold.Plan.skipped)
    * [unread](#sas_lineage.dbt_project.fold.Plan.unread)
    * [written](#sas_lineage.dbt_project.fold.Plan.written)
  * [fold](#sas_lineage.dbt_project.fold.fold)
* [incremental](#sas_lineage.dbt_project.incremental)
  * [Incremental](#sas_lineage.dbt_project.incremental.Incremental)
  * [build](#sas_lineage.dbt_project.incremental.build)
* [names](#sas_lineage.dbt_project.names)
  * [plain](#sas_lineage.dbt_project.names.plain)
  * [needs\_quotes](#sas_lineage.dbt_project.names.needs_quotes)
  * [Claims](#sas_lineage.dbt_project.names.Claims)
    * [\_\_init\_\_](#sas_lineage.dbt_project.names.Claims.__init__)
    * [claim](#sas_lineage.dbt_project.names.Claims.claim)
    * [mark](#sas_lineage.dbt_project.names.Claims.mark)
    * [undo](#sas_lineage.dbt_project.names.Claims.undo)
  * [jinja\_str](#sas_lineage.dbt_project.names.jinja_str)
* [writer](#sas_lineage.dbt_project.writer)
  * [write\_project](#sas_lineage.dbt_project.writer.write_project)
  * [merge\_files](#sas_lineage.dbt_project.writer.merge_files)
* [trace](#sas_lineage.trace)
  * [Hop](#sas_lineage.trace.Hop)
  * [TrailGap](#sas_lineage.trace.TrailGap)
  * [TableHop](#sas_lineage.trace.TableHop)
  * [Trail](#sas_lineage.trace.Trail)
    * [complete](#sas_lineage.trace.Trail.complete)
    * [percent](#sas_lineage.trace.Trail.percent)
  * [Tracer](#sas_lineage.trace.Tracer)
    * [\_\_init\_\_](#sas_lineage.trace.Tracer.__init__)
    * [written\_tables](#sas_lineage.trace.Tracer.written_tables)
    * [final\_tables](#sas_lineage.trace.Tracer.final_tables)
    * [last\_working\_tables](#sas_lineage.trace.Tracer.last_working_tables)
    * [trail](#sas_lineage.trace.Tracer.trail)
    * [open\_gaps](#sas_lineage.trace.Tracer.open_gaps)
    * [past](#sas_lineage.trace.Tracer.past)
* [ids](#sas_lineage.ids)
  * [table\_id](#sas_lineage.ids.table_id)
  * [column\_id](#sas_lineage.ids.column_id)
  * [job\_id](#sas_lineage.ids.job_id)
  * [flow\_id](#sas_lineage.ids.flow_id)
  * [hop\_id](#sas_lineage.ids.hop_id)
  * [lineage\_chain\_id](#sas_lineage.ids.lineage_chain_id)
  * [table\_lineage\_id](#sas_lineage.ids.table_lineage_id)
  * [quality\_rule\_id](#sas_lineage.ids.quality_rule_id)
  * [flag\_id](#sas_lineage.ids.flag_id)
  * [statement\_id](#sas_lineage.ids.statement_id)
  * [gap\_id](#sas_lineage.ids.gap_id)
* [unnamed\_tables](#sas_lineage.parser.unnamed_tables)
  * [null\_output](#sas_lineage.parser.unnamed_tables.null_output)
  * [unnamed\_table\_edits](#sas_lineage.parser.unnamed_tables.unnamed_table_edits)
* [report\_columns](#sas_lineage.parser.report_columns)
  * [CONTENTS\_OUT](#sas_lineage.parser.report_columns.CONTENTS_OUT)
  * [COMPARE\_HARMLESS](#sas_lineage.parser.report_columns.COMPARE_HARMLESS)
  * [CORR\_HARMLESS](#sas_lineage.parser.report_columns.CORR_HARMLESS)
  * [CORR\_ODS\_HARMLESS](#sas_lineage.parser.report_columns.CORR_ODS_HARMLESS)
  * [CORR\_MATRIX](#sas_lineage.parser.report_columns.CORR_MATRIX)
  * [CORR\_CROSS](#sas_lineage.parser.report_columns.CORR_CROSS)
  * [CORR\_BY\_VARIABLE](#sas_lineage.parser.report_columns.CORR_BY_VARIABLE)
  * [CORR\_PAIRS](#sas_lineage.parser.report_columns.CORR_PAIRS)
* [log\_counts](#sas_lineage.parser.log_counts)
  * [ColumnNote](#sas_lineage.parser.log_counts.ColumnNote)
    * [table](#sas_lineage.parser.log_counts.ColumnNote.table)
    * [appended](#sas_lineage.parser.log_counts.ColumnNote.appended)
  * [column\_notes](#sas_lineage.parser.log_counts.column_notes)
  * [Differs](#sas_lineage.parser.log_counts.Differs)
    * [write](#sas_lineage.parser.log_counts.Differs.write)
    * [\_\_str\_\_](#sas_lineage.parser.log_counts.Differs.__str__)
  * [check](#sas_lineage.parser.log_counts.check)
* [sql\_writes](#sas_lineage.parser.sql_writes)
  * [Assignment](#sas_lineage.parser.sql_writes.Assignment)
  * [Using](#sas_lineage.parser.sql_writes.Using)
  * [Write](#sas_lineage.parser.sql_writes.Write)
    * [kind](#sas_lineage.parser.sql_writes.Write.kind)
    * [target](#sas_lineage.parser.sql_writes.Write.target)
    * [columns](#sas_lineage.parser.sql_writes.Write.columns)
    * [unread](#sas_lineage.parser.sql_writes.Write.unread)
  * [parse\_write](#sas_lineage.parser.sql_writes.parse_write)
* [unmade\_tables](#sas_lineage.parser.unmade_tables)
  * [Why](#sas_lineage.parser.unmade_tables.Why)
  * [without\_unmade](#sas_lineage.parser.unmade_tables.without_unmade)
* [cli](#sas_lineage.parser.cli)
  * [main](#sas_lineage.parser.cli.main)
* [stub\_reader](#sas_lineage.parser.stub_reader)
  * [StubJob](#sas_lineage.parser.stub_reader.StubJob)
  * [StubReader](#sas_lineage.parser.stub_reader.StubReader)
    * [\_\_init\_\_](#sas_lineage.parser.stub_reader.StubReader.__init__)
    * [stops](#sas_lineage.parser.stub_reader.StubReader.stops)
    * [read](#sas_lineage.parser.stub_reader.StubReader.read)
    * [close\_unfollowed](#sas_lineage.parser.stub_reader.StubReader.close_unfollowed)
* [stored\_attributes](#sas_lineage.parser.stored_attributes)
  * [Unworked](#sas_lineage.parser.stored_attributes.Unworked)
  * [Stored](#sas_lineage.parser.stored_attributes.Stored)
    * [data\_type](#sas_lineage.parser.stored_attributes.Stored.data_type)
    * [over](#sas_lineage.parser.stored_attributes.Stored.over)
  * [read\_stored](#sas_lineage.parser.stored_attributes.read_stored)
  * [clears\_formats](#sas_lineage.parser.stored_attributes.clears_formats)
  * [created](#sas_lineage.parser.stored_attributes.created)
  * [quoted\_text](#sas_lineage.parser.stored_attributes.quoted_text)
* [statement\_walk](#sas_lineage.parser.statement_walk)
  * [Walked](#sas_lineage.parser.statement_walk.Walked)
    * [text](#sas_lineage.parser.statement_walk.Walked.text)
    * [comment](#sas_lineage.parser.statement_walk.Walked.comment)
    * [macro](#sas_lineage.parser.statement_walk.Walked.macro)
    * [sure](#sas_lineage.parser.statement_walk.Walked.sure)
  * [walk](#sas_lineage.parser.statement_walk.walk)
* [procedure\_tables](#sas_lineage.parser.procedure_tables)
  * [\_Table](#sas_lineage.parser.procedure_tables._Table)
    * [\_\_init\_\_](#sas_lineage.parser.procedure_tables._Table.__init__)
    * [add](#sas_lineage.parser.procedure_tables._Table.add)
    * [copy](#sas_lineage.parser.procedure_tables._Table.copy)
    * [note](#sas_lineage.parser.procedure_tables._Table.note)
    * [names](#sas_lineage.parser.procedure_tables._Table.names)
    * [variables](#sas_lineage.parser.procedure_tables._Table.variables)
    * [behind](#sas_lineage.parser.procedure_tables._Table.behind)
    * [option](#sas_lineage.parser.procedure_tables._Table.option)
    * [flag](#sas_lineage.parser.procedure_tables._Table.flag)
    * [statement](#sas_lineage.parser.procedure_tables._Table.statement)
  * [\_Models](#sas_lineage.parser.procedure_tables._Models)
    * [intercept](#sas_lineage.parser.procedure_tables._Models.intercept)
  * [\_Procedure](#sas_lineage.parser.procedure_tables._Procedure)
    * [harmless](#sas_lineage.parser.procedure_tables._Procedure.harmless)
    * [statements](#sas_lineage.parser.procedure_tables._Procedure.statements)
  * [read\_procedure](#sas_lineage.parser.procedure_tables.read_procedure)
* [descriptions](#sas_lineage.parser.descriptions)
  * [labelled](#sas_lineage.parser.descriptions.labelled)
  * [header](#sas_lineage.parser.descriptions.header)
  * [describe](#sas_lineage.parser.descriptions.describe)
  * [describe\_tables](#sas_lineage.parser.descriptions.describe_tables)
* [constraints](#sas_lineage.parser.constraints)
  * [Constraint](#sas_lineage.parser.constraints.Constraint)
    * [name](#sas_lineage.parser.constraints.Constraint.name)
    * [kind](#sas_lineage.parser.constraints.Constraint.kind)
    * [columns](#sas_lineage.parser.constraints.Constraint.columns)
  * [Declared](#sas_lineage.parser.constraints.Declared)
    * [key](#sas_lineage.parser.constraints.Declared.key)
    * [job](#sas_lineage.parser.constraints.Declared.job)
  * [may\_constrain](#sas_lineage.parser.constraints.may_constrain)
  * [without\_constraints](#sas_lineage.parser.constraints.without_constraints)
  * [only\_constrains](#sas_lineage.parser.constraints.only_constrains)
  * [ConstraintReader](#sas_lineage.parser.constraints.ConstraintReader)
    * [\_\_init\_\_](#sas_lineage.parser.constraints.ConstraintReader.__init__)
    * [read](#sas_lineage.parser.constraints.ConstraintReader.read)
    * [declared](#sas_lineage.parser.constraints.ConstraintReader.declared)
  * [apply](#sas_lineage.parser.constraints.apply)
* [flow\_inventory](#sas_lineage.parser.flow_inventory)
  * [FlowInventoryError](#sas_lineage.parser.flow_inventory.FlowInventoryError)
  * [FlowInventory](#sas_lineage.parser.flow_inventory.FlowInventory)
  * [load\_inventory](#sas_lineage.parser.flow_inventory.load_inventory)
  * [add\_flows](#sas_lineage.parser.flow_inventory.add_flows)
  * [add\_tables](#sas_lineage.parser.flow_inventory.add_tables)
  * [diff\_tables](#sas_lineage.parser.flow_inventory.diff_tables)
* [log\_resolver](#sas_lineage.parser.log_resolver)
  * [LogResolver](#sas_lineage.parser.log_resolver.LogResolver)
    * [\_\_init\_\_](#sas_lineage.parser.log_resolver.LogResolver.__init__)
    * [disagreements](#sas_lineage.parser.log_resolver.LogResolver.disagreements)
    * [load\_code\_macros](#sas_lineage.parser.log_resolver.LogResolver.load_code_macros)
    * [apply\_lets](#sas_lineage.parser.log_resolver.LogResolver.apply_lets)
    * [define\_relay](#sas_lineage.parser.log_resolver.LogResolver.define_relay)
    * [relay\_map](#sas_lineage.parser.log_resolver.LogResolver.relay_map)
    * [through\_relay](#sas_lineage.parser.log_resolver.LogResolver.through_relay)
    * [scd2\_target](#sas_lineage.parser.log_resolver.LogResolver.scd2_target)
    * [is\_scd2\_scratch](#sas_lineage.parser.log_resolver.LogResolver.is_scd2_scratch)
    * [note\_columns](#sas_lineage.parser.log_resolver.LogResolver.note_columns)
    * [note\_staged](#sas_lineage.parser.log_resolver.LogResolver.note_staged)
    * [note\_set\_by\_loader](#sas_lineage.parser.log_resolver.LogResolver.note_set_by_loader)
    * [table\_key](#sas_lineage.parser.log_resolver.LogResolver.table_key)
    * [drop\_assumed](#sas_lineage.parser.log_resolver.LogResolver.drop_assumed)
    * [full\_write](#sas_lineage.parser.log_resolver.LogResolver.full_write)
    * [columns\_of](#sas_lineage.parser.log_resolver.LogResolver.columns_of)
    * [shape\_of](#sas_lineage.parser.log_resolver.LogResolver.shape_of)
    * [columns\_listed](#sas_lineage.parser.log_resolver.LogResolver.columns_listed)
    * [columns\_after\_write](#sas_lineage.parser.log_resolver.LogResolver.columns_after_write)
    * [columns\_partly](#sas_lineage.parser.log_resolver.LogResolver.columns_partly)
    * [columns\_inferred](#sas_lineage.parser.log_resolver.LogResolver.columns_inferred)
    * [declared\_columns](#sas_lineage.parser.log_resolver.LogResolver.declared_columns)
    * [unknown\_tables](#sas_lineage.parser.log_resolver.LogResolver.unknown_tables)
    * [define\_keyed](#sas_lineage.parser.log_resolver.LogResolver.define_keyed)
    * [keyed](#sas_lineage.parser.log_resolver.LogResolver.keyed)
    * [run\_timestamps](#sas_lineage.parser.log_resolver.LogResolver.run_timestamps)
    * [log\_step\_count](#sas_lineage.parser.log_resolver.LogResolver.log_step_count)
    * [mprint\_statements](#sas_lineage.parser.log_resolver.LogResolver.mprint_statements)
    * [executed\_code](#sas_lineage.parser.log_resolver.LogResolver.executed_code)
    * [executed\_line\_numbers](#sas_lineage.parser.log_resolver.LogResolver.executed_line_numbers)
    * [executed\_macros](#sas_lineage.parser.log_resolver.LogResolver.executed_macros)
    * [wrapped\_lines](#sas_lineage.parser.log_resolver.LogResolver.wrapped_lines)
    * [row\_counts](#sas_lineage.parser.log_resolver.LogResolver.row_counts)
    * [datatype](#sas_lineage.parser.log_resolver.LogResolver.datatype)
    * [resolve](#sas_lineage.parser.log_resolver.LogResolver.resolve)
    * [enter](#sas_lineage.parser.log_resolver.LogResolver.enter)
    * [place](#sas_lineage.parser.log_resolver.LogResolver.place)
    * [in\_macro](#sas_lineage.parser.log_resolver.LogResolver.in_macro)
    * [two\_part](#sas_lineage.parser.log_resolver.LogResolver.two_part)
    * [held](#sas_lineage.parser.log_resolver.LogResolver.held)
    * [doubted](#sas_lineage.parser.log_resolver.LogResolver.doubted)
    * [rests\_on\_log](#sas_lineage.parser.log_resolver.LogResolver.rests_on_log)
    * [value\_here](#sas_lineage.parser.log_resolver.LogResolver.value_here)
    * [read\_text](#sas_lineage.parser.log_resolver.LogResolver.read_text)
    * [macro\_values](#sas_lineage.parser.log_resolver.LogResolver.macro_values)
    * [get](#sas_lineage.parser.log_resolver.LogResolver.get)
  * [unquote\_macro](#sas_lineage.parser.log_resolver.unquote_macro)
* [failed\_program](#sas_lineage.parser.failed_program)
  * [Failure](#sas_lineage.parser.failed_program.Failure)
    * [what](#sas_lineage.parser.failed_program.Failure.what)
    * [flag](#sas_lineage.parser.failed_program.Failure.flag)
  * [Failures](#sas_lineage.parser.failed_program.Failures)
    * [guard](#sas_lineage.parser.failed_program.Failures.guard)
  * [lost\_writes](#sas_lineage.parser.failed_program.lost_writes)
  * [stubbed\_writes](#sas_lineage.parser.failed_program.stubbed_writes)
* [stub\_trace](#sas_lineage.parser.stub_trace)
  * [KNOWN](#sas_lineage.parser.stub_trace.KNOWN)
  * [data\_options](#sas_lineage.parser.stub_trace.data_options)
  * [for\_one\_table](#sas_lineage.parser.stub_trace.for_one_table)
  * [list\_words](#sas_lineage.parser.stub_trace.list_words)
  * [writes\_column](#sas_lineage.parser.stub_trace.writes_column)
  * [kept\_names](#sas_lineage.parser.stub_trace.kept_names)
  * [dataset\_lists](#sas_lineage.parser.stub_trace.dataset_lists)
  * [Trace](#sas_lineage.parser.stub_trace.Trace)
    * [whole](#sas_lineage.parser.stub_trace.Trace.whole)
  * [names\_read](#sas_lineage.parser.stub_trace.names_read)
  * [never\_written](#sas_lineage.parser.stub_trace.never_written)
  * [without\_ifs](#sas_lineage.parser.stub_trace.without_ifs)
  * [\_State](#sas_lineage.parser.stub_trace._State)
    * [copy](#sas_lineage.parser.stub_trace._State.copy)
  * [trace\_data\_step](#sas_lineage.parser.stub_trace.trace_data_step)
* [ownership](#sas_lineage.parser.ownership)
  * [Ownership](#sas_lineage.parser.ownership.Ownership)
    * [\_\_init\_\_](#sas_lineage.parser.ownership.Ownership.__init__)
    * [nothing](#sas_lineage.parser.ownership.Ownership.nothing)
    * [owns](#sas_lineage.parser.ownership.Ownership.owns)
    * [region](#sas_lineage.parser.ownership.Ownership.region)
    * [for\_executed](#sas_lineage.parser.ownership.Ownership.for_executed)
    * [owns\_executed](#sas_lineage.parser.ownership.Ownership.owns_executed)
    * [user\_text](#sas_lineage.parser.ownership.Ownership.user_text)
* [user\_lineage](#sas_lineage.parser.user_lineage)
  * [Found](#sas_lineage.parser.user_lineage.Found)
  * [MAY\_ALSO](#sas_lineage.parser.user_lineage.MAY_ALSO)
  * [Col](#sas_lineage.parser.user_lineage.Col)
    * [\_\_post\_init\_\_](#sas_lineage.parser.user_lineage.Col.__post_init__)
  * [Lists](#sas_lineage.parser.user_lineage.Lists)
    * [before](#sas_lineage.parser.user_lineage.Lists.before)
  * [Base](#sas_lineage.parser.user_lineage.Base)
    * [\_\_init\_\_](#sas_lineage.parser.user_lineage.Base.__init__)
    * [tables](#sas_lineage.parser.user_lineage.Base.tables)
    * [names](#sas_lineage.parser.user_lineage.Base.names)
    * [has](#sas_lineage.parser.user_lineage.Base.has)
    * [named](#sas_lineage.parser.user_lineage.Base.named)
    * [earlier](#sas_lineage.parser.user_lineage.Base.earlier)
    * [was\_read](#sas_lineage.parser.user_lineage.Base.was_read)
    * [left\_out](#sas_lineage.parser.user_lineage.Base.left_out)
    * [lookup](#sas_lineage.parser.user_lineage.Base.lookup)
  * [Open](#sas_lineage.parser.user_lineage.Open)
    * [\_\_init\_\_](#sas_lineage.parser.user_lineage.Open.__init__)
    * [label](#sas_lineage.parser.user_lineage.Open.label)
    * [partly](#sas_lineage.parser.user_lineage.Open.partly)
    * [tables](#sas_lineage.parser.user_lineage.Open.tables)
    * [names](#sas_lineage.parser.user_lineage.Open.names)
    * [has](#sas_lineage.parser.user_lineage.Open.has)
    * [left\_out](#sas_lineage.parser.user_lineage.Open.left_out)
    * [was\_read](#sas_lineage.parser.user_lineage.Open.was_read)
    * [lookup](#sas_lineage.parser.user_lineage.Open.lookup)
  * [Frame](#sas_lineage.parser.user_lineage.Frame)
    * [label](#sas_lineage.parser.user_lineage.Frame.label)
    * [cols\_named](#sas_lineage.parser.user_lineage.Frame.cols_named)
    * [tables](#sas_lineage.parser.user_lineage.Frame.tables)
    * [partly](#sas_lineage.parser.user_lineage.Frame.partly)
    * [names](#sas_lineage.parser.user_lineage.Frame.names)
    * [has](#sas_lineage.parser.user_lineage.Frame.has)
    * [left\_out](#sas_lineage.parser.user_lineage.Frame.left_out)
    * [was\_read](#sas_lineage.parser.user_lineage.Frame.was_read)
    * [lookup](#sas_lineage.parser.user_lineage.Frame.lookup)
  * [Walker](#sas_lineage.parser.user_lineage.Walker)
    * [\_\_init\_\_](#sas_lineage.parser.user_lineage.Walker.__init__)
    * [known](#sas_lineage.parser.user_lineage.Walker.known)
    * [widening](#sas_lineage.parser.user_lineage.Walker.widening)
    * [note\_stub](#sas_lineage.parser.user_lineage.Walker.note_stub)
    * [overlay](#sas_lineage.parser.user_lineage.Walker.overlay)
    * [wrote](#sas_lineage.parser.user_lineage.Walker.wrote)
    * [left\_out](#sas_lineage.parser.user_lineage.Walker.left_out)
    * [read](#sas_lineage.parser.user_lineage.Walker.read)
    * [note\_tested](#sas_lineage.parser.user_lineage.Walker.note_tested)
    * [was\_read](#sas_lineage.parser.user_lineage.Walker.was_read)
    * [names\_in](#sas_lineage.parser.user_lineage.Walker.names_in)
    * [columns](#sas_lineage.parser.user_lineage.Walker.columns)
    * [query](#sas_lineage.parser.user_lineage.Walker.query)
  * [copies\_all](#sas_lineage.parser.user_lineage.copies_all)
* [score\_names](#sas_lineage.parser.score_names)
  * [Scores](#sas_lineage.parser.score_names.Scores)
  * [score\_columns](#sas_lineage.parser.score_names.score_columns)
* [sql\_passthrough](#sas_lineage.parser.sql_passthrough)
  * [location](#sas_lineage.parser.sql_passthrough.location)
  * [Passed](#sas_lineage.parser.sql_passthrough.Passed)
  * [split](#sas_lineage.parser.sql_passthrough.split)
* [column\_types](#sas_lineage.parser.column_types)
  * [Source](#sas_lineage.parser.column_types.Source)
    * [PROC\_CONTENTS](#sas_lineage.parser.column_types.Source.PROC_CONTENTS)
    * [DI\_MACRO](#sas_lineage.parser.column_types.Source.DI_MACRO)
    * [CODE\_STATEMENT](#sas_lineage.parser.column_types.Source.CODE_STATEMENT)
    * [DI\_DESCRIBES](#sas_lineage.parser.column_types.Source.DI_DESCRIBES)
    * [COLUMNS\_EXPORT](#sas_lineage.parser.column_types.Source.COLUMNS_EXPORT)
    * [LOG\_BY\_NAME](#sas_lineage.parser.column_types.Source.LOG_BY_NAME)
    * [COPY](#sas_lineage.parser.column_types.Source.COPY)
    * [evidence](#sas_lineage.parser.column_types.Source.evidence)
  * [saw](#sas_lineage.parser.column_types.saw)
  * [keep](#sas_lineage.parser.column_types.keep)
  * [Stated](#sas_lineage.parser.column_types.Stated)
    * [jobs](#sas_lineage.parser.column_types.Stated.jobs)
    * [value](#sas_lineage.parser.column_types.Stated.value)
  * [stated](#sas_lineage.parser.column_types.stated)
  * [settled](#sas_lineage.parser.column_types.settled)
  * [settle](#sas_lineage.parser.column_types.settle)
* [user\_attributes](#sas_lineage.parser.user_attributes)
  * [Modified](#sas_lineage.parser.user_attributes.Modified)
    * [first\_line](#sas_lineage.parser.user_attributes.Modified.first_line)
  * [modified](#sas_lineage.parser.user_attributes.modified)
  * [step\_facts](#sas_lineage.parser.user_attributes.step_facts)
  * [stated](#sas_lineage.parser.user_attributes.stated)
  * [reshown](#sas_lineage.parser.user_attributes.reshown)
* [unsettled\_names](#sas_lineage.parser.unsettled_names)
  * [UnsettledWrite](#sas_lineage.parser.unsettled_names.UnsettledWrite)
    * [name](#sas_lineage.parser.unsettled_names.UnsettledWrite.name)
    * [counts](#sas_lineage.parser.unsettled_names.UnsettledWrite.counts)
    * [rests\_on](#sas_lineage.parser.unsettled_names.UnsettledWrite.rests_on)
    * [may\_be](#sas_lineage.parser.unsettled_names.UnsettledWrite.may_be)
    * [report](#sas_lineage.parser.unsettled_names.UnsettledWrite.report)
  * [unread\_writes](#sas_lineage.parser.unsettled_names.unread_writes)
  * [unsettled\_writes](#sas_lineage.parser.unsettled_names.unsettled_writes)
  * [fingerprint](#sas_lineage.parser.unsettled_names.fingerprint)
  * [settled\_names](#sas_lineage.parser.unsettled_names.settled_names)
* [given\_answers](#sas_lineage.parser.given_answers)
  * [Given](#sas_lineage.parser.given_answers.Given)
  * [Reading](#sas_lineage.parser.given_answers.Reading)
  * [given\_before](#sas_lineage.parser.given_answers.given_before)
  * [give](#sas_lineage.parser.given_answers.give)
  * [columns\_for](#sas_lineage.parser.given_answers.columns_for)
  * [said](#sas_lineage.parser.given_answers.said)
  * [\_Fitting](#sas_lineage.parser.given_answers._Fitting)
    * [\_\_init\_\_](#sas_lineage.parser.given_answers._Fitting.__init__)
    * [pin](#sas_lineage.parser.given_answers._Fitting.pin)
    * [fits](#sas_lineage.parser.given_answers._Fitting.fits)
  * [\_Order](#sas_lineage.parser.given_answers._Order)
    * [\_\_init\_\_](#sas_lineage.parser.given_answers._Order.__init__)
    * [many](#sas_lineage.parser.given_answers._Order.many)
  * [value\_told](#sas_lineage.parser.given_answers.value_told)
  * [mark\_supplied](#sas_lineage.parser.given_answers.mark_supplied)
  * [mark\_given](#sas_lineage.parser.given_answers.mark_given)
* [unread\_feeds](#sas_lineage.parser.unread_feeds)
  * [may\_feed](#sas_lineage.parser.unread_feeds.may_feed)
* [known\_shape](#sas_lineage.parser.known_shape)
  * [ShapeSource](#sas_lineage.parser.known_shape.ShapeSource)
  * [Shape](#sas_lineage.parser.known_shape.Shape)
    * [certain](#sas_lineage.parser.known_shape.Shape.certain)
  * [ShapeReport](#sas_lineage.parser.known_shape.ShapeReport)
  * [KnownShapes](#sas_lineage.parser.known_shape.KnownShapes)
    * [\_\_init\_\_](#sas_lineage.parser.known_shape.KnownShapes.__init__)
    * [read](#sas_lineage.parser.known_shape.KnownShapes.read)
    * [widening](#sas_lineage.parser.known_shape.KnownShapes.widening)
    * [export\_lacks](#sas_lineage.parser.known_shape.KnownShapes.export_lacks)
    * [listed](#sas_lineage.parser.known_shape.KnownShapes.listed)
    * [read\_unlisted](#sas_lineage.parser.known_shape.KnownShapes.read_unlisted)
    * [lacked](#sas_lineage.parser.known_shape.KnownShapes.lacked)
    * [exported](#sas_lineage.parser.known_shape.KnownShapes.exported)
    * [wrote](#sas_lineage.parser.known_shape.KnownShapes.wrote)
    * [set\_by\_loader](#sas_lineage.parser.known_shape.KnownShapes.set_by_loader)
    * [full\_write](#sas_lineage.parser.known_shape.KnownShapes.full_write)
    * [report](#sas_lineage.parser.known_shape.KnownShapes.report)
* [work\_alias](#sas_lineage.parser.work_alias)
  * [work\_librefs](#sas_lineage.parser.work_alias.work_librefs)
  * [\_Text](#sas_lineage.parser.work_alias._Text)
    * [\_\_init\_\_](#sas_lineage.parser.work_alias._Text.__init__)
    * [starts\_statement](#sas_lineage.parser.work_alias._Text.starts_statement)
    * [runs](#sas_lineage.parser.work_alias._Text.runs)
* [pdv\_step](#sas_lineage.parser.pdv_step)
  * [Followed](#sas_lineage.parser.pdv_step.Followed)
  * [Follower](#sas_lineage.parser.pdv_step.Follower)
    * [\_\_init\_\_](#sas_lineage.parser.pdv_step.Follower.__init__)
    * [answer](#sas_lineage.parser.pdv_step.Follower.answer)
    * [apply](#sas_lineage.parser.pdv_step.Follower.apply)
    * [columns](#sas_lineage.parser.pdv_step.Follower.columns)
* [builder](#sas_lineage.parser.builder)
  * [ProvenanceBuilder](#sas_lineage.parser.builder.ProvenanceBuilder)
    * [\_\_init\_\_](#sas_lineage.parser.builder.ProvenanceBuilder.__init__)
    * [with\_default\_extractors](#sas_lineage.parser.builder.ProvenanceBuilder.with_default_extractors)
    * [register](#sas_lineage.parser.builder.ProvenanceBuilder.register)
    * [step\_edges](#sas_lineage.parser.builder.ProvenanceBuilder.step_edges)
    * [assembly](#sas_lineage.parser.builder.ProvenanceBuilder.assembly)
    * [run\_code](#sas_lineage.parser.builder.ProvenanceBuilder.run_code)
    * [build](#sas_lineage.parser.builder.ProvenanceBuilder.build)
* [sql\_tokeniser](#sas_lineage.parser.sql_tokeniser)
  * [Token](#sas_lineage.parser.sql_tokeniser.Token)
    * [kind](#sas_lineage.parser.sql_tokeniser.Token.kind)
    * [value](#sas_lineage.parser.sql_tokeniser.Token.value)
  * [blank\_comments](#sas_lineage.parser.sql_tokeniser.blank_comments)
  * [scan\_tokens](#sas_lineage.parser.sql_tokeniser.scan_tokens)
  * [statement\_end](#sas_lineage.parser.sql_tokeniser.statement_end)
  * [split\_top\_level](#sas_lineage.parser.sql_tokeniser.split_top_level)
  * [statement\_spans](#sas_lineage.parser.sql_tokeniser.statement_spans)
  * [closing\_paren](#sas_lineage.parser.sql_tokeniser.closing_paren)
  * [qualified\_column\_refs](#sas_lineage.parser.sql_tokeniser.qualified_column_refs)
  * [subquery\_spans](#sas_lineage.parser.sql_tokeniser.subquery_spans)
  * [inline\_views](#sas_lineage.parser.sql_tokeniser.inline_views)
  * [split\_set\_operations](#sas_lineage.parser.sql_tokeniser.split_set_operations)
  * [extract\_sql\_tables](#sas_lineage.parser.sql_tokeniser.extract_sql_tables)
  * [extract\_scoped\_tables](#sas_lineage.parser.sql_tokeniser.extract_scoped_tables)
* [report\_tables](#sas_lineage.parser.report_tables)
  * [read\_reports](#sas_lineage.parser.report_tables.read_reports)
  * [hops](#sas_lineage.parser.report_tables.hops)
  * [\_Analysis](#sas_lineage.parser.report_tables._Analysis)
    * [groups](#sas_lineage.parser.report_tables._Analysis.groups)
    * [reads](#sas_lineage.parser.report_tables._Analysis.reads)
  * [\_Tables](#sas_lineage.parser.report_tables._Tables)
    * [request](#sas_lineage.parser.report_tables._Tables.request)
    * [options](#sas_lineage.parser.report_tables._Tables.options)
  * [\_Variables](#sas_lineage.parser.report_tables._Variables)
    * [analysed](#sas_lineage.parser.report_tables._Variables.analysed)
    * [rows](#sas_lineage.parser.report_tables._Variables.rows)
    * [every](#sas_lineage.parser.report_tables._Variables.every)
    * [behind](#sas_lineage.parser.report_tables._Variables.behind)
    * [reads](#sas_lineage.parser.report_tables._Variables.reads)
* [blocks](#sas_lineage.parser.blocks)
  * [Block](#sas_lineage.parser.blocks.Block)
* [log\_listing](#sas_lineage.parser.log_listing)
  * [Listings](#sas_lineage.parser.log_listing.Listings)
    * [type\_by\_name](#sas_lineage.parser.log_listing.Listings.type_by_name)
  * [Echo](#sas_lineage.parser.log_listing.Echo)
    * [shown](#sas_lineage.parser.log_listing.Echo.shown)
    * [code](#sas_lineage.parser.log_listing.Echo.code)
    * [numbers](#sas_lineage.parser.log_listing.Echo.numbers)
    * [unrun](#sas_lineage.parser.log_listing.Echo.unrun)
  * [echoed\_source](#sas_lineage.parser.log_listing.echoed_source)
  * [read\_listings](#sas_lineage.parser.log_listing.read_listings)
* [doubted\_statements](#sas_lineage.parser.doubted_statements)
  * [\_Blocks](#sas_lineage.parser.doubted_statements._Blocks)
    * [\_\_init\_\_](#sas_lineage.parser.doubted_statements._Blocks.__init__)
    * [read](#sas_lineage.parser.doubted_statements._Blocks.read)
  * [Doubts](#sas_lineage.parser.doubted_statements.Doubts)
    * [everywhere](#sas_lineage.parser.doubted_statements.Doubts.everywhere)
    * [columns](#sas_lineage.parser.doubted_statements.Doubts.columns)
  * [doubts\_of](#sas_lineage.parser.doubted_statements.doubts_of)
* [columns\_export](#sas_lineage.parser.columns_export)
  * [ColumnsExportError](#sas_lineage.parser.columns_export.ColumnsExportError)
  * [ExportedColumn](#sas_lineage.parser.columns_export.ExportedColumn)
  * [Export](#sas_lineage.parser.columns_export.Export)
  * [load](#sas_lineage.parser.columns_export.load)
* [data\_step](#sas_lineage.parser.extractors.data_step)
  * [DataStepExtractor](#sas_lineage.parser.extractors.data_step.DataStepExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.data_step.DataStepExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.data_step.DataStepExtractor.extract)
  * [\_Origin](#sas_lineage.parser.extractors.data_step._Origin)
    * [\_\_init\_\_](#sas_lineage.parser.extractors.data_step._Origin.__init__)
    * [whole\_master](#sas_lineage.parser.extractors.data_step._Origin.whole_master)
    * [writes](#sas_lineage.parser.extractors.data_step._Origin.writes)
    * [only](#sas_lineage.parser.extractors.data_step._Origin.only)
    * [of](#sas_lineage.parser.extractors.data_step._Origin.of)
    * [has\_unlisted\_but](#sas_lineage.parser.extractors.data_step._Origin.has_unlisted_but)
    * [looked\_up](#sas_lineage.parser.extractors.data_step._Origin.looked_up)
    * [holds](#sas_lineage.parser.extractors.data_step._Origin.holds)
    * [lists\_every\_input](#sas_lineage.parser.extractors.data_step._Origin.lists_every_input)
    * [gives](#sas_lineage.parser.extractors.data_step._Origin.gives)
    * [passthrough](#sas_lineage.parser.extractors.data_step._Origin.passthrough)
  * [\_Output](#sas_lineage.parser.extractors.data_step._Output)
    * [name](#sas_lineage.parser.extractors.data_step._Output.name)
    * [listed](#sas_lineage.parser.extractors.data_step._Output.listed)
  * [ds\_options](#sas_lineage.parser.extractors.data_step.ds_options)
  * [modify\_keys](#sas_lineage.parser.extractors.data_step.modify_keys)
  * [modify\_adds\_rows](#sas_lineage.parser.extractors.data_step.modify_adds_rows)
  * [modify\_takes\_unnamed](#sas_lineage.parser.extractors.data_step.modify_takes_unnamed)
  * [modify\_renames](#sas_lineage.parser.extractors.data_step.modify_renames)
  * [modify\_master](#sas_lineage.parser.extractors.data_step.modify_master)
  * [hash\_outputs](#sas_lineage.parser.extractors.data_step.hash_outputs)
  * [hash\_lookups](#sas_lineage.parser.extractors.data_step.hash_lookups)
  * [never\_read](#sas_lineage.parser.extractors.data_step.never_read)
* [data\_step\_arrays](#sas_lineage.parser.extractors.data_step_arrays)
  * [declared](#sas_lineage.parser.extractors.data_step_arrays.declared)
  * [settle](#sas_lineage.parser.extractors.data_step_arrays.settle)
  * [\_Settler](#sas_lineage.parser.extractors.data_step_arrays._Settler)
    * [\_\_init\_\_](#sas_lineage.parser.extractors.data_step_arrays._Settler.__init__)
    * [statements](#sas_lineage.parser.extractors.data_step_arrays._Settler.statements)
    * [statement](#sas_lineage.parser.extractors.data_step_arrays._Settler.statement)
  * [unsettled](#sas_lineage.parser.extractors.data_step_arrays.unsettled)
* [proc\_sort](#sas_lineage.parser.extractors.proc_sort)
  * [ProcSortExtractor](#sas_lineage.parser.extractors.proc_sort.ProcSortExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.proc_sort.ProcSortExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.proc_sort.ProcSortExtractor.extract)
* [macro\_call](#sas_lineage.parser.extractors.macro_call)
  * [MacroCallExtractor](#sas_lineage.parser.extractors.macro_call.MacroCallExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.macro_call.MacroCallExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.macro_call.MacroCallExtractor.extract)
* [rsubmit](#sas_lineage.parser.extractors.rsubmit)
  * [RsubmitExtractor](#sas_lineage.parser.extractors.rsubmit.RsubmitExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.rsubmit.RsubmitExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.rsubmit.RsubmitExtractor.extract)
  * [step\_type\_at](#sas_lineage.parser.extractors.rsubmit.step_type_at)
* [scd2](#sas_lineage.parser.extractors.scd2)
  * [Scd2Extractor](#sas_lineage.parser.extractors.scd2.Scd2Extractor)
    * [can\_extract](#sas_lineage.parser.extractors.scd2.Scd2Extractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.scd2.Scd2Extractor.extract)
* [file\_reader](#sas_lineage.parser.extractors.file_reader)
  * [input\_names](#sas_lineage.parser.extractors.file_reader.input_names)
  * [variables](#sas_lineage.parser.extractors.file_reader.variables)
  * [calculating\_read](#sas_lineage.parser.extractors.file_reader.calculating_read)
  * [FileReaderExtractor](#sas_lineage.parser.extractors.file_reader.FileReaderExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.file_reader.FileReaderExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.file_reader.FileReaderExtractor.extract)
* [proc\_reshape](#sas_lineage.parser.extractors.proc_reshape)
  * [trace\_reshape](#sas_lineage.parser.extractors.proc_reshape.trace_reshape)
  * [Options](#sas_lineage.parser.extractors.proc_reshape.Options)
    * [\_\_init\_\_](#sas_lineage.parser.extractors.proc_reshape.Options.__init__)
    * [read](#sas_lineage.parser.extractors.proc_reshape.Options.read)
    * [written](#sas_lineage.parser.extractors.proc_reshape.Options.written)
  * [options\_after](#sas_lineage.parser.extractors.proc_reshape.options_after)
  * [names\_of](#sas_lineage.parser.extractors.proc_reshape.names_of)
  * [statistic\_reads](#sas_lineage.parser.extractors.proc_reshape.statistic_reads)
* [data\_step\_body](#sas_lineage.parser.extractors.data_step_body)
  * [Origin](#sas_lineage.parser.extractors.data_step_body.Origin)
    * [holds](#sas_lineage.parser.extractors.data_step_body.Origin.holds)
    * [lists\_every\_input](#sas_lineage.parser.extractors.data_step_body.Origin.lists_every_input)
  * [\_Read](#sas_lineage.parser.extractors.data_step_body._Read)
    * [reached\_by](#sas_lineage.parser.extractors.data_step_body._Read.reached_by)
    * [comes\_round\_to](#sas_lineage.parser.extractors.data_step_body._Read.comes_round_to)
  * [Assignment](#sas_lineage.parser.extractors.data_step_body.Assignment)
  * [StepBody](#sas_lineage.parser.extractors.data_step_body.StepBody)
    * [\_\_init\_\_](#sas_lineage.parser.extractors.data_step_body.StepBody.__init__)
    * [created](#sas_lineage.parser.extractors.data_step_body.StepBody.created)
    * [by](#sas_lineage.parser.extractors.data_step_body.StepBody.by)
    * [retains](#sas_lineage.parser.extractors.data_step_body.StepBody.retains)
    * [carries](#sas_lineage.parser.extractors.data_step_body.StepBody.carries)
    * [may\_keep](#sas_lineage.parser.extractors.data_step_body.StepBody.may_keep)
    * [output\_before\_set](#sas_lineage.parser.extractors.data_step_body.StepBody.output_before_set)
    * [is\_row\_count](#sas_lineage.parser.extractors.data_step_body.StepBody.is_row_count)
    * [sources](#sas_lineage.parser.extractors.data_step_body.StepBody.sources)
    * [overwritten](#sas_lineage.parser.extractors.data_step_body.StepBody.overwritten)
* [proc\_generic](#sas_lineage.parser.extractors.proc_generic)
  * [GenericProcExtractor](#sas_lineage.parser.extractors.proc_generic.GenericProcExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.proc_generic.GenericProcExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.proc_generic.GenericProcExtractor.extract)
* [skg](#sas_lineage.parser.extractors.skg)
  * [keyed\_pass](#sas_lineage.parser.extractors.skg.keyed_pass)
  * [SurrogateKeyExtractor](#sas_lineage.parser.extractors.skg.SurrogateKeyExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.skg.SurrogateKeyExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.skg.SurrogateKeyExtractor.extract)
* [proc\_sql](#sas_lineage.parser.extractors.proc_sql)
  * [\_Optioned](#sas_lineage.parser.extractors.proc_sql._Optioned)
    * [\_\_new\_\_](#sas_lineage.parser.extractors.proc_sql._Optioned.__new__)
  * [\_Read](#sas_lineage.parser.extractors.proc_sql._Read)
    * [\_\_init\_\_](#sas_lineage.parser.extractors.proc_sql._Read.__init__)
    * [extend](#sas_lineage.parser.extractors.proc_sql._Read.extend)
  * [View](#sas_lineage.parser.extractors.proc_sql.View)
  * [Views](#sas_lineage.parser.extractors.proc_sql.Views)
    * [\_\_init\_\_](#sas_lineage.parser.extractors.proc_sql.Views.__init__)
  * [ProcSqlExtractor](#sas_lineage.parser.extractors.proc_sql.ProcSqlExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.proc_sql.ProcSqlExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.proc_sql.ProcSqlExtractor.extract)
* [libname](#sas_lineage.parser.extractors.libname)
  * [LibnameExtractor](#sas_lineage.parser.extractors.libname.LibnameExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.libname.LibnameExtractor.can_extract)
    * [libraries](#sas_lineage.parser.extractors.libname.LibnameExtractor.libraries)
  * [infer\_layer](#sas_lineage.parser.extractors.libname.infer_layer)
* [data\_step\_statements](#sas_lineage.parser.extractors.data_step_statements)
  * [Kind](#sas_lineage.parser.extractors.data_step_statements.Kind)
  * [Statement](#sas_lineage.parser.extractors.data_step_statements.Statement)
  * [split](#sas_lineage.parser.extractors.data_step_statements.split)
* [proc\_append](#sas_lineage.parser.extractors.proc_append)
  * [ProcAppendExtractor](#sas_lineage.parser.extractors.proc_append.ProcAppendExtractor)
    * [can\_extract](#sas_lineage.parser.extractors.proc_append.ProcAppendExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractors.proc_append.ProcAppendExtractor.extract)
* [sql\_options](#sas_lineage.parser.extractors.sql_options)
  * [Options](#sas_lineage.parser.extractors.sql_options.Options)
  * [unquoted](#sas_lineage.parser.extractors.sql_options.unquoted)
  * [lift](#sas_lineage.parser.extractors.sql_options.lift)
  * [read\_as](#sas_lineage.parser.extractors.sql_options.read_as)
  * [called](#sas_lineage.parser.extractors.sql_options.called)
* [var\_lists](#sas_lineage.parser.extractors.var_lists)
  * [expand\_ranges](#sas_lineage.parser.extractors.var_lists.expand_ranges)
  * [written\_out](#sas_lineage.parser.extractors.var_lists.written_out)
  * [has\_prefix](#sas_lineage.parser.extractors.var_lists.has_prefix)
  * [covers](#sas_lineage.parser.extractors.var_lists.covers)
  * [Covered](#sas_lineage.parser.extractors.var_lists.Covered)
    * [\_\_init\_\_](#sas_lineage.parser.extractors.var_lists.Covered.__init__)
    * [\_\_contains\_\_](#sas_lineage.parser.extractors.var_lists.Covered.__contains__)
  * [listed](#sas_lineage.parser.extractors.var_lists.listed)
* [\_factory](#sas_lineage.parser.extractors._factory)
  * [names\_from\_calls](#sas_lineage.parser.extractors._factory.names_from_calls)
  * [flag\_macro](#sas_lineage.parser.extractors._factory.flag_macro)
  * [new\_column](#sas_lineage.parser.extractors._factory.new_column)
  * [whole\_block](#sas_lineage.parser.extractors._factory.whole_block)
  * [forget\_columns](#sas_lineage.parser.extractors._factory.forget_columns)
* [grain](#sas_lineage.parser.grain)
  * [Grain](#sas_lineage.parser.grain.Grain)
    * [columns](#sas_lineage.parser.grain.Grain.columns)
  * [Doubt](#sas_lineage.parser.grain.Doubt)
    * [reason](#sas_lineage.parser.grain.Doubt.reason)
  * [\_Table](#sas_lineage.parser.grain._Table)
    * [ident](#sas_lineage.parser.grain._Table.ident)
    * [unread](#sas_lineage.parser.grain._Table.unread)
    * [shape](#sas_lineage.parser.grain._Table.shape)
  * [\_Job](#sas_lineage.parser.grain._Job)
    * [\_\_init\_\_](#sas_lineage.parser.grain._Job.__init__)
    * [source](#sas_lineage.parser.grain._Job.source)
    * [write](#sas_lineage.parser.grain._Job.write)
    * [taint](#sas_lineage.parser.grain._Job.taint)
    * [unsurely](#sas_lineage.parser.grain._Job.unsurely)
    * [macro\_writes](#sas_lineage.parser.grain._Job.macro_writes)
    * [call](#sas_lineage.parser.grain._Job.call)
    * [data](#sas_lineage.parser.grain._Job.data)
    * [of\_or\_null](#sas_lineage.parser.grain._Job.of_or_null)
    * [sort](#sas_lineage.parser.grain._Job.sort)
    * [append](#sas_lineage.parser.grain._Job.append)
    * [datasets](#sas_lineage.parser.grain._Job.datasets)
    * [other](#sas_lineage.parser.grain._Job.other)
    * [sql](#sas_lineage.parser.grain._Job.sql)
  * [read\_job](#sas_lineage.parser.grain.read_job)
  * [settle](#sas_lineage.parser.grain.settle)
  * [grain\_tables](#sas_lineage.parser.grain.grain_tables)
* [compile](#sas_lineage.parser.pdv.compile)
  * [Options](#sas_lineage.parser.pdv.compile.Options)
    * [rename](#sas_lineage.parser.pdv.compile.Options.rename)
  * [InOrder](#sas_lineage.parser.pdv.compile.InOrder)
  * [Read](#sas_lineage.parser.pdv.compile.Read)
  * [Out](#sas_lineage.parser.pdv.compile.Out)
  * [Node](#sas_lineage.parser.pdv.compile.Node)
  * [Assign](#sas_lineage.parser.pdv.compile.Assign)
    * [adds](#sas_lineage.parser.pdv.compile.Assign.adds)
  * [If](#sas_lineage.parser.pdv.compile.If)
  * [Subset](#sas_lineage.parser.pdv.compile.Subset)
  * [Jump](#sas_lineage.parser.pdv.compile.Jump)
  * [Goto](#sas_lineage.parser.pdv.compile.Goto)
  * [Label](#sas_lineage.parser.pdv.compile.Label)
  * [Loop](#sas_lineage.parser.pdv.compile.Loop)
    * [check](#sas_lineage.parser.pdv.compile.Loop.check)
  * [Table](#sas_lineage.parser.pdv.compile.Table)
  * [Output](#sas_lineage.parser.pdv.compile.Output)
  * [Input](#sas_lineage.parser.pdv.compile.Input)
  * [Infile](#sas_lineage.parser.pdv.compile.Infile)
    * [source](#sas_lineage.parser.pdv.compile.Infile.source)
  * [Call](#sas_lineage.parser.pdv.compile.Call)
  * [Step](#sas_lineage.parser.pdv.compile.Step)
    * [names](#sas_lineage.parser.pdv.compile.Step.names)
    * [hidden](#sas_lineage.parser.pdv.compile.Step.hidden)
    * [open\_prefixes](#sas_lineage.parser.pdv.compile.Step.open_prefixes)
    * [doubted](#sas_lineage.parser.pdv.compile.Step.doubted)
    * [unread](#sas_lineage.parser.pdv.compile.Step.unread)
    * [wide](#sas_lineage.parser.pdv.compile.Step.wide)
    * [found](#sas_lineage.parser.pdv.compile.Step.found)
    * [held](#sas_lineage.parser.pdv.compile.Step.held)
    * [loose](#sas_lineage.parser.pdv.compile.Step.loose)
    * [explicit](#sas_lineage.parser.pdv.compile.Step.explicit)
    * [partial](#sas_lineage.parser.pdv.compile.Step.partial)
    * [feeds\_rows](#sas_lineage.parser.pdv.compile.Step.feeds_rows)
    * [mention](#sas_lineage.parser.pdv.compile.Step.mention)
  * [compile\_step](#sas_lineage.parser.pdv.compile.compile_step)
  * [\_Reader](#sas_lineage.parser.pdv.compile._Reader)
    * [\_\_init\_\_](#sas_lineage.parser.pdv.compile._Reader.__init__)
    * [next](#sas_lineage.parser.pdv.compile._Reader.next)
    * [peek](#sas_lineage.parser.pdv.compile._Reader.peek)
    * [header](#sas_lineage.parser.pdv.compile._Reader.header)
    * [block](#sas_lineage.parser.pdv.compile._Reader.block)
    * [statement](#sas_lineage.parser.pdv.compile._Reader.statement)
    * [settle](#sas_lineage.parser.pdv.compile._Reader.settle)
* [values](#sas_lineage.parser.pdv.values)
  * [Value](#sas_lineage.parser.pdv.values.Value)
    * [sources](#sas_lineage.parser.pdv.values.Value.sources)
    * [copy](#sas_lineage.parser.pdv.values.Value.copy)
  * [join](#sas_lineage.parser.pdv.values.join)
  * [union](#sas_lineage.parser.pdv.values.union)
  * [join\_states](#sas_lineage.parser.pdv.values.join_states)
  * [read\_of](#sas_lineage.parser.pdv.values.read_of)
  * [by](#sas_lineage.parser.pdv.values.by)
* [pdv](#sas_lineage.parser.pdv)
  * [Source](#sas_lineage.parser.pdv.Source)
  * [Column](#sas_lineage.parser.pdv.Column)
  * [Table](#sas_lineage.parser.pdv.Table)
  * [Unknown](#sas_lineage.parser.pdv.Unknown)
  * [follow](#sas_lineage.parser.pdv.follow)
* [hashes](#sas_lineage.parser.pdv.hashes)
  * [Method](#sas_lineage.parser.pdv.hashes.Method)
    * [data](#sas_lineage.parser.pdv.hashes.Method.data)
  * [Hash](#sas_lineage.parser.pdv.hashes.Hash)
    * [pairs](#sas_lineage.parser.pdv.hashes.Hash.pairs)
  * [HashReader](#sas_lineage.parser.pdv.hashes.HashReader)
  * [HashRun](#sas_lineage.parser.pdv.hashes.HashRun)
    * [do\_method](#sas_lineage.parser.pdv.hashes.HashRun.do_method)
    * [hold](#sas_lineage.parser.pdv.hashes.HashRun.hold)
    * [hash\_output](#sas_lineage.parser.pdv.hashes.HashRun.hash_output)
* [run](#sas_lineage.parser.pdv.run)
  * [summed](#sas_lineage.parser.pdv.run.summed)
  * [Turns](#sas_lineage.parser.pdv.run.Turns)
    * [\_\_init\_\_](#sas_lineage.parser.pdv.run.Turns.__init__)
  * [Run](#sas_lineage.parser.pdv.run.Run)
    * [\_\_init\_\_](#sas_lineage.parser.pdv.run.Run.__init__)
    * [step\_loop](#sas_lineage.parser.pdv.run.Run.step_loop)
    * [emit](#sas_lineage.parser.pdv.run.Run.emit)
    * [block](#sas_lineage.parser.pdv.run.Run.block)
    * [spend](#sas_lineage.parser.pdv.run.Run.spend)
    * [members](#sas_lineage.parser.pdv.run.Run.members)
    * [under](#sas_lineage.parser.pdv.run.Run.under)
    * [write](#sas_lineage.parser.pdv.run.Run.write)
    * [chosen](#sas_lineage.parser.pdv.run.Run.chosen)
    * [value](#sas_lineage.parser.pdv.run.Run.value)
    * [named](#sas_lineage.parser.pdv.run.Run.named)
    * [got](#sas_lineage.parser.pdv.run.Run.got)
    * [of\_the\_rows](#sas_lineage.parser.pdv.run.Run.of_the_rows)
    * [call](#sas_lineage.parser.pdv.run.Run.call)
    * [element](#sas_lineage.parser.pdv.run.Run.element)
    * [outside](#sas_lineage.parser.pdv.run.Run.outside)
    * [const](#sas_lineage.parser.pdv.run.Run.const)
    * [condition](#sas_lineage.parser.pdv.run.Run.condition)
    * [do\_assign](#sas_lineage.parser.pdv.run.Run.do_assign)
    * [do\_if](#sas_lineage.parser.pdv.run.Run.do_if)
    * [drops](#sas_lineage.parser.pdv.run.Run.drops)
    * [only\_writes](#sas_lineage.parser.pdv.run.Run.only_writes)
    * [sets\_before\_use](#sas_lineage.parser.pdv.run.Run.sets_before_use)
    * [do\_subset](#sas_lineage.parser.pdv.run.Run.do_subset)
    * [do\_jump](#sas_lineage.parser.pdv.run.Run.do_jump)
    * [do\_output](#sas_lineage.parser.pdv.run.Run.do_output)
    * [do\_infile](#sas_lineage.parser.pdv.run.Run.do_infile)
    * [do\_input](#sas_lineage.parser.pdv.run.Run.do_input)
    * [do\_call](#sas_lineage.parser.pdv.run.Run.do_call)
    * [do\_table](#sas_lineage.parser.pdv.run.Run.do_table)
    * [do\_loop](#sas_lineage.parser.pdv.run.Run.do_loop)
    * [counts](#sas_lineage.parser.pdv.run.Run.counts)
    * [turn](#sas_lineage.parser.pdv.run.Run.turn)
    * [rounds](#sas_lineage.parser.pdv.run.Run.rounds)
    * [walk\_rounds](#sas_lineage.parser.pdv.run.Run.walk_rounds)
    * [unrolled](#sas_lineage.parser.pdv.run.Run.unrolled)
    * [walk](#sas_lineage.parser.pdv.run.Run.walk)
    * [repeated](#sas_lineage.parser.pdv.run.Run.repeated)
    * [literal\_rounds](#sas_lineage.parser.pdv.run.Run.literal_rounds)
    * [written](#sas_lineage.parser.pdv.run.Run.written)
    * [only\_retained](#sas_lineage.parser.pdv.run.Run.only_retained)
    * [master](#sas_lineage.parser.pdv.run.Run.master)
    * [modified](#sas_lineage.parser.pdv.run.Run.modified)
    * [settled](#sas_lineage.parser.pdv.run.Run.settled)
  * [run](#sas_lineage.parser.pdv.run.run)
* [column\_kinds](#sas_lineage.parser.column_kinds)
  * [kind\_of](#sas_lineage.parser.column_kinds.kind_of)
* [doubted\_names](#sas_lineage.parser.doubted_names)
  * [flag\_doubted\_names](#sas_lineage.parser.doubted_names.flag_doubted_names)
* [extractor](#sas_lineage.parser.extractor)
  * [ExtractResult](#sas_lineage.parser.extractor.ExtractResult)
    * [\_\_iter\_\_](#sas_lineage.parser.extractor.ExtractResult.__iter__)
  * [StepExtractor](#sas_lineage.parser.extractor.StepExtractor)
    * [can\_extract](#sas_lineage.parser.extractor.StepExtractor.can_extract)
    * [extract](#sas_lineage.parser.extractor.StepExtractor.extract)
  * [unread\_flag](#sas_lineage.parser.extractor.unread_flag)
  * [read\_or\_flag](#sas_lineage.parser.extractor.read_or_flag)
* [typed\_values](#sas_lineage.parser.typed_values)
  * [only\_read](#sas_lineage.parser.typed_values.only_read)
  * [Typed](#sas_lineage.parser.typed_values.Typed)
    * [rows](#sas_lineage.parser.typed_values.Typed.rows)
    * [labelled](#sas_lineage.parser.typed_values.Typed.labelled)
  * [typed\_table](#sas_lineage.parser.typed_values.typed_table)
* [freshness](#sas_lineage.parser.freshness)
  * [infer\_from\_name](#sas_lineage.parser.freshness.infer_from_name)
  * [infer\_from\_log\_timestamps](#sas_lineage.parser.freshness.infer_from_log_timestamps)
* [patterns](#sas_lineage.parser.patterns)
  * [without\_literals](#sas_lineage.parser.patterns.without_literals)
* [di\_headers](#sas_lineage.parser.di_headers)
  * [UserRegion](#sas_lineage.parser.di_headers.UserRegion)
  * [DiHarvest](#sas_lineage.parser.di_headers.DiHarvest)
  * [io\_query\_aliases](#sas_lineage.parser.di_headers.io_query_aliases)
  * [has\_di\_steps](#sas_lineage.parser.di_headers.has_di_steps)
  * [user\_spans](#sas_lineage.parser.di_headers.user_spans)
  * [harvest\_di\_headers](#sas_lineage.parser.di_headers.harvest_di_headers)
  * [stated\_whole](#sas_lineage.parser.di_headers.stated_whole)
* [job\_reading](#sas_lineage.parser.job_reading)
  * [user\_unread](#sas_lineage.parser.job_reading.user_unread)
  * [JobYield](#sas_lineage.parser.job_reading.JobYield)
  * [JobRun](#sas_lineage.parser.job_reading.JobRun)
    * [stated](#sas_lineage.parser.job_reading.JobRun.stated)
  * [Answered](#sas_lineage.parser.job_reading.Answered)
  * [JobReader](#sas_lineage.parser.job_reading.JobReader)
    * [\_\_init\_\_](#sas_lineage.parser.job_reading.JobReader.__init__)
    * [new\_yield](#sas_lineage.parser.job_reading.JobReader.new_yield)
    * [read](#sas_lineage.parser.job_reading.JobReader.read)
    * [lose\_writes](#sas_lineage.parser.job_reading.JobReader.lose_writes)
    * [check\_step\_count](#sas_lineage.parser.job_reading.JobReader.check_step_count)
    * [extract\_blocks](#sas_lineage.parser.job_reading.JobReader.extract_blocks)
* [assembly](#sas_lineage.parser.assembly)
  * [ProgramText](#sas_lineage.parser.assembly.ProgramText)
    * [text](#sas_lineage.parser.assembly.ProgramText.text)
    * [location](#sas_lineage.parser.assembly.ProgramText.location)
  * [alias\_rows](#sas_lineage.parser.assembly.alias_rows)
  * [Mark](#sas_lineage.parser.assembly.Mark)
  * [Earlier](#sas_lineage.parser.assembly.Earlier)
  * [\_Layered](#sas_lineage.parser.assembly._Layered)
    * [\_\_init\_\_](#sas_lineage.parser.assembly._Layered.__init__)
    * [\_\_getitem\_\_](#sas_lineage.parser.assembly._Layered.__getitem__)
    * [\_\_setitem\_\_](#sas_lineage.parser.assembly._Layered.__setitem__)
    * [\_\_delitem\_\_](#sas_lineage.parser.assembly._Layered.__delitem__)
    * [\_\_contains\_\_](#sas_lineage.parser.assembly._Layered.__contains__)
    * [\_\_iter\_\_](#sas_lineage.parser.assembly._Layered.__iter__)
    * [\_\_len\_\_](#sas_lineage.parser.assembly._Layered.__len__)
    * [own](#sas_lineage.parser.assembly._Layered.own)
    * [merge\_into](#sas_lineage.parser.assembly._Layered.merge_into)
  * [Assembly](#sas_lineage.parser.assembly.Assembly)
    * [\_\_init\_\_](#sas_lineage.parser.assembly.Assembly.__init__)
    * [tables](#sas_lineage.parser.assembly.Assembly.tables)
    * [columns](#sas_lineage.parser.assembly.Assembly.columns)
    * [statements](#sas_lineage.parser.assembly.Assembly.statements)
    * [hops](#sas_lineage.parser.assembly.Assembly.hops)
    * [table\_lineage](#sas_lineage.parser.assembly.Assembly.table_lineage)
    * [written](#sas_lineage.parser.assembly.Assembly.written)
    * [flags](#sas_lineage.parser.assembly.Assembly.flags)
    * [earlier](#sas_lineage.parser.assembly.Assembly.earlier)
    * [merge](#sas_lineage.parser.assembly.Assembly.merge)
    * [note\_meta\_id](#sas_lineage.parser.assembly.Assembly.note_meta_id)
    * [overlaid](#sas_lineage.parser.assembly.Assembly.overlaid)
    * [add\_table](#sas_lineage.parser.assembly.Assembly.add_table)
    * [add\_column](#sas_lineage.parser.assembly.Assembly.add_column)
    * [keep\_column](#sas_lineage.parser.assembly.Assembly.keep_column)
    * [state\_stored](#sas_lineage.parser.assembly.Assembly.state_stored)
    * [replace\_column](#sas_lineage.parser.assembly.Assembly.replace_column)
    * [add\_statement](#sas_lineage.parser.assembly.Assembly.add_statement)
    * [reads\_of](#sas_lineage.parser.assembly.Assembly.reads_of)
    * [mint\_statements](#sas_lineage.parser.assembly.Assembly.mint_statements)
    * [table\_row](#sas_lineage.parser.assembly.Assembly.table_row)
    * [file\_row](#sas_lineage.parser.assembly.Assembly.file_row)
    * [add\_hops](#sas_lineage.parser.assembly.Assembly.add_hops)
    * [replace\_hops](#sas_lineage.parser.assembly.Assembly.replace_hops)
    * [touches\_scd2\_scratch](#sas_lineage.parser.assembly.Assembly.touches_scd2_scratch)
    * [add\_table\_lineage](#sas_lineage.parser.assembly.Assembly.add_table_lineage)
    * [mark\_written](#sas_lineage.parser.assembly.Assembly.mark_written)
    * [add\_flag](#sas_lineage.parser.assembly.Assembly.add_flag)
    * [add\_flags](#sas_lineage.parser.assembly.Assembly.add_flags)
    * [drop\_columns](#sas_lineage.parser.assembly.Assembly.drop_columns)
    * [discard](#sas_lineage.parser.assembly.Assembly.discard)
    * [mark](#sas_lineage.parser.assembly.Assembly.mark)
    * [rollback](#sas_lineage.parser.assembly.Assembly.rollback)
  * [JobRows](#sas_lineage.parser.assembly.JobRows)
    * [\_\_init\_\_](#sas_lineage.parser.assembly.JobRows.__init__)
* [inheritance](#sas_lineage.parser.inheritance)
  * [Rule](#sas_lineage.parser.inheritance.Rule)
    * [only\_creating](#sas_lineage.parser.inheritance.Rule.only_creating)
    * [shown\_only](#sas_lineage.parser.inheritance.Rule.shown_only)
  * [\_Held](#sas_lineage.parser.inheritance._Held)
    * [value](#sas_lineage.parser.inheritance._Held.value)
  * [carry](#sas_lineage.parser.inheritance.carry)
  * [step\_copies](#sas_lineage.parser.inheritance.step_copies)
  * [\_Copied](#sas_lineage.parser.inheritance._Copied)
    * [stacked](#sas_lineage.parser.inheritance._Copied.stacked)
    * [summary](#sas_lineage.parser.inheritance._Copied.summary)
    * [listed](#sas_lineage.parser.inheritance._Copied.listed)
    * [of](#sas_lineage.parser.inheritance._Copied.of)
* [macro\_text](#sas_lineage.parser.macro_text)
  * [lets](#sas_lineage.parser.macro_text.lets)
  * [name\_pattern](#sas_lineage.parser.macro_text.name_pattern)
  * [keeps\_value](#sas_lineage.parser.macro_text.keeps_value)
  * [Shared](#sas_lineage.parser.macro_text.Shared)
  * [lets\_run](#sas_lineage.parser.macro_text.lets_run)
  * [macro\_end](#sas_lineage.parser.macro_text.macro_end)
  * [substitute](#sas_lineage.parser.macro_text.substitute)
  * [read\_text](#sas_lineage.parser.macro_text.read_text)
  * [doubted](#sas_lineage.parser.macro_text.doubted)
  * [used\_values](#sas_lineage.parser.macro_text.used_values)
  * [replay](#sas_lineage.parser.macro_text.replay)
  * [Replay](#sas_lineage.parser.macro_text.Replay)
    * [\_\_init\_\_](#sas_lineage.parser.macro_text.Replay.__init__)
    * [\_\_call\_\_](#sas_lineage.parser.macro_text.Replay.__call__)
* [unread](#sas_lineage.parser.unread)
  * [unclosed\_macro\_flags](#sas_lineage.parser.unread.unclosed_macro_flags)
  * [unknown\_target\_flags](#sas_lineage.parser.unread.unknown_target_flags)
* [metadata\_steps](#sas_lineage.parser.metadata_steps)
  * [MetaTable](#sas_lineage.parser.metadata_steps.MetaTable)
  * [MetaColumn](#sas_lineage.parser.metadata_steps.MetaColumn)
  * [MetaMap](#sas_lineage.parser.metadata_steps.MetaMap)
  * [MetaStep](#sas_lineage.parser.metadata_steps.MetaStep)
    * [is\_custom](#sas_lineage.parser.metadata_steps.MetaStep.is_custom)
  * [MetaFacts](#sas_lineage.parser.metadata_steps.MetaFacts)
  * [read\_table\_columns](#sas_lineage.parser.metadata_steps.read_table_columns)
  * [read\_table\_descriptions](#sas_lineage.parser.metadata_steps.read_table_descriptions)
  * [read\_steps](#sas_lineage.parser.metadata_steps.read_steps)
* [family\_members](#sas_lineage.parser.family_members)
  * [join](#sas_lineage.parser.family_members.join)
* [gap\_notes](#sas_lineage.parser.gap_notes)
  * [note\_writes](#sas_lineage.parser.gap_notes.note_writes)
  * [note\_hidden](#sas_lineage.parser.gap_notes.note_hidden)
  * [readable\_dropped](#sas_lineage.parser.gap_notes.readable_dropped)
  * [missing\_includes](#sas_lineage.parser.gap_notes.missing_includes)
  * [macro\_call\_steps](#sas_lineage.parser.gap_notes.macro_call_steps)
  * [find\_unread\_calls](#sas_lineage.parser.gap_notes.find_unread_calls)
  * [add\_log\_writes](#sas_lineage.parser.gap_notes.add_log_writes)
  * [stub\_write](#sas_lineage.parser.gap_notes.stub_write)
* [endsas](#sas_lineage.parser.endsas)
  * [Stop](#sas_lineage.parser.endsas.Stop)
  * [apply](#sas_lineage.parser.endsas.apply)
  * [doubt](#sas_lineage.parser.endsas.doubt)
* [procedure\_step](#sas_lineage.parser.procedure_step)
  * [Name](#sas_lineage.parser.procedure_step.Name)
  * [Shape](#sas_lineage.parser.procedure_step.Shape)
  * [Report](#sas_lineage.parser.procedure_step.Report)
  * [stops\_at\_by](#sas_lineage.parser.procedure_step.stops_at_by)
  * [ProcStep](#sas_lineage.parser.procedure_step.ProcStep)
  * [first\_word](#sas_lineage.parser.procedure_step.first_word)
  * [table\_name](#sas_lineage.parser.procedure_step.table_name)
  * [option\_at](#sas_lineage.parser.procedure_step.option_at)
  * [option\_names](#sas_lineage.parser.procedure_step.option_names)
  * [head\_options](#sas_lineage.parser.procedure_step.head_options)
  * [output\_table](#sas_lineage.parser.procedure_step.output_table)
  * [report\_of](#sas_lineage.parser.procedure_step.report_of)
  * [typed\_input](#sas_lineage.parser.procedure_step.typed_input)
* [metadata\_run](#sas_lineage.parser.metadata_run)
  * [MetadataRunError](#sas_lineage.parser.metadata_run.MetadataRunError)
  * [MetaJob](#sas_lineage.parser.metadata_run.MetaJob)
  * [JobTables](#sas_lineage.parser.metadata_run.JobTables)
    * [add](#sas_lineage.parser.metadata_run.JobTables.add)
  * [ExistingJob](#sas_lineage.parser.metadata_run.ExistingJob)
  * [MetadataRun](#sas_lineage.parser.metadata_run.MetadataRun)
  * [join\_flow](#sas_lineage.parser.metadata_run.join_flow)
  * [two\_flow\_flags](#sas_lineage.parser.metadata_run.two_flow_flags)
  * [load\_run](#sas_lineage.parser.metadata_run.load_run)
* [table\_identity](#sas_lineage.parser.table_identity)
  * [Library](#sas_lineage.parser.table_identity.Library)
    * [path\_resolved](#sas_lineage.parser.table_identity.Library.path_resolved)
    * [physical\_libref](#sas_lineage.parser.table_identity.Library.physical_libref)
  * [LibrefConflict](#sas_lineage.parser.table_identity.LibrefConflict)
  * [MetaIdLedger](#sas_lineage.parser.table_identity.MetaIdLedger)
    * [\_\_init\_\_](#sas_lineage.parser.table_identity.MetaIdLedger.__init__)
    * [note](#sas_lineage.parser.table_identity.MetaIdLedger.note)
  * [find\_libref\_aliases](#sas_lineage.parser.table_identity.find_libref_aliases)
  * [LibrefScope](#sas_lineage.parser.table_identity.LibrefScope)
    * [real](#sas_lineage.parser.table_identity.LibrefScope.real)
    * [add\_job\_library](#sas_lineage.parser.table_identity.LibrefScope.add_job_library)
    * [job\_libraries](#sas_lineage.parser.table_identity.LibrefScope.job_libraries)
    * [add\_metadata\_library](#sas_lineage.parser.table_identity.LibrefScope.add_metadata_library)
    * [lookup](#sas_lineage.parser.table_identity.LibrefScope.lookup)
    * [mint\_for](#sas_lineage.parser.table_identity.LibrefScope.mint_for)
  * [TableMint](#sas_lineage.parser.table_identity.TableMint)
    * [\_\_init\_\_](#sas_lineage.parser.table_identity.TableMint.__init__)
    * [file](#sas_lineage.parser.table_identity.TableMint.file)
    * [database\_of](#sas_lineage.parser.table_identity.TableMint.database_of)
    * [database\_librefs](#sas_lineage.parser.table_identity.TableMint.database_librefs)
    * [assigns](#sas_lineage.parser.table_identity.TableMint.assigns)
    * [id\_of](#sas_lineage.parser.table_identity.TableMint.id_of)
    * [table](#sas_lineage.parser.table_identity.TableMint.table)
    * [real](#sas_lineage.parser.table_identity.TableMint.real)
  * [table\_named](#sas_lineage.parser.table_identity.table_named)
* [user\_library](#sas_lineage.parser.user_library)
  * [qualify](#sas_lineage.parser.user_library.qualify)
  * [qualifications](#sas_lineage.parser.user_library.qualifications)
* [exports](#sas_lineage.parser.exports)
  * [exported\_tables](#sas_lineage.parser.exports.exported_tables)
* [gap\_finder](#sas_lineage.parser.gap_finder)
  * [MacroCall](#sas_lineage.parser.gap_finder.MacroCall)
    * [run\_as\_text](#sas_lineage.parser.gap_finder.MacroCall.run_as_text)
    * [not\_run](#sas_lineage.parser.gap_finder.MacroCall.not_run)
  * [\_Calls](#sas_lineage.parser.gap_finder._Calls)
    * [\_\_init\_\_](#sas_lineage.parser.gap_finder._Calls.__init__)
    * [bind](#sas_lineage.parser.gap_finder._Calls.bind)
    * [call](#sas_lineage.parser.gap_finder._Calls.call)
    * [raw](#sas_lineage.parser.gap_finder._Calls.raw)
    * [collect](#sas_lineage.parser.gap_finder._Calls.collect)
    * [supplied](#sas_lineage.parser.gap_finder._Calls.supplied)
    * [filled](#sas_lineage.parser.gap_finder._Calls.filled)
  * [run\_text](#sas_lineage.parser.gap_finder.run_text)
  * [unread\_calls](#sas_lineage.parser.gap_finder.unread_calls)
  * [placed\_names](#sas_lineage.parser.gap_finder.placed_names)
  * [JobTrail](#sas_lineage.parser.gap_finder.JobTrail)
    * [unread](#sas_lineage.parser.gap_finder.JobTrail.unread)
    * [named](#sas_lineage.parser.gap_finder.JobTrail.named)
    * [ran](#sas_lineage.parser.gap_finder.JobTrail.ran)
    * [partly](#sas_lineage.parser.gap_finder.JobTrail.partly)
    * [copied](#sas_lineage.parser.gap_finder.JobTrail.copied)
    * [hashed](#sas_lineage.parser.gap_finder.JobTrail.hashed)
    * [supplied](#sas_lineage.parser.gap_finder.JobTrail.supplied)
    * [made](#sas_lineage.parser.gap_finder.JobTrail.made)
    * [dropped](#sas_lineage.parser.gap_finder.JobTrail.dropped)
    * [placed](#sas_lineage.parser.gap_finder.JobTrail.placed)
    * [log\_fits](#sas_lineage.parser.gap_finder.JobTrail.log_fits)
    * [unnamed](#sas_lineage.parser.gap_finder.JobTrail.unnamed)
    * [forget](#sas_lineage.parser.gap_finder.JobTrail.forget)
  * [blank\_trail](#sas_lineage.parser.gap_finder.blank_trail)
  * [GapFinder](#sas_lineage.parser.gap_finder.GapFinder)
    * [\_\_init\_\_](#sas_lineage.parser.gap_finder.GapFinder.__init__)
    * [find](#sas_lineage.parser.gap_finder.GapFinder.find)
    * [unsettled](#sas_lineage.parser.gap_finder.GapFinder.unsettled)
* [reconciler](#sas_lineage.parser.reconciler)
  * [reconcile](#sas_lineage.parser.reconciler.reconcile)
* [as\_written](#sas_lineage.parser.as_written)
  * [edited](#sas_lineage.parser.as_written.edited)
  * [place\_before](#sas_lineage.parser.as_written.place_before)
* [metadata\_jobs](#sas_lineage.parser.metadata_jobs)
  * [BlockExtractor](#sas_lineage.parser.metadata_jobs.BlockExtractor)
    * [\_\_call\_\_](#sas_lineage.parser.metadata_jobs.BlockExtractor.__call__)
  * [JobReading](#sas_lineage.parser.metadata_jobs.JobReading)
  * [JobsSoFar](#sas_lineage.parser.metadata_jobs.JobsSoFar)
  * [MetadataJobs](#sas_lineage.parser.metadata_jobs.MetadataJobs)
    * [\_\_init\_\_](#sas_lineage.parser.metadata_jobs.MetadataJobs.__init__)
    * [add](#sas_lineage.parser.metadata_jobs.MetadataJobs.add)
* [user\_reader](#sas_lineage.parser.user_reader)
  * [writes\_no\_table](#sas_lineage.parser.user_reader.writes_no_table)
  * [StubRead](#sas_lineage.parser.user_reader.StubRead)
  * [UserRead](#sas_lineage.parser.user_reader.UserRead)
    * [stopped](#sas_lineage.parser.user_reader.UserRead.stopped)
  * [flag\_failure](#sas_lineage.parser.user_reader.flag_failure)
  * [read\_user\_code](#sas_lineage.parser.user_reader.read_user_code)
  * [\_Reading](#sas_lineage.parser.user_reader._Reading)
    * [\_\_init\_\_](#sas_lineage.parser.user_reader._Reading.__init__)
    * [run](#sas_lineage.parser.user_reader._Reading.run)
* [stand\_in\_gate](#sas_lineage.parser.stand_in_gate)
  * [without\_stand\_ins](#sas_lineage.parser.stand_in_gate.without_stand_ins)
  * [spelled\_gaps](#sas_lineage.parser.stand_in_gate.spelled_gaps)
* [edge\_merge](#sas_lineage.parser.edge_merge)
  * [CustomUse](#sas_lineage.parser.edge_merge.CustomUse)
  * [mint\_hop\_ids](#sas_lineage.parser.edge_merge.mint_hop_ids)
  * [fold\_flags](#sas_lineage.parser.edge_merge.fold_flags)
  * [\_Sources](#sas_lineage.parser.edge_merge._Sources)
    * [step\_reads](#sas_lineage.parser.edge_merge._Sources.step_reads)
    * [described](#sas_lineage.parser.edge_merge._Sources.described)
    * [valued](#sas_lineage.parser.edge_merge._Sources.valued)
  * [reconcile\_declared\_edges](#sas_lineage.parser.edge_merge.reconcile_declared_edges)
  * [merge\_log\_edges](#sas_lineage.parser.edge_merge.merge_log_edges)
  * [merge\_metadata\_edges](#sas_lineage.parser.edge_merge.merge_metadata_edges)
  * [stitch\_chains](#sas_lineage.parser.edge_merge.stitch_chains)
  * [resolve\_temporary\_tables](#sas_lineage.parser.edge_merge.resolve_temporary_tables)
* [di\_attributes](#sas_lineage.parser.di_attributes)
  * [constraints\_in\_code](#sas_lineage.parser.di_attributes.constraints_in_code)
  * [stated\_in\_code](#sas_lineage.parser.di_attributes.stated_in_code)
* [gap\_answers](#sas_lineage.parser.gap_answers)
  * [GapAnswerError](#sas_lineage.parser.gap_answers.GapAnswerError)
  * [Code](#sas_lineage.parser.gap_answers.Code)
    * [text](#sas_lineage.parser.gap_answers.Code.text)
    * [lines](#sas_lineage.parser.gap_answers.Code.lines)
  * [Pinned](#sas_lineage.parser.gap_answers.Pinned)
    * [depends](#sas_lineage.parser.gap_answers.Pinned.depends)
    * [fingerprint](#sas_lineage.parser.gap_answers.Pinned.fingerprint)
  * [load](#sas_lineage.parser.gap_answers.load)
  * [supply](#sas_lineage.parser.gap_answers.supply)
  * [JobCode](#sas_lineage.parser.gap_answers.JobCode)
  * [RunCode](#sas_lineage.parser.gap_answers.RunCode)
  * [Answering](#sas_lineage.parser.gap_answers.Answering)
    * [\_\_init\_\_](#sas_lineage.parser.gap_answers.Answering.__init__)
    * [table\_name](#sas_lineage.parser.gap_answers.Answering.table_name)
    * [key](#sas_lineage.parser.gap_answers.Answering.key)
    * [table](#sas_lineage.parser.gap_answers.Answering.table)
    * [column](#sas_lineage.parser.gap_answers.Answering.column)
    * [pinned](#sas_lineage.parser.gap_answers.Answering.pinned)
  * [Settled](#sas_lineage.parser.gap_answers.Settled)
  * [apply](#sas_lineage.parser.gap_answers.apply)
  * [Asked](#sas_lineage.parser.gap_answers.Asked)
  * [show](#sas_lineage.parser.gap_answers.show)
* [model\_reads](#sas_lineage.parser.model_reads)
  * [ask](#sas_lineage.parser.model_reads.ask)
* [step\_writes](#sas_lineage.parser.step_writes)
  * [datasets\_appends](#sas_lineage.parser.step_writes.datasets_appends)
  * [StepWrite](#sas_lineage.parser.step_writes.StepWrite)
    * [modify\_key](#sas_lineage.parser.step_writes.StepWrite.modify_key)
    * [lose](#sas_lineage.parser.step_writes.StepWrite.lose)
  * [Hidden](#sas_lineage.parser.step_writes.Hidden)
  * [Unseen](#sas_lineage.parser.step_writes.Unseen)
  * [hidden\_code](#sas_lineage.parser.step_writes.hidden_code)
  * [di\_writes](#sas_lineage.parser.step_writes.di_writes)
  * [\_Reading](#sas_lineage.parser.step_writes._Reading)
    * [\_\_init\_\_](#sas_lineage.parser.step_writes._Reading.__init__)
    * [block](#sas_lineage.parser.step_writes._Reading.block)
    * [unknown\_names](#sas_lineage.parser.step_writes._Reading.unknown_names)
    * [named\_writes](#sas_lineage.parser.step_writes._Reading.named_writes)
    * [hidden](#sas_lineage.parser.step_writes._Reading.hidden)
  * [report\_outputs](#sas_lineage.parser.step_writes.report_outputs)
  * [summary\_names](#sas_lineage.parser.step_writes.summary_names)
  * [kept\_lists](#sas_lineage.parser.step_writes.kept_lists)
  * [close\_by\_keep](#sas_lineage.parser.step_writes.close_by_keep)
  * [reads\_nothing](#sas_lineage.parser.step_writes.reads_nothing)
  * [named\_variables](#sas_lineage.parser.step_writes.named_variables)
  * [held\_variables](#sas_lineage.parser.step_writes.held_variables)
* [grid](#sas_lineage.parser.grid)
  * [Unusable](#sas_lineage.parser.grid.Unusable)
  * [GridError](#sas_lineage.parser.grid.GridError)
  * [read\_delimited](#sas_lineage.parser.grid.read_delimited)
  * [read\_xlsx](#sas_lineage.parser.grid.read_xlsx)
* [write\_order](#sas_lineage.parser.write_order)
  * [Written](#sas_lineage.parser.write_order.Written)
  * [is\_same\_value](#sas_lineage.parser.write_order.is_same_value)
  * [is\_copy\_of](#sas_lineage.parser.write_order.is_copy_of)
  * [is\_replaced](#sas_lineage.parser.write_order.is_replaced)
  * [record](#sas_lineage.parser.write_order.record)
  * [link](#sas_lineage.parser.write_order.link)
  * [distances](#sas_lineage.parser.write_order.distances)
* [walker](#sas_lineage.parser.walker)
  * [JobPair](#sas_lineage.parser.walker.JobPair)
    * [log\_path](#sas_lineage.parser.walker.JobPair.log_path)
  * [relative\_path](#sas_lineage.parser.walker.relative_path)
  * [walk\_pairs](#sas_lineage.parser.walker.walk_pairs)
  * [duplicate\_jobs](#sas_lineage.parser.walker.duplicate_jobs)
* [temporary](#sas_lineage.temporary)
  * [is\_temporary](#sas_lineage.temporary.is_temporary)
  * [permanent\_only](#sas_lineage.temporary.permanent_only)
* [app](#sas_lineage.web_ui.app)
  * [create\_app](#sas_lineage.web_ui.app.create_app)
  * [main](#sas_lineage.web_ui.app.main)
* [flags](#sas_lineage.web_ui.views.flags)
  * [flags](#sas_lineage.web_ui.views.flags.flags)
* [lineage](#sas_lineage.web_ui.views.lineage)
  * [lineage](#sas_lineage.web_ui.views.lineage.lineage)
* [provenance](#sas_lineage.web_ui.views.provenance)
  * [provenance](#sas_lineage.web_ui.views.provenance.provenance)
* [db](#sas_lineage.web_ui.db)
  * [get\_connection](#sas_lineage.web_ui.db.get_connection)
  * [query](#sas_lineage.web_ui.db.query)
  * [find\_columns](#sas_lineage.web_ui.db.find_columns)
* [models](#sas_lineage.models)
  * [Layer](#sas_lineage.models.Layer)
  * [StepType](#sas_lineage.models.StepType)
  * [UnmappableReason](#sas_lineage.models.UnmappableReason)
  * [Taking](#sas_lineage.models.Taking)
    * [GONE](#sas_lineage.models.Taking.GONE)
  * [NoStatementReason](#sas_lineage.models.NoStatementReason)
  * [FlagReason](#sas_lineage.models.FlagReason)
  * [GapReason](#sas_lineage.models.GapReason)
  * [Evidence](#sas_lineage.models.Evidence)
  * [Frequency](#sas_lineage.models.Frequency)
  * [Table](#sas_lineage.models.Table)
    * [description](#sas_lineage.models.Table.description)
    * [grain](#sas_lineage.models.Table.grain)
    * [grain\_doubt](#sas_lineage.models.Table.grain_doubt)
    * [is\_exported](#sas_lineage.models.Table.is_exported)
  * [LibrefAlias](#sas_lineage.models.LibrefAlias)
  * [Kind](#sas_lineage.models.Kind)
  * [Column](#sas_lineage.models.Column)
    * [nullable](#sas_lineage.models.Column.nullable)
    * [ordinal](#sas_lineage.models.Column.ordinal)
    * [generated\_in](#sas_lineage.models.Column.generated_in)
    * [format](#sas_lineage.models.Column.format)
    * [format\_evidence](#sas_lineage.models.Column.format_evidence)
    * [length](#sas_lineage.models.Column.length)
    * [label](#sas_lineage.models.Column.label)
    * [primary\_key\_position](#sas_lineage.models.Column.primary_key_position)
    * [kind\_evidence](#sas_lineage.models.Column.kind_evidence)
    * [stated\_by\_job](#sas_lineage.models.Column.stated_by_job)
    * [seen](#sas_lineage.models.Column.seen)
    * [person\_confirmed\_in](#sas_lineage.models.Column.person_confirmed_in)
  * [Flow](#sas_lineage.models.Flow)
  * [Trigger](#sas_lineage.models.Trigger)
  * [Job](#sas_lineage.models.Job)
  * [Span](#sas_lineage.models.Span)
  * [StatementLocation](#sas_lineage.models.StatementLocation)
  * [Statement](#sas_lineage.models.Statement)
  * [ChainStatement](#sas_lineage.models.ChainStatement)
  * [LineageChain](#sas_lineage.models.LineageChain)
  * [StatementDraft](#sas_lineage.models.StatementDraft)
  * [TableLineage](#sas_lineage.models.TableLineage)
  * [Gap](#sas_lineage.models.Gap)
  * [QualityRule](#sas_lineage.models.QualityRule)
  * [Flag](#sas_lineage.models.Flag)
  * [ReconciliationResult](#sas_lineage.models.ReconciliationResult)
  * [MetadataRunMeta](#sas_lineage.models.MetadataRunMeta)
  * [ProvenanceMeta](#sas_lineage.models.ProvenanceMeta)
  * [Provenance](#sas_lineage.models.Provenance)
    * [to\_dict](#sas_lineage.models.Provenance.to_dict)
    * [to\_json](#sas_lineage.models.Provenance.to_json)
* [invariants](#sas_lineage.invariants)
  * [Violation](#sas_lineage.invariants.Violation)
  * [check\_provenance](#sas_lineage.invariants.check_provenance)
  * [check\_all](#sas_lineage.invariants.check_all)
  * [check\_openlineage](#sas_lineage.invariants.check_openlineage)
  * [to\_flags](#sas_lineage.invariants.to_flags)
* [flag\_refs](#sas_lineage.flag_refs)
  * [StepRef](#sas_lineage.flag_refs.StepRef)
    * [\_\_post\_init\_\_](#sas_lineage.flag_refs.StepRef.__post_init__)
  * [ParsedRef](#sas_lineage.flag_refs.ParsedRef)
  * [column\_ref](#sas_lineage.flag_refs.column_ref)
  * [table\_ref](#sas_lineage.flag_refs.table_ref)
  * [job\_ref](#sas_lineage.flag_refs.job_ref)
  * [flow\_ref](#sas_lineage.flag_refs.flow_ref)
  * [edge\_ref](#sas_lineage.flag_refs.edge_ref)
  * [mark\_multi\_source](#sas_lineage.flag_refs.mark_multi_source)
  * [by\_name\_flags](#sas_lineage.flag_refs.by_name_flags)
  * [step\_ref](#sas_lineage.flag_refs.step_ref)
  * [parse\_ref](#sas_lineage.flag_refs.parse_ref)
* [cli](#sas_lineage.openlineage.cli)
  * [main](#sas_lineage.openlineage.cli.main)
* [wraith\_facets](#sas_lineage.openlineage.wraith_facets)
  * [FlagRouter](#sas_lineage.openlineage.wraith_facets.FlagRouter)
    * [\_\_init\_\_](#sas_lineage.openlineage.wraith_facets.FlagRouter.__init__)
  * [job\_facet](#sas_lineage.openlineage.wraith_facets.job_facet)
  * [statements\_facet](#sas_lineage.openlineage.wraith_facets.statements_facet)
  * [JobTrails](#sas_lineage.openlineage.wraith_facets.JobTrails)
    * [\_\_init\_\_](#sas_lineage.openlineage.wraith_facets.JobTrails.__init__)
    * [gaps\_facet](#sas_lineage.openlineage.wraith_facets.JobTrails.gaps_facet)
  * [DatasetFacets](#sas_lineage.openlineage.wraith_facets.DatasetFacets)
    * [\_\_init\_\_](#sas_lineage.openlineage.wraith_facets.DatasetFacets.__init__)
    * [for\_table](#sas_lineage.openlineage.wraith_facets.DatasetFacets.for_table)
* [events](#sas_lineage.openlineage.events)
  * [build\_job\_events](#sas_lineage.openlineage.events.build_job_events)
* [column\_lineage](#sas_lineage.openlineage.column_lineage)
  * [build\_facets](#sas_lineage.openlineage.column_lineage.build_facets)
* [data\_step\_order](#sas_lineage.translator.data_step_order)
  * [Rows](#sas_lineage.translator.data_step_order.Rows)
    * [\_\_init\_\_](#sas_lineage.translator.data_step_order.Rows.__init__)
    * [add](#sas_lineage.translator.data_step_order.Rows.add)
    * [edge](#sas_lineage.translator.data_step_order.Rows.edge)
    * [last\_row](#sas_lineage.translator.data_step_order.Rows.last_row)
    * [group\_sum](#sas_lineage.translator.data_step_order.Rows.group_sum)
    * [group\_extreme](#sas_lineage.translator.data_step_order.Rows.group_extreme)
    * [lag](#sas_lineage.translator.data_step_order.Rows.lag)
    * [total](#sas_lineage.translator.data_step_order.Rows.total)
    * [carried](#sas_lineage.translator.data_step_order.Rows.carried)
    * [stage](#sas_lineage.translator.data_step_order.Rows.stage)
* [one\_value](#sas_lineage.translator.one_value)
  * [stand\_for](#sas_lineage.translator.one_value.stand_for)
* [refused](#sas_lineage.translator.refused)
  * [lineage\_reading](#sas_lineage.translator.refused.lineage_reading)
  * [for\_lineage](#sas_lineage.translator.refused.for_lineage)
  * [Refused](#sas_lineage.translator.refused.Refused)
  * [UnknownOption](#sas_lineage.translator.refused.UnknownOption)
    * [\_\_str\_\_](#sas_lineage.translator.refused.UnknownOption.__str__)
  * [for\_columns](#sas_lineage.translator.refused.for_columns)
  * [only\_columns](#sas_lineage.translator.refused.only_columns)
  * [refuse](#sas_lineage.translator.refused.refuse)
* [columns](#sas_lineage.translator.columns)
  * [source\_tables](#sas_lineage.translator.columns.source_tables)
  * [needed](#sas_lineage.translator.columns.needed)
  * [proves\_text](#sas_lineage.translator.columns.proves_text)
* [log\_check](#sas_lineage.translator.log_check)
  * [Log](#sas_lineage.translator.log_check.Log)
  * [numbered\_lines](#sas_lineage.translator.log_check.numbered_lines)
  * [read\_log](#sas_lineage.translator.log_check.read_log)
  * [Made](#sas_lineage.translator.log_check.Made)
    * [matches](#sas_lineage.translator.log_check.Made.matches)
  * [check](#sas_lineage.translator.log_check.check)
  * [WithLogs](#sas_lineage.translator.log_check.WithLogs)
    * [\_\_init\_\_](#sas_lineage.translator.log_check.WithLogs.__init__)
    * [\_\_call\_\_](#sas_lineage.translator.log_check.WithLogs.__call__)
* [data\_step\_totals](#sas_lineage.translator.data_step_totals)
  * [Totals](#sas_lineage.translator.data_step_totals.Totals)
    * [\_\_init\_\_](#sas_lineage.translator.data_step_totals.Totals.__init__)
    * [holds](#sas_lineage.translator.data_step_totals.Totals.holds)
    * [check](#sas_lineage.translator.data_step_totals.Totals.check)
    * [look\_at](#sas_lineage.translator.data_step_totals.Totals.look_at)
    * [drop\_unneeded\_test](#sas_lineage.translator.data_step_totals.Totals.drop_unneeded_test)
  * [last\_row](#sas_lineage.translator.data_step_totals.last_row)
  * [added](#sas_lineage.translator.data_step_totals.added)
  * [held](#sas_lineage.translator.data_step_totals.held)
  * [picked](#sas_lineage.translator.data_step_totals.picked)
  * [summed](#sas_lineage.translator.data_step_totals.summed)
* [tokens](#sas_lineage.translator.tokens)
  * [Tok](#sas_lineage.translator.tokens.Tok)
    * [is\_semicolon](#sas_lineage.translator.tokens.Tok.is_semicolon)
  * [lex](#sas_lineage.translator.tokens.lex)
  * [unclosed](#sas_lineage.translator.tokens.unclosed)
* [table\_options](#sas_lineage.translator.table_options)
  * [lift](#sas_lineage.translator.table_options.lift)
  * [put](#sas_lineage.translator.table_options.put)
  * [closing](#sas_lineage.translator.table_options.closing)
  * [column\_options](#sas_lineage.translator.table_options.column_options)
* [sas\_rows](#sas_lineage.translator.sas_rows)
  * [apply](#sas_lineage.translator.sas_rows.apply)
  * [Types](#sas_lineage.translator.sas_rows.Types)
    * [\_\_init\_\_](#sas_lineage.translator.sas_rows.Types.__init__)
    * [is\_date](#sas_lineage.translator.sas_rows.Types.is_date)
    * [made](#sas_lineage.translator.sas_rows.Types.made)
    * [is\_number](#sas_lineage.translator.sas_rows.Types.is_number)
    * [is\_text](#sas_lineage.translator.sas_rows.Types.is_text)
    * [not\_null](#sas_lineage.translator.sas_rows.Types.not_null)
  * [\_Know](#sas_lineage.translator.sas_rows._Know)
    * [\_\_init\_\_](#sas_lineage.translator.sas_rows._Know.__init__)
    * [is\_number](#sas_lineage.translator.sas_rows._Know.is_number)
    * [is\_text](#sas_lineage.translator.sas_rows._Know.is_text)
    * [is\_date](#sas_lineage.translator.sas_rows._Know.is_date)
    * [not\_null](#sas_lineage.translator.sas_rows._Know.not_null)
    * [note](#sas_lineage.translator.sas_rows._Know.note)
  * [joins\_padded\_text](#sas_lineage.translator.sas_rows.joins_padded_text)
  * [mixes\_dates\_and\_datetimes](#sas_lineage.translator.sas_rows.mixes_dates_and_datetimes)
  * [note](#sas_lineage.translator.sas_rows.note)
  * [equal\_with\_missing](#sas_lineage.translator.sas_rows.equal_with_missing)
  * [all\_columns](#sas_lineage.translator.sas_rows.all_columns)
* [proc\_parts](#sas_lineage.translator.proc_parts)
  * [Part](#sas_lineage.translator.proc_parts.Part)
  * [Proc](#sas_lineage.translator.proc_parts.Proc)
    * [option](#sas_lineage.translator.proc_parts.Proc.option)
    * [has](#sas_lineage.translator.proc_parts.Proc.has)
    * [all](#sas_lineage.translator.proc_parts.Proc.all)
  * [without\_comments](#sas_lineage.translator.proc_parts.without_comments)
  * [parse\_proc](#sas_lineage.translator.proc_parts.parse_proc)
  * [options\_of](#sas_lineage.translator.proc_parts.options_of)
  * [names](#sas_lineage.translator.proc_parts.names)
  * [only\_prints](#sas_lineage.translator.proc_parts.only_prints)
  * [unhandled](#sas_lineage.translator.proc_parts.unhandled)
  * [where\_of](#sas_lineage.translator.proc_parts.where_of)
  * [\_ModelTable](#sas_lineage.translator.proc_parts._ModelTable)
    * [working](#sas_lineage.translator.proc_parts._ModelTable.working)
  * [keep\_as\_model](#sas_lineage.translator.proc_parts.keep_as_model)
* [data\_step\_join](#sas_lineage.translator.data_step_join)
  * [Side](#sas_lineage.translator.data_step_join.Side)
  * [side\_query](#sas_lineage.translator.data_step_join.side_query)
  * [merged](#sas_lineage.translator.data_step_join.merged)
  * [\_Merge](#sas_lineage.translator.data_step_join._Merge)
    * [\_\_init\_\_](#sas_lineage.translator.data_step_join._Merge.__init__)
    * [column](#sas_lineage.translator.data_step_join._Merge.column)
    * [present](#sas_lineage.translator.data_step_join._Merge.present)
    * [key\_value](#sas_lineage.translator.data_step_join._Merge.key_value)
    * [holders](#sas_lineage.translator.data_step_join._Merge.holders)
    * [shares](#sas_lineage.translator.data_step_join._Merge.shares)
    * [value](#sas_lineage.translator.data_step_join._Merge.value)
    * [items](#sas_lineage.translator.data_step_join._Merge.items)
    * [columns](#sas_lineage.translator.data_step_join._Merge.columns)
* [formats](#sas_lineage.translator.formats)
  * [BUILT\_IN](#sas_lineage.translator.formats.BUILT_IN)
  * [Item](#sas_lineage.translator.formats.Item)
  * [Format](#sas_lineage.translator.formats.Format)
  * [Catalogue](#sas_lineage.translator.formats.Catalogue)
  * [current](#sas_lineage.translator.formats.current)
  * [program\_formats](#sas_lineage.translator.formats.program_formats)
  * [read\_catalogue](#sas_lineage.translator.formats.read_catalogue)
  * [tokens](#sas_lineage.translator.formats.tokens)
  * [\_Reader](#sas_lineage.translator.formats._Reader)
    * [\_\_init\_\_](#sas_lineage.translator.formats._Reader.__init__)
    * [peek](#sas_lineage.translator.formats._Reader.peek)
    * [take](#sas_lineage.translator.formats._Reader.take)
    * [expect](#sas_lineage.translator.formats._Reader.expect)
    * [bound](#sas_lineage.translator.formats._Reader.bound)
    * [range](#sas_lineage.translator.formats._Reader.range)
  * [parse\_value](#sas_lineage.translator.formats.parse_value)
  * [is\_user\_format](#sas_lineage.translator.formats.is_user_format)
  * [width\_of](#sas_lineage.translator.formats.width_of)
  * [Lookup](#sas_lineage.translator.formats.Lookup)
  * [resolve](#sas_lineage.translator.formats.resolve)
  * [case\_of](#sas_lineage.translator.formats.case_of)
  * [unmatched\_number](#sas_lineage.translator.formats.unmatched_number)
* [held](#sas_lineage.translator.held)
  * [Variable](#sas_lineage.translator.held.Variable)
  * [Held](#sas_lineage.translator.held.Held)
  * [read\_by](#sas_lineage.translator.held.read_by)
  * [labelled\_of](#sas_lineage.translator.held.labelled_of)
  * [formats\_of](#sas_lineage.translator.held.formats_of)
  * [written\_out](#sas_lineage.translator.held.written_out)
* [data\_step\_input](#sas_lineage.translator.data_step_input)
  * [Lifted](#sas_lineage.translator.data_step_input.Lifted)
  * [lift](#sas_lineage.translator.data_step_input.lift)
  * [hidden\_name](#sas_lineage.translator.data_step_input.hidden_name)
  * [source\_name](#sas_lineage.translator.data_step_input.source_name)
  * [needs\_loading](#sas_lineage.translator.data_step_input.needs_loading)
* [data\_step\_sql](#sas_lineage.translator.data_step_sql)
  * [INDSNAME\_LENGTH](#sas_lineage.translator.data_step_sql.INDSNAME_LENGTH)
  * [SMALL\_CONSTANT](#sas_lineage.translator.data_step_sql.SMALL_CONSTANT)
  * [Snapshot](#sas_lineage.translator.data_step_sql.Snapshot)
  * [Source](#sas_lineage.translator.data_step_sql.Source)
    * [of](#sas_lineage.translator.data_step_sql.Source.of)
  * [Made](#sas_lineage.translator.data_step_sql.Made)
  * [ident](#sas_lineage.translator.data_step_sql.ident)
  * [stage](#sas_lineage.translator.data_step_sql.stage)
  * [table\_node](#sas_lineage.translator.data_step_sql.table_node)
  * [Run](#sas_lineage.translator.data_step_sql.Run)
    * [\_\_init\_\_](#sas_lineage.translator.data_step_sql.Run.__init__)
    * [stacked](#sas_lineage.translator.data_step_sql.Run.stacked)
    * [known](#sas_lineage.translator.data_step_sql.Run.known)
    * [qualifier](#sas_lineage.translator.data_step_sql.Run.qualifier)
    * [flag](#sas_lineage.translator.data_step_sql.Run.flag)
    * [column](#sas_lineage.translator.data_step_sql.Run.column)
    * [mention](#sas_lineage.translator.data_step_sql.Run.mention)
    * [declare](#sas_lineage.translator.data_step_sql.Run.declare)
    * [size](#sas_lineage.translator.data_step_sql.Run.size)
    * [named\_before](#sas_lineage.translator.data_step_sql.Run.named_before)
    * [run](#sas_lineage.translator.data_step_sql.Run.run)
    * [check\_rows](#sas_lineage.translator.data_step_sql.Run.check_rows)
    * [keep\_assigned\_apart](#sas_lineage.translator.data_step_sql.Run.keep_assigned_apart)
    * [prepare](#sas_lineage.translator.data_step_sql.Run.prepare)
    * [prepare\_kept](#sas_lineage.translator.data_step_sql.Run.prepare_kept)
    * [check\_running](#sas_lineage.translator.data_step_sql.Run.check_running)
    * [is\_written](#sas_lineage.translator.data_step_sql.Run.is_written)
    * [ordered\_rows](#sas_lineage.translator.data_step_sql.Run.ordered_rows)
    * [drop\_whole\_groups](#sas_lineage.translator.data_step_sql.Run.drop_whole_groups)
    * [edge](#sas_lineage.translator.data_step_sql.Run.edge)
    * [temporary](#sas_lineage.translator.data_step_sql.Run.temporary)
    * [helper](#sas_lineage.translator.data_step_sql.Run.helper)
    * [over\_rows](#sas_lineage.translator.data_step_sql.Run.over_rows)
    * [lag](#sas_lineage.translator.data_step_sql.Run.lag)
    * [reset](#sas_lineage.translator.data_step_sql.Run.reset)
    * [row\_before](#sas_lineage.translator.data_step_sql.Run.row_before)
    * [total](#sas_lineage.translator.data_step_sql.Run.total)
    * [keep\_value](#sas_lineage.translator.data_step_sql.Run.keep_value)
    * [not\_in\_input](#sas_lineage.translator.data_step_sql.Run.not_in_input)
    * [check\_output](#sas_lineage.translator.data_step_sql.Run.check_output)
    * [walk](#sas_lineage.translator.data_step_sql.Run.walk)
    * [path\_condition](#sas_lineage.translator.data_step_sql.Run.path_condition)
    * [read](#sas_lineage.translator.data_step_sql.Run.read)
    * [points](#sas_lineage.translator.data_step_sql.Run.points)
    * [use](#sas_lineage.translator.data_step_sql.Run.use)
    * [could\_be\_input](#sas_lineage.translator.data_step_sql.Run.could_be_input)
    * [fill\_held](#sas_lineage.translator.data_step_sql.Run.fill_held)
    * [substitute](#sas_lineage.translator.data_step_sql.Run.substitute)
    * [is\_array\_name](#sas_lineage.translator.data_step_sql.Run.is_array_name)
    * [whole\_array](#sas_lineage.translator.data_step_sql.Run.whole_array)
    * [is\_dim\_of\_array](#sas_lineage.translator.data_step_sql.Run.is_dim_of_array)
    * [replace\_element](#sas_lineage.translator.data_step_sql.Run.replace_element)
    * [element\_name](#sas_lineage.translator.data_step_sql.Run.element_name)
    * [kind\_given](#sas_lineage.translator.data_step_sql.Run.kind_given)
    * [hold](#sas_lineage.translator.data_step_sql.Run.hold)
    * [assign](#sas_lineage.translator.data_step_sql.Run.assign)
    * [cut\_text](#sas_lineage.translator.data_step_sql.Run.cut_text)
    * [condition](#sas_lineage.translator.data_step_sql.Run.condition)
    * [one\_output](#sas_lineage.translator.data_step_sql.Run.one_output)
    * [set\_apart](#sas_lineage.translator.data_step_sql.Run.set_apart)
    * [snapshot](#sas_lineage.translator.data_step_sql.Run.snapshot)
    * [kind\_of](#sas_lineage.translator.data_step_sql.Run.kind_of)
    * [check](#sas_lineage.translator.data_step_sql.Run.check)
    * [make](#sas_lineage.translator.data_step_sql.Run.make)
    * [apply\_options](#sas_lineage.translator.data_step_sql.Run.apply_options)
    * [visible](#sas_lineage.translator.data_step_sql.Run.visible)
    * [select](#sas_lineage.translator.data_step_sql.Run.select)
    * [put\_in\_relations](#sas_lineage.translator.data_step_sql.Run.put_in_relations)
    * [columns\_to\_ensure](#sas_lineage.translator.data_step_sql.Run.columns_to_ensure)
    * [ensure\_columns](#sas_lineage.translator.data_step_sql.Run.ensure_columns)
    * [stack\_flags](#sas_lineage.translator.data_step_sql.Run.stack_flags)
    * [after\_apply](#sas_lineage.translator.data_step_sql.Run.after_apply)
    * [input\_label](#sas_lineage.translator.data_step_sql.Run.input_label)
    * [item](#sas_lineage.translator.data_step_sql.Run.item)
    * [star](#sas_lineage.translator.data_step_sql.Run.star)
    * [input\_item](#sas_lineage.translator.data_step_sql.Run.input_item)
    * [order\_from\_input](#sas_lineage.translator.data_step_sql.Run.order_from_input)
    * [from\_clause](#sas_lineage.translator.data_step_sql.Run.from_clause)
    * [input\_where](#sas_lineage.translator.data_step_sql.Run.input_where)
    * [assemble](#sas_lineage.translator.data_step_sql.Run.assemble)
  * [stack](#sas_lineage.translator.data_step_sql.stack)
* [macros](#sas_lineage.translator.macros)
  * [Unsupported](#sas_lineage.translator.macros.Unsupported)
  * [\_Goto](#sas_lineage.translator.macros._Goto)
    * [\_\_init\_\_](#sas_lineage.translator.macros._Goto.__init__)
  * [Run](#sas_lineage.translator.macros.Run)
  * [Source](#sas_lineage.translator.macros.Source)
  * [Value](#sas_lineage.translator.macros.Value)
    * [unknown](#sas_lineage.translator.macros.Value.unknown)
    * [unsettled](#sas_lineage.translator.macros.Value.unsettled)
    * [may\_be\_set](#sas_lineage.translator.macros.Value.may_be_set)
  * [Variable](#sas_lineage.translator.macros.Variable)
  * [hand\_set](#sas_lineage.translator.macros.hand_set)
  * [Problem](#sas_lineage.translator.macros.Problem)
  * [Expansion](#sas_lineage.translator.macros.Expansion)
    * [doubted](#sas_lineage.translator.macros.Expansion.doubted)
    * [ran](#sas_lineage.translator.macros.Expansion.ran)
    * [decided](#sas_lineage.translator.macros.Expansion.decided)
    * [imports](#sas_lineage.translator.macros.Expansion.imports)
    * [listed](#sas_lineage.translator.macros.Expansion.listed)
    * [absent](#sas_lineage.translator.macros.Expansion.absent)
  * [Macro](#sas_lineage.translator.macros.Macro)
    * [elsewhere](#sas_lineage.translator.macros.Macro.elsewhere)
    * [minoperator](#sas_lineage.translator.macros.Macro.minoperator)
  * [PastedLine](#sas_lineage.translator.macros.PastedLine)
    * [\_\_new\_\_](#sas_lineage.translator.macros.PastedLine.__new__)
    * [\_\_add\_\_](#sas_lineage.translator.macros.PastedLine.__add__)
  * [Out](#sas_lineage.translator.macros.Out)
    * [followed](#sas_lineage.translator.macros.Out.followed)
    * [add](#sas_lineage.translator.macros.Out.add)
    * [cut](#sas_lineage.translator.macros.Out.cut)
    * [whole\_statements](#sas_lineage.translator.macros.Out.whole_statements)
    * [tail](#sas_lineage.translator.macros.Out.tail)
  * [Held](#sas_lineage.translator.macros.Held)
    * [at](#sas_lineage.translator.macros.Held.at)
    * [ran](#sas_lineage.translator.macros.Held.ran)
    * [answered](#sas_lineage.translator.macros.Held.answered)
  * [Uncounted](#sas_lineage.translator.macros.Uncounted)
  * [is\_macro](#sas_lineage.translator.macros.is_macro)
  * [run\_time\_calls](#sas_lineage.translator.macros.run_time_calls)
  * [expand](#sas_lineage.translator.macros.expand)
  * [Expander](#sas_lineage.translator.macros.Expander)
    * [\_\_init\_\_](#sas_lineage.translator.macros.Expander.__init__)
    * [run](#sas_lineage.translator.macros.Expander.run)
    * [result](#sas_lineage.translator.macros.Expander.result)
    * [ran](#sas_lineage.translator.macros.Expander.ran)
    * [traced](#sas_lineage.translator.macros.Expander.traced)
    * [stream](#sas_lineage.translator.macros.Expander.stream)
    * [rows](#sas_lineage.translator.macros.Expander.rows)
    * [take](#sas_lineage.translator.macros.Expander.take)
    * [hold](#sas_lineage.translator.macros.Expander.hold)
    * [follow](#sas_lineage.translator.macros.Expander.follow)
    * [doubt](#sas_lineage.translator.macros.Expander.doubt)
    * [doubt\_in](#sas_lineage.translator.macros.Expander.doubt_in)
    * [copy](#sas_lineage.translator.macros.Expander.copy)
    * [single\_quote\_end](#sas_lineage.translator.macros.Expander.single_quote_end)
    * [leave\_problem](#sas_lineage.translator.macros.Expander.leave_problem)
    * [raw](#sas_lineage.translator.macros.Expander.raw)
    * [copy\_steps](#sas_lineage.translator.macros.Expander.copy_steps)
    * [filled](#sas_lineage.translator.macros.Expander.filled)
    * [named\_symdel](#sas_lineage.translator.macros.Expander.named_symdel)
    * [unknown\_argument](#sas_lineage.translator.macros.Expander.unknown_argument)
    * [percent](#sas_lineage.translator.macros.Expander.percent)
    * [label\_end](#sas_lineage.translator.macros.Expander.label_end)
    * [goto](#sas_lineage.translator.macros.Expander.goto)
    * [jump](#sas_lineage.translator.macros.Expander.jump)
    * [unknown](#sas_lineage.translator.macros.Expander.unknown)
    * [sum\_call](#sas_lineage.translator.macros.Expander.sum_call)
    * [stand\_in](#sas_lineage.translator.macros.Expander.stand_in)
    * [own\_statement](#sas_lineage.translator.macros.Expander.own_statement)
    * [written](#sas_lineage.translator.macros.Expander.written)
    * [doubt\_unsaid](#sas_lineage.translator.macros.Expander.doubt_unsaid)
    * [built\_in](#sas_lineage.translator.macros.Expander.built_in)
    * [text\_function](#sas_lineage.translator.macros.Expander.text_function)
    * [scanned](#sas_lineage.translator.macros.Expander.scanned)
    * [position](#sas_lineage.translator.macros.Expander.position)
    * [construct\_end](#sas_lineage.translator.macros.Expander.construct_end)
    * [comment\_left\_open](#sas_lineage.translator.macros.Expander.comment_left_open)
    * [statement\_end](#sas_lineage.translator.macros.Expander.statement_end)
    * [find](#sas_lineage.translator.macros.Expander.find)
    * [marked](#sas_lineage.translator.macros.Expander.marked)
    * [chosen](#sas_lineage.translator.macros.Expander.chosen)
    * [noted](#sas_lineage.translator.macros.Expander.noted)
    * [assign](#sas_lineage.translator.macros.Expander.assign)
    * [may\_set\_empty](#sas_lineage.translator.macros.Expander.may_set_empty)
    * [lose](#sas_lineage.translator.macros.Expander.lose)
    * [resolved](#sas_lineage.translator.macros.Expander.resolved)
    * [macro\_name](#sas_lineage.translator.macros.Expander.macro_name)
    * [let](#sas_lineage.translator.macros.Expander.let)
    * [declare](#sas_lineage.translator.macros.Expander.declare)
    * [settable](#sas_lineage.translator.macros.Expander.settable)
    * [define](#sas_lineage.translator.macros.Expander.define)
    * [call\_args](#sas_lineage.translator.macros.Expander.call_args)
    * [call](#sas_lineage.translator.macros.Expander.call)
    * [run\_body](#sas_lineage.translator.macros.Expander.run_body)
    * [bind](#sas_lineage.translator.macros.Expander.bind)
    * [run\_from](#sas_lineage.translator.macros.Expander.run_from)
    * [block\_end](#sas_lineage.translator.macros.Expander.block_end)
    * [do\_parts](#sas_lineage.translator.macros.Expander.do_parts)
    * [action](#sas_lineage.translator.macros.Expander.action)
    * [if\_parts](#sas_lineage.translator.macros.Expander.if_parts)
    * [either\_if](#sas_lineage.translator.macros.Expander.either_if)
    * [if\_](#sas_lineage.translator.macros.Expander.if_)
    * [fetches](#sas_lineage.translator.macros.Expander.fetches)
    * [do](#sas_lineage.translator.macros.Expander.do)
    * [whole](#sas_lineage.translator.macros.Expander.whole)
    * [truth](#sas_lineage.translator.macros.Expander.truth)
    * [reference](#sas_lineage.translator.macros.Expander.reference)
    * [one\_value](#sas_lineage.translator.macros.Expander.one_value)
    * [rescanned](#sas_lineage.translator.macros.Expander.rescanned)
    * [collapse](#sas_lineage.translator.macros.Expander.collapse)
    * [plain](#sas_lineage.translator.macros.Expander.plain)
    * [emit](#sas_lineage.translator.macros.Expander.emit)
    * [query\_text](#sas_lineage.translator.macros.Expander.query_text)
    * [note\_read](#sas_lineage.translator.macros.Expander.note_read)
    * [rows\_counted](#sas_lineage.translator.macros.Expander.rows_counted)
    * [variable](#sas_lineage.translator.macros.Expander.variable)
    * [bound\_value](#sas_lineage.translator.macros.Expander.bound_value)
    * [value\_of](#sas_lineage.translator.macros.Expander.value_of)
    * [data\_made](#sas_lineage.translator.macros.Expander.data_made)
    * [whole\_call](#sas_lineage.translator.macros.Expander.whole_call)
    * [supplied](#sas_lineage.translator.macros.Expander.supplied)
    * [exact](#sas_lineage.translator.macros.Expander.exact)
    * [literal](#sas_lineage.translator.macros.Expander.literal)
    * [one\_plain](#sas_lineage.translator.macros.Expander.one_plain)
    * [stream\_sysfunc](#sas_lineage.translator.macros.Expander.stream_sysfunc)
    * [sysfunc](#sas_lineage.translator.macros.Expander.sysfunc)
    * [dated](#sas_lineage.translator.macros.Expander.dated)
    * [function](#sas_lineage.translator.macros.Expander.function)
    * [of\_text](#sas_lineage.translator.macros.Expander.of_text)
    * [word\_place](#sas_lineage.translator.macros.Expander.word_place)
    * [year](#sas_lineage.translator.macros.Expander.year)
    * [word](#sas_lineage.translator.macros.Expander.word)
    * [argument](#sas_lineage.translator.macros.Expander.argument)
    * [coerce](#sas_lineage.translator.macros.Expander.coerce)
    * [number](#sas_lineage.translator.macros.Expander.number)
    * [intnx](#sas_lineage.translator.macros.Expander.intnx)
    * [put](#sas_lineage.translator.macros.Expander.put)
    * [number\_read](#sas_lineage.translator.macros.Expander.number_read)
    * [inputn](#sas_lineage.translator.macros.Expander.inputn)
    * [evaluate](#sas_lineage.translator.macros.Expander.evaluate)
  * [searched](#sas_lineage.translator.macros.searched)
  * [shift](#sas_lineage.translator.macros.shift)
  * [Condition](#sas_lineage.translator.macros.Condition)
    * [\_\_init\_\_](#sas_lineage.translator.macros.Condition.__init__)
    * [run](#sas_lineage.translator.macros.Condition.run)
    * [peek](#sas_lineage.translator.macros.Condition.peek)
    * [take](#sas_lineage.translator.macros.Condition.take)
    * [or\_](#sas_lineage.translator.macros.Condition.or_)
    * [and\_](#sas_lineage.translator.macros.Condition.and_)
    * [not\_](#sas_lineage.translator.macros.Condition.not_)
    * [compare](#sas_lineage.translator.macros.Condition.compare)
    * [among](#sas_lineage.translator.macros.Condition.among)
    * [sum](#sas_lineage.translator.macros.Condition.sum)
    * [product](#sas_lineage.translator.macros.Condition.product)
    * [atom](#sas_lineage.translator.macros.Condition.atom)
    * [number](#sas_lineage.translator.macros.Condition.number)
  * [table\_value\_reason](#sas_lineage.translator.macros.table_value_reason)
  * [data\_values](#sas_lineage.translator.macros.data_values)
  * [written\_tables](#sas_lineage.translator.macros.written_tables)
  * [query\_refusal](#sas_lineage.translator.macros.query_refusal)
* [branch\_calls](#sas_lineage.translator.branch_calls)
  * [copy](#sas_lineage.translator.branch_calls.copy)
* [shared](#sas_lineage.translator.shared)
  * [Template](#sas_lineage.translator.shared.Template)
  * [NotRead](#sas_lineage.translator.shared.NotRead)
    * [\_\_init\_\_](#sas_lineage.translator.shared.NotRead.__init__)
    * [code](#sas_lineage.translator.shared.NotRead.code)
  * [Ambiguous](#sas_lineage.translator.shared.Ambiguous)
  * [Library](#sas_lineage.translator.shared.Library)
    * [\_\_init\_\_](#sas_lineage.translator.shared.Library.__init__)
    * [unread](#sas_lineage.translator.shared.Library.unread)
    * [for\_program](#sas_lineage.translator.shared.Library.for_program)
    * [marking](#sas_lineage.translator.shared.Library.marking)
    * [macro\_file](#sas_lineage.translator.shared.Library.macro_file)
    * [disputed](#sas_lineage.translator.shared.Library.disputed)
    * [supplied](#sas_lineage.translator.shared.Library.supplied)
    * [in\_macro\_dir](#sas_lineage.translator.shared.Library.in_macro_dir)
    * [include\_file](#sas_lineage.translator.shared.Library.include_file)
    * [stated\_by\_name](#sas_lineage.translator.shared.Library.stated_by_name)
    * [texts\_used](#sas_lineage.translator.shared.Library.texts_used)
    * [allowed](#sas_lineage.translator.shared.Library.allowed)
  * [follow](#sas_lineage.translator.shared.follow)
  * [as\_written](#sas_lineage.translator.shared.as_written)
  * [note\_unread\_includes](#sas_lineage.translator.shared.note_unread_includes)
  * [mark](#sas_lineage.translator.shared.mark)
  * [registered](#sas_lineage.translator.shared.registered)
  * [same](#sas_lineage.translator.shared.same)
  * [macro\_files](#sas_lineage.translator.shared.macro_files)
* [sas\_sql\_text](#sas_lineage.translator.sas_sql_text)
  * [to\_sql](#sas_lineage.translator.sas_sql_text.to_sql)
  * [expand\_table\_ranges](#sas_lineage.translator.sas_sql_text.expand_table_ranges)
  * [name\_range](#sas_lineage.translator.sas_sql_text.name_range)
* [column\_text](#sas_lineage.translator.column_text)
  * [unsettled](#sas_lineage.translator.column_text.unsettled)
  * [only\_orders](#sas_lineage.translator.column_text.only_orders)
  * [by\_row\_order](#sas_lineage.translator.column_text.by_row_order)
  * [why\_unsettled](#sas_lineage.translator.column_text.why_unsettled)
  * [called](#sas_lineage.translator.column_text.called)
  * [written](#sas_lineage.translator.column_text.written)
  * [keep\_text](#sas_lineage.translator.column_text.keep_text)
  * [shown](#sas_lineage.translator.column_text.shown)
  * [unwrap](#sas_lineage.translator.column_text.unwrap)
  * [list\_names](#sas_lineage.translator.column_text.list_names)
  * [uses\_an\_sql\_name](#sas_lineage.translator.column_text.uses_an_sql_name)
  * [to\_sql](#sas_lineage.translator.column_text.to_sql)
* [statements](#sas_lineage.translator.statements)
  * [Block](#sas_lineage.translator.statements.Block)
  * [split\_statements](#sas_lineage.translator.statements.split_statements)
  * [split\_blocks](#sas_lineage.translator.statements.split_blocks)
  * [paren\_end](#sas_lineage.translator.statements.paren_end)
  * [without\_comments](#sas_lineage.translator.statements.without_comments)
  * [without\_strings](#sas_lineage.translator.statements.without_strings)
  * [is\_global](#sas_lineage.translator.statements.is_global)
  * [split\_commas](#sas_lineage.translator.statements.split_commas)
* [run\_time\_names](#sas_lineage.translator.run_time_names)
  * [may\_be\_hashed](#sas_lineage.translator.run_time_names.may_be_hashed)
* [data\_step](#sas_lineage.translator.readers.data_step)
  * [read](#sas_lineage.translator.readers.data_step.read)
* [proc\_sort](#sas_lineage.translator.readers.proc_sort)
  * [read](#sas_lineage.translator.readers.proc_sort.read)
* [proc\_freq](#sas_lineage.translator.readers.proc_freq)
  * [PRINT\_ONLY](#sas_lineage.translator.readers.proc_freq.PRINT_ONLY)
  * [Table](#sas_lineage.translator.readers.proc_freq.Table)
  * [read](#sas_lineage.translator.readers.proc_freq.read)
* [lineage\_reports](#sas_lineage.translator.readers.lineage_reports)
  * [read](#sas_lineage.translator.readers.lineage_reports.read)
* [proc\_copy](#sas_lineage.translator.readers.proc_copy)
  * [read](#sas_lineage.translator.readers.proc_copy.read)
  * [catalogs\_only](#sas_lineage.translator.readers.proc_copy.catalogs_only)
  * [whole](#sas_lineage.translator.readers.proc_copy.whole)
* [proc\_report](#sas_lineage.translator.readers.proc_report)
  * [read](#sas_lineage.translator.readers.proc_report.read)
* [proc\_transfer](#sas_lineage.translator.readers.proc_transfer)
  * [read](#sas_lineage.translator.readers.proc_transfer.read)
* [proc\_means](#sas_lineage.translator.readers.proc_means)
  * [NO\_SQL](#sas_lineage.translator.readers.proc_means.NO_SQL)
  * [PRINT\_ONLY](#sas_lineage.translator.readers.proc_means.PRINT_ONLY)
  * [Spec](#sas_lineage.translator.readers.proc_means.Spec)
  * [Output](#sas_lineage.translator.readers.proc_means.Output)
  * [Setup](#sas_lineage.translator.readers.proc_means.Setup)
    * [reads](#sas_lineage.translator.readers.proc_means.Setup.reads)
  * [read](#sas_lineage.translator.readers.proc_means.read)
* [proc\_rank](#sas_lineage.translator.readers.proc_rank)
  * [read](#sas_lineage.translator.readers.proc_rank.read)
* [proc\_transpose](#sas_lineage.translator.readers.proc_transpose)
  * [read](#sas_lineage.translator.readers.proc_transpose.read)
* [proc\_sql](#sas_lineage.translator.readers.proc_sql)
  * [read](#sas_lineage.translator.readers.proc_sql.read)
* [proc\_import](#sas_lineage.translator.readers.proc_import)
  * [read](#sas_lineage.translator.readers.proc_import.read)
* [proc\_format](#sas_lineage.translator.readers.proc_format)
  * [read](#sas_lineage.translator.readers.proc_format.read)
* [proc\_append](#sas_lineage.translator.readers.proc_append)
  * [read](#sas_lineage.translator.readers.proc_append.read)
  * [append\_from](#sas_lineage.translator.readers.proc_append.append_from)
* [proc\_datasets](#sas_lineage.translator.readers.proc_datasets)
  * [read](#sas_lineage.translator.readers.proc_datasets.read)
* [tables](#sas_lineage.translator.tables)
  * [Table](#sas_lineage.translator.tables.Table)
  * [Scan](#sas_lineage.translator.tables.Scan)
  * [clean](#sas_lineage.translator.tables.clean)
  * [scan](#sas_lineage.translator.tables.scan)
  * [read\_first](#sas_lineage.translator.tables.read_first)
  * [scan\_each](#sas_lineage.translator.tables.scan_each)
  * [unbracketed](#sas_lineage.translator.tables.unbracketed)
* [di\_job](#sas_lineage.translator.di_job)
  * [Prepared](#sas_lineage.translator.di_job.Prepared)
    * [skipped\_forms](#sas_lineage.translator.di_job.Prepared.skipped_forms)
    * [skipped](#sas_lineage.translator.di_job.Prepared.skipped)
  * [prepare](#sas_lineage.translator.di_job.prepare)
  * [\_Cleaner](#sas_lineage.translator.di_job._Cleaner)
    * [\_\_init\_\_](#sas_lineage.translator.di_job._Cleaner.__init__)
    * [text](#sas_lineage.translator.di_job._Cleaner.text)
    * [run](#sas_lineage.translator.di_job._Cleaner.run)
* [proc\_sql\_set](#sas_lineage.translator.proc_sql_set)
  * [Operator](#sas_lineage.translator.proc_sql_set.Operator)
    * [text](#sas_lineage.translator.proc_sql_set.Operator.text)
  * [Parts](#sas_lineage.translator.proc_sql_set.Parts)
  * [split](#sas_lineage.translator.proc_sql_set.split)
  * [combine](#sas_lineage.translator.proc_sql_set.combine)
  * [union\_all](#sas_lineage.translator.proc_sql_set.union_all)
* [hash\_objects](#sas_lineage.translator.hash_objects)
  * [Listed](#sas_lineage.translator.hash_objects.Listed)
    * [every](#sas_lineage.translator.hash_objects.Listed.every)
  * [dataset\_text](#sas_lineage.translator.hash_objects.dataset_text)
  * [output\_name](#sas_lineage.translator.hash_objects.output_name)
  * [made\_names](#sas_lineage.translator.hash_objects.made_names)
  * [listed](#sas_lineage.translator.hash_objects.listed)
  * [loaded\_columns](#sas_lineage.translator.hash_objects.loaded_columns)
  * [HashObject](#sas_lineage.translator.hash_objects.HashObject)
    * [keys](#sas_lineage.translator.hash_objects.HashObject.keys)
    * [loaded](#sas_lineage.translator.hash_objects.HashObject.loaded)
    * [pairs](#sas_lineage.translator.hash_objects.HashObject.pairs)
  * [read](#sas_lineage.translator.hash_objects.read)
  * [HashOutput](#sas_lineage.translator.hash_objects.HashOutput)
  * [outputs](#sas_lineage.translator.hash_objects.outputs)
* [data\_step\_parse](#sas_lineage.translator.data_step_parse)
  * [Name](#sas_lineage.translator.data_step_parse.Name)
  * [Target](#sas_lineage.translator.data_step_parse.Target)
  * [Set](#sas_lineage.translator.data_step_parse.Set)
    * [typed](#sas_lineage.translator.data_step_parse.Set.typed)
  * [Merge](#sas_lineage.translator.data_step_parse.Merge)
  * [By](#sas_lineage.translator.data_step_parse.By)
  * [Hash](#sas_lineage.translator.data_step_parse.Hash)
    * [every](#sas_lineage.translator.data_step_parse.Hash.every)
  * [Find](#sas_lineage.translator.data_step_parse.Find)
  * [Assign](#sas_lineage.translator.data_step_parse.Assign)
  * [If](#sas_lineage.translator.data_step_parse.If)
  * [Subset](#sas_lineage.translator.data_step_parse.Subset)
  * [Delete](#sas_lineage.translator.data_step_parse.Delete)
  * [Output](#sas_lineage.translator.data_step_parse.Output)
  * [Group](#sas_lineage.translator.data_step_parse.Group)
  * [MissingAll](#sas_lineage.translator.data_step_parse.MissingAll)
  * [Loop](#sas_lineage.translator.data_step_parse.Loop)
  * [Array](#sas_lineage.translator.data_step_parse.Array)
  * [Length](#sas_lineage.translator.data_step_parse.Length)
  * [Mention](#sas_lineage.translator.data_step_parse.Mention)
  * [Keep](#sas_lineage.translator.data_step_parse.Keep)
    * [bare](#sas_lineage.translator.data_step_parse.Keep.bare)
  * [Drop](#sas_lineage.translator.data_step_parse.Drop)
    * [bare](#sas_lineage.translator.data_step_parse.Drop.bare)
  * [Rename](#sas_lineage.translator.data_step_parse.Rename)
  * [Retain](#sas_lineage.translator.data_step_parse.Retain)
  * [Sum](#sas_lineage.translator.data_step_parse.Sum)
  * [Where](#sas_lineage.translator.data_step_parse.Where)
  * [Infile](#sas_lineage.translator.data_step_parse.Infile)
  * [Input](#sas_lineage.translator.data_step_parse.Input)
  * [Datalines](#sas_lineage.translator.data_step_parse.Datalines)
  * [Ignored](#sas_lineage.translator.data_step_parse.Ignored)
  * [DataStep](#sas_lineage.translator.data_step_parse.DataStep)
  * [Line](#sas_lineage.translator.data_step_parse.Line)
    * [word](#sas_lineage.translator.data_step_parse.Line.word)
    * [closes](#sas_lineage.translator.data_step_parse.Line.closes)
    * [after](#sas_lineage.translator.data_step_parse.Line.after)
    * [text](#sas_lineage.translator.data_step_parse.Line.text)
    * [source](#sas_lineage.translator.data_step_parse.Line.source)
  * [make\_line](#sas_lineage.translator.data_step_parse.make_line)
  * [parse](#sas_lineage.translator.data_step_parse.parse)
  * [Reader](#sas_lineage.translator.data_step_parse.Reader)
    * [\_\_init\_\_](#sas_lineage.translator.data_step_parse.Reader.__init__)
    * [peek](#sas_lineage.translator.data_step_parse.Reader.peek)
    * [block](#sas_lineage.translator.data_step_parse.Reader.block)
    * [statement](#sas_lineage.translator.data_step_parse.Reader.statement)
  * [held](#sas_lineage.translator.data_step_parse.held)
  * [expression](#sas_lineage.translator.data_step_parse.expression)
  * [reads\_as\_element](#sas_lineage.translator.data_step_parse.reads_as_element)
  * [columns\_read](#sas_lineage.translator.data_step_parse.columns_read)
  * [make\_line\_of](#sas_lineage.translator.data_step_parse.make_line_of)
  * [attrib\_names](#sas_lineage.translator.data_step_parse.attrib_names)
  * [parse\_array](#sas_lineage.translator.data_step_parse.parse_array)
  * [retained\_sizes](#sas_lineage.translator.data_step_parse.retained_sizes)
  * [set\_in\_every\_block](#sas_lineage.translator.data_step_parse.set_in_every_block)
* [history\_load](#sas_lineage.translator.history_load)
  * [Group](#sas_lineage.translator.history_load.Group)
    * [last](#sas_lineage.translator.history_load.Group.last)
  * [find](#sas_lineage.translator.history_load.find)
  * [read](#sas_lineage.translator.history_load.read)
  * [Closing](#sas_lineage.translator.history_load.Closing)
  * [Added](#sas_lineage.translator.history_load.Added)
* [proc\_sql\_change](#sas_lineage.translator.proc_sql_change)
  * [emptied](#sas_lineage.translator.proc_sql_change.emptied)
  * [Emptied](#sas_lineage.translator.proc_sql_change.Emptied)
    * [\_\_init\_\_](#sas_lineage.translator.proc_sql_change.Emptied.__init__)
  * [read](#sas_lineage.translator.proc_sql_change.read)
* [value\_chain](#sas_lineage.translator.value_chain)
  * [Chain](#sas_lineage.translator.value_chain.Chain)
    * [\_\_deepcopy\_\_](#sas_lineage.translator.value_chain.Chain.__deepcopy__)
  * [chain\_of](#sas_lineage.translator.value_chain.chain_of)
  * [stamp](#sas_lineage.translator.value_chain.stamp)
  * [add](#sas_lineage.translator.value_chain.add)
* [di\_lineage](#sas_lineage.translator.di_lineage)
  * [parsed\_sources](#sas_lineage.translator.di_lineage.parsed_sources)
  * [flag\_differences](#sas_lineage.translator.di_lineage.flag_differences)
  * [stub\_bad\_loaders](#sas_lineage.translator.di_lineage.stub_bad_loaders)
* [run\_time](#sas_lineage.translator.run_time)
  * [Made](#sas_lineage.translator.run_time.Made)
  * [WrittenOut](#sas_lineage.translator.run_time.WrittenOut)
    * [settled](#sas_lineage.translator.run_time.WrittenOut.settled)
    * [set\_here](#sas_lineage.translator.run_time.WrittenOut.set_here)
    * [built](#sas_lineage.translator.run_time.WrittenOut.built)
  * [written\_out](#sas_lineage.translator.run_time.written_out)
  * [\_Step](#sas_lineage.translator.run_time._Step)
    * [\_\_init\_\_](#sas_lineage.translator.run_time._Step.__init__)
    * [run](#sas_lineage.translator.run_time._Step.run)
    * [execute](#sas_lineage.translator.run_time._Step.execute)
    * [loop](#sas_lineage.translator.run_time._Step.loop)
    * [symput](#sas_lineage.translator.run_time._Step.symput)
    * [value](#sas_lineage.translator.run_time._Step.value)
    * [assign](#sas_lineage.translator.run_time._Step.assign)
  * [\_Expression](#sas_lineage.translator.run_time._Expression)
    * [\_\_init\_\_](#sas_lineage.translator.run_time._Expression.__init__)
    * [take](#sas_lineage.translator.run_time._Expression.take)
    * [next\_is](#sas_lineage.translator.run_time._Expression.next_is)
    * [joined](#sas_lineage.translator.run_time._Expression.joined)
    * [term](#sas_lineage.translator.run_time._Expression.term)
    * [call](#sas_lineage.translator.run_time._Expression.call)
    * [unread](#sas_lineage.translator.run_time._Expression.unread)
* [data\_step\_update](#sas_lineage.translator.data_step_update)
  * [read](#sas_lineage.translator.data_step_update.read)
* [dataset\_options](#sas_lineage.translator.dataset_options)
  * [DataSet](#sas_lineage.translator.dataset_options.DataSet)
    * [library](#sas_lineage.translator.dataset_options.DataSet.library)
    * [name](#sas_lineage.translator.dataset_options.DataSet.name)
    * [known\_columns](#sas_lineage.translator.dataset_options.DataSet.known_columns)
    * [columns\_after](#sas_lineage.translator.dataset_options.DataSet.columns_after)
    * [hidden](#sas_lineage.translator.dataset_options.DataSet.hidden)
    * [check](#sas_lineage.translator.dataset_options.DataSet.check)
    * [relation](#sas_lineage.translator.dataset_options.DataSet.relation)
    * [shape](#sas_lineage.translator.dataset_options.DataSet.shape)
  * [parse](#sas_lineage.translator.dataset_options.parse)
  * [harmless](#sas_lineage.translator.dataset_options.harmless)
  * [telling\_options](#sas_lineage.translator.dataset_options.telling_options)
  * [split\_options](#sas_lineage.translator.dataset_options.split_options)
  * [take\_dataset](#sas_lineage.translator.dataset_options.take_dataset)
  * [condition](#sas_lineage.translator.dataset_options.condition)
* [stand\_in](#sas_lineage.translator.stand_in)
  * [Unknown](#sas_lineage.translator.stand_in.Unknown)
    * [word](#sas_lineage.translator.stand_in.Unknown.word)
    * [call](#sas_lineage.translator.stand_in.Unknown.call)
    * [inner](#sas_lineage.translator.stand_in.Unknown.inner)
    * [may\_name](#sas_lineage.translator.stand_in.Unknown.may_name)
    * [is\_data](#sas_lineage.translator.stand_in.Unknown.is_data)
    * [marker](#sas_lineage.translator.stand_in.Unknown.marker)
    * [doubt](#sas_lineage.translator.stand_in.Unknown.doubt)
  * [unknown](#sas_lineage.translator.stand_in.unknown)
  * [ahead](#sas_lineage.translator.stand_in.ahead)
  * [is\_name](#sas_lineage.translator.stand_in.is_name)
  * [is\_dropped](#sas_lineage.translator.stand_in.is_dropped)
  * [unknown\_call](#sas_lineage.translator.stand_in.unknown_call)
  * [spelled](#sas_lineage.translator.stand_in.spelled)
  * [mask](#sas_lineage.translator.stand_in.mask)
* [context](#sas_lineage.translator.context)
  * [Context](#sas_lineage.translator.context.Context)
    * [\_\_init\_\_](#sas_lineage.translator.context.Context.__init__)
    * [make\_step](#sas_lineage.translator.context.Context.make_step)
    * [make\_steps](#sas_lineage.translator.context.Context.make_steps)
    * [record\_order](#sas_lineage.translator.context.Context.record_order)
    * [order\_of](#sas_lineage.translator.context.Context.order_of)
    * [writer\_of](#sas_lineage.translator.context.Context.writer_of)
    * [columns\_of](#sas_lineage.translator.context.Context.columns_of)
    * [written\_in](#sas_lineage.translator.context.Context.written_in)
    * [read\_later](#sas_lineage.translator.context.Context.read_later)
    * [stubbed](#sas_lineage.translator.context.Context.stubbed)
  * [step\_columns](#sas_lineage.translator.context.step_columns)
* [transpose\_columns](#sas_lineage.translator.transpose_columns)
  * [step](#sas_lineage.translator.transpose_columns.step)
  * [family](#sas_lineage.translator.transpose_columns.family)
* [program](#sas_lineage.translator.program)
  * [find\_readers](#sas_lineage.translator.program.find_readers)
  * [unclosed\_text](#sas_lineage.translator.program.unclosed_text)
  * [read\_program](#sas_lineage.translator.program.read_program)
  * [read\_program\_once](#sas_lineage.translator.program.read_program_once)
  * [no\_reader\_reason](#sas_lineage.translator.program.no_reader_reason)
* [proc\_sql\_query](#sas_lineage.translator.proc_sql_query)
  * [settle](#sas_lineage.translator.proc_sql_query.settle)
* [written\_names](#sas_lineage.translator.written_names)
  * [filled](#sas_lineage.translator.written_names.filled)
  * [may\_be](#sas_lineage.translator.written_names.may_be)
* [sysfunc\_text](#sas_lineage.translator.sysfunc_text)
  * [worked](#sas_lineage.translator.sysfunc_text.worked)
  * [compressed](#sas_lineage.translator.sysfunc_text.compressed)
  * [nth\_word](#sas_lineage.translator.sysfunc_text.nth_word)
* [steps](#sas_lineage.translator.steps)
  * [read\_as\_work](#sas_lineage.translator.steps.read_as_work)
  * [library\_of](#sas_lineage.translator.steps.library_of)
  * [Statement](#sas_lineage.translator.steps.Statement)
    * [doubted](#sas_lineage.translator.steps.Statement.doubted)
    * [listed](#sas_lineage.translator.steps.Statement.listed)
    * [import\_place](#sas_lineage.translator.steps.Statement.import_place)
    * [keyword](#sas_lineage.translator.steps.Statement.keyword)
    * [types\_rows](#sas_lineage.translator.steps.Statement.types_rows)
  * [Flag](#sas_lineage.translator.steps.Flag)
  * [TableRef](#sas_lineage.translator.steps.TableRef)
    * [working](#sas_lineage.translator.steps.TableRef.working)
    * [label](#sas_lineage.translator.steps.TableRef.label)
  * [Located](#sas_lineage.translator.steps.Located)
    * [file](#sas_lineage.translator.steps.Located.file)
    * [first\_line](#sas_lineage.translator.steps.Located.first_line)
    * [last\_line](#sas_lineage.translator.steps.Located.last_line)
    * [place](#sas_lineage.translator.steps.Located.place)
  * [History](#sas_lineage.translator.steps.History)
  * [Step](#sas_lineage.translator.steps.Step)
  * [Unknown](#sas_lineage.translator.steps.Unknown)
  * [Stub](#sas_lineage.translator.steps.Stub)
  * [Untranslated](#sas_lineage.translator.steps.Untranslated)
  * [Result](#sas_lineage.translator.steps.Result)
  * [Program](#sas_lineage.translator.steps.Program)
    * [ran](#sas_lineage.translator.steps.Program.ran)
    * [copied](#sas_lineage.translator.steps.Program.copied)
    * [hashed](#sas_lineage.translator.steps.Program.hashed)
* [sas\_functions](#sas_lineage.translator.sas_functions)
  * [program\_options](#sas_lineage.translator.sas_functions.program_options)
  * [full\_year](#sas_lineage.translator.sas_functions.full_year)
  * [Know](#sas_lineage.translator.sas_functions.Know)
    * [is\_number](#sas_lineage.translator.sas_functions.Know.is_number)
    * [is\_text](#sas_lineage.translator.sas_functions.Know.is_text)
    * [is\_date](#sas_lineage.translator.sas_functions.Know.is_date)
    * [not\_null](#sas_lineage.translator.sas_functions.Know.not_null)
    * [note](#sas_lineage.translator.sas_functions.Know.note)
  * [Function](#sas_lineage.translator.sas_functions.Function)
  * [translate](#sas_lineage.translator.sas_functions.translate)
  * [known](#sas_lineage.translator.sas_functions.known)
  * [cut\_length](#sas_lineage.translator.sas_functions.cut_length)
  * [days\_between](#sas_lineage.translator.sas_functions.days_between)
* [safe](#sas_lineage.translator.safe)
  * [Failed](#sas_lineage.translator.safe.Failed)
  * [Reading](#sas_lineage.translator.safe.Reading)
    * [\_\_init\_\_](#sas_lineage.translator.safe.Reading.__init__)
    * [\_\_enter\_\_](#sas_lineage.translator.safe.Reading.__enter__)
    * [\_\_exit\_\_](#sas_lineage.translator.safe.Reading.__exit__)
    * [read](#sas_lineage.translator.safe.Reading.read)
  * [read\_programs](#sas_lineage.translator.safe.read_programs)
  * [failed\_program](#sas_lineage.translator.safe.failed_program)
* [loader](#sas_lineage.schema_mapper.loader)
  * [ProvenanceLoader](#sas_lineage.schema_mapper.loader.ProvenanceLoader)
    * [\_\_init\_\_](#sas_lineage.schema_mapper.loader.ProvenanceLoader.__init__)
    * [connect](#sas_lineage.schema_mapper.loader.ProvenanceLoader.connect)
    * [close](#sas_lineage.schema_mapper.loader.ProvenanceLoader.close)
    * [load](#sas_lineage.schema_mapper.loader.ProvenanceLoader.load)
* [cli](#sas_lineage.schema_mapper.cli)
  * [main](#sas_lineage.schema_mapper.cli.main)
* [diff](#sas_lineage.schema_mapper.diff)
  * [generate\_diff\_report](#sas_lineage.schema_mapper.diff.generate_diff_report)
* [gaps](#sas_lineage.schema_mapper.gaps)
  * [generate\_gaps\_report](#sas_lineage.schema_mapper.gaps.generate_gaps_report)
* [odcs](#sas_lineage.schema_mapper.odcs)
  * [TableScope](#sas_lineage.schema_mapper.odcs.TableScope)
  * [table\_scopes](#sas_lineage.schema_mapper.odcs.table_scopes)
  * [route\_flag](#sas_lineage.schema_mapper.odcs.route_flag)
  * [Written](#sas_lineage.schema_mapper.odcs.Written)
  * [write\_contracts](#sas_lineage.schema_mapper.odcs.write_contracts)
* [enrich](#sas_lineage.schema_mapper.enrich)
  * [load\_owners](#sas_lineage.schema_mapper.enrich.load_owners)
  * [load\_quality\_rules](#sas_lineage.schema_mapper.enrich.load_quality_rules)
* [lineage](#sas_lineage.schema_mapper.lineage)
  * [ContractLineage](#sas_lineage.schema_mapper.lineage.ContractLineage)
    * [\_\_init\_\_](#sas_lineage.schema_mapper.lineage.ContractLineage.__init__)
    * [column](#sas_lineage.schema_mapper.lineage.ContractLineage.column)
    * [table](#sas_lineage.schema_mapper.lineage.ContractLineage.table)
* [servers](#sas_lineage.schema_mapper.servers)
  * [ServersError](#sas_lineage.schema_mapper.servers.ServersError)
  * [Server](#sas_lineage.schema_mapper.servers.Server)
  * [Servers](#sas_lineage.schema_mapper.servers.Servers)
    * [of](#sas_lineage.schema_mapper.servers.Servers.of)
  * [load\_servers](#sas_lineage.schema_mapper.servers.load_servers)

<a id="sas_lineage.provenance_input"></a>

# provenance\_input

What a command says of a provenance.json it cannot read.

<a id="sas_lineage.provenance_input.unreadable"></a>

#### unreadable

```python
def unreadable(provenance: Path, command: str) -> str
```

Return the error text for an unreadable provenance file.

**Arguments**:

- `provenance` - Path of the provenance.json file that cannot be read.
- `command` - Name of the command that cannot read the file.


**Returns**:

  Message telling the user to run sas-parse again.

<a id="sas_lineage.provenance_input.require_fed_by"></a>

#### require\_fed\_by

```python
def require_fed_by(document: dict, provenance: Path, command: str) -> None
```

Refuse provenance files whose hops lack fed_by.

A file written before each hop recorded the writes it reads has no fed_by,
so the trail cannot show what feeds each hop.

**Arguments**:

- `document` - Parsed contents of the provenance.json file.
- `provenance` - Path of the provenance.json file, named in the error.
- `command` - Name of the command that refuses the file.


**Raises**:

- `ClickException` - Raised when any hop in lineage_chain lacks fed_by.

<a id="sas_lineage.trace_export.cli"></a>

# cli

CLI entry point: provenance.json to the trace workbook.

<a id="sas_lineage.trace_export.cli.Refused"></a>

## Refused

```python
class Refused(click.ClickException)
```

One line and exit code 2.

<a id="sas_lineage.trace_export.cli.main"></a>

#### main

```python
@click.command()
@click.option(
    "--provenance",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="provenance.json written by sas-parse.",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(dir_okay=False, path_type=Path),
    help="Workbook to write (.xlsx).",
)
@click.option(
    "--library",
    "libraries",
    multiple=True,
    help="LIBREF to trace every table of. May be given again.",
)
@click.option(
    "--table",
    "tables",
    multiple=True,
    help="LIBREF.TABLE whose columns to trace. May be given again.",
)
@click.option(
    "--column",
    "columns",
    multiple=True,
    help="LIBREF.TABLE.COLUMN to trace. May be given again.",
)
def main(provenance: Path, output: Path, libraries: tuple[str, ...],
         tables: tuple[str, ...], columns: tuple[str, ...]) -> None
```

Write the trail of each final column to a workbook, a row per hop.



**Arguments**:

- `provenance` - the provenance.json file written by sas-parse to trace from
- `output` - the workbook path to write, as .xlsx
- `libraries` - LIBREF names whose every table to trace
- `tables` - LIBREF.TABLE names whose columns to trace
- `columns` - LIBREF.TABLE.COLUMN names to trace


**Raises**:

- `Refused` - when the trace would have more rows than one sheet holds

<a id="sas_lineage.trace_export.workbook"></a>

# workbook

Rows to an .xlsx that is safe to open: every string is text.

<a id="sas_lineage.trace_export.workbook.write_workbook"></a>

#### write\_workbook

```python
def write_workbook(path: Path, sheets: dict[str, tuple[tuple, list]]) -> None
```

Saves sheets of headings and rows as one Excel workbook.

**Arguments**:

- `path` - Where to write the workbook; parent folders are created if
  missing.
- `sheets` - Maps each sheet title to its (headings, rows) pair.

<a id="sas_lineage.trace_export.rows"></a>

# rows

The rows of the two sheets, from a provenance document.

The trails are `sas_lineage.trace`'s; this only names what is on them.

<a id="sas_lineage.trace_export.rows.UnknownName"></a>

## UnknownName

```python
class UnknownName(ValueError)
```

A library, table or column asked for that the estate does not have.

<a id="sas_lineage.trace_export.rows.Export"></a>

## Export

```python
class Export()
```

One document, indexed once, and the rows of any of its columns.

<a id="sas_lineage.trace_export.rows.Export.__init__"></a>

#### \_\_init\_\_

```python
def __init__(document: dict) -> None
```

Indexes a lineage document for lookup by id.

**Arguments**:

- `document` - The lineage document with tables, columns, jobs and
  statements.

<a id="sas_lineage.trace_export.rows.Export.left_out"></a>

#### left\_out

```python
def left_out() -> list[str]
```

Lists written tables the default trace does not follow.

**Returns**:

  Sorted names of the written tables that the default trace leaves
  out.

<a id="sas_lineage.trace_export.rows.Export.finals"></a>

#### finals

```python
def finals(tables: tuple, columns: tuple, libraries: tuple) -> list[str]
```

Lists the column ids to report, as asked or by default.

With nothing asked for, every column of the final tables and the last
temporary tables is reported.

**Arguments**:

- `tables` - Table names asked for, or empty.
- `columns` - Column names asked for, or empty.
- `libraries` - Library names asked for, or empty.


**Returns**:

  Column ids sorted by their full names.

<a id="sas_lineage.trace_export.rows.Export.hop_rows"></a>

#### hop\_rows

```python
def hop_rows(column: str, trail: Trail) -> list[tuple]
```

Builds one report row per hop and per Gap.

Rows run nearest first, each led by the final column's name.

**Arguments**:

- `column` - The final column id the trail is for.
- `trail` - The trail traced back from that column.


**Returns**:

  Report rows, each led by the final column's name.

<a id="sas_lineage.trace_export.rows.Export.final_row"></a>

#### final\_row

```python
def final_row(column: str, trail: Trail) -> tuple
```

Builds the summary row for one final column.

**Arguments**:

- `column` - The final column id.
- `trail` - The trail traced back from that column.


**Returns**:

  The summary row for the column, with its sources and Gaps.

<a id="sas_lineage.trace_export.rows.Export.sheets"></a>

#### sheets

```python
def sheets(tables: tuple, columns: tuple,
           libraries: tuple) -> tuple[list, list]
```

Builds the hop and final rows for the report sheets.

**Arguments**:

- `tables` - Table names asked for, or empty.
- `columns` - Column names asked for, or empty.
- `libraries` - Library names asked for, or empty.


**Returns**:

  The hop rows and the final rows, as two lists.

<a id="sas_lineage.trace_export.rows.no_statement"></a>

#### no\_statement

```python
def no_statement(reason: str | None) -> str
```

Explains in words why a hop has no Statement.

**Arguments**:

- `reason` - The reason code recorded for the hop, or None.


**Returns**:

  The reason in words, or No Statement alone when no reason is given.

<a id="sas_lineage.macro_words"></a>

# macro\_words

Macro words that nobody has to supply.

The macro words that are not a person's code to supply: SAS's own
statements and functions, and the macros SAS and DI Studio ship.

<a id="sas_lineage.macro_words.nothing_supplied"></a>

#### nothing\_supplied

```python
def nothing_supplied(name: str) -> bool
```

Report that no macro was supplied, so every name is unsupplied.

**Arguments**:

- `name` - The macro name, in lower case.


**Returns**:

  Always False.

<a id="sas_lineage.macro_words.is_sas_own"></a>

#### is\_sas\_own

```python
def is_sas_own(name: str, supplied: Callable[[str], bool]) -> bool
```

Return whether `%name` is SAS's or DI Studio's.

Such a macro has nothing to look into. `supplied` says whether we were
given a macro of a (lower case) name: one we were given is judged by its
body, whatever it is called.

**Arguments**:

- `name` - The macro name, in any case.
- `supplied` - Tells whether a macro of the given lower case name was
  supplied.


**Returns**:

  True when the macro is SAS's or DI Studio's and was not supplied.

<a id="sas_lineage.secrets"></a>

# secrets

Passwords are blanked: all writes and prints pass through `blank`.

It covers `sas-dbt` and `sas-parse`, so no file has to remember to.

<a id="sas_lineage.secrets.Place"></a>

## Place

```python
class Place(NamedTuple)
```

Where a password stands in a text.

<a id="sas_lineage.secrets.places"></a>

#### places

```python
def places(text: str) -> Iterator[Place]
```

Yields each password place in text.

Covers literal values and macro references alike. A name may also stand
inside quoted text.

**Arguments**:

- `text` - The text to search for password places.


**Yields**:

  Each Place where a password stands in the text.

<a id="sas_lineage.secrets.secret_name"></a>

#### secret\_name

```python
def secret_name(name: str) -> bool
```

Tells whether a variable name suggests a password.

**Arguments**:

- `name` - The variable name to check.


**Returns**:

  True when the name holds a password or the like.

<a id="sas_lineage.secrets.blank"></a>

#### blank

```python
def blank(text: str) -> str
```

Hides every password value in text as XXXX.

Quotes round a value stay, so a blanked string is still a string.

**Arguments**:

- `text` - The text that may hold password values.


**Returns**:

  The text with each password value replaced by XXXX.

<a id="sas_lineage.secrets.blank_all"></a>

#### blank\_all

```python
def blank_all(value: Any) -> Any
```

Hides passwords in every text of a JSON-like value.

Repeated texts are blanked once, since a document repeats them across hops.
Single-word texts are passed through, as no password pattern matches them.

**Arguments**:

- `value` - The JSON-like value, with nested dicts and lists.


**Returns**:

  A copy of the value with every text blanked.

<a id="sas_lineage.secrets.Argument"></a>

## Argument

```python
class Argument(NamedTuple)
```

An argument of a macro call, or a parameter of a definition.

<a id="sas_lineage.secrets.closing"></a>

#### closing

```python
def closing(text: str, start: int) -> int
```

Finds where a bracket opened before start closes.

**Arguments**:

- `text` - The text holding the bracket.
- `start` - The position just after the opening bracket.


**Returns**:

  The index of the matching closing bracket, or the text length if none.

<a id="sas_lineage.secrets._Variables"></a>

## \_Variables

```python
class _Variables()
```

Describes what each `texts` macro variable holds, and its scope.

A parameter holds what its own macro is given. A scope is that macro's
name, or None.

<a id="sas_lineage.secrets._Variables.__init__"></a>

#### \_\_init\_\_

```python
def __init__(texts: list[str], macros: list[tuple[str, str]]) -> None
```

Reads the macro variables and parameters the texts give.

**Arguments**:

- `texts` - The SAS texts to scan.
- `macros` - Pairs of macro name and value given from outside the texts.

<a id="sas_lineage.secrets._Variables.values"></a>

#### values

```python
def values(name: str, scope: str | None) -> list[tuple]
```

The values a name can hold in a scope.

**Arguments**:

- `name` - The variable name, in upper case.
- `scope` - The scope the name is read in, or None.


**Returns**:

  Pairs of value and the scope it was written in.

<a id="sas_lineage.secrets._Variables.starting"></a>

#### starting

```python
def starting(stem: str) -> set[str]
```

Names of variables that begin with a stem.

**Arguments**:

- `stem` - The start of the names to find, in upper case.


**Returns**:

  The known names beginning with `stem`.

<a id="sas_lineage.secrets._Variables.named"></a>

#### named

```python
def named(value: str, scope: str | None) -> set[str]
```

The variables a value can read.

The variables `value` can read.

**Arguments**:

- `value` - The text that may read variables.
- `scope` - The scope the text is in, or None.


**Returns**:

  The upper-case names the value can read, found by reference,
  indirection or pointer.

<a id="sas_lineage.secrets.KnownPasswords"></a>

## KnownPasswords

```python
class KnownPasswords()
```

The passwords a job or project states, which `blank` also blanks.

Translated or macro-resolved code can hold a value without the name that
gives it away. Here `blank` also blanks each known value inside a quoted
string.

<a id="sas_lineage.secrets.KnownPasswords.__init__"></a>

#### \_\_init\_\_

```python
def __init__(code: str, macros: Iterable[tuple[str, str]] = ()) -> None
```

Collects the passwords that code and macros state.

Only quoted values and long names are kept, so `first_pass = 'FAIL'`
does not blank every other 'FAIL'. Each value is kept in doubled-quote
forms too, since translated code may hold it either way.

**Arguments**:

- `code` - The SAS code to read.
- `macros` - Pairs of macro name and value to read too.

<a id="sas_lineage.secrets.KnownPasswords.learn"></a>

#### learn

```python
@classmethod
def learn(
    cls, texts: Iterable[str], macros: Iterable[tuple[str, str]] = ()
) -> "KnownPasswords"
```

Learns the passwords that texts and macro values state.

The passwords `texts` and the macro values state. One text is read at a
time: an unclosed comment must not hide the next.

**Arguments**:

- `texts` - The SAS texts to read, one at a time.
- `macros` - Pairs of macro name and value to read too.


**Returns**:

  A KnownPasswords holding the passwords found.

<a id="sas_lineage.secrets.KnownPasswords.together"></a>

#### together

```python
@classmethod
def together(cls, known: Iterable["KnownPasswords"]) -> "KnownPasswords"
```

Combines the passwords of several KnownPasswords.

The passwords of all of `known`.

**Arguments**:

- `known` - The KnownPasswords objects to combine.


**Returns**:

  A KnownPasswords holding the passwords of all of them.

<a id="sas_lineage.secrets.KnownPasswords.blank"></a>

#### blank

```python
def blank(text: str) -> str
```

Blanks text, then each known password that may be inside.

`blank`, then each known value that may be inside a quoted string, or
stands in a macro statement or call.

**Arguments**:

- `text` - The text to blank.


**Returns**:

  The text with the passwords blanked.

<a id="sas_lineage.secrets.KnownPasswords.scrub"></a>

#### scrub

```python
def scrub(text: str, also: Iterable[str] = ()) -> str
```

Blanks every known password in text, quoted or not.

`text` with every known value blanked, quoted or not, and each of
`also` as it is written.

**Arguments**:

- `text` - The text to blank.
- `also` - Extra strings to blank exactly as written.


**Returns**:

  The text with the known values and `also` blanked.

<a id="sas_lineage.secrets.KnownPasswords.blank_value"></a>

#### blank\_value

```python
def blank_value(value: str) -> str
```

Returns a variable's value with known values blanked.

Blanks each known value in the value, quotes or none. A number that
holds one goes whole, as a part of a number is not SQL.

**Arguments**:

- `value` - The variable's value to blank.


**Returns**:

  The value with known values blanked, or BLANK when a number holds
  one.

<a id="sas_lineage.secrets.KnownPasswords.changes_code"></a>

#### changes\_code

```python
def changes_code(sql: str) -> bool
```

Whether known values alter SQL beyond name-based blanking.

Comments are left out of the check.

**Arguments**:

- `sql` - The SQL text to check.


**Returns**:

  True if a known value is blanked in the SQL beyond what `blank`
  blanks by name.

<a id="sas_lineage.secrets.in_force"></a>

#### in\_force

```python
def in_force() -> KnownPasswords
```

Returns the passwords in force in this context.

**Returns**:

  The known passwords set by the enclosing passwords_in_force.

<a id="sas_lineage.secrets.passwords_in_force"></a>

#### passwords\_in\_force

```python
@contextmanager
def passwords_in_force(known: KnownPasswords) -> Iterator[None]
```

Applies known passwords to cut calls within a block.

Inside the block, `cut` also blanks the values of `known`. The setting is
reset on exit, even if the block raises.

**Arguments**:

- `known` - The passwords that `cut` blanks while inside the block.


**Yields**:

  Nothing; the block runs while the passwords are in force.

<a id="sas_lineage.secrets.cut"></a>

#### cut

```python
def cut(text: str,
        length: int | None,
        blanking: Callable[[str], str] | None = None) -> str
```

The first `length` characters of `text`, blanked first.

A cut through a password, or through the quote that shows it is one, leaves
a part that nothing finds. Every cut of a text for an output goes through
here.

**Arguments**:

- `text` - The text to cut.
- `length` - How many characters to keep, or None to keep all.
- `blanking` - Blanks the text; defaults to the passwords in force.


**Returns**:

  The blanked text, cut to `length` characters.

<a id="sas_lineage.secrets.blanked_in_code"></a>

#### blanked\_in\_code

```python
def blanked_in_code(sql: str) -> list[str]
```

Names in the SQL whose value blanking would change.

Comments are left out: a real column called `pass` would be hit the same
way.

**Arguments**:

- `sql` - The SQL text to check.


**Returns**:

  The sorted names whose value would be blanked in the code.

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

With a provenance.json beside the events file, the WORK trails too.



**Arguments**:

- `input_path` - OpenLineage events file written by sas-openlineage.
- `output` - Viewer data JSON to write.

<a id="sas_lineage.viewer.working"></a>

# working

The trails that end in a temporary column, which the events leave out.

They are the ones `sas-trace` shows, taken from provenance.json and shaped
as JobEvents so the viewer data reads them like any other.

<a id="sas_lineage.viewer.working.WorkTrails"></a>

## WorkTrails

```python
class WorkTrails()
```

What the temporary tables of one provenance document add.

A temporary table is shown when a trail ends in it, or it has a Gap, or
a trail shown starts in it. Where two share a name, each is named with
its job.

<a id="sas_lineage.viewer.working.WorkTrails.__init__"></a>

#### \_\_init\_\_

```python
def __init__(provenance: dict) -> None
```

Builds a view of provenance with temporaries as permanent.

Temporary tables are shaped like permanent ones, so their trails match
the rest.

**Arguments**:

- `provenance` - The provenance record of one extract run.

<a id="sas_lineage.viewer.data"></a>

# data

Shape OpenLineage JobEvents into the viewer's static data file.

<a id="sas_lineage.viewer.data.severity"></a>

#### severity

```python
def severity(reason: str | None) -> str
```

Viewer severity of a flag reason.

Unknown or missing reasons count as warnings.

**Arguments**:

- `reason` - the flag's reason, or None when it has none


**Returns**:

  The level the viewer shows: error, info or warning.

<a id="sas_lineage.viewer.data._Facets"></a>

## \_Facets

```python
class _Facets()
```

Collects flags and per-dataset field facts from the event facets.

<a id="sas_lineage.viewer.data._Facets.__init__"></a>

#### \_\_init\_\_

```python
def __init__() -> None
```

Create empty collections for the viewer's facets.

<a id="sas_lineage.viewer.data._Facets.work"></a>

#### work

```python
def work(trails: WorkTrails) -> None
```

Attach temporary-table Gaps to the fields showing them.

**Arguments**:

- `trails` - the working trails whose Gaps are placed

<a id="sas_lineage.viewer.data._Facets.flag"></a>

#### flag

```python
def flag(flag_id: str, reason: str | None = None, **more: str) -> str
```

Record a flag once, keeping a known reason.

A later call that brings a reason fills in a flag stored without one.

**Arguments**:

- `flag_id` - the id of the flag
- `reason` - why the flag was raised, or None
- `**more` - extra fields such as ref or context


**Returns**:

  The flag id, for use in field and node lists.

<a id="sas_lineage.viewer.data._Facets.field"></a>

#### field

```python
def field(ds_id: str, name: str) -> dict
```

Get or create a column's record on a dataset.

**Arguments**:

- `ds_id` - the node id of the dataset
- `name` - the column name


**Returns**:

  The column's record, created empty if it is new.

<a id="sas_lineage.viewer.data._Facets.job"></a>

#### job

```python
def job(event: dict) -> None
```

Record a job's flows, flags, statements and Gaps.

**Arguments**:

- `event` - one extract event, with the job's facets

<a id="sas_lineage.viewer.data._Facets.gap"></a>

#### gap

```python
def gap(gap: dict, job_id: str) -> None
```

Record a Gap once and link it to what it breaks.

Its id goes on each column whose trail it breaks, or on the table when
no column of it is known.

**Arguments**:

- `gap` - the Gap as the job's facet gives it
- `job_id` - the node id of the job that reports the Gap

<a id="sas_lineage.viewer.data._Facets.described"></a>

#### described

```python
def described(ds: dict) -> None
```

Take a read table's field facts, not its lineage.

**Arguments**:

- `ds` - a dataset the job reads, with its facets

<a id="sas_lineage.viewer.data._Facets.dataset"></a>

#### dataset

```python
def dataset(ds: dict, job_id: str) -> None
```

Record a written dataset's fields, lineage and flags.

**Arguments**:

- `ds` - a dataset the job writes, with its facets
- `job_id` - the node id of the job that writes it

<a id="sas_lineage.viewer.data.build_viewer_data"></a>

#### build\_viewer\_data

```python
def build_viewer_data(events: list[dict],
                      max_depth: int = MAX_DEPTH,
                      provenance: dict | None = None) -> dict
```

Build nodes, edges, search index and reach lists.

Reach lists hold [node id, hops] up to max_depth each way, so the page only
filters by the chosen depth. With the provenance the events came from, the
trails ending in temporary tables are added and marked.

**Arguments**:

- `events` - extract events, one per job run
- `max_depth` - the furthest number of hops each way that reach lists keep
- `provenance` - the provenance the events came from, or None


**Returns**:

  A dict with flags, gaps, flows, statements, columns, nodes, edges,
  search, reach and default_focus.

<a id="sas_lineage.dbt_project.join"></a>

# join

Several programs, one project.

A table that a program of the folder writes is made by a model, and a read
of it in any other program is a `ref()` to that model; any other table is a
source. Nothing here looks at the order of the files: the programs are put
in an order of their own text first, so renaming files changes nothing.

Before anything is written, this settles three things that would stop dbt
(two models of one name, a loop) or give wrong rows without a word:

- a program that reads a table before it writes it, when another program
  writes it too, reads a version the code does not settle: a Stub;
- a table with several writers is the rows of all of them added together
  when every writer appends and none has a key, and otherwise one Stub that
  names every writer;
- tables that read each other in a loop are each a Stub that names the loop.

It changes the programs it is given: reads are rebound across programs,
and a step that reads an unsettled version is replaced by a Stub.

<a id="sas_lineage.dbt_project.join.Added"></a>

## Added

```python
@dataclass(eq=False)
class Added(Step)
```

The rows of every writer of a table, added together.

No writer matches rows on a key, so the rows of all of them make up the
table.

<a id="sas_lineage.dbt_project.join.Added.place"></a>

#### place

```python
@property
def place() -> str
```

The places of the writers, joined with a semicolon.

Each place is the program file and line the writer comes from.

<a id="sas_lineage.dbt_project.join.WritersStub"></a>

## WritersStub

```python
@dataclass(eq=False)
class WritersStub(Stub)
```

The one Stub for a table written by several programs, or in a loop.

It names every writer.

<a id="sas_lineage.dbt_project.join.WritersStub.place"></a>

#### place

```python
@property
def place() -> str
```

The places of the writers, joined with a semicolon.

Each place is the program file and line the writer comes from.

<a id="sas_lineage.dbt_project.join.Note"></a>

## Note

```python
@dataclass(frozen=True)
class Note()
```

One line of the report's part on several writers and loops.

`kind` says which part; `table` names the table; `text` is the line.

<a id="sas_lineage.dbt_project.join.Joined"></a>

## Joined

```python
@dataclass
class Joined()
```

What `fold` needs from the joining.

`resolved` says what makes each permanent table, in the order the
tables first appear; `extra` are the steps made here, which no program
holds; `retired` are writers that no longer have a model of their own,
with the reason; `rank` is an order in which a model comes after every
model it refs.

<a id="sas_lineage.dbt_project.join.join"></a>

#### join

```python
def join(programs: list[Program]) -> Joined
```

Settle how each permanent table is made, across the programs.

**Arguments**:

- `programs` - The programs of the folder. They are changed in place.


**Returns**:

  The joining: what makes each table, the extra steps, the retired
  writers, the order of the models and the notes for the report.

<a id="sas_lineage.dbt_project.cli"></a>

# cli

`sas-dbt`: a folder of SAS in, a dbt project out.

<a id="sas_lineage.dbt_project.cli.main"></a>

#### main

```python
@click.command()
@click.option(
    "--code-dir",
    required=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of SAS programs; one folder makes one dbt project.",
)
@click.option(
    "--output",
    required=True,
    type=click.Path(file_okay=False, path_type=Path),
    help="Folder to write the dbt project to.",
)
@click.option(
    "--time-limit",
    default=DEFAULT_TIME_LIMIT,
    show_default=True,
    type=click.FloatRange(min=0, min_open=True),
    help="Seconds one program may take to read; a program that passes it "
    "becomes a Stub for each table it writes.",
)
@click.option(
    "--macro-dir",
    "macro_dirs",
    multiple=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of shared macros, searched in the order given; repeatable.",
)
@click.option(
    "--log-dir",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of SAS logs, laid out like the code; a log run with "
    "MPRINT, MLOGIC and SYMBOLGEN is checked against the macro work. It "
    "adds flags and evidence in Stubs, and never changes a model.",
)
@click.option(
    "--metadata-run",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="A promoted metadata run folder. Its output tables say which "
    "tables a DI job has as targets; the report lists each job whose "
    "code disagrees. No model is dropped for it.",
)
def main(code_dir: Path, output: Path, time_limit: float,
         macro_dirs: tuple[Path, ...], log_dir: Path | None,
         metadata_run: Path | None) -> None
```

Write a dbt project from the SAS programs in CODE_DIR.



A run rewrites the generated files and keeps any that were edited by
hand, so a second run over the same output does not lose work.

**Arguments**:

- `code_dir` - Folder of SAS programs; one folder makes one project.
- `output` - Folder to write the dbt project to.
- `time_limit` - Seconds one program may take to read.
- `macro_dirs` - Folders of shared macros, searched in the order given.
- `log_dir` - Folder of SAS logs laid out like the code, or None.
- `metadata_run` - A promoted metadata run folder, or None.

<a id="sas_lineage.dbt_project.cli.say"></a>

#### say

```python
def say(text: str) -> None
```

Print a line to the screen with passwords blanked.

This is the output the command line uses, so a password found by name
does not show on the terminal.

**Arguments**:

- `text` - The line to show.

<a id="sas_lineage.dbt_project.cli.quiet"></a>

#### quiet

```python
@contextmanager
def quiet() -> Iterator[None]
```

Keep warnings and library logging off the screen while it runs.

Logging is switched back on when the block ends, even when it fails,
so only this command's own output is shown.

**Yields**:

  Nothing; the block runs with the warnings and logging off.

<a id="sas_lineage.dbt_project.cli.convert"></a>

#### convert

```python
def convert(code_dir: Path,
            output: Path,
            time_limit: float = DEFAULT_TIME_LIMIT,
            echo: Callable[[str], None] = say,
            reader: Reader = read_program,
            macro_dirs: tuple[Path, ...] = (),
            log_dir: Path | None = None,
            metadata_run: Path | None = None) -> Plan
```

Write the dbt project for the SAS programs in `code_dir`.

Read every program, write the project and `report.md`, and report
the counts through `echo`. Passwords are learned first and blanked
from everything shown or written, so a known value never reaches the
report or a model.

**Arguments**:

- `code_dir` - Folder of SAS programs; one folder makes one project.
- `output` - Folder to write the dbt project to.
- `time_limit` - Seconds one program may take to read.
- `echo` - Receives each line of the screen report.
- `reader` - Reads one program from its file name and source text.
- `macro_dirs` - Folders of shared macros, searched in the order given.
- `log_dir` - Folder of SAS logs laid out like the code, or None.
- `metadata_run` - A promoted metadata run folder, or None.


**Returns**:

  The plan the project was written from.

<a id="sas_lineage.dbt_project.passwords"></a>

# passwords

The passwords that a project's programs state.

They are learned the way `sas-parse` learns those of a job. A project mixes
its programs in shared files, so `sas-dbt` blanks them all everywhere.

<a id="sas_lineage.dbt_project.passwords.learn"></a>

#### learn

```python
def learn(programs: dict[str, str], code_dir: Path, macro_dirs: tuple[Path,
                                                                      ...],
          log_dir: Path | None) -> KnownPasswords
```

Learn every password the project's programs state.

The code, the log, and the shared macro and `%include` files of each
program are read together, so a password stated in any of them is
blanked in all of them.

**Arguments**:

- `programs` - A mapping from program file to its SAS code.
- `code_dir` - The folder that holds the programs and their includes.
- `macro_dirs` - The folders that hold the shared macro files.
- `log_dir` - The folder that holds each program's log, or None when
  the project has no logs.


**Returns**:

  The passwords learned from the programs, their logs and includes.

<a id="sas_lineage.dbt_project.history"></a>

# history

A table of versions, written as an `incremental` merge.

The rows the model makes are the versions SAS closes, with their end and
flag as SAS sets them, and the versions it adds, with keys that continue
from the highest the table holds, in the order the code gives. A merge on
the surrogate key changes the first and adds the second, and nothing else in
the table moves: a row whose source row is not there, or is not changed, is
not in the model's rows at all. The table is read as `{{ this }}`, so it is
the model's own columns that are written, never a `*`.

<a id="sas_lineage.dbt_project.history.build"></a>

#### build

```python
def build(model: Model, cte: Callable[[str, exp.Select], str]) -> Incremental
```

Write the history load of a model.

The model's rows are the versions SAS closes and the versions it adds,
merged on the surrogate key into the table as it stands.

**Arguments**:

- `model` - The model, whose step is a history table.
- `cte` - Writes a working query as a CTE of the model, and returns the
  CTE's text.


**Returns**:

  The merge configuration and the ending of the model.


**Raises**:

- `ValueError` - A column name needs quotes, or the source does not give
  the key or a column the table holds.

<a id="sas_lineage.dbt_project.text"></a>

# text

Words the parts share.

<a id="sas_lineage.dbt_project.text.origin"></a>

#### origin

```python
def origin(step: Step | Stub) -> str
```

Return the place in the SAS source where a step sits.

**Arguments**:

- `step` - The translated step or Stub whose origin is wanted.


**Returns**:

  The place the step has in its source file.

<a id="sas_lineage.dbt_project.text.fault"></a>

#### fault

```python
def fault(error: Exception) -> str
```

Return a one-line description of an error, naming its class.

A report line says what went wrong and where, without a traceback
that a reader has to unpick.

**Arguments**:

- `error` - The exception that stopped the work.


**Returns**:

  The class name of the error, a colon, and its message.

<a id="sas_lineage.dbt_project.parts.readme"></a>

# readme

README.md: the sections in `templates/readme/`, in name order.

<a id="sas_lineage.dbt_project.parts.readme.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Write the README from its sections.

**Arguments**:

- `plan` - The plan, which gives the project name.


**Returns**:

  The README, with `{project}` replaced by the project name.

<a id="sas_lineage.dbt_project.parts.warehouses"></a>

# warehouses

One query text for both warehouses.

A tree is printed for DuckDB and for BigQuery. Where the two differ the text
cannot be one, so what differs has to be a macro of the project, which each
warehouse fills in itself: a call of one is written as Jinja, and the types
are dbt's own. What still differs after that is reported, so that it is
flagged and never left to fail on the warehouse that was not run.

<a id="sas_lineage.dbt_project.parts.warehouses.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Return no files, as this part only shapes query text.

The writer asks every part for its files, and this part has none.

**Arguments**:

- `plan` - The folded plan, which this part does not need.


**Returns**:

  An empty mapping.

<a id="sas_lineage.dbt_project.parts.warehouses.to_macros"></a>

#### to\_macros

```python
def to_macros(tree: exp.Expression) -> exp.Expression
```

Return a copy with SAS functions and types written as Jinja.

A copy with the types and the macro calls of the SAS functions
written as Jinja, so that it prints the same on both warehouses.

**Arguments**:

- `tree` - The expression tree to copy; it is not changed.


**Returns**:

  The copy, with its types, macro calls, set sides and stars written as
  Jinja or macro calls.

<a id="sas_lineage.dbt_project.parts.warehouses.moved"></a>

#### moved

```python
def moved(tree: exp.Expression) -> list[str]
```

List the renamed columns that BigQuery puts in another place.

Where BigQuery gives the columns in another order than DuckDB: a
`* rename` puts the renamed columns last, as BigQuery has no rename and
the macro leaves them out of the star and adds them again.

**Arguments**:

- `tree` - The expression tree to search for stars.


**Returns**:

  One note for each star with a rename, naming the renamed columns.

<a id="sas_lineage.dbt_project.parts.warehouses.printed"></a>

#### printed

```python
def printed(tree: exp.Expression, dialect: str = "duckdb") -> str
```

Print a tree as query text, with the macros written in.

**Arguments**:

- `tree` - The expression tree to print. It is not changed.
- `dialect` - The `sqlglot` dialect to print in.


**Returns**:

  The pretty-printed query text, with the set side macro written in.

<a id="sas_lineage.dbt_project.parts.warehouses.differences"></a>

#### differences

```python
def differences(tree: exp.Expression) -> list[str]
```

List the smallest parts that print differently on the two warehouses.

What prints differently on BigQuery than on DuckDB, once the macros
are written: the smallest parts that differ, as DuckDB and BigQuery
print them.

**Arguments**:

- `tree` - The expression tree to compare. It is not changed.


**Returns**:

  One note per differing part, showing its DuckDB and BigQuery text.

<a id="sas_lineage.dbt_project.parts.static"></a>

# static

Files that do not depend on the programs.

They are copied from `templates/static/`, so a new macro or setting is a
new file there.

<a id="sas_lineage.dbt_project.parts.static.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Return every file under the static templates folder, with its path.

The plan is not read: these files are the same for every project. It
is in the signature so that each part has the same shape.

**Arguments**:

- `plan` - The folded plan, unused here.


**Returns**:

  A mapping from project path, with folders as slashes, to the text
  of each template file.

<a id="sas_lineage.dbt_project.parts.staging"></a>

# staging

Sources and their staging views.

There is one view per source table, with the columns the programs name.

<a id="sas_lineage.dbt_project.parts.staging.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Return the source and staging files for every library in the plan.

Each library gets a sources file. Its tables that have a view get a
models file and one SQL file for each view.

**Arguments**:

- `plan` - The folded plan whose staging tables are written.


**Returns**:

  A mapping from project path to the text of that file.

<a id="sas_lineage.dbt_project.parts.report"></a>

# report

report.md: what was built and what is left to do, counts first.

<a id="sas_lineage.dbt_project.parts.report.counts"></a>

#### counts

```python
def counts(plan: Plan) -> dict[str, int]
```

Count what the report shows at its top and on the screen.

**Arguments**:

- `plan` - The plan whose programs, steps and notes are counted.


**Returns**:

  Each count by its name, from the number of programs to the number of
  sources to load.

<a id="sas_lineage.dbt_project.parts.report.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Write the report file.

**Arguments**:

- `plan` - The plan to report on.


**Returns**:

  The report, as the only file.

<a id="sas_lineage.dbt_project.parts.report.render"></a>

#### render

```python
def render(plan: Plan, settled: Settled | None = None) -> str
```

Write the whole report as Markdown.

**Arguments**:

- `plan` - The plan to report on.
- `settled` - What the earlier run left on disk, when there was one.


**Returns**:

  The report, ending in a newline.

<a id="sas_lineage.dbt_project.parts.report.date_columns"></a>

#### date\_columns

```python
def date_columns(plan: Plan) -> list[str]
```

List the columns of outside tables that a step treats as dates.

These are the arguments of a date function or a date format. The
warehouse's own type is not changed; this is for a person to check it is
one.

**Arguments**:

- `plan` - The plan whose steps are searched.


**Returns**:

  Each column as its table's label and the column name, sorted without
  regard to case.

<a id="sas_lineage.dbt_project.parts.report.rerun_lines"></a>

#### rerun\_lines

```python
def rerun_lines(settled: Settled) -> list[str]
```

Write the screen's version of the section above.

**Arguments**:

- `settled` - What the earlier run left on disk.


**Returns**:

  One line per file that was left alone.

<a id="sas_lineage.dbt_project.parts.marts"></a>

# marts

One mart per target.

Refs are in CTEs at the top, and the last line is `select * from final`.

<a id="sas_lineage.dbt_project.parts.marts.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Write the SQL of every mart, and the YAML that describes them.

A mart that cannot be written becomes a model that fails a build, so the
fault is recorded in the plan.

**Arguments**:

- `plan` - The plan with the models.


**Returns**:

  The model files and the marts' YAML, or no files when there are no
  models.

<a id="sas_lineage.dbt_project.parts.unique_by"></a>

# unique\_by

The tests a step needs on a table it reads.

`unique_by` is used when its rows must not repeat some columns and the code
does not prove it (PROC TRANSPOSE, merge, hash look-up), and
`shares_no_column` when a merge does not name the table's columns. A test
sits on the model the step reads, or on the staging view of a table read
from outside, so a failure stops everything that reads it.

<a id="sas_lineage.dbt_project.parts.unique_by.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Return the test macros and the YAML that places each test.

A step's unique and apart tests are placed on the model it reads, and
each macro file is written only when a test uses it.

**Arguments**:

- `plan` - The folded plan whose steps name the tables they need tested.


**Returns**:

  A mapping from project path to the text of each macro file and each
  model file that holds tests. It is empty when no test is needed.

<a id="sas_lineage.dbt_project.parts.formats"></a>

# formats

The seed `sas_formats`, when a program uses a format it never defines.

It has headers only, in the layout `proc format cntlout=` exports, for the
user to drop their export into. A test names every format the project uses
that the seed lacks.

<a id="sas_lineage.dbt_project.parts.formats.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Write the `sas_formats` seed and its test.

**Arguments**:

- `plan` - The plan with the programs.


**Returns**:

  The seed CSV and its YAML, or no files when no format is used.

<a id="sas_lineage.dbt_project.parts.stubs"></a>

# stubs

One model per Stub.

Its header says why and what it touches, then the SAS. Its only statement is
`select error(...)`, so a build fails it and skips whatever needs it.

<a id="sas_lineage.dbt_project.parts.stubs.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Return the model and its YAML for every Stub in the plan.

A Stub whose model cannot be written is still given a model that
fails the build, and the fault is recorded in the plan for the report.

**Arguments**:

- `plan` - The folded plan whose Stubs are written.


**Returns**:

  A mapping from project path to the text of each model and its YAML.

<a id="sas_lineage.dbt_project.parts.stubs.needed_by"></a>

#### needed\_by

```python
def needed_by(plan: Plan, stub: Stub) -> list[str]
```

Models, Stubs and skipped steps that need what `stub` writes.

The search also follows working tables and earlier versions of a table,
which have no model of their own.

**Arguments**:

- `plan` - The folded plan that holds the programs, models and Stubs.
- `stub` - The Stub whose output is followed downstream.


**Returns**:

  The names of the models and Stubs that need the output, then the
  labels of the skipped steps that need it, each marked as skipped.

<a id="sas_lineage.dbt_project.parts.stubs.waits_for"></a>

#### waits\_for

```python
def waits_for(plan: Plan, step: Step | Stub) -> list[str]
```

Return the Stubs nearest upstream of a step.

The search follows every step between, models and working tables alike.

**Arguments**:

- `plan` - The folded plan whose names give each Stub its model name.
- `step` - The step or Stub whose inputs are followed upstream.


**Returns**:

  The sorted model names of the nearest Stubs upstream of the step.

<a id="sas_lineage.dbt_project.parts.carried"></a>

# carried

The macros the models that carry on from rows their table already holds use.

These are `on_duckdb`, and `load_before`, which puts `sas_check/before/*.csv`
into the tables as they stood before the run.

<a id="sas_lineage.dbt_project.parts.carried.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Write the macros for the carried models.

**Arguments**:

- `plan` - The plan with the models.


**Returns**:

  The two macro files, or no files when no model carries on.

<a id="sas_lineage.dbt_project.parts.settings"></a>

# settings

dbt_project.yml and profiles.yml.

<a id="sas_lineage.dbt_project.parts.settings.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Write the dbt project file and the profiles file.

**Arguments**:

- `plan` - The plan, which gives the project name.


**Returns**:

  The text of `dbt_project.yml` and of `profiles.yml`.

<a id="sas_lineage.dbt_project.parts.variables"></a>

# variables

The variables that macro code sets by hand, with their defaults.

The defaults go in `dbt_project.yml`. The run clock has none: its default
is today.

<a id="sas_lineage.dbt_project.parts.variables.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Return the `dbt_project.yml` vars that the programs fix by default.

A variable is written only when every program that sets it gives the
same default, so one file never holds two values for one name.

**Arguments**:

- `plan` - The folded plan whose programs declare the variables.


**Returns**:

  A mapping holding `dbt_project.yml` with the chosen vars, or an
  empty mapping when no variable has one default.

<a id="sas_lineage.dbt_project.parts.seeds"></a>

# seeds

Typed-in rows that several models read, as one seed each.

Each seed is a CSV of the rows and a YAML that types its columns.

<a id="sas_lineage.dbt_project.parts.seeds.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Write one seed CSV per typed-in table, and the YAML that types them.

**Arguments**:

- `plan` - The plan with the seeds.


**Returns**:

  The seed CSVs, and the seeds' YAML when there is any seed.

<a id="sas_lineage.dbt_project.parts.shared_macros"></a>

# shared\_macros

The shared macros that were kept as dbt macros, one file each.

<a id="sas_lineage.dbt_project.parts.shared_macros.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Return the dbt macro file for each shared macro the programs use.

The macros are kept as dbt macros, so a reader finds the same code
the SAS programs call, one file for each macro.

**Arguments**:

- `plan` - The folded plan whose programs draw on the shared macros.


**Returns**:

  A mapping from project path to the text of that macro file.

<a id="sas_lineage.dbt_project.parts.sas_check"></a>

# sas\_check

The `matches_sas` test on every mart, switched on for DuckDB only.

<a id="sas_lineage.dbt_project.parts.sas_check.sas_name"></a>

#### sas\_name

```python
def sas_name(plan: Plan, model: Model) -> str
```

The name a model's file has in `sas_check/expected` and `before`.

A SAS name shared by two models is replaced by the model's dbt name.

**Arguments**:

- `plan` - The plan with the models.
- `model` - The model whose file name is wanted.


**Returns**:

  The name the model's file is known by.

<a id="sas_lineage.dbt_project.parts.sas_check.files"></a>

#### files

```python
def files(plan: Plan) -> dict[str, str]
```

Write the `matches_sas` test for every mart.

**Arguments**:

- `plan` - The plan with the models.


**Returns**:

  The marts' YAML, or no files when there are no models.

<a id="sas_lineage.dbt_project.formatting"></a>

# formatting

Run SQLFluff's fix over the generated models.

It uses the project's own `.sqlfluff` and macros, so `sqlfluff lint` on the
project finds nothing.

<a id="sas_lineage.dbt_project.formatting.format_models"></a>

#### format\_models

```python
def format_models(
        files: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]
```

Fix every `.sql` model with SQLFluff.

Each model SQLFluff could not format is returned as written: SQLFluff
gives it back unchanged without saying so, so the reason is recorded here.

**Arguments**:

- `files` - The project's files, by path in the project.


**Returns**:

  The files with every `.sql` model fixed, and `{path: why}` for each
  model SQLFluff could not format.

<a id="sas_lineage.dbt_project.rerun"></a>

# rerun

Writing a project on top of an earlier run without losing anyone's work.

`sas_dbt_record.json` holds the hash of each file as `sas-dbt` wrote it. A
file is replaced or removed only while it still matches, so whatever a
person edited, or a file that was there before the first run, stays.

<a id="sas_lineage.dbt_project.rerun.Kept"></a>

## Kept

```python
@dataclass
class Kept()
```

A file left as it is, and what `sas-dbt` would have put there.

The diff says how the file would have differed from the new output.

<a id="sas_lineage.dbt_project.rerun.Settled"></a>

## Settled

```python
@dataclass
class Settled()
```

What a run did to files that were already there.

Each list records one kind of change, so the report can name them.

<a id="sas_lineage.dbt_project.rerun.Settled.count"></a>

#### count

```python
@property
def count() -> int
```

Count the files that need a person's attention.

**Returns**:

  The number of edited, foreign, orphan, shadowed and unsafe files.

<a id="sas_lineage.dbt_project.rerun.Settled.kept"></a>

#### kept

```python
@property
def kept() -> int
```

Count the files on disk that this run left as they were.

These are files that the run had a use for the path of.

**Returns**:

  The number of edited, foreign and orphan files.

<a id="sas_lineage.dbt_project.rerun.Record"></a>

## Record

```python
@dataclass
class Record()
```

What `sas-dbt` wrote last time, by path and hash.

**Attributes**:

- `files` - The hash of each file as it was last written.
- `folders` - The folders that `sas-dbt` created.
- `pending` - The hash of each file a run was writing when it stopped.
- `unusable` - True when the record exists but cannot be read.

<a id="sas_lineage.dbt_project.rerun.Record.ours"></a>

#### ours

```python
def ours(path: str) -> set[str]
```

Return the hashes that `sas-dbt` may have written at a path.

**Arguments**:

- `path` - The project path of the file.


**Returns**:

  The recorded and pending hashes of the path, without empty ones.

<a id="sas_lineage.dbt_project.rerun.Record.knows"></a>

#### knows

```python
def knows(path: str) -> bool
```

Return whether the record has any entry for a path.

**Arguments**:

- `path` - The project path of the file.


**Returns**:

  True when the path is recorded or pending.

<a id="sas_lineage.dbt_project.rerun.digest"></a>

#### digest

```python
def digest(data: bytes) -> str
```

Return the SHA-256 hash of a file, ignoring line-ending differences.

Line endings git changes on Windows are not part of the hash.

**Arguments**:

- `data` - The bytes of the file.


**Returns**:

  The hexadecimal hash of the file with CRLF read as LF.

<a id="sas_lineage.dbt_project.rerun.put"></a>

#### put

```python
def put(path: Path, data: bytes) -> None
```

Replace a file with new bytes through a temporary file beside it.

Write beside the target, then rename: a stopped run leaves a whole
file or the old one.

**Arguments**:

- `path` - The file to replace.
- `data` - The new contents of the file.

<a id="sas_lineage.dbt_project.rerun.settle"></a>

#### settle

```python
def settle(output: Path,
           files: dict[str, str],
           known: KnownPasswords = NONE_KNOWN) -> Settled
```

Write the project files into a folder, keeping anyone's own work.

Write `files` into `output` (all but the report) where that is safe,
passwords blanked.

**Arguments**:

- `output` - The folder to write the project into.
- `files` - The text of each project file, by path.
- `known` - The passwords to blank out of the text.


**Returns**:

  What the run wrote, kept, removed and could not write.

<a id="sas_lineage.dbt_project.rerun.report_name"></a>

#### report\_name

```python
def report_name(output: Path) -> str | None
```

Return the file name for the report in a folder.

Where the report goes: `report.md` unless a person's file or folder
is there, then `sas_dbt_report.md`; `None` when both are taken.

**Arguments**:

- `output` - The folder that will hold the report.


**Returns**:

  The report's file name, or None when both names are taken.

<a id="sas_lineage.dbt_project.rerun._Run"></a>

## \_Run

```python
class _Run()
```

One write of a project into a folder, from classifying to saving.

Each file is sorted into write, keep or remove, then the changes are
applied and the record is saved.

<a id="sas_lineage.dbt_project.rerun._Run.__init__"></a>

#### \_\_init\_\_

```python
def __init__(output: Path, files: dict[str, str],
             known: KnownPasswords) -> None
```

Prepare a run: the wanted files, hashes and the record on disk.

**Arguments**:

- `output` - The folder to write the project into.
- `files` - The text of each project file, by path.
- `known` - The passwords to blank out of the text.

<a id="sas_lineage.dbt_project.rerun._Run.go"></a>

#### go

```python
def go() -> Settled
```

Run every step of the write and return what was done.

**Returns**:

  What the run wrote, kept, removed and could not write.

<a id="sas_lineage.dbt_project.targets"></a>

# targets

What a metadata run says about the tables each job writes.

<a id="sas_lineage.dbt_project.targets.run_outputs"></a>

#### run\_outputs

```python
def run_outputs(folder: Path) -> dict[str, set[tuple[str, str]]]
```

Return the output tables the metadata run lists for each job.

Names are lower-cased so that a job is matched to its program by stem
whatever the case of either.

**Arguments**:

- `folder` - The folder that holds the metadata run.


**Returns**:

  A mapping from lower-cased job name to the set of
  (library, table) pairs that the job writes.

<a id="sas_lineage.dbt_project.targets.notes"></a>

#### notes

```python
def notes(program: Program,
          listed: dict[str, set[tuple[str, str]]] | None) -> list[str]
```

Where the code and the metadata run disagree on a job's targets.

A table the run lists is a target; the code decides how it is built,
so a difference is reported and no model is dropped.

**Arguments**:

- `program` - The translated program of one job.
- `listed` - The run's outputs from `run_outputs`, or None when the run
  was not read.


**Returns**:

  One note for each disagreement, or a single note when the run does
  not list the job at all.

<a id="sas_lineage.dbt_project.variables"></a>

# variables

The dbt variables that macro code makes.

The number that stands for a variable in a model is replaced by its
`{{ var(...) }}`.

<a id="sas_lineage.dbt_project.variables.substitute"></a>

#### substitute

```python
def substitute(files: dict[str, str], plan: Plan) -> dict[str, str]
```

Replace each sentinel number with its dbt variable, file by file.

A model gets the dbt variable; a Stub's comment and the report, which
a person reads, get the name the SAS wrote.

**Arguments**:

- `files` - The project files, as a mapping from path to text, before
  the variables are put in.
- `plan` - The folded plan whose programs declare the variables.


**Returns**:

  The same mapping, with each sentinel replaced in the text where it
  stands. Files are returned as they were when no variable exists.

<a id="sas_lineage.dbt_project.describe"></a>

# describe

What a step does, in words a CTE can be named with.

A name is read off the query: a grouping by columns, a join with a table, a
calculated column, a filter, a choice of columns. Candidates come from the
plainest to the most specific; the caller takes the first not yet in use.

<a id="sas_lineage.dbt_project.describe.candidates"></a>

#### candidates

```python
def candidates(subject: str,
               tree: exp.Select,
               library: str = "",
               earlier: bool = False) -> list[str]
```

Names for the step that makes `subject` from `tree`, plainest first.

The last is the most specific. `library` is put before the subject to
tell two tables of one name apart; `earlier` marks a version of a
target that is written again later.

**Arguments**:

- `subject` - The table the step makes.
- `tree` - The query the step runs.
- `library` - The library of the table, or "" when none is needed.
- `earlier` - Whether the step makes an earlier version of a target.


**Returns**:

  The candidate names, plainest first; the caller takes the first
  one not yet in use.

<a id="sas_lineage.dbt_project.fold"></a>

# fold

Fold steps into models.

Decides which tables become staging views and marts, and what each mart
reads.

<a id="sas_lineage.dbt_project.fold.Import"></a>

## Import

```python
@dataclass(frozen=True)
class Import()
```

A CTE at the top of a model.

It reads one table from outside the model, as
`<cte> as (select * from <ref>)`.

<a id="sas_lineage.dbt_project.fold.Cte"></a>

## Cte

```python
@dataclass(frozen=True)
class Cte()
```

A step folded into a mart.

It is one CTE, with the SAS comment written just above the step.

<a id="sas_lineage.dbt_project.fold.Model"></a>

## Model

```python
@dataclass
class Model()
```

One mart, one per target.

`imports` are read from outside, `ctes` are the working steps it needs
in program order, and `final` is the target's own step.

<a id="sas_lineage.dbt_project.fold.Kind"></a>

## Kind

```python
class Kind(Enum)
```

The fate a step can have in the plan.

Each member is one fate; its value says in words what the fate is.

<a id="sas_lineage.dbt_project.fold.Fate"></a>

## Fate

```python
@dataclass(frozen=True)
class Fate()
```

What became of one step.

`model` is the mart of a TARGET.

<a id="sas_lineage.dbt_project.fold.Staging"></a>

## Staging

```python
@dataclass
class Staging()
```

One staging view over one source table.

`steps` are the steps that read the table, and `columns` are the
columns they read, or None when one of them reads all of them.

<a id="sas_lineage.dbt_project.fold.Staging.viewed"></a>

#### viewed

```python
@property
def viewed() -> bool
```

Whether a view is made for the table.

A table only Stubs read is declared as a source and has no view:
the scan can name a table that is not one.

<a id="sas_lineage.dbt_project.fold.Staging.identifier"></a>

#### identifier

```python
@property
def identifier() -> str | None
```

The table's name in the warehouse, when `source_name` is not it.

None means the warehouse uses the source name unchanged.

<a id="sas_lineage.dbt_project.fold.Plan"></a>

## Plan

```python
@dataclass
class Plan()
```

The plan the writer turns into a project.

It holds everything the writer needs, and nothing of SAS.

<a id="sas_lineage.dbt_project.fold.Plan.settle"></a>

#### settle

```python
def settle(step: Step | Stub, kind: Kind, **more: str | Model) -> None
```

Record the one fate of a step.

A step folded into several models is settled again with the same
kind; any other change is a step in two places.

**Arguments**:

- `step` - The step whose fate is recorded.
- `kind` - The fate the step has.
- `**more` - The other fields of the Fate, such as `reason` or `model`.


**Raises**:

- `AssertionError` - The step already has a different fate.

<a id="sas_lineage.dbt_project.fold.Plan.checkpoint"></a>

#### checkpoint

```python
def checkpoint() -> tuple[
    dict[
        tuple[str, str],
        tuple[list[Step | Stub], tuple[str, ...] | None, frozenset[str]],
    ],
    int,
    dict[str, int],
]
```

Note where a build can roll back to.

The checkpoint holds the staging views, name claims and source claims
a build may add to, so `rollback` can hand them back if it fails.

**Returns**:

  The staging views, the name claims and the source claims, as
  `rollback` takes them.

<a id="sas_lineage.dbt_project.fold.Plan.rollback"></a>

#### rollback

```python
def rollback(
    checkpoint: tuple[
        dict[
            tuple[str, str],
            tuple[list[Step | Stub], tuple[str, ...] | None, frozenset[str]],
        ],
        int,
        dict[str, int],
    ]
) -> None
```

Undo the changes a failed build made since its checkpoint.

Staging views, name claims and source claims go back to the
checkpoint.

**Arguments**:

- `checkpoint` - The state from `checkpoint`, before the build.

<a id="sas_lineage.dbt_project.fold.Plan.models"></a>

#### models

```python
@property
def models() -> list[Model]
```

Every mart that was built, in program order.

Each target step has a model, so the list has no gaps.

<a id="sas_lineage.dbt_project.fold.Plan.stubs"></a>

#### stubs

```python
@property
def stubs() -> list[Step | Stub]
```

Every Stub in the plan, in program order.

A Stub stands in for a step whose output is not built here.

<a id="sas_lineage.dbt_project.fold.Plan.skipped"></a>

#### skipped

```python
@property
def skipped() -> list[tuple[Step | Stub, str]]
```

Each skipped step with the reason it was skipped.

The reason is what the output shows in place of the step.

<a id="sas_lineage.dbt_project.fold.Plan.unread"></a>

#### unread

```python
@property
def unread() -> list[Step | Stub]
```

The working steps that nothing reads.

Such steps are left out of the output unless a Gap says why.

<a id="sas_lineage.dbt_project.fold.Plan.written"></a>

#### written

```python
def written(step: Step | Stub) -> bool
```

Say whether a model, seed or Stub exists for a step.

A model can read the step only when one of these exists for it.

**Arguments**:

- `step` - The step to look up.


**Returns**:

  True when the step has a model, seed or Stub.

<a id="sas_lineage.dbt_project.fold.fold"></a>

#### fold

```python
def fold(name: str, programs: list[Program]) -> Plan
```

Fold the programs into one model per target table.

The last step to write a target is its model. Every working step it
needs, followed back through the table versions it reads, becomes a CTE
inside it. Earlier writes of a target that nothing reads and steps that
read a model not built are skipped, with the reason.

**Arguments**:

- `name` - The name of the dbt project.
- `programs` - The programs read from the SAS files.


**Returns**:

  The plan with the fate of every step.

<a id="sas_lineage.dbt_project.incremental"></a>

# incremental

Models that carry on from the rows their table already holds.

- `append`: the rows are added to the table. When a column of them is set
  from the run date, a run first removes the rows of that date, so a rerun
  gives the same table (`delete+insert` on DuckDB, `insert_overwrite` on
  BigQuery, which has neither `append` nor `delete+insert`). A column that
  holds the run date as a SAS day number cannot be overwritten by on
  BigQuery, so there a rerun adds the rows again, and the model is flagged.
  Without such a column the rows are added on every run, and it is flagged.
- `merge`: the rows with the same key are changed and the others added. A
  value the transaction leaves missing keeps the one the table holds, as
  SAS's `update` does.
- `history`: written by `history`, which owns the whole of it.

<a id="sas_lineage.dbt_project.incremental.Incremental"></a>

## Incremental

```python
@dataclass(frozen=True)
class Incremental()
```

The config block and the ending of an incremental model.

`config` is the `{{ config(...) }}` block; `ending` the last lines of the
model.

<a id="sas_lineage.dbt_project.incremental.build"></a>

#### build

```python
def build(model: Model, cte: Callable[[str, exp.Select],
                                      str]) -> Incremental | None
```

Write the carry-on part of a model, when it carries on.

**Arguments**:

- `model` - The model, whose step may carry on from its table.
- `cte` - Writes a working query as a CTE of the model, and returns the
  CTE's text.


**Returns**:

  The config and ending of the model, or None when it does not carry
  on.

<a id="sas_lineage.dbt_project.names"></a>

# names

How SAS names become dbt names, and which names need quoting.

<a id="sas_lineage.dbt_project.names.plain"></a>

#### plain

```python
def plain(name: str) -> str
```

Make a name that dbt and a CTE accept.

Every run of other characters becomes `_`, and a leading digit gets one
in front.

**Arguments**:

- `name` - The SAS name.


**Returns**:

  The name, spelled with plain characters only.

<a id="sas_lineage.dbt_project.names.needs_quotes"></a>

#### needs\_quotes

```python
def needs_quotes(name: str) -> bool
```

Say whether a name must be quoted in SQL.

It must when it is not a plain name, or when it is a reserved word.

**Arguments**:

- `name` - The name to check.


**Returns**:

  True when the name needs quotes.

<a id="sas_lineage.dbt_project.names.Claims"></a>

## Claims

```python
class Claims()
```

Hands out names without repeating one, ignoring case.

Each name is taken once, so two steps never write the same name.

<a id="sas_lineage.dbt_project.names.Claims.__init__"></a>

#### \_\_init\_\_

```python
def __init__(taken: Iterable[str] = ()) -> None
```

Start with the names already in use.

**Arguments**:

- `taken` - The names no claim may take, ignoring case.

<a id="sas_lineage.dbt_project.names.Claims.claim"></a>

#### claim

```python
def claim(*candidates: str) -> str
```

Hand out the first candidate not yet given out.

If all of them are taken, the last one gets `_2`, `_3` ... after it.

**Arguments**:

- `*candidates` - The names to try, plainest first.


**Returns**:

  The name handed out.

<a id="sas_lineage.dbt_project.names.Claims.mark"></a>

#### mark

```python
def mark() -> int
```

Note a point to hand back to `undo`.

**Returns**:

  The number of names given out so far.

<a id="sas_lineage.dbt_project.names.Claims.undo"></a>

#### undo

```python
def undo(mark: int) -> None
```

Give back every name claimed since a mark.

**Arguments**:

- `mark` - A point noted by `mark`.

<a id="sas_lineage.dbt_project.names.jinja_str"></a>

#### jinja\_str

```python
def jinja_str(text: str) -> str
```

`text` as a single-quoted Jinja string.

**Arguments**:

- `text` - The text to quote.


**Returns**:

  The text in single quotes, with backslashes and quotes escaped.

<a id="sas_lineage.dbt_project.writer"></a>

# writer

The parts' files, merged into one project.

<a id="sas_lineage.dbt_project.writer.write_project"></a>

#### write\_project

```python
def write_project(plan: Plan) -> dict[str, str]
```

`{path: text}` for the whole project, before formatting.

Every module in the parts package is asked for its files, in name
order, and the answers are merged before the variables are put in.

**Arguments**:

- `plan` - The folded plan that every part reads.


**Returns**:

  A mapping from project path to file text.

<a id="sas_lineage.dbt_project.writer.merge_files"></a>

#### merge\_files

```python
def merge_files(contributions: list[dict[str, str]]) -> dict[str, str]
```

Merge the files that the parts write, YAML files by their content.

Two parts may write the same YAML file, and their content is merged. Any
other file may be written only once.

**Arguments**:

- `contributions` - One mapping from path to text for each part.


**Returns**:

  The merged mapping from path to text.


**Raises**:

- `ValueError` - If two parts write the same file that is not YAML.

<a id="sas_lineage.trace"></a>

# trace

The trail of a column, back to its ultimate sources.

The one place in Python that walks a trail. It reads a provenance document
(`provenance.json` as a dict) and nothing else:

    trail = Tracer(document).trail(column_id)

Hops are followed column by column. At a Gap the trail goes on table by
table where the Gap knows the table; where it does not, the end is unknown
and the trail has no percentage.

<a id="sas_lineage.trace.Hop"></a>

## Hop

```python
@dataclass(frozen=True)
class Hop()
```

One step of the trail; `row` is its `lineage_chain` row.

The row includes the job, the expression and the Statement's id.

<a id="sas_lineage.trace.TrailGap"></a>

## TrailGap

```python
@dataclass(frozen=True)
class TrailGap()
```

A Gap on the trail, `distance` hops from the column asked for.

<a id="sas_lineage.trace.TableHop"></a>

## TableHop

```python
@dataclass(frozen=True)
class TableHop()
```

A step past a Gap, where only the tables are known.

<a id="sas_lineage.trace.Trail"></a>

## Trail

```python
@dataclass
class Trail()
```

What is behind one column, nearest first.

`source_column_ids` are its ultimate sources; past a Gap only the
`source_table_ids` are known. `generated_column_ids` are the columns
made from nothing read, where a trail ends too; `confirmed_column_ids`
are those of them that a person's answer says are made.

<a id="sas_lineage.trace.Trail.complete"></a>

#### complete

```python
@property
def complete() -> bool
```

Every hop is known, with its Statement, to the very end.

<a id="sas_lineage.trace.Trail.percent"></a>

#### percent

```python
@property
def percent() -> int | None
```

Hops found with their Statement, rounded down; None if unknown.

They count the hops the trail is known to have. It is None when an end
is unknown. Nobody can say how many hops are behind it.

<a id="sas_lineage.trace.Tracer"></a>

## Tracer

```python
class Tracer()
```

Every trail of one document; the document is indexed once.

<a id="sas_lineage.trace.Tracer.__init__"></a>

#### \_\_init\_\_

```python
def __init__(document: dict) -> None
```

Indexes a lineage document for trail queries.

**Arguments**:

- `document` - Parsed lineage document with columns, tables, jobs, gaps
  and lineage rows.

<a id="sas_lineage.trace.Tracer.written_tables"></a>

#### written\_tables

```python
def written_tables() -> set[str]
```

Lists permanent tables that some step writes.

**Returns**:

  Set of permanent table IDs that something writes.

<a id="sas_lineage.trace.Tracer.final_tables"></a>

#### final\_tables

```python
def final_tables() -> set[str]
```

Written permanent tables no other permanent table reads.

A permanent table read only through temporary tables still counts as
read.

**Returns**:

  Set of permanent table IDs that no later step reads on.

<a id="sas_lineage.trace.Tracer.last_working_tables"></a>

#### last\_working\_tables

```python
def last_working_tables() -> set[str]
```

Temporary tables that nothing later is made from.

A reader that feeds back into the table does not count as later use.

**Returns**:

  Set of temporary table IDs that end their chain of use.

<a id="sas_lineage.trace.Tracer.trail"></a>

#### trail

```python
def trail(column_id: str, job_id: str | None = None) -> Trail
```

Traces a column back to its ultimate sources.

With a job ID, only what that job does is traced, so the trail ends at
the first permanent column or table.

**Arguments**:

- `column_id` - Column whose trail is traced.
- `job_id` - Job to restrict the trail to, or None for every job.


**Returns**:

  Trail of hops, gaps, and the sources and tables it reaches.

<a id="sas_lineage.trace.Tracer.open_gaps"></a>

#### open\_gaps

```python
def open_gaps(columns: list[str]) -> list[dict]
```

Table Gaps that none of the given columns' trails show.

Other columns of such a table are not known, so these Gaps are shown on
their own.

**Arguments**:

- `columns` - Columns whose tables are checked.


**Returns**:

  Gaps on those tables that no listed column's trail shows.

<a id="sas_lineage.trace.Tracer.past"></a>

#### past

```python
def past(gap: dict) -> tuple[list[str], bool]
```

Finds the permanent tables a Gap's trail leads to.

It also reports whether an end behind the Gap is unknown.

**Arguments**:

- `gap` - Gap record whose trail is followed.


**Returns**:

  Pair of the permanent table IDs reached and a flag for an unknown
  end.

<a id="sas_lineage.ids"></a>

# ids

Content-hashed stable IDs: re-runs produce diffable output.

<a id="sas_lineage.ids.table_id"></a>

#### table\_id

```python
def table_id(libref: str,
             name: str,
             job: str = "",
             temporary: bool = False) -> str
```

Return the ID of a table, scoped to its job when it is temporary.

A temporary table lives for one SAS session, so `job` scopes its id.
`temporary` is for a library only its LIBNAME says is temporary.

**Arguments**:

- `libref` - The library reference of the table.
- `name` - The name of the table.
- `job` - The job that the table belongs to, when it is temporary.
- `temporary` - True when the LIBNAME says the library is temporary.


**Returns**:

  The ID of the table, with the `tbl_` prefix.

<a id="sas_lineage.ids.column_id"></a>

#### column\_id

```python
def column_id(table_id: str, name: str) -> str
```

Return the ID of a column of a table.

**Arguments**:

- `table_id` - The ID of the table that holds the column.
- `name` - The name of the column.


**Returns**:

  The ID of the column, with the `col_` prefix.

<a id="sas_lineage.ids.job_id"></a>

#### job\_id

```python
def job_id(name: str) -> str
```

Return the ID of a job.

**Arguments**:

- `name` - The name of the job.


**Returns**:

  The ID of the job, with the `job_` prefix.

<a id="sas_lineage.ids.flow_id"></a>

#### flow\_id

```python
def flow_id(name: str) -> str
```

Return the ID of a flow.

**Arguments**:

- `name` - The name of the flow.


**Returns**:

  The ID of the flow, with the `flow_` prefix.

<a id="sas_lineage.ids.hop_id"></a>

#### hop\_id

```python
def hop_id(job_id: str,
           target_col_id: str,
           source_col_id: str,
           writer: int | None = None) -> str
```

Return the ID of one column hop, keyed by its edge merge key.

One column hop: the edge merge key (job, target, source).

`writer` is the write-order position of the step, given only when more
than one step writes the target column.

**Arguments**:

- `job_id` - The ID of the job that makes the hop.
- `target_col_id` - The ID of the column that the hop writes to.
- `source_col_id` - The ID of the column that the hop reads from.
- `writer` - The write-order position of the step, when more than one
  step writes the target column.


**Returns**:

  The ID of the hop, with the `hop_` prefix.

<a id="sas_lineage.ids.lineage_chain_id"></a>

#### lineage\_chain\_id

```python
def lineage_chain_id(hop: str, mart_col_id: str, chain_order: int) -> str
```

Return the ID of a stitched row, seen from one terminal column.

A stitched row: the hop it was built from, seen from one terminal.

**Arguments**:

- `hop` - The ID of the hop the row was built from.
- `mart_col_id` - The ID of the terminal column the row is seen from.
- `chain_order` - The position of the row in its chain.


**Returns**:

  The ID of the row, with the `lc_` prefix.

<a id="sas_lineage.ids.table_lineage_id"></a>

#### table\_lineage\_id

```python
def table_lineage_id(source_table_id: str, target_table_id: str,
                     step_name: str) -> str
```

Return the ID of a table-level lineage edge.

**Arguments**:

- `source_table_id` - The ID of the table that is read.
- `target_table_id` - The ID of the table that is written.
- `step_name` - The name of the step that makes the edge.


**Returns**:

  The ID of the edge, with the `tl_` prefix.

<a id="sas_lineage.ids.quality_rule_id"></a>

#### quality\_rule\_id

```python
def quality_rule_id(job_id: str,
                    rule_name: str,
                    column_id: str | None = None) -> str
```

Return the ID of a quality rule.

A rule: its job, its name and the column it is on, if any.

**Arguments**:

- `job_id` - The ID of the job that holds the rule.
- `rule_name` - The name of the rule.
- `column_id` - The ID of the column the rule is on, if any.


**Returns**:

  The ID of the rule, with the `qr_` prefix.

<a id="sas_lineage.ids.flag_id"></a>

#### flag\_id

```python
def flag_id(ref_id: str, reason: str) -> str
```

Return the ID of a Flag, from its ref and its reason.

**Arguments**:

- `ref_id` - The ref of the thing the Flag is on.
- `reason` - The reason the Flag was raised.


**Returns**:

  The ID of the Flag, with the `flg_` prefix.

<a id="sas_lineage.ids.statement_id"></a>

#### statement\_id

```python
def statement_id(job_id: str, path: str | None, start_line: int,
                 text: str) -> str
```

Return the ID of a Statement from its job, place and text.

A Statement: its job, file place and text, passwords blanked.

The place tells apart identical text written twice in one job. A
Statement from a log has no lasting place: path "log", line 0.

**Arguments**:

- `job_id` - The ID of the job that holds the Statement.
- `path` - The file the Statement is in, or None when it has no place.
- `start_line` - The line where the Statement starts.
- `text` - The text of the Statement, with passwords blanked.


**Returns**:

  The ID of the Statement, with the `stmt_` prefix.

<a id="sas_lineage.ids.gap_id"></a>

#### gap\_id

```python
def gap_id(job_id: str,
           reason: str,
           maker: str,
           target_id: str,
           nth: int = 0) -> str
```

Return the ID of a Gap, which a later run of changed code keeps.

A Gap: its job, reason, macro or kind of step, and target column (or
table). Never a line or a step's position, so that a later run of
changed code finds the same Gap. `nth` tells the second and later ones
of one key apart, in write order.

**Arguments**:

- `job_id` - The ID of the job that holds the Gap.
- `reason` - The reason the Gap was raised.
- `maker` - The macro or kind of step that made the Gap.
- `target_id` - The ID of the target column or table.
- `nth` - The write-order number of the Gap among those with one key.
  Zero for the first.


**Returns**:

  The ID of the Gap, with the `gap_` prefix.

<a id="sas_lineage.parser.unnamed_tables"></a>

# unnamed\_tables

SAS picks the output table of `data;`, `_last_`, or a bare report PROC.

Here a report PROC means one with no `data=` name. Where the code shows which
table SAS picks, its name is written out, so every reader sees it.

The last table made is known only after a step whose outputs are all shown:
a DATA step with one output, PROC SQL that ends in CREATE TABLE, PROC SORT;
PROC PRINT makes none. A wrong table would be a wrong hop on every column,
so anything else, and any doubt, leaves it unknown.

Lines do not move, and a Statement is still cut from the text as written
(see `as_written`). Where the code does not show it, `set _last_` becomes a
bare `set`, which has a Gap: `_last_` is not a table to trace back to.

<a id="sas_lineage.parser.unnamed_tables.null_output"></a>

#### null\_output

```python
def null_output(library: str, name: str, resolver: LogResolver,
                step: Iterable[str]) -> bool
```

Whether a table is a procedure's _NULL_ output in WORK.

Excludes libref._NULL_ and PROC SQL output. The step text is expanded and
read only when the name is _NULL_ in WORK.

**Arguments**:

- `library` - Libref the table is read from.
- `name` - Table name, checked against _NULL_.
- `resolver` - Resolver that expands macro references in the step text.
- `step` - Lines of the step, read only when the table is _NULL_ in WORK.


**Returns**:

  True when the table is a procedure's _NULL_ output, not SQL's.

<a id="sas_lineage.parser.unnamed_tables.unnamed_table_edits"></a>

#### unnamed\_table\_edits

```python
def unnamed_table_edits(code: str) -> Edits
```

Edits that name unnamed tables in SAS code.

Gives unnamed step outputs work.dataN names and fills in the input a step
reads from the last table. Only cases the code settles are edited; the rest
stay as written.

**Arguments**:

- `code` - SAS source text, read as written with no macro expansion.


**Returns**:

  Offset edits as (start, end, text) to apply to code, in order.

<a id="sas_lineage.parser.report_columns"></a>

# report\_columns

The columns that PROC UNIVARIATE and FREQ write to their output tables.

One table of data, read by `report_tables`. The columns were measured by
running generated programs in OpenSAS 0.9.2 (Apache-2.0), which is not SAS:
where the SAS documentation says otherwise, the documentation wins.

<a id="sas_lineage.parser.report_columns.CONTENTS_OUT"></a>

#### CONTENTS\_OUT

Every column of `out=` of PROC CONTENTS.

<a id="sas_lineage.parser.report_columns.COMPARE_HARMLESS"></a>

#### COMPARE\_HARMLESS

Options of PROC COMPARE that change the rows of `out=`, or the report,
and no column.

<a id="sas_lineage.parser.report_columns.CORR_HARMLESS"></a>

#### CORR\_HARMLESS

Options of PROC CORR that change no column of its output data sets.

<a id="sas_lineage.parser.report_columns.CORR_ODS_HARMLESS"></a>

#### CORR\_ODS\_HARMLESS

Those that change no column of an ODS table: NOPRINT leaves none, and
the others print another shape.

<a id="sas_lineage.parser.report_columns.CORR_MATRIX"></a>

#### CORR\_MATRIX

`Variable`, then a column and a p-value column for each VAR variable.

<a id="sas_lineage.parser.report_columns.CORR_CROSS"></a>

#### CORR\_CROSS

`Variable`, then a column for each VAR variable.

<a id="sas_lineage.parser.report_columns.CORR_BY_VARIABLE"></a>

#### CORR\_BY\_VARIABLE

`Variable`, then fixed statistics of it.

<a id="sas_lineage.parser.report_columns.CORR_PAIRS"></a>

#### CORR\_PAIRS

The two names of a pair, then its statistics.

<a id="sas_lineage.parser.log_counts"></a>

# log\_counts

The column counts a SAS log states, against the columns listed.

SAS writes one count each time it makes or appends to a table. The counts
of a table are tied to its writes in the order both come in. Where their
numbers differ, a count cannot be tied to one write.

<a id="sas_lineage.parser.log_counts.ColumnNote"></a>

## ColumnNote

```python
@dataclass(frozen=True)
class ColumnNote()
```

One column count the log states for a table.

**Attributes**:

- `table` - LIBREF.NAME, as the log writes it.
- `columns` - The number of columns the log says the table has.
- `appended` - Whether the count is of the table appended to.

<a id="sas_lineage.parser.log_counts.ColumnNote.table"></a>

#### table

LIBREF.NAME, as the log writes it

<a id="sas_lineage.parser.log_counts.ColumnNote.appended"></a>

#### appended

the count is of the table appended to

<a id="sas_lineage.parser.log_counts.column_notes"></a>

#### column\_notes

```python
def column_notes(log_text: str) -> list[ColumnNote]
```

Reads every column count of a SAS log, in log order.

**Arguments**:

- `log_text` - The full text of the SAS log.


**Returns**:

  One note per count, marked as appended where the log announced an
  append to that table just before it.

<a id="sas_lineage.parser.log_counts.Differs"></a>

## Differs

```python
@dataclass(frozen=True)
class Differs()
```

A column count from the log that the listed columns do not match.

**Attributes**:

- `table_id` - The table the count is of.
- `write` - The position of the write, when one can be named.
- `wrote` - The number of columns the log says SAS wrote.
- `listed` - The number of columns the tool has listed for it.

<a id="sas_lineage.parser.log_counts.Differs.write"></a>

#### write

the position of the write, when one can be named

<a id="sas_lineage.parser.log_counts.Differs.__str__"></a>

#### \_\_str\_\_

```python
def __str__() -> str
```

Describes the mismatch in words.

**Returns**:

  The log's count set against the columns listed.

<a id="sas_lineage.parser.log_counts.check"></a>

#### check

```python
def check(counts: Sequence[tuple[str, int, bool]], tables: Sequence[str],
          listed: Callable[[int], int], total: Callable[[str], int],
          hopped: set[str]) -> tuple[list[Differs], set[int]]
```

Finds the logged column counts that differ from the columns listed.

Counts are tied to the writes of a table in order, where their numbers
agree. A count is compared with the whole table when it is of an append,
and with one write otherwise. Where the numbers of counts and writes of a
table differ, a count cannot be tied to one write, so only the last
write or the whole table is compared.

**Arguments**:

- `counts` - The (table id, columns, appended) of each count, in log
  order.
- `tables` - The table of each write of the job, in run order.
- `listed` - The number of columns listed for the write at a position.
- `total` - The number of columns listed for the whole table.
- `hopped` - The tables the job gives a hop.


**Returns**:

  The counts that differ, and the positions of the writes whose count
  is the same.

<a id="sas_lineage.parser.sql_writes"></a>

# sql\_writes

What a PROC SQL statement other than a query writes.

INSERT with VALUES or SET, UPDATE, MERGE, and CREATE TABLE with no query
each parse to a ``Write``: the table written and, per column, every
expression that can fill it. Where the values come from is for the
extractor to resolve. Conditions (WHERE, ON, WHEN) decide which rows
change, not what a value is, so they are not kept.

Text is one statement with comments blanked and no closing ``;``.

<a id="sas_lineage.parser.sql_writes.Assignment"></a>

## Assignment

```python
class Assignment(NamedTuple)
```

``column`` is None where only position says which column it is.

``inserted``: a MERGE value for a new row, which has no old one.

<a id="sas_lineage.parser.sql_writes.Using"></a>

## Using

```python
class Using(NamedTuple)
```

A MERGE's source: a table as written, or a query.

<a id="sas_lineage.parser.sql_writes.Write"></a>

## Write

```python
class Write(NamedTuple)
```

One parsed write: its kind, target and parts.

Parts that could not be read are kept in unread rather than dropped.

<a id="sas_lineage.parser.sql_writes.Write.kind"></a>

#### kind

insert | update | merge | define | like

<a id="sas_lineage.parser.sql_writes.Write.target"></a>

#### target

as written, so a macro reference stays one

<a id="sas_lineage.parser.sql_writes.Write.columns"></a>

#### columns

define

<a id="sas_lineage.parser.sql_writes.Write.unread"></a>

#### unread

parts that could not be read

<a id="sas_lineage.parser.sql_writes.parse_write"></a>

#### parse\_write

```python
def parse_write(text: str) -> Write | None
```

Parses one SQL write statement, or returns None.

**Arguments**:

- `text` - Statement text to parse.


**Returns**:

  The parsed write, or None when the text is not a write.

<a id="sas_lineage.parser.unmade_tables"></a>

# unmade\_tables

Each `ods output` name that its PROC never makes is dropped first.

These are the PROC FREQ, MEANS, SUMMARY, UNIVARIATE and CORR, as the SAS
documentation has it. SAS writes no such table, so the name is taken out before
the program is read. A table of that name made earlier stays as it was. What
cannot be told stays in.

<a id="sas_lineage.parser.unmade_tables.Why"></a>

#### Why

Why the step makes no table of this ODS name, empty where it may.
The flag tells that the name was read whole.

<a id="sas_lineage.parser.unmade_tables.without_unmade"></a>

#### without\_unmade

```python
def without_unmade(code: str) -> tuple[str, list[str]]
```

Blanks ods output pairs for tables a step does not make.

Each ods output statement that names a table the PROC step will not write
is blanked, so lineage does not count a table that is never made.
Statements that persist a table are kept, since later steps may write it.

**Arguments**:

- `code` - The SAS code to check, possibly with several steps and macro
  calls.


**Returns**:

  The code with the unwritten ods output pairs blanked in place, and one
  reason for each pair blanked.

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
    "--columns",
    "columns_file",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help=("Export of dictionary.columns (.csv, .tsv, .txt or .xlsx): the "
          "columns of existing tables."),
)
@click.option(
    "--flow-inventory",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help=("Flow inventory (.xlsx or .csv: FlowName, JobName, TableName, "
          "Usage). Fills each job's flows; jobs match code files by stem."),
)
@click.option(
    "--macro-dir",
    "macro_dirs",
    multiple=True,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Folder of shared macros, searched in the order given; repeatable.",
)
@click.option(
    "--gap-answers",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Answers a person gave to Gaps (schema: gap_answers.json).",
)
@click.option(
    "--show-gap",
    metavar="GAP_ID",
    help="Print what is needed to answer one Gap; write no file.",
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
         metadata_run: Path | None, columns_file: Path | None,
         flow_inventory: Path | None, macro_dirs: tuple[Path, ...],
         gap_answers: Path | None, show_gap: str | None, estate: str,
         output: Path, report: Path, excel: tuple[Path, ...]) -> None
```

Extract lineage from SAS code and logs, emit provenance.json.

Writes provenance.json and parse_report.json, unless --show-gap is
given: that prints what one Gap needs and writes no file. Exits 1
when a program failed, after the lineage of the others is written.


**Arguments**:

- `code_dir` - Root folder of the deployed .sas files, or None.
- `log_dir` - Root folder of the verbose .log files, or None.
- `metadata_run` - A promoted metadata run folder, or None.
- `columns_file` - Columns export of existing tables, or None.
- `flow_inventory` - Flow inventory giving each job's flows, or None.
- `macro_dirs` - Folders of shared macros, searched in the order given.
- `gap_answers` - Answers a person gave to Gaps, or None.
- `show_gap` - The Gap ID to explain, or None.
- `estate` - Estate name embedded in the provenance metadata.
- `output` - Path to write provenance.json to.
- `report` - Path to write parse_report.json to.
- `excel` - Manual mapping workbooks or folders, each reconciled alone.


**Raises**:

- `click.UsageError` - When neither code_dir nor metadata_run is given.
- `click.ClickException` - When a run, inventory, columns export or gap
  answer file is invalid.

<a id="sas_lineage.parser.stub_reader"></a>

# stub\_reader

What one job's User code says of the tables it could not translate.

These are tables it could not be translated to write. It says whether a reader
closes, lists, copies or traces each Stub, and the hops it draws.

<a id="sas_lineage.parser.stub_reader.StubJob"></a>

## StubJob

```python
@dataclass(frozen=True)
class StubJob()
```

The job a Stub is read in, and where what is read goes.

**Attributes**:

- `resolver` - The log resolver of the job.
- `job_id` - The job's id.
- `source` - The text its Statements are cut from; None for none.
- `edge_sink` - The job's hops, added to.
- `flag_sink` - The job's Flags, added to; None where none are kept.
- `trail` - What the job's run leaves for the Gaps.

<a id="sas_lineage.parser.stub_reader.StubReader"></a>

## StubReader

```python
class StubReader()
```

Reads the Stubs of one job's User code, once each.

<a id="sas_lineage.parser.stub_reader.StubReader.__init__"></a>

#### \_\_init\_\_

```python
def __init__(job: StubJob, code: str, assembly: Assembly,
             extractors: list[StepExtractor]) -> None
```

Start with nothing read.

**Arguments**:

- `job` - The job the Stubs are in.
- `code` - The job's code, which the Stubs' spans point into.
- `assembly` - Where tables, columns and Statements are added.
- `extractors` - The step readers, in dispatch order.

<a id="sas_lineage.parser.stub_reader.StubReader.stops"></a>

#### stops

```python
def stops(stub: Stub) -> str
```

Why SAS stops a step, which then makes no table, else empty.

**Arguments**:

- `stub` - A table of the step.


**Returns**:

  The reason SAS stops it, or an empty string.

<a id="sas_lineage.parser.stub_reader.StubReader.read"></a>

#### read

```python
def read(read: StubRead) -> list[str] | None
```

A Stub still gives its plain column copies, each flagged.

The extractors run on its text. Only hops that copy a column under its
own name are kept.

Macro variables beside the tables are filled as the macro reader
ran them. Other macro code is left alone: the extractors would name
its tables from the log, or the last `%let` of the file, which may
not be the one in force.

**Arguments**:

- `read` - The Stub, at its place in the program.


**Returns**:

  The columns of its table, None when this reading did not say
  them all: a table whose write stays unlisted has no known shape
  for any reader.

<a id="sas_lineage.parser.stub_reader.StubReader.close_unfollowed"></a>

#### close\_unfollowed

```python
def close_unfollowed(reads: Iterable[StubRead]) -> None
```

Leave the write of each Stub no reading followed, for its Gap.

This covers each Stub that no reading followed on the job's trail.

**Arguments**:

- `reads` - Every Stub of the job.

<a id="sas_lineage.parser.stored_attributes"></a>

# stored\_attributes

The stored type, length, format and label that SAS text states per column.

`read_stored` takes one statement (`length`, `format`, `label`, `attrib`,
a PROC SQL `create table` with column definitions) or one SELECT item. It knows
nothing of jobs or of where the answer goes. A list of names it cannot
work out (`a1-a3`, `a--c`, `pre:`, `_numeric_`) gets nothing.

<a id="sas_lineage.parser.stored_attributes.Unworked"></a>

## Unworked

```python
class Unworked(str)
```

A label in double quotes with a macro variable in it, as written.

<a id="sas_lineage.parser.stored_attributes.Stored"></a>

## Stored

```python
class Stored(NamedTuple)
```

None where the text says nothing, else the format and label.

``format`` is as written, ``label`` without its quotes; "" where the text
takes one away.

<a id="sas_lineage.parser.stored_attributes.Stored.data_type"></a>

#### data\_type

CHAR or NUM

<a id="sas_lineage.parser.stored_attributes.Stored.over"></a>

#### over

```python
def over(before: Stored) -> Stored
```

Layers this set of facts over an earlier set.

**Arguments**:

- `before` - The facts said earlier about the same column.


**Returns**:

  The earlier facts, with each fact set here taking the place of the
  earlier one.

<a id="sas_lineage.parser.stored_attributes.read_stored"></a>

#### read\_stored

```python
def read_stored(text: str) -> dict[str, Stored]
```

What a SAS statement says of each column it names.

Handles LENGTH, FORMAT, LABEL, ATTRIB, CREATE TABLE and SELECT forms. Keys
are lower-cased column names.

**Arguments**:

- `text` - A SAS statement, which may carry comments and a closing
  semicolon.


**Returns**:

  Lower-cased column name to what the statement states of it.

<a id="sas_lineage.parser.stored_attributes.clears_formats"></a>

#### clears\_formats

```python
def clears_formats(statement: str) -> bool
```

Whether a statement clears every column's format.

**Arguments**:

- `statement` - The SAS statement to test, with string literals blanked
  first.


**Returns**:

  True if the statement is `format _all_;`, which clears all formats.

<a id="sas_lineage.parser.stored_attributes.created"></a>

#### created

```python
def created(statement: str) -> list[str]
```

The SELECT items a create statement makes, else its text.

The counterpart of read_stored for a create table statement.

**Arguments**:

- `statement` - A create table statement, which may carry comments and a
  closing semicolon.


**Returns**:

  The top-level SELECT items when the statement has a SELECT, otherwise
  the cleaned statement text as one item.

<a id="sas_lineage.parser.stored_attributes.quoted_text"></a>

#### quoted\_text

```python
def quoted_text(word: str) -> str | None
```

The text inside a quoted label, or None if unquoted.

**Arguments**:

- `word` - One token that may be a quoted label.


**Returns**:

  The label text with doubled quotes undone, marked unworked when a
  double-quoted label holds a macro variable; None if the word is not
  quoted.

<a id="sas_lineage.parser.statement_walk"></a>

# statement\_walk

One program's statements in order, with its `%let` values filled in.

Macro variables its own `%let`s give are filled in. Each statement says whether
it is sure to run. For what a table is and what a row of it stands for:
`descriptions`, `grain`.

A name that cannot be filled in stays as written. A macro body is read
where it stands, and marked: nobody knows from there that it runs.

<a id="sas_lineage.parser.statement_walk.Walked"></a>

## Walked

```python
class Walked(NamedTuple)
```

One statement of walked code, with its comments and scope.

text is the statement without comments or its closing semicolon. comment
holds the comments just above it, joined on one line. macro names the
enclosing macro, or is empty in open code. sure is false under %if, %else
or %do, where the statement may not run.

<a id="sas_lineage.parser.statement_walk.Walked.text"></a>

#### text

no comments, no closing `;`

<a id="sas_lineage.parser.statement_walk.Walked.comment"></a>

#### comment

the comments just above it, on one line

<a id="sas_lineage.parser.statement_walk.Walked.macro"></a>

#### macro

the macro whose body it is in; "" in open code

<a id="sas_lineage.parser.statement_walk.Walked.sure"></a>

#### sure

false under `%if` or `%do`

<a id="sas_lineage.parser.statement_walk.walk"></a>

#### walk

```python
def walk(code: str) -> Iterator[Walked]
```

Yields SAS statements with their macro values applied.

Tracks %let values, %macro scopes and %do blocks so that macro-driven code
can be followed. Statements under conditional or loop code are marked as
not certain. A data step that writes a table sets SYSLAST, unless it is
inside a macro or writes to _NULL_.

**Arguments**:

- `code` - the SAS source to walk.


**Yields**:

  each statement in source order, as a Walked.

<a id="sas_lineage.parser.procedure_tables"></a>

# procedure\_tables

Output tables of the statistics procedures, and of PROC FORMAT.

The tables are read from the step, with CNTLOUT= of PROC FORMAT.

A procedure is data (`_PROCEDURES`): which option names a table, and the
parts its columns are made of. One reader, `read_procedure`, serves them
all. What the data does not know (an option, a statement, a count that the
data decides) is said in `Report.more`, never guessed.

<a id="sas_lineage.parser.procedure_tables._Table"></a>

## \_Table

```python
class _Table()
```

One output table being put together.

Its columns are read from the input, from the variables the statements
list, or made up by the procedure. What is not known is kept as a note.

<a id="sas_lineage.parser.procedure_tables._Table.__init__"></a>

#### \_\_init\_\_

```python
def __init__(step: ProcStep, source: Name, request: str) -> None
```

Starts a table with no columns and no notes.

**Arguments**:

- `step` - The procedure step that makes the table.
- `source` - The table the step reads its columns from.
- `request` - The statement that asks for the table, or empty where
  the PROC statement asks for it.

<a id="sas_lineage.parser.procedure_tables._Table.add"></a>

#### add

```python
def add(name: str, reads: list[str] = [], logic: str = "") -> None
```

Adds a column, computed from the columns ``reads``.

**Arguments**:

- `name` - The column, which is named in upper case.
- `reads` - The input columns it is computed from.
- `logic` - What is done to them, where it is not a plain copy.

<a id="sas_lineage.parser.procedure_tables._Table.copy"></a>

#### copy

```python
def copy(names: list[str]) -> None
```

Adds each column as a plain copy of the input column.

**Arguments**:

- `names` - The columns, which are copied under the same name.

<a id="sas_lineage.parser.procedure_tables._Table.note"></a>

#### note

```python
def note(text: str) -> None
```

Keeps a note of what the table may have that is not known.

**Arguments**:

- `text` - The note, which is kept once.

<a id="sas_lineage.parser.procedure_tables._Table.names"></a>

#### names

```python
def names(word: str) -> list[str]
```

The variables the statements ``word`` list.

Of several BY statements SAS takes the last one. Where a list cannot
be written out, a note says so.

**Arguments**:

- `word` - The statement word, such as ``var`` or ``by``.


**Returns**:

  The variables, or none where the statements do not list them.

<a id="sas_lineage.parser.procedure_tables._Table.variables"></a>

#### variables

```python
def variables(word: str = "var") -> list[str]
```

The analysis variables; a note where no statement names them.

**Arguments**:

- `word` - The statement that lists them.


**Returns**:

  The variables, or none where no statement lists them.

<a id="sas_lineage.parser.procedure_tables._Table.behind"></a>

#### behind

```python
def behind() -> list[str]
```

The weight and frequency variables, which every column reads.

**Returns**:

  The WEIGHT and FREQ variables, in that order.

<a id="sas_lineage.parser.procedure_tables._Table.option"></a>

#### option

```python
def option(pattern: str, text: str = "") -> str | None
```

The value the PROC statement, or ``text``, gives an option.

**Arguments**:

- `pattern` - The option name, or names separated by ``|``.
- `text` - The statement to read; the PROC statement where empty.


**Returns**:

  The value as written, or None where the option is not given.

<a id="sas_lineage.parser.procedure_tables._Table.flag"></a>

#### flag

```python
def flag(word: str, text: str = "") -> bool
```

Tells whether an option is given without a value.

**Arguments**:

- `word` - The option name.
- `text` - The statement to read; the PROC statement where empty.


**Returns**:

  True where the option is given.

<a id="sas_lineage.parser.procedure_tables._Table.statement"></a>

#### statement

```python
def statement(word: str) -> str
```

The last statement ``word``, without its first word.

**Arguments**:

- `word` - The first word of the statement.


**Returns**:

  The rest of that statement, or empty where there is none.

<a id="sas_lineage.parser.procedure_tables._Models"></a>

## \_Models

```python
class _Models(NamedTuple)
```

What the MODEL statements of PROC REG name.

The dependents and regressors are each listed once, in order. The
intercept is fitted where any model does not say NOINT.

<a id="sas_lineage.parser.procedure_tables._Models.intercept"></a>

#### intercept

in any of them

<a id="sas_lineage.parser.procedure_tables._Procedure"></a>

## \_Procedure

```python
class _Procedure(NamedTuple)
```

The output tables of one procedure, and what changes no column.

The tables are keyed by a PROC option, or by ``statement.option``.
``harmless`` lists PROC options that change no column; ``statements``
lists statements that change none.

<a id="sas_lineage.parser.procedure_tables._Procedure.harmless"></a>

#### harmless

PROC options that change no column

<a id="sas_lineage.parser.procedure_tables._Procedure.statements"></a>

#### statements

statements that change no column

<a id="sas_lineage.parser.procedure_tables.read_procedure"></a>

#### read\_procedure

```python
def read_procedure(step: ProcStep) -> Iterator[tuple[Name, Report]]
```

The output tables that one procedure step writes, each with its report.

A procedure that is not known writes none.

**Arguments**:

- `step` - The procedure step.


**Yields**:

  Each output table, with the report of the columns it has.

<a id="sas_lineage.parser.descriptions"></a>

# descriptions

Describe a table by its SAS label, metadata description or job header.

A table is described by its SAS label, else its metadata description, else
the header of the job that writes it, and which of the three is recorded.

The sources rank as those of a column's label do, and jobs that differ are
settled the same way (`column_types.stated`): a writer wins over a reader,
and where the writers differ nothing is said.

<a id="sas_lineage.parser.descriptions.labelled"></a>

#### labelled

```python
def labelled(statements: Iterable[Walked]) -> Iterable[tuple[str, str]]
```

Find the label that each statement gives a table.

Each `data`, `create table` and PROC DATASETS `modify` that labels a
table is reported in order. A `modify` takes the library of the last
PROC DATASETS before it.

**Arguments**:

- `statements` - The walked statements of a job, in order.


**Yields**:

  The table as written, and its label.

<a id="sas_lineage.parser.descriptions.header"></a>

#### header

```python
def header(code: str) -> str
```

Find what the comment at the top of a job says of the job.

Of a DI Studio box only its Description is taken. Where the comment is
in doubt, nothing is taken.

**Arguments**:

- `code` - The text of the job.


**Returns**:

  The text of the comment, or an empty string.

<a id="sas_lineage.parser.descriptions.describe"></a>

#### describe

```python
def describe(tables: Iterable[Table], said: dict[str, list[tuple[Source, str,
                                                                 str]]],
             writers: dict[str, set[str]], headers: dict[str, str]) -> None
```

Set the description of each table that has a stated one.

A label that the sources state settles the description. Otherwise the
header of the writing jobs does, but only where they all give the same
text.

**Arguments**:

- `tables` - The tables to describe; each is changed in place.
- `said` - Table id to (source, job id or "", text) of each label.
- `writers` - Table id to the ids of the jobs that write it.
- `headers` - Job id to the header of the job.

<a id="sas_lineage.parser.descriptions.describe_tables"></a>

#### describe\_tables

```python
def describe_tables(assembly: Assembly, writers: set[tuple[str, str]],
                    metadata: dict[tuple[str, str],
                                   str], job_code: Mapping[str, JobCode],
                    failures: Failures, code_dir: Path | None) -> None
```

Describe each table of the Assembly from what the run says of it.

**Arguments**:

- `assembly` - The Provenance under construction.
- `writers` - (job id, table id) of every table that a job writes.
- `metadata` - The metadata run's description by (libref, name).
- `job_code` - The code each job was read from.
- `failures` - Takes a job whose program cannot be read.
- `code_dir` - The folder of the code; None where there is none.

<a id="sas_lineage.parser.constraints"></a>

# constraints

`not null` and primary key constraints, as SAS statements state them.

A `ConstraintReader` takes one program's statements in order, from PROC
SQL (`create table`, `alter table`) and PROC DATASETS (`ic create`, `ic
delete`), and holds what each table is left with: a later statement wins,
and a table made again has lost its constraints. `apply` puts what every
program declared on the columns. A unique constraint or an index is no
primary key and is not read.

<a id="sas_lineage.parser.constraints.Constraint"></a>

## Constraint

```python
class Constraint(NamedTuple)
```

A `not null` or primary key constraint, as one statement states it.

**Attributes**:

- `name` - The constraint's name in lower case, or None when none is
  given.
- `kind` - "key" for a primary key, "required" for a `not null`.
- `columns` - The column names in lower case, in the order stated.

<a id="sas_lineage.parser.constraints.Constraint.name"></a>

#### name

None where the program gives none

<a id="sas_lineage.parser.constraints.Constraint.kind"></a>

#### kind

"key" or "required"

<a id="sas_lineage.parser.constraints.Constraint.columns"></a>

#### columns

lower case, in the order stated

<a id="sas_lineage.parser.constraints.Declared"></a>

## Declared

```python
@dataclass(frozen=True)
class Declared()
```

What one program leaves declared on one table.

**Attributes**:

- `table_id` - The metadata object ID of the table.
- `required` - The columns left with a not-null constraint, in lower case.
- `key` - The columns of the primary key, in order.

<a id="sas_lineage.parser.constraints.Declared.key"></a>

#### key

empty when no primary key is left

<a id="sas_lineage.parser.constraints.Declared.job"></a>

#### job

one job may be read by two readers, each its own part

<a id="sas_lineage.parser.constraints.may_constrain"></a>

#### may\_constrain

```python
def may_constrain(statement: str) -> bool
```

Whether a statement can declare a constraint at all.

A statement with no `not null` or `primary key` in its text declares
none, so it need not be read.

**Arguments**:

- `statement` - The statement to check.


**Returns**:

  True when the text holds a `not null` or `primary key`.

<a id="sas_lineage.parser.constraints.without_constraints"></a>

#### without\_constraints

```python
def without_constraints(definition: str) -> str
```

One entry of a list without its `not null` and `primary key`.

A table constraint of either kind is removed whole. Any other words of
a column definition are kept.

**Arguments**:

- `definition` - One entry of the list, as written.


**Returns**:

  The entry without the constraints, or "" when the entry is a table
  constraint of one of those kinds.

<a id="sas_lineage.parser.constraints.only_constrains"></a>

#### only\_constrains

```python
def only_constrains(statement: str) -> bool
```

Whether an `alter table` only adds or drops such constraints.

Such a statement changes no column.

**Arguments**:

- `statement` - The statement to check.


**Returns**:

  True when the statement adds or drops only `not null` or primary key
  constraints.

<a id="sas_lineage.parser.constraints.ConstraintReader"></a>

## ConstraintReader

```python
class ConstraintReader()
```

Holds the constraints that each table is left with.

One program's statements are taken in order with ``read``, and
``declared`` gives what they leave. A macro is kept as text and read
again where it is called.

<a id="sas_lineage.parser.constraints.ConstraintReader.__init__"></a>

#### \_\_init\_\_

```python
def __init__() -> None
```

Start a program with no constraints declared.

Nothing is open yet: no PROC, DATA step, macro or `%do` block.

<a id="sas_lineage.parser.constraints.ConstraintReader.read"></a>

#### read

```python
def read(statement: str, table: TableOf, *, sure: bool = True) -> None
```

Take the next statement of the program.

One that is not sure to run (under `%if` or `%do`, or in a macro
that is not called) states nothing, though it can still take a
constraint away.

**Arguments**:

- `statement` - The statement's text, as written.
- `table` - Resolves a table as written to its id.
- `sure` - False where the statement may not run.

<a id="sas_lineage.parser.constraints.ConstraintReader.declared"></a>

#### declared

```python
def declared() -> list[Declared]
```

List what the programs declare on each table they touch.

**Returns**:

  One entry for each table with a key, a `not null` or a table
  that a program makes anew.

<a id="sas_lineage.parser.constraints.apply"></a>

#### apply

```python
def apply(assembly: Assembly, declared: Iterable[Declared]) -> None
```

Put the constraints that the programs declare on the columns.

A `not null` or a key of a program holds, but where several make the
table anew each of them has to state it. A key column is also not null.
Where programs state different keys for a table, none is stated, and a
key naming a column that is not known gets no positions.

**Arguments**:

- `assembly` - Holds the columns, and takes the changed ones.
- `declared` - What each program states of each table.

<a id="sas_lineage.parser.flow_inventory"></a>

# flow\_inventory

Read a flow inventory: which jobs belong to which flows.

<a id="sas_lineage.parser.flow_inventory.FlowInventoryError"></a>

## FlowInventoryError

```python
class FlowInventoryError(Exception)
```

The inventory file cannot be used.

Raised when the file has the wrong type, is empty or lacks a required
column; the run then writes no provenance.json.

<a id="sas_lineage.parser.flow_inventory.FlowInventory"></a>

## FlowInventory

```python
@dataclass
class FlowInventory()
```

The flow membership and table rows read from an inventory file.

Holds what the run needs to join flows onto jobs and to compare the
inventory's tables with the tables the code parses.

<a id="sas_lineage.parser.flow_inventory.load_inventory"></a>

#### load\_inventory

```python
def load_inventory(path: Path) -> FlowInventory
```

Read an inventory export into flows, jobs and table rows.

Rows without a flow or a job are skipped. A table that cannot be used is
kept aside so it can be reported as a flag.

**Arguments**:

- `path` - The .xlsx or .csv export of the inventory.


**Returns**:

  The inventory as read.


**Raises**:

- `FlowInventoryError` - The file type is not .xlsx or .csv, the grid
  cannot be read, or the file lacks a required column.

<a id="sas_lineage.parser.flow_inventory.add_flows"></a>

#### add\_flows

```python
def add_flows(inventory: FlowInventory, assembly: Assembly,
              jobs: dict[str, Job], flows: list[Flow], pairs: list[JobPair],
              code_dir: Path | None) -> dict
```

Merge the inventory's flow membership into each job.

**Arguments**:

- `inventory` - The inventory as read.
- `assembly` - The Provenance under construction.
- `jobs` - The run's jobs by id; takes a job the inventory alone names.
- `flows` - The run's flows; takes the inventory's new ones.
- `pairs` - The jobs' code and log files.
- `code_dir` - The folder of the code; None where there is none.


**Returns**:

  The inventory report: each flow's jobs, the jobs with no code and the
  code files in no flow.

<a id="sas_lineage.parser.flow_inventory.add_tables"></a>

#### add\_tables

```python
def add_tables(inventory: FlowInventory, assembly: Assembly,
               jobs: Mapping[str, Job],
               pairs: list[JobPair]) -> dict[str, JobTables]
```

Fill jobs that have no code from the inventory's table rows.

**Arguments**:

- `inventory` - The inventory as read.
- `assembly` - The Provenance under construction.
- `jobs` - The run's jobs by id, the inventory's among them.
- `pairs` - The jobs' code and log files.


**Returns**:

  The rows of each job that has code, to compare with what is parsed.

<a id="sas_lineage.parser.flow_inventory.diff_tables"></a>

#### diff\_tables

```python
def diff_tables(assembly: Assembly, jobs: Mapping[str, Job],
                listed: Mapping[str, JobTables]) -> dict
```

Inventory rows against parsed tables, for jobs with code.

**Arguments**:

- `assembly` - The Provenance under construction.
- `jobs` - The run's jobs by id.
- `listed` - What `add_tables` gave.


**Returns**:

  The count of matches and what only one side has.

<a id="sas_lineage.parser.log_resolver"></a>

# log\_resolver

Resolves macro variables from verbose execution logs.

Strategy: logs emitted with MPRINT/SYMBOLGEN/MLOGIC options contain
fully-resolved macro variable values. A value the code settles at a
place wins there; the log fills what the code cannot say (ADR 0003). A
log value is one flat value for the whole run, so where no %LET is
replayed it is the fallback, and a value from the code that the log
never states is Flagged.

<a id="sas_lineage.parser.log_resolver.LogResolver"></a>

## LogResolver

```python
class LogResolver()
```

Extracts macro variable resolutions from a SAS log file.

The values the log states are kept beside the ones the code sets, so
that each place in the program is read with the value it had in the
run. The executed statements, row counts, column notes and listings
the log shows are kept too.

<a id="sas_lineage.parser.log_resolver.LogResolver.__init__"></a>

#### \_\_init\_\_

```python
def __init__(log_path: Path | None) -> None
```

Reads the log at `log_path` when one is given and exists.

**Arguments**:

- `log_path` - The SAS log to read, or None for no log.

<a id="sas_lineage.parser.log_resolver.LogResolver.disagreements"></a>

#### disagreements

```python
def disagreements(job_id: str) -> list[Flag]
```

Flags where the code and the log give a value differently.

A value the code sets that the log does not state is flagged, and
so is a column list that differs from the COLUMNS export. A
password, or a name that is secret, is not shown in the flag.

**Arguments**:

- `job_id` - The id of the job the flags are for.


**Returns**:

  One flag for each disagreement found.

<a id="sas_lineage.parser.log_resolver.LogResolver.load_code_macros"></a>

#### load\_code\_macros

```python
def load_code_macros(code: str) -> None
```

Seed %LET / %SYSLPUT literals from code as a fallback.

Only fills names the log did not already resolve: what a %LET
settles at a place is replayed there, and wins.

**Arguments**:

- `code` - The code whose %LET and %SYSLPUT literals are seeded.

<a id="sas_lineage.parser.log_resolver.LogResolver.apply_lets"></a>

#### apply\_lets

```python
def apply_lets(code: str) -> None
```

Replays the %LETs in a block, in order, into the current scope.

**Arguments**:

- `code` - The block whose %LET statements are replayed.

<a id="sas_lineage.parser.log_resolver.LogResolver.define_relay"></a>

#### define\_relay

```python
def define_relay(view: tuple[str, str], source: tuple[str, str],
                 computed: set[str], mapping: dict[str, list[str]]) -> None
```

Record that ``view`` relays ``source``, bar its computed columns.

``mapping`` is each view column -> the source columns it reads.

**Arguments**:

- `view` - The libref and name of the relay view.
- `source` - The libref and name of the table the view relays.
- `computed` - The view's columns that are not relayed from source.
- `mapping` - Each view column and the source columns it reads.

<a id="sas_lineage.parser.log_resolver.LogResolver.relay_map"></a>

#### relay\_map

```python
def relay_map(
    view: tuple[str,
                str]) -> tuple[tuple[str, str], dict[str, list[str]]] | None
```

Gives a relay view's source table and column map, if it is one.

**Arguments**:

- `view` - The libref and name of the table to look up.


**Returns**:

  The source table and the column map, or None where the table
  is not a relay view.

<a id="sas_lineage.parser.log_resolver.LogResolver.through_relay"></a>

#### through\_relay

```python
def through_relay(table: tuple[str, str],
                  column: str) -> tuple[str, str] | None
```

Finds where a read of ``table.column`` really comes from.

``table`` itself unless it is a relay view; a relay's own computed
column has no source table (None).

**Arguments**:

- `table` - The libref and name of the table that is read.
- `column` - The column that is read.


**Returns**:

  The table the column is read from, or None for a computed
  column of a relay.

<a id="sas_lineage.parser.log_resolver.LogResolver.scd2_target"></a>

#### scd2\_target

```python
def scd2_target() -> tuple[str, str] | None
```

Gives the loader target while inside a hand-written SCD2 step.

The target is read from the output macro variable, and is settled
only when that value holds no macro reference.

**Returns**:

  The libref and name of the loader target in upper case, or
  None outside an SCD2 step or where the target is not known.

<a id="sas_lineage.parser.log_resolver.LogResolver.is_scd2_scratch"></a>

#### is\_scd2\_scratch

```python
def is_scd2_scratch(libref: str, name: str) -> bool
```

Tells whether a table is one the SCD2 loader stages through.

Such a table is an etls_* table in a temporary library, and only
counts while the job is inside an SCD2 step.

**Arguments**:

- `libref` - The libref of the table.
- `name` - The name of the table.


**Returns**:

  True when the table is one the SCD2 loader stages through.

<a id="sas_lineage.parser.log_resolver.LogResolver.note_columns"></a>

#### note\_columns

```python
def note_columns(table: tuple[str, str],
                 names: list[str],
                 *,
                 inferred: bool = False,
                 staging: bool = False) -> None
```

Record the columns a step gave ``table``, in order.

``inferred`` marks a partial view, an INSERT's column list, and
``staging`` a step that only stages the SCD2 loader's target.

**Arguments**:

- `table` - The libref and name of the table.
- `names` - The columns the step gave the table, in order.
- `inferred` - Whether the columns come from a partial view or an
  INSERT's column list.
- `staging` - Whether the step only stages the SCD2 loader's target.

<a id="sas_lineage.parser.log_resolver.LogResolver.note_staged"></a>

#### note\_staged

```python
def note_staged(target: tuple[str, str]) -> None
```

Record that the SCD2 loader stages columns into ``target``.

The ones noted for it may not be all it has.

**Arguments**:

- `target` - The libref and name of the loader target.

<a id="sas_lineage.parser.log_resolver.LogResolver.note_set_by_loader"></a>

#### note\_set\_by\_loader

```python
def note_set_by_loader(target: tuple[str, str], names: list[str]) -> None
```

Record columns the SCD2 loader sets on ``target`` itself.

**Arguments**:

- `target` - The libref and name of the loader target.
- `names` - The columns the loader sets.

<a id="sas_lineage.parser.log_resolver.LogResolver.table_key"></a>

#### table\_key

```python
def table_key(table: tuple[str, str]) -> tuple[str, str]
```

Gives the key a table is stored under.

The libref is taken as the mint resolves it, and both parts are
upper case.

**Arguments**:

- `table` - The libref and name of the table.


**Returns**:

  The upper-case libref and name used as the table's key.

<a id="sas_lineage.parser.log_resolver.LogResolver.drop_assumed"></a>

#### drop\_assumed

```python
def drop_assumed(table: tuple[str, str]) -> None
```

Stop borrowing other jobs' columns for ``table``.

Afterwards, reads of the table use only the columns this job notes
for it.

**Arguments**:

- `table` - The libref and name of the table.

<a id="sas_lineage.parser.log_resolver.LogResolver.full_write"></a>

#### full\_write

```python
def full_write(table: tuple[str, str]) -> Shape | None
```

The very shape the last full write of ``table`` left.

**Arguments**:

- `table` - The libref and name of the table.


**Returns**:

  The shape of the table after its last full write, or None.

<a id="sas_lineage.parser.log_resolver.LogResolver.columns_of"></a>

#### columns\_of

```python
def columns_of(table: tuple[str, str]) -> list[str]
```

The columns this job noted for ``table``, else other jobs'.

Other jobs' columns are used only where this job noted none.

**Arguments**:

- `table` - The libref and name of the table.


**Returns**:

  The column names of the table.

<a id="sas_lineage.parser.log_resolver.LogResolver.shape_of"></a>

#### shape\_of

```python
def shape_of(table: tuple[str, str]) -> list[str] | None
```

Every column of a table, None where they are not all known.

A table whose columns are only partly known gives None.

**Arguments**:

- `table` - The libref and name of the table.


**Returns**:

  Every column name of the table, or None where they are not all
  known.

<a id="sas_lineage.parser.log_resolver.LogResolver.columns_listed"></a>

#### columns\_listed

```python
def columns_listed(table: tuple[str, str]) -> tuple[str, ...] | None
```

Every column of an exported table before this job's writes end.

**Arguments**:

- `table` - The libref and name of the table.


**Returns**:

  The column names, or None where none are known.

<a id="sas_lineage.parser.log_resolver.LogResolver.columns_after_write"></a>

#### columns\_after\_write

```python
def columns_after_write(table: tuple[str, str], sure: list[str]) -> list[str]
```

Some columns of a table whose write here cannot list them.

**Arguments**:

- `table` - The libref and name of the table.
- `sure` - The columns already known to be in the table.


**Returns**:

  The column names of the table that are known.

<a id="sas_lineage.parser.log_resolver.LogResolver.columns_partly"></a>

#### columns\_partly

```python
def columns_partly(table: tuple[str, str]) -> list[str]
```

Some columns of a table another step or job writes.

**Arguments**:

- `table` - The libref and name of the table.


**Returns**:

  The column names that are known for the table.

<a id="sas_lineage.parser.log_resolver.LogResolver.columns_inferred"></a>

#### columns\_inferred

```python
def columns_inferred(table: tuple[str, str]) -> bool
```

Tells whether ``columns_of(table)`` rests only on INSERT lists.

**Arguments**:

- `table` - The libref and name of the table.


**Returns**:

  True when the columns come only from INSERT column lists.

<a id="sas_lineage.parser.log_resolver.LogResolver.declared_columns"></a>

#### declared\_columns

```python
def declared_columns() -> dict[tuple[str, str], tuple[list[str], bool]]
```

Each table's columns as this job wrote them; inferred or not.

**Returns**:

  For each table, its column names and whether they are inferred.

<a id="sas_lineage.parser.log_resolver.LogResolver.unknown_tables"></a>

#### unknown\_tables

```python
def unknown_tables() -> set[tuple[str, str]]
```

Tables read before any step of this job noted their columns.

**Returns**:

  The libref and name of each such table.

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

**Arguments**:

- `table` - The libref and name of the key-join work table.
- `source` - The libref and name of the table it carries columns of.
- `keys` - Each key column and the table it was read from.

<a id="sas_lineage.parser.log_resolver.LogResolver.keyed"></a>

#### keyed

```python
def keyed(
    table: tuple[str, str]
) -> tuple[tuple[str, str], dict[str, tuple[str, str]]] | None
```

Gives the source and key map that ``define_keyed`` recorded.

**Arguments**:

- `table` - The libref and name of the key-join work table.


**Returns**:

  The source table and the key map, or None where the table was
  not recorded as a key-join work table.

<a id="sas_lineage.parser.log_resolver.LogResolver.run_timestamps"></a>

#### run\_timestamps

```python
def run_timestamps() -> list[datetime]
```

Return run timestamps found in the log (for cadence inference).

**Returns**:

  The timestamps in the order the log gives them.

<a id="sas_lineage.parser.log_resolver.LogResolver.log_step_count"></a>

#### log\_step\_count

```python
def log_step_count() -> int
```

Number of DATA/PROC step-completion NOTEs seen in the log.

**Returns**:

  The count of step-completion NOTEs.

<a id="sas_lineage.parser.log_resolver.LogResolver.mprint_statements"></a>

#### mprint\_statements

```python
def mprint_statements() -> list[str]
```

Return fully-resolved statement text captured from MPRINT lines.

**Returns**:

  The statement text of each MPRINT line, in log order.

<a id="sas_lineage.parser.log_resolver.LogResolver.executed_code"></a>

#### executed\_code

```python
def executed_code() -> str
```

Reassemble MPRINT fragments into a parseable code stream.

MPRINT lines are post-macro-expansion executed statements; joined
one per line they feed straight back through the block splitter.

**Returns**:

  The executed statements, one per line.

<a id="sas_lineage.parser.log_resolver.LogResolver.executed_line_numbers"></a>

#### executed\_line\_numbers

```python
def executed_line_numbers() -> list[int]
```

The log line of each line of `executed_code`.

**Returns**:

  The log line number of each line of `executed_code`.

<a id="sas_lineage.parser.log_resolver.LogResolver.executed_macros"></a>

#### executed\_macros

```python
def executed_macros() -> dict[int, str]
```

The macro each MPRINT line names, by log line.

`outer.inner` names one that another macro called.

**Returns**:

  The macro name of each MPRINT line, keyed by its log line.

<a id="sas_lineage.parser.log_resolver.LogResolver.wrapped_lines"></a>

#### wrapped\_lines

```python
def wrapped_lines() -> list[int]
```

Indexes of the lines of `executed_code` that the log cut off.

**Returns**:

  The index of each cut line in `executed_code`.

<a id="sas_lineage.parser.log_resolver.LogResolver.row_counts"></a>

#### row\_counts

```python
def row_counts() -> dict[str, int]
```

Table name (upper) → last observed row count from log NOTEs.

**Returns**:

  The last row count seen in the log for each table.

<a id="sas_lineage.parser.log_resolver.LogResolver.datatype"></a>

#### datatype

```python
def datatype(column_name: str) -> str | None
```

Return the logged SAS datatype (CHAR/NUM) for a column, if known.

**Arguments**:

- `column_name` - The name of the column.


**Returns**:

  The SAS datatype of the column, or None where the log does not
  say.

<a id="sas_lineage.parser.log_resolver.LogResolver.resolve"></a>

#### resolve

```python
def resolve(value: str) -> tuple[str, bool]
```

Replace &macvar references in value using log-resolved table.

fully_resolved is False if any &macvar remains after substitution.

**Arguments**:

- `value` - The text whose &macvar references are replaced.


**Returns**:

  (resolved_value, fully_resolved): the text with its references
  replaced, and whether no &macvar remains in it.

<a id="sas_lineage.parser.log_resolver.LogResolver.enter"></a>

#### enter

```python
def enter(before: str, block: str = "") -> None
```

Sets what is read next to ``block``, which runs after ``before``.

A name the block itself sets has its new value only if that is set
before the block first reads it.

**Arguments**:

- `before` - The code that runs before the block.
- `block` - The code that is read next.

<a id="sas_lineage.parser.log_resolver.LogResolver.place"></a>

#### place

```python
def place(within: str = "") -> None
```

Reads what follows with the values the %LETs run so far leave.

Those are the values before the block, then those of ``within``.

**Arguments**:

- `within` - The code of the block that runs before what follows.

<a id="sas_lineage.parser.log_resolver.LogResolver.in_macro"></a>

#### in\_macro

```python
def in_macro() -> bool
```

Tells whether what is read now stands in the text of a macro.

A macro parameter there may hold another value than the variable
has outside.

**Returns**:

  True when the last macro marker read is a %macro.

<a id="sas_lineage.parser.log_resolver.LogResolver.two_part"></a>

#### two\_part

```python
def two_part(code: str) -> str
```

Puts values into the references in ``code`` that are read wrongly.

Covers `&&t&i`, `c.&col`, a macro alias, and a SELECT item that is
only a reference, whose value may list several columns. One that is
not certain stays as written, for its Gap.

**Arguments**:

- `code` - The SAS code whose references are given values.


**Returns**:

  The code, with the certain references given their values.

<a id="sas_lineage.parser.log_resolver.LogResolver.held"></a>

#### held

```python
def held(code: str = "", starts: Iterable[int] = ()) -> macros.Held
```

Gives what the hand reader needs to follow values by the same rule.

It holds what ``code`` leaves at each of ``starts``.

**Arguments**:

- `code` - The code whose values are followed.
- `starts` - The offsets in ``code`` at which the values are read.


**Returns**:

  The values to follow, at each start, by the same rule as the
  log-based reading.

<a id="sas_lineage.parser.log_resolver.LogResolver.doubted"></a>

#### doubted

```python
def doubted(text: str) -> list[str]
```

Lists what is not certain about the values ``text`` reads here.

This is `macro_text.doubted` at this place.

**Arguments**:

- `text` - The text whose values are read.


**Returns**:

  A message for each value that is not certain.

<a id="sas_lineage.parser.log_resolver.LogResolver.rests_on_log"></a>

#### rests\_on\_log

```python
def rests_on_log(name: str) -> bool
```

Tells whether only the log says what the code before here leaves.

That is so when the code sets ``name`` to what cannot be worked out,
or calls a macro that is not supplied after setting it. That code
may have changed since the run the log is of.

**Arguments**:

- `name` - The macro variable name.


**Returns**:

  True when only the log says what ``name`` holds at this place.

<a id="sas_lineage.parser.log_resolver.LogResolver.value_here"></a>

#### value\_here

```python
def value_here(name: str) -> str | None
```

Gives the value of a name at this place, noted as used.

It is the value read at this place, or else the value that no %LET
above gives.

**Arguments**:

- `name` - The macro variable name, in any case.


**Returns**:

  The value, or None where it is not known.

<a id="sas_lineage.parser.log_resolver.LogResolver.read_text"></a>

#### read\_text

```python
def read_text(text: str) -> tuple[str, list[str]]
```

Reads ``text`` as `macro_text.read_text` does, at this place.

A password is never read as a name.

**Arguments**:

- `text` - The text to read.


**Returns**:

  The text as read, and the list `macro_text.read_text` returns
  beside it.

<a id="sas_lineage.parser.log_resolver.LogResolver.macro_values"></a>

#### macro\_values

```python
def macro_values() -> list[tuple[str, str]]
```

Lists every (name, value) known, from the log or the code.

Each macro parameter the log gives is included too. Parameters are
local to their call, so `resolve` does not use them.

**Returns**:

  Every known (name, value) pair.

<a id="sas_lineage.parser.log_resolver.LogResolver.get"></a>

#### get

```python
def get(name: str) -> str | None
```

Gives the value of a name in scope, else the value the log states.

**Arguments**:

- `name` - The macro variable name, in any case.


**Returns**:

  The value, or None where it is not known.

<a id="sas_lineage.parser.log_resolver.unquote_macro"></a>

#### unquote\_macro

```python
def unquote_macro(value: str) -> str
```

Drops macro quoting functions, so %nrquote(X) is X to the parser.

Quoting functions may be nested, so they are removed until none is
left.

**Arguments**:

- `value` - The text that may be wrapped in quoting functions.


**Returns**:

  The text inside the quoting functions.

<a id="sas_lineage.parser.failed_program"></a>

# failed\_program

Keeps a failed program from stopping the run.

What was seen of the program is left out, and each table it writes has a Gap
that says so.

<a id="sas_lineage.parser.failed_program.Failure"></a>

## Failure

```python
@dataclass
class Failure()
```

One program the tool failed on.

Holds the job, the program's name and the first error the tool raised
while it was read.

<a id="sas_lineage.parser.failed_program.Failure.what"></a>

#### what

```python
@property
def what() -> str
```

The error's type and the place in the tool.

Never its message, which may quote the code, and so a password.

<a id="sas_lineage.parser.failed_program.Failure.flag"></a>

#### flag

```python
def flag() -> Flag
```

Makes the flag that says the program could not be read.

**Returns**:

  A hand-written code flag on the job, naming the error and place.

<a id="sas_lineage.parser.failed_program.Failures"></a>

## Failures

```python
class Failures(dict[str, Failure])
```

The failed programs by job id, with the first error of each program.

Each job keeps the first error, so a later error does not replace it.

<a id="sas_lineage.parser.failed_program.Failures.guard"></a>

#### guard

```python
@contextmanager
def guard(job_id: str, program: str) -> Iterator[None]
```

Keeps an error that one stage raises on one program, not the run.

**Arguments**:

- `job_id` - The job the program belongs to.
- `program` - The name of the program.


**Yields**:

  Nothing. An error the stage raises is kept as the job's failure.

<a id="sas_lineage.parser.failed_program.lost_writes"></a>

#### lost\_writes

```python
def lost_writes(failure: Failure, texts: list[str], mint: TableMint,
                outputs: set[str]) -> tuple[list[Table], list[StepWrite]]
```

Finds the tables a failed program writes, by a plain scan of its text.

Each table, and each of `outputs`, gets a write that says nothing of it
is traced.

**Arguments**:

- `failure` - The program that could not be read.
- `texts` - The code of the program that was not read.
- `mint` - Mints the table identities.
- `outputs` - The tables the job is known to write.


**Returns**:

  The tables found, and a write of each one that has a Gap.

<a id="sas_lineage.parser.failed_program.stubbed_writes"></a>

#### stubbed\_writes

```python
def stubbed_writes(job_id: str, program: str, texts: list[str],
                   mint: TableMint, outputs: set[str],
                   why: str) -> tuple[list[Table], list[StepWrite]]
```

Finds the tables written by a program the tool could not read.

This is `lost_writes`, for any reason the texts were not read.

**Arguments**:

- `job_id` - The job the program belongs to.
- `program` - The name of the program.
- `texts` - The code of the program that was not read.
- `mint` - Mints the table identities.
- `outputs` - The tables the job is known to write.
- `why` - The reason that goes on each Gap.


**Returns**:

  The tables found, and a write of each one, with the reason why.

<a id="sas_lineage.parser.stub_trace"></a>

# stub\_trace

What a DATA step the translator could not read still says for sure.

The step is followed statement by statement on a short list of forms:
assignments, sum statements, `if ... then` and `else`, `do` and `end`
blocks, the declarations, and the `infile` and `input` of a file read. An
assignment replaces what a variable came from; after an `if` it has what
either branch left, and what the condition reads where a branch sets it.
With an `output` in the step a column has what it held at each one, else
what it holds at the end; `return` ends the trace.
What a variable keeps from row to row is found by following the step again
until nothing changes. A `%if` that was not worked out may hold the same
but the declarations: what it assigns, and what reads that, gets no
source. Any other statement ends the trace: `None` comes back and nothing
is claimed.
What an expression reads is told by the translator, as for any other step;
where it cannot tell, only the variable assigned is in doubt.

<a id="sas_lineage.parser.stub_trace.KNOWN"></a>

#### KNOWN

fmt: skip

<a id="sas_lineage.parser.stub_trace.data_options"></a>

#### data\_options

```python
def data_options(head: str) -> str | None
```

Options of the one table a DATA statement names.

None when the statement is not a DATA statement that names one table.

**Arguments**:

- `head` - The first statement of a step, as text.


**Returns**:

  The text between the table's parentheses, or an empty string when it
  has none; None when the statement names no single table.

<a id="sas_lineage.parser.stub_trace.for_one_table"></a>

#### for\_one\_table

```python
def for_one_table(statements: list[str],
                  output: tuple[str, str]) -> list[str] | None
```

The step as if it wrote only the one table.

A step that writes several tables is read as one that writes only the
output table. An output of another table does nothing here.

**Arguments**:

- `statements` - The statements of a DATA step, the first being its DATA
  statement.
- `output` - The library and name of the table being read, in lower case.


**Returns**:

  The statements rewritten for that one table, or None where the DATA
  statement is not a list of tables or no row is written to this one.

<a id="sas_lineage.parser.stub_trace.list_words"></a>

#### list\_words

```python
def list_words(statements: list[str], word: str) -> list[str]
```

The words of a step's keep or drop statements.

Numbered ranges are written out in full before the words are split.

**Arguments**:

- `statements` - The statements of a DATA step.
- `word` - Either keep or drop.


**Returns**:

  The lower-case words of the matching statements, in order.

<a id="sas_lineage.parser.stub_trace.writes_column"></a>

#### writes\_column

```python
def writes_column(name: str, shown: str, keeps: list[str], drops: list[str],
                  options: dict[str, list[str]]) -> bool | None
```

Whether a column stays in the table a step writes.

The step's statements hold the column under its name, and the DATA
statement options hold it under the shown name, after renames.

**Arguments**:

- `name` - The column name as the step's code holds it.
- `shown` - The column name as the DATA statement shows it, after renames.
- `keeps` - The words of the step's keep statements.
- `drops` - The words of the step's drop statements.
- `options` - The keep and drop lists of the DATA statement, keyed by
  option.


**Returns**:

  True if the column is written, False if it is not, and None where the
  code alone does not say.

<a id="sas_lineage.parser.stub_trace.kept_names"></a>

#### kept\_names

```python
def kept_names(text: str) -> list[str] | None
```

Columns a step's own lists keep, by name.

None when the lists do not give the columns by name, or when a rename
statement is present.

**Arguments**:

- `text` - The full text of a DATA step.


**Returns**:

  The kept column names in lower case, or None when they are not all
  named.

<a id="sas_lineage.parser.stub_trace.dataset_lists"></a>

#### dataset\_lists

```python
def dataset_lists(text: str) -> tuple[dict, dict[str, str], list[str]]
```

Keep and drop lists, renames and in= flags of options.

**Arguments**:

- `text` - The dataset options written between parentheses.


**Returns**:

  A tuple of the keep and drop lists keyed by option, a map of new name
  to old name, and the in= flag names, all in lower case.

<a id="sas_lineage.parser.stub_trace.Trace"></a>

## Trace

```python
@dataclass
class Trace()
```

Output columns, each with the input columns it came from.

A column in `loose` may have other sources. The reasons why follow.

<a id="sas_lineage.parser.stub_trace.Trace.whole"></a>

#### whole

no column of the table is missing from `columns`

<a id="sas_lineage.parser.stub_trace.names_read"></a>

#### names\_read

```python
def names_read(statements: list[Any]) -> list[str]
```

Names a DATA or PROC SORT step reads from rows.

For a DATA step these are the names in its by statements and expressions.
For a PROC SORT they are its by names. Any other step reads none.

**Arguments**:

- `statements` - The statements of one step, each with its keyword and text.


**Returns**:

  The distinct names the step reads from its rows, leaving out names the
  step itself creates.

<a id="sas_lineage.parser.stub_trace.never_written"></a>

#### never\_written

```python
def never_written(statements: list[str]) -> tuple[set[str], set[str]]
```

Names a step holds that SAS writes to no table.

These are the names its input options fill, and the names only a retain
with no first value declares. The second group may still be columns of an
input.

**Arguments**:

- `statements` - The statements of a DATA step.


**Returns**:

  A tuple of the lower-case names that input options fill, and the
  lower-case names that only a retain declares.

<a id="sas_lineage.parser.stub_trace.without_ifs"></a>

#### without\_ifs

```python
def without_ifs(block: str) -> str | None
```

The block without its %if words and tests.

None when the block has no %if. What is left says whether it holds other
macro code.

**Arguments**:

- `block` - The macro code text to strip.


**Returns**:

  The text with its %if words and tests removed, or None when it has no
  %if.

<a id="sas_lineage.parser.stub_trace._State"></a>

## \_State

```python
@dataclass
class _State()
```

What each variable set so far in the row came from.

<a id="sas_lineage.parser.stub_trace._State.copy"></a>

#### copy

```python
def copy() -> _State
```

Returns a copy of this state with its own dicts.

A branch can change its own state without changing the state it started
from.

**Returns**:

  a new state holding copies of the assigned and loose maps

<a id="sas_lineage.parser.stub_trace.trace_data_step"></a>

#### trace\_data\_step

```python
def trace_data_step(
    text: str,
    output: tuple[str, str],
    known: Callable[[tuple[str, str]], list[str] | None],
    asked: frozenset[str] = frozenset()
) -> Trace | None
```

Traces where a DATA step's output columns come from.

For a step that reads a file, known(FILE) gives the variables of its table
in the order SAS lists them, and its sources are under FILE. Returns None
when a statement is not one the trace follows.

**Arguments**:

- `text` - source text of the DATA step, including its statements
- `output` - the table the step writes, as a library and member name pair
- `known` - gives the variable list of a table, or None when it is not known
- `asked` - columns that later steps read from the output table


**Returns**:

  the trace of the step, or None when a statement is not one the trace
  follows

<a id="sas_lineage.parser.ownership"></a>

# ownership

Who reads which block of a job's code.

A User program, and the text between DI's User Written markers, belong to
the user reader. Every other block is DI-generated and belongs to the
extractors. A block has one owner, in the code and in the executed code
from the log alike.

<a id="sas_lineage.parser.ownership.Ownership"></a>

## Ownership

```python
class Ownership()
```

Which blocks of a job's code belong to the user reader.

The user blocks are found once, from the code or from the spans given,
and then answer for every block the readers meet, in the code and in
the log.

<a id="sas_lineage.parser.ownership.Ownership.__init__"></a>

#### \_\_init\_\_

```python
def __init__(code: str = "",
             *,
             whole: bool = False,
             spans: list[tuple[Span, str]] | None = None) -> None
```

Work out the user blocks of `code`, unless they are given.

A code with no DI steps is user code all through. Otherwise its user
blocks are found from its DI markers.

**Arguments**:

- `code` - The code of the job.
- `whole` - True when all of the code is user code.
- `spans` - The user blocks, each with the name of its DI step; found
  from `code` when None.

<a id="sas_lineage.parser.ownership.Ownership.nothing"></a>

#### nothing

```python
@classmethod
def nothing(cls) -> Ownership
```

An Ownership that gives no block to the user reader.

**Returns**:

  An Ownership with no user code in it.

<a id="sas_lineage.parser.ownership.Ownership.owns"></a>

#### owns

```python
def owns(text: str, start: int) -> bool
```

Whether the block `text`, found at offset `start`, is user code.

A block is user code when all the code is, or when it starts inside a
user span. Its text is then kept for the executed code.

**Arguments**:

- `text` - The block of code.
- `start` - The offset of the block in the code.


**Returns**:

  True when the user reader owns the block.

<a id="sas_lineage.parser.ownership.Ownership.region"></a>

#### region

```python
def region(text: str, start: int) -> str | None
```

The name of the DI step whose markers hold the block, if any.

**Arguments**:

- `text` - The block of code.
- `start` - The offset of the block in the code.


**Returns**:

  The name of the DI step, or None when no marker holds the block.

<a id="sas_lineage.parser.ownership.Ownership.for_executed"></a>

#### for\_executed

```python
def for_executed() -> Ownership
```

The rule for the log's executed code.

A User program is all user code. In a DI job a block is user code
only when its text is that of a user block of the code.

**Returns**:

  An Ownership that matches the user blocks of this one by text.

<a id="sas_lineage.parser.ownership.Ownership.owns_executed"></a>

#### owns\_executed

```python
def owns_executed(text: str) -> bool
```

Whether the executed block `text` is user code.

**Arguments**:

- `text` - The executed block of code.


**Returns**:

  True when all the code is user code, or the text is that of a
  user block.

<a id="sas_lineage.parser.ownership.Ownership.user_text"></a>

#### user\_text

```python
def user_text(code: str) -> str
```

The code with everything the user reader does not own blanked.

Lines and offsets stay. DI's `_INPUT` and `_OUTPUT` assignments
before each region stay, so the user code can name its tables, and
so does each macro it may call.

**Arguments**:

- `code` - The code of the job.


**Returns**:

  The code, with the blocks the user reader does not own blanked.

<a id="sas_lineage.parser.user_lineage"></a>

# user\_lineage

Column lineage read off the tree of a translated step.

A step's tree names, for each column it writes, the columns it reads. A
`*` hides names: where the columns of the table it reads are known they are
listed, and where they are not, only the columns the step names itself and
the ones a later step reads from the result are traced. Anything the tree
does not settle comes back with a `doubt` saying why, never as a guess.
A value whose sources are all known, but which the order of the rows
decides, carries that in `by_row` instead.

<a id="sas_lineage.parser.user_lineage.Found"></a>

#### Found

origins, doubt, by_row

<a id="sas_lineage.parser.user_lineage.MAY_ALSO"></a>

#### MAY\_ALSO

one source known, and another not

<a id="sas_lineage.parser.user_lineage.Col"></a>

## Col

```python
@dataclass
class Col()
```

A column a step writes, with where its value comes from.

<a id="sas_lineage.parser.user_lineage.Col.__post_init__"></a>

#### \_\_post\_init\_\_

```python
def __post_init__() -> None
```

Sets the formula from logic when none is given.

<a id="sas_lineage.parser.user_lineage.Lists"></a>

## Lists

```python
@dataclass(frozen=True)
class Lists()
```

`keep`, `drop`, `rename`, `in` written at one place, lower case.

<a id="sas_lineage.parser.user_lineage.Lists.before"></a>

#### before

```python
def before(name: str) -> tuple[str, bool] | None
```

Finds what a column was called before a rename or drop.

Says whether it is sure the step leaves the column. None means the step
surely does not leave it.

**Arguments**:

- `name` - The column name as it stands after the step.


**Returns**:

  The old name and whether it is sure the step leaves it, or None if
  surely not.

<a id="sas_lineage.parser.user_lineage.Base"></a>

## Base

```python
class Base()
```

A stored table a step reads.

<a id="sas_lineage.parser.user_lineage.Base.__init__"></a>

#### \_\_init\_\_

```python
def __init__(ref: TableRef, walker: Walker) -> None
```

Pairs a table reference with the walker that reads it.

**Arguments**:

- `ref` - The table reference this frame stands for.
- `walker` - The walker that resolves columns for the reference.

<a id="sas_lineage.parser.user_lineage.Base.tables"></a>

#### tables

```python
def tables() -> list[str]
```

Lists the label of this frame's table.

**Returns**:

  A list holding only the frame's label.

<a id="sas_lineage.parser.user_lineage.Base.names"></a>

#### names

```python
def names() -> list[str] | None
```

Lists the columns known for this frame's table.

**Returns**:

  The known column names, or None when they are not known.

<a id="sas_lineage.parser.user_lineage.Base.has"></a>

#### has

```python
def has(name: str) -> bool | None
```

Tells whether a table has a column, if it is known.

An unlisted table surely has what its writing step wrote.

**Arguments**:

- `name` - The column name to look for.


**Returns**:

  True or False when known, or None when it cannot be told.

<a id="sas_lineage.parser.user_lineage.Base.named"></a>

#### named

```python
def named() -> list[str]
```

Lists the columns surely there when a list hides the rest.

**Returns**:

  The columns the writing step surely gave, or an empty list.

<a id="sas_lineage.parser.user_lineage.Base.earlier"></a>

#### earlier

```python
def earlier() -> list[str]
```

Lists the columns the writing step surely gave the table.

This holds whether or not the step lists them all.

**Returns**:

  The names of the columns the writing step surely gave, if known.

<a id="sas_lineage.parser.user_lineage.Base.was_read"></a>

#### was\_read

```python
def was_read(name: str) -> bool
```

Whether this view's walker surely reads a column.

**Arguments**:

- `name` - Column name to check.


**Returns**:

  Whether the walker surely reads the column from the source.

<a id="sas_lineage.parser.user_lineage.Base.left_out"></a>

#### left\_out

```python
def left_out(name: str) -> bool
```

Whether the writer leaves the named column out.

**Arguments**:

- `name` - Column name to check.


**Returns**:

  True when the writer exists and the walker leaves the column out.

<a id="sas_lineage.parser.user_lineage.Base.lookup"></a>

#### lookup

```python
def lookup(name: str) -> Found | None
```

Finds where a column comes from, or None if left out.

A name the columns export does not list is flagged as lacked from the
write.

**Arguments**:

- `name` - Column name to look up.


**Returns**:

  A frozenset holding the (library, table, column) origin, then two
  empty strings; None when left out.

<a id="sas_lineage.parser.user_lineage.Open"></a>

## Open

```python
class Open()
```

The columns a `*` copies from a source, less `gone`, some renamed.

`renamed` maps the new name to the old one. `picked`: only the ones a list
such as `_numeric_` holds.

<a id="sas_lineage.parser.user_lineage.Open.__init__"></a>

#### \_\_init\_\_

```python
def __init__(base: Base | Frame,
             gone: Iterable[str] = (),
             renamed: dict[str, str] | None = None,
             picked: bool = False,
             read: tuple[Statement, ...] = ()) -> None
```

Creates a view of a source with columns dropped or renamed.

The base may be a Frame or another source with the same methods.

**Arguments**:

- `base` - The source being narrowed.
- `gone` - Names of the columns to drop.
- `renamed` - Maps each new name to the old name it replaces.
- `picked` - Whether only some of the base's columns were picked.
- `read` - Statements that read the input the star copies, found from
  the base when not given.

<a id="sas_lineage.parser.user_lineage.Open.label"></a>

#### label

```python
@property
def label() -> str
```

Name of the source, taken from its base.

**Returns**:

  The label of the base source.

<a id="sas_lineage.parser.user_lineage.Open.partly"></a>

#### partly

```python
@property
def partly() -> bool
```

Whether only some of the source's columns are in play.

**Returns**:

  True when columns were picked, or the base frame is partly known.

<a id="sas_lineage.parser.user_lineage.Open.tables"></a>

#### tables

```python
def tables() -> list[str]
```

Names of the tables the base source reads.

**Returns**:

  The tables the base source reads.

<a id="sas_lineage.parser.user_lineage.Open.names"></a>

#### names

```python
def names() -> list[str] | None
```

Column names of the source after renames and drops.

**Returns**:

  The names in the view, or None when they cannot be known.

<a id="sas_lineage.parser.user_lineage.Open.has"></a>

#### has

```python
def has(name: str) -> bool | None
```

Whether the source has the named column, if known.

**Arguments**:

- `name` - Column name to check.


**Returns**:

  True or False when known, None when unsure.

<a id="sas_lineage.parser.user_lineage.Open.left_out"></a>

#### left\_out

```python
def left_out(name: str) -> bool
```

Whether the named column is left out of the source.

**Arguments**:

- `name` - Column name to check.


**Returns**:

  True when the column is dropped or missing from the base.

<a id="sas_lineage.parser.user_lineage.Open.was_read"></a>

#### was\_read

```python
def was_read(name: str) -> bool
```

Whether a step surely reads the column from the source.

**Arguments**:

- `name` - Column name to check.


**Returns**:

  True when the column is surely read from the base.

<a id="sas_lineage.parser.user_lineage.Open.lookup"></a>

#### lookup

```python
def lookup(
        name: str) -> tuple[frozenset[tuple[str, str, str]], str, str] | None
```

Finds a column's origin through the base, if present.

**Arguments**:

- `name` - Column name to look up.


**Returns**:

  The base's origin, marked unsure when not surely read; None if
  absent.

<a id="sas_lineage.parser.user_lineage.Frame"></a>

## Frame

```python
@dataclass
class Frame()
```

The columns a query writes: the ones it names, and the `*`s.

`passes` answers for the lists of the step itself.

<a id="sas_lineage.parser.user_lineage.Frame.label"></a>

#### label

```python
@property
def label() -> str
```

Label for a subquery source.

**Returns**:

  The fixed label, a subquery.

<a id="sas_lineage.parser.user_lineage.Frame.cols_named"></a>

#### cols\_named

```python
def cols_named() -> list[str]
```

Names of the columns this source declares itself.

**Returns**:

  The declared column names, in their stored order.

<a id="sas_lineage.parser.user_lineage.Frame.tables"></a>

#### tables

```python
def tables() -> list[str]
```

Tables read by the items this source opens.

**Returns**:

  The tables of every opened item, in order.

<a id="sas_lineage.parser.user_lineage.Frame.partly"></a>

#### partly

```python
@property
def partly() -> bool
```

Whether any opened item is only partly known.

**Returns**:

  True when any opened item is partly known.

<a id="sas_lineage.parser.user_lineage.Frame.names"></a>

#### names

```python
def names() -> list[str] | None
```

Known column names of the table, or None if unknown.

**Returns**:

  The names that pass the filter, or None when the table cannot be
  listed.

<a id="sas_lineage.parser.user_lineage.Frame.has"></a>

#### has

```python
def has(name: str) -> bool | None
```

Whether the table has the named column, if known.

**Arguments**:

- `name` - Column name to check.


**Returns**:

  True or False when known, None when unsure, after the filter.

<a id="sas_lineage.parser.user_lineage.Frame.left_out"></a>

#### left\_out

```python
def left_out(name: str) -> bool
```

Whether a list surely leaves a column out of the step.

Here or in every table copied. A step that makes columns not listed may
give it.

**Arguments**:

- `name` - Column name, in lower case.


**Returns**:

  True when the lists surely leave the column out, otherwise False.

<a id="sas_lineage.parser.user_lineage.Frame.was_read"></a>

#### was\_read

```python
def was_read(name: str) -> bool
```

Whether an input read the column by name.

**Arguments**:

- `name` - Column name, in lower case.


**Returns**:

  True when the name passes the lists and an input read it, otherwise
  False.

<a id="sas_lineage.parser.user_lineage.Frame.lookup"></a>

#### lookup

```python
def lookup(
        name: str) -> tuple[frozenset[tuple[str, str, str]], str, str] | None
```

Gives where a column comes from and how sure that is.

**Arguments**:

- `name` - Column name, in lower case.


**Returns**:

  The origins, doubt and by-row text of the column, or None when no
  input has it.

<a id="sas_lineage.parser.user_lineage.Walker"></a>

## Walker

```python
class Walker()
```

Reads the tree of every step of a program, in order.

<a id="sas_lineage.parser.user_lineage.Walker.__init__"></a>

#### \_\_init\_\_

```python
def __init__(known_outside: Callable[[TableRef], list[str] | None],
             known_partly: Callable[[TableRef, list[str]], list[str]],
             lacked: Callable[[TableRef, str], None]) -> None
```

Sets up the column tracker with its lookup callbacks.

**Arguments**:

- `known_outside` - Gives the columns of a table outside the job, or
  None when they are not known.
- `known_partly` - Gives the names of a table's columns that are surely
  in it, from the names already known to be there.
- `lacked` - Called with a table and a column name when the table is
  found to lack that column.

<a id="sas_lineage.parser.user_lineage.Walker.known"></a>

#### known

```python
def known(ref: TableRef) -> list[str] | None
```

Returns a table's known columns, or None when unknown.

**Arguments**:

- `ref` - Table reference to find the columns of.


**Returns**:

  The column names of the table in order, or None when they are not
  known.

<a id="sas_lineage.parser.user_lineage.Walker.widening"></a>

#### widening

```python
def widening(ref: TableRef) -> list[str]
```

Lists columns a * copies that cannot be listed in full.

Some of its columns, never all of them.

**Arguments**:

- `ref` - Table reference of a written table.


**Returns**:

  The names of the columns a * carries that are not known in full, or
  an empty list when the columns are known.

<a id="sas_lineage.parser.user_lineage.Walker.note_stub"></a>

#### note\_stub

```python
def note_stub(stub: Stub, names: list[str]) -> None
```

Records the columns a step not translated leaves.

A list that does not name its columns (`o--q`, `p:`) leaves them not
known: `_carried` then answers column by column.

**Arguments**:

- `stub` - The step that was not translated.
- `names` - Column names the step leaves.

<a id="sas_lineage.parser.user_lineage.Walker.overlay"></a>

#### overlay

```python
def overlay(step: Step | Stub, inputs: tuple[TableRef, ...]) -> Frame
```

Passes on the columns of an untranslated step's inputs.

What a DATA step that is not translated passes on from the tables it
reads, through the options each is read with.

**Arguments**:

- `step` - The step not translated, or a stub for it.
- `inputs` - The tables the step reads.


**Returns**:

  A frame that passes on the columns of the inputs, read through
  their options.

<a id="sas_lineage.parser.user_lineage.Walker.wrote"></a>

#### wrote

```python
def wrote(writer: Step | Stub | None, name: str) -> bool | None
```

Whether the table a writer left has a column, if known.

The table is of unknown shape.

**Arguments**:

- `writer` - The step or stub that wrote the table, or None.
- `name` - Column name, in lower case.


**Returns**:

  True if the table has the column, False if it does not, or None
  when unsure.

<a id="sas_lineage.parser.user_lineage.Walker.left_out"></a>

#### left\_out

```python
def left_out(writer: Step | Stub, name: str) -> bool
```

Whether a writer's lists surely leave a column out.

Covers the lists of the step that wrote a table and of those before it.

**Arguments**:

- `writer` - The step or stub that wrote the table.
- `name` - Column name, in lower case.


**Returns**:

  True when the lists surely leave the column out, otherwise False.

<a id="sas_lineage.parser.user_lineage.Walker.read"></a>

#### read

```python
def read(step: Step) -> Frame
```

Works out the output columns of a step from its code.

**Arguments**:

- `step` - The step to read, with its tree and statements.


**Returns**:

  A frame describing the output columns of the step.

<a id="sas_lineage.parser.user_lineage.Walker.note_tested"></a>

#### note\_tested

```python
def note_tested(step: Step | Stub) -> None
```

Records columns a DATA step's conditions read as inputs.

A condition may choose rows only and give no column an origin, yet what
it reads is in the input all the same.

**Arguments**:

- `step` - The step whose conditions are checked.

<a id="sas_lineage.parser.user_lineage.Walker.was_read"></a>

#### was\_read

```python
def was_read(ref: TableRef, name: str) -> bool
```

Whether a column of a table version has been read.

False until every step is read, so that the order of the reader and the
MERGE does not matter.

**Arguments**:

- `ref` - Table reference to the version of the table.
- `name` - Column name, in lower case.


**Returns**:

  True if the column of that version was read by name or carried,
  otherwise False.

<a id="sas_lineage.parser.user_lineage.Walker.names_in"></a>

#### names\_in

```python
def names_in(ref: TableRef) -> set[str]
```

Names a step is known to read from a table version.

Includes names the step that wrote the table is known to copy.

**Arguments**:

- `ref` - The table version to look up, with the step that wrote it.


**Returns**:

  The names read from this version and those its writer copies.

<a id="sas_lineage.parser.user_lineage.Walker.columns"></a>

#### columns

```python
def columns(step: Step, frame: Frame) -> list[Col]
```

Columns a step writes: named, then asked for later.

Call in reverse program order, so every later step has asked.

**Arguments**:

- `step` - The step whose written columns are listed.
- `frame` - The frame the step built.


**Returns**:

  Named columns first, then those later steps asked for from its `*`.

<a id="sas_lineage.parser.user_lineage.Walker.query"></a>

#### query

```python
def query(q: exp.Expression, ctes: dict) -> Frame
```

Builds the frame of columns a query writes.

A set operation merges both sides; EXCEPT keeps only the first side's
columns. Anything other than a plain SELECT gives a frame with a doubt.

**Arguments**:

- `q` - The query expression to read.
- `ctes` - Frames of the CTEs in scope, keyed by name.


**Returns**:

  The frame of columns the query writes.

<a id="sas_lineage.parser.user_lineage.copies_all"></a>

#### copies\_all

```python
def copies_all(statement: Statement, source: str, target: str,
               names: set[str]) -> bool
```

Whether a statement copies unnamed source columns to target.

In doubt, the answer is True.

**Arguments**:

- `statement` - The statement that makes the hop.
- `source` - The source table label.
- `target` - The table the statement writes into.
- `names` - The columns the statement has a hop from.


**Returns**:

  True if the statement may take source columns that it does not name.

<a id="sas_lineage.parser.score_names"></a>

# score\_names

PROC SCORE's score columns: the `_NAME_` values of the rows asked for.

The values are `_NAME_`, or `_MODEL_` where there is no `_NAME_`. They sit in
the rows of the SCORE= table whose `_TYPE_` is the one asked for. The variables
whose coefficients each of them uses are listed too. They are known where the
last step to make that table types the rows in, or is a PROC REG or FACTOR
whose rows are named by the step itself, and nothing later can have changed it.

<a id="sas_lineage.parser.score_names.Scores"></a>

#### Scores

Each score column, with the variables whose coefficients it uses.

<a id="sas_lineage.parser.score_names.score_columns"></a>

#### score\_columns

```python
def score_columns(program: str, name: str, kind: str,
                  predict: bool) -> Scores | None
```

Variables that PROC SCORE takes from a WORK table.

Gives None where rows are left out, the table's making step is not found,
or later code may change the table.

**Arguments**:

- `program` - the SAS code of the job, as it stands, with comments blanked.
- `name` - the name of the WORK table, without its WORK. libref.
- `kind` - the TYPE= value, or empty where none is given.
- `predict` - whether the PREDICT option is set, which treats a coefficient
  of -1 as 0.


**Returns**:

  the variables each score takes, keyed by score name, or None where the
  code does not settle them.

<a id="sas_lineage.parser.sql_passthrough"></a>

# sql\_passthrough

SQL passed through to a database, made readable as PROC SQL.

``split`` takes a PROC SQL block apart: its own statements, and each
statement that sends SQL over a connection (``execute (...) by`` and
``from connection to``) rewritten so that the database's ``schema.table``
reads as ``libref.table``. A table is renamed only when exactly one of the
job's librefs is that schema of the connected database. Where one cannot
be tied, or the database SQL holds something the reader would misread,
the statement is not rewritten and says why.

<a id="sas_lineage.parser.sql_passthrough.location"></a>

#### location

```python
def location(options: str) -> frozenset
```

Gets the options naming a CONNECT's or LIBNAME's database.

**Arguments**:

- `options` - The option text of a CONNECT or LIBNAME statement.


**Returns**:

  A frozen set of (key, value) pairs, with keys lower-cased and values
  unquoted and casefolded.

<a id="sas_lineage.parser.sql_passthrough.Passed"></a>

## Passed

```python
class Passed(NamedTuple)
```

One statement holding database SQL; ``sql`` is read in its place.

``sql`` is what to read in its place, or None when ``why`` says it cannot
be read. ``inner`` is the database SQL as written.

<a id="sas_lineage.parser.sql_passthrough.split"></a>

#### split

```python
def split(block: str, librefs: Librefs,
          libref_database: Callable[[str], Database | None],
          resolve: Callable[[str], str]) -> tuple[str, list[Passed]]
```

Blanks pass-through statements in a block and lists them.

Each pass-through statement is blanked to spaces, with its newlines kept,
so the rest of the block can be read as SAS.

**Arguments**:

- `block` - The SAS code to scan for pass-through statements.
- `librefs` - Resolves a database reach and schema to the job's librefs.
- `libref_database` - Gives the database that a libref of the job connects
  to, or None.
- `resolve` - Resolves macro references in the text of a CONNECT statement.


**Returns**:

  The block with pass-through statements blanked, and the pass-through
  statements found.

<a id="sas_lineage.parser.column_types"></a>

# column\_types

One settled type, format, length and label per column, from what was seen.

A reader says what it saw, and in which job, with `saw`; `settle` alone
sets the column's fields, at the end of a parse or of a harvest handed out
on its own. The order of evidence is `Source`, and nowhere else (ADR
0006). Nothing may rest on which job was read first: a job's name is that
of its file.

<a id="sas_lineage.parser.column_types.Source"></a>

## Source

```python
class Source(IntEnum)
```

Where a fact was seen, the surest first.

Not every source has a reader yet.

<a id="sas_lineage.parser.column_types.Source.PROC_CONTENTS"></a>

#### PROC\_CONTENTS

in a log, for that table

<a id="sas_lineage.parser.column_types.Source.DI_MACRO"></a>

#### DI\_MACRO

DI column macros and generated code

<a id="sas_lineage.parser.column_types.Source.CODE_STATEMENT"></a>

#### CODE\_STATEMENT

hand-written code

<a id="sas_lineage.parser.column_types.Source.DI_DESCRIBES"></a>

#### DI\_DESCRIBES

DI column macros of a User Written step

<a id="sas_lineage.parser.column_types.Source.COLUMNS_EXPORT"></a>

#### COLUMNS\_EXPORT

the columns export, for that table

<a id="sas_lineage.parser.column_types.Source.LOG_BY_NAME"></a>

#### LOG\_BY\_NAME

a log that names the column but not its table

<a id="sas_lineage.parser.column_types.Source.COPY"></a>

#### COPY

inherited through a plain copy

<a id="sas_lineage.parser.column_types.Source.evidence"></a>

#### evidence

```python
@property
def evidence() -> str
```

The name of the source shown beside a value.

A DI_DESCRIBES fact is shown as DI_MACRO.

<a id="sas_lineage.parser.column_types.saw"></a>

#### saw

```python
def saw(column: Column,
        source: Source,
        data_type: str | None = None,
        *,
        format: str | None = None,
        length: int | None = None,
        label: str | None = None,
        job: str = "") -> None
```

Record what one source states about one column.

A label that only repeats the column's name states nothing. An empty
format or label says the column has none. From any source but PROC
CONTENTS that empty statement is kept apart, so it stops a copy from
bringing a format or label without overruling the other sources.

**Arguments**:

- `column` - The column that the facts are about.
- `source` - Where the facts were seen.
- `data_type` - CHAR or NUM, or None when the source states none.
- `format` - The format as written, or None when the source states none.
- `length` - The length of the column, or None when the source states
  none.
- `label` - The label, or None when the source states none.
- `job` - The job that states the facts, or "" for a source that is no
  job's.

<a id="sas_lineage.parser.column_types.keep"></a>

#### keep

```python
def keep(columns: MutableMapping[str, Column], column: Column) -> Column
```

Register a column; the first object of an id stays.

The kept column takes what was seen on this one.

**Arguments**:

- `columns` - The columns by id.
- `column` - The column to register.


**Returns**:

  The column that is kept under the id.

<a id="sas_lineage.parser.column_types.Stated"></a>

## Stated

```python
class Stated(NamedTuple)
```

What the surest source of one fact states.

**Attributes**:

- `source` - The source the fact rests on.
- `jobs` - What each job states, or only those worked out, if any were.
- `value` - The one value the jobs agree on, or None where they do not.

<a id="sas_lineage.parser.column_types.Stated.jobs"></a>

#### jobs

what could be worked out, where any could

<a id="sas_lineage.parser.column_types.Stated.value"></a>

#### value

None where the jobs do not agree

<a id="sas_lineage.parser.column_types.stated"></a>

#### stated

```python
def stated(
    column: Column,
    fact: str = "data_type",
    writers: frozenset[str] = frozenset()
) -> Stated | None
```

The surest source's statement of one fact.

A statement by a job of ``writers``, those that write the table, wins
over one by a job that only reads it.

**Arguments**:

- `column` - The column whose fact is stated.
- `fact` - The fact to settle, such as ``format``.
- `writers` - The jobs that write the table of the column.


**Returns**:

  What the surest source states, or None when nobody stated the fact.

<a id="sas_lineage.parser.column_types.settled"></a>

#### settled

```python
def settled(column: Column,
            fact: str = "data_type") -> tuple[str | int | None, Source] | None
```

The settled value of one fact, and the source it rests on.

Unlike ``stated``, the value is None where the jobs do not agree.

**Arguments**:

- `column` - The column whose fact is settled.
- `fact` - The fact to settle, such as ``format``.


**Returns**:

  The value and its source, or None when nobody stated the fact.

<a id="sas_lineage.parser.column_types.settle"></a>

#### settle

```python
def settle(
    columns: Iterable[Column],
    writers: Iterable[tuple[str, str]] = (),
    job_names: Mapping[str, str] | None = None,
    table_names: Mapping[str, str] | None = None,
    shown: frozenset[str] | set[str] = frozenset()
) -> list[Flag]
```

Settle the type, format, length and label of each column.

A column that jobs state to be of two kinds gets a Flag. The columns of
``shown`` have a format that gives no kind, so it is not weighed.

**Arguments**:

- `columns` - The columns to settle.
- `writers` - The (job id, table id) pairs: which job writes which table.
- `job_names` - The job names by job id, for the flag text, or None.
- `table_names` - The table names by table id, for the flag text, or
  None.
- `shown` - The ids of the columns whose format gives no kind.


**Returns**:

  The Flags raised: kind conflicts, and facts that the code, the log
  or the columns export state apart.

<a id="sas_lineage.parser.user_attributes"></a>

# user\_attributes

How a hand-written step sets a table's type, length, format and label.

It acts on the table the step writes, its stored attributes. It states them in
`length`, `format`, `label` and `attrib` statements in a DATA step, in column
definitions or SELECT items in PROC SQL, and in PROC DATASETS `modify`. It
keeps, moves or drops what was said before. Where that cannot be told, nothing
is said. A PROC's `format` or `label` statement, DATASETS apart, only shapes
what it prints.

<a id="sas_lineage.parser.user_attributes.Modified"></a>

## Modified

```python
@dataclass(frozen=True)
class Modified()
```

One PROC DATASETS `modify` statement, and the table it changes.

It belongs to a `modify` group.

<a id="sas_lineage.parser.user_attributes.Modified.first_line"></a>

#### first\_line

```python
@property
def first_line() -> int
```

Gives the line where the statement starts.

**Returns**:

  The line number of the statement in the source.

<a id="sas_lineage.parser.user_attributes.modified"></a>

#### modified

```python
def modified(statements: Iterable[Statement],
             worked_out: WorkedOut) -> Iterator[Modified]
```

Yields each modify statement under a PROC DATASETS step.

**Arguments**:

- `statements` - The statements of the code, in code order.
- `worked_out` - Gives a statement's text with the macro variables it can
  fill in.


**Yields**:

  Each statement that modifies a table under a PROC DATASETS step, with
  that table.

<a id="sas_lineage.parser.user_attributes.step_facts"></a>

#### step\_facts

```python
def step_facts(step: Step | Stub, before: Facts,
               worked_out: WorkedOut) -> Facts
```

Gives the facts a step leaves in the table it writes.

If the step only appends or changes rows, the facts stay as before. If the
code cannot be read with certainty, none are given.

**Arguments**:

- `step` - The step or stub that writes the table.
- `before` - The facts of the table before the step ran.
- `worked_out` - Gives a statement's text with the macro variables it can
  fill in.


**Returns**:

  The facts of the table after the step, or none when they are not known.

<a id="sas_lineage.parser.user_attributes.stated"></a>

#### stated

```python
def stated(facts: Facts, text: str) -> Facts
```

Gives the facts after one declaring or rename statement.

A format or attrib that may touch any column first clears the format of
every column, since it may set or remove it.

**Arguments**:

- `facts` - The facts before the statement.
- `text` - The statement's text, with the macro variables it can fill in
  filled in.


**Returns**:

  The facts after the statement, or none when a rename cannot be read.

<a id="sas_lineage.parser.user_attributes.reshown"></a>

#### reshown

```python
def reshown(step: Step, worked_out: WorkedOut) -> Callable[[str], Stored]
```

Tells which formats and labels a step's output loses.

A field set to empty means the step's own format or label statements change
it, so the input's value is not the output's.

**Arguments**:

- `step` - The step whose format, label and attrib statements are read.
- `worked_out` - Gives a statement's text with the macro variables it can
  fill in.


**Returns**:

  A function that takes a lower-case column name and returns its Stored
  marks.

<a id="sas_lineage.parser.unsettled_names"></a>

# unsettled\_names

Writes whose table name does not settle, as the expander leaves them.

A reference or a function marker is still in the name. `unread_writes` reads
code that was not run, as it is written.

A read of a table such a name may be gets a Gap; a write no read takes up
is listed in the parse report. A name of which something is known also gets
a table row named by its pattern, with no columns or hops and a Gap for each
job that writes it: a target for those Gaps only, never matched against a
read.

<a id="sas_lineage.parser.unsettled_names.UnsettledWrite"></a>

## UnsettledWrite

```python
@dataclass(frozen=True)
class UnsettledWrite()
```

A write to a table name the code does not settle.

`name` is `library.table` in lower case, with `*` where the code does not
settle it. `counts` names the macro variables that set how often the
enclosing `%do` runs, when the code does not set them. `loop` is the
fingerprint of that loop. `rests_on` lists the macro variables written in
the name.

<a id="sas_lineage.parser.unsettled_names.UnsettledWrite.name"></a>

#### name

`library.table`, lower case, `*` where the code does not settle it.

<a id="sas_lineage.parser.unsettled_names.UnsettledWrite.counts"></a>

#### counts

The names that say how often the `%do` around this write runs, when
the code does not say them; `loop` is the fingerprint of that loop.

<a id="sas_lineage.parser.unsettled_names.UnsettledWrite.rests_on"></a>

#### rests\_on

The macro variables written in the name.

<a id="sas_lineage.parser.unsettled_names.UnsettledWrite.may_be"></a>

#### may\_be

```python
def may_be(library: str, table: str) -> bool
```

Whether this write may land in library.table.

A name of which nothing is known is no permanent table.

**Arguments**:

- `library` - The library name to test against.
- `table` - The table name to test against.


**Returns**:

  True when this write may land in library.table, read under this
  job; otherwise False.

<a id="sas_lineage.parser.unsettled_names.UnsettledWrite.report"></a>

#### report

```python
def report() -> dict
```

The fields of this write as a plain dict.

**Returns**:

  A dict with job, line, call, name, inputs as a list, and missing.

<a id="sas_lineage.parser.unsettled_names.unread_writes"></a>

#### unread\_writes

```python
def unread_writes(job: str, line: int, call: str,
                  texts: list[str]) -> list[UnsettledWrite]
```

Writes under an unsettled name, in code that was not read.

Nothing is filled in. What the run knows may not hold where that code runs.

**Arguments**:

- `job` - The job that holds the call.
- `line` - The line of the call.
- `call` - The statement as written.
- `texts` - The code of each candidate, as written.


**Returns**:

  One write a name, told at `line`, with what any of the texts reads
  for it.

<a id="sas_lineage.parser.unsettled_names.unsettled_writes"></a>

#### unsettled\_writes

```python
def unsettled_writes(
        job: str,
        code: str,
        library: Library,
        resolve: Callable[[str], tuple[str, bool]],
        given: Mapping[str, str] | None = None) -> list[UnsettledWrite]
```

Lists the writes of code whose table name does not settle.

Only writes whose name stays unsettled are returned, each once.

**Arguments**:

- `job` - The name of the job the code belongs to.
- `code` - The SAS code to scan.
- `library` - The library the code runs under, passed to macro expansion.
- `resolve` - Function giving the value of a macro reference the run knows.
- `given` - Macro values known beforehand, keyed by name.


**Returns**:

  The unsettled writes found, in the order they were first seen.

<a id="sas_lineage.parser.unsettled_names.fingerprint"></a>

#### fingerprint

```python
def fingerprint(loop: str) -> str
```

Hash of a loop's code, without comments or white space.

**Arguments**:

- `loop` - The code of one loop, comments and white space included.


**Returns**:

  The first 12 hex digits of the SHA-256 of the loop's code, in lower
  case.

<a id="sas_lineage.parser.unsettled_names.settled_names"></a>

#### settled\_names

```python
def settled_names(
        code: str,
        library: Library,
        resolve: Callable[[str], tuple[str, bool]],
        given: Mapping[str, str] | None = None) -> dict[int, set[str]]
```

Maps each source line to the names the code settles there.

A name counts as settled when the code and the given macro values fix it
with no unknown reference.

**Arguments**:

- `code` - The SAS code to read.
- `library` - The library the code runs under, passed to macro expansion.
- `resolve` - Function giving the value of a macro reference the run knows.
- `given` - Macro values known beforehand, keyed by name.


**Returns**:

  A dict from source line number to the set of settled library.table
  names written at that line.

<a id="sas_lineage.parser.given_answers"></a>

# given\_answers

Answers that give what the code cannot say.

What the code cannot say is the value of a macro variable or the columns of
an imported table. Each has a source and a person's yes.

Such an answer changes how the program reads, so it is put in before a run
and not after one. The estate is read without them, each is matched to its
Gap by the fingerprint `--show-gap` prints, and the estate is read again with
those that fit, until no more do: one answer may open the Gap of another. A
hop that only a run with answers has is the person's.

<a id="sas_lineage.parser.given_answers.Given"></a>

## Given

```python
@dataclass
class Given()
```

What the answers put into a run.

The values, columns, hops and made columns are kept by job id.

<a id="sas_lineage.parser.given_answers.Reading"></a>

## Reading

```python
class Reading(NamedTuple)
```

One finished read of the estate.

**Attributes**:

- `assembly` - Its Provenance.
- `code` - Its jobs and their code.
- `gaps` - Its Gaps.

<a id="sas_lineage.parser.given_answers.given_before"></a>

#### given\_before

```python
def given_before(answer: dict) -> bool
```

Tell whether an answer is one that goes into a run before it.

The count of a loop has the fingerprint of that loop, which is one part.

**Arguments**:

- `answer` - The answer as loaded.


**Returns**:

  True for an answer of columns or of a macro variable's value that
  names a loop's fingerprint.

<a id="sas_lineage.parser.given_answers.give"></a>

#### give

```python
def give(answers: list[dict], read: Callable[[Given], Reading]) -> Given
```

What the accepted answers that fit put into the run.

**Arguments**:

- `answers` - The answers as loaded.
- `read` - Reads the estate with what it is given.


**Returns**:

  What to put into the run, with what was said of each answer.

<a id="sas_lineage.parser.given_answers.columns_for"></a>

#### columns\_for

```python
def columns_for(answers: list[dict]) -> set[tuple[str, tuple[str, str]]]
```

Find the job and table of each accepted answer of columns.

**Arguments**:

- `answers` - The answers as loaded.


**Returns**:

  The job and table, as (library, name), of each accepted answer.

<a id="sas_lineage.parser.given_answers.said"></a>

#### said

```python
def said(answer: dict) -> str
```

What a hop shows of the answer it rests on.

**Arguments**:

- `answer` - The answer the hop rests on.


**Returns**:

  The table or variable it gives, with its source.

<a id="sas_lineage.parser.given_answers._Fitting"></a>

## \_Fitting

```python
class _Fitting(Answering)
```

The Gaps of one run, and whether an answer fits one of them.

It reads each Gap's step once, and keeps what it reads.

<a id="sas_lineage.parser.given_answers._Fitting.__init__"></a>

#### \_\_init\_\_

```python
def __init__(run: Reading) -> None
```

Take the Gaps of one read.

**Arguments**:

- `run` - The read the answers are tried against.

<a id="sas_lineage.parser.given_answers._Fitting.pin"></a>

#### pin

```python
def pin(gap: Gap, told: bool = False) -> Pinned | None
```

`pinned`, once for each step and what its Gaps name.

**Arguments**:

- `gap` - The Gap whose step is read.
- `told` - Whether the macro variables the Gap's text names count too.


**Returns**:

  What the Gap's answer rests on, or None where nothing is read.

<a id="sas_lineage.parser.given_answers._Fitting.fits"></a>

#### fits

```python
def fits(answer: dict) -> tuple[str, str]
```

The state of the answer in this run, and why.

**Arguments**:

- `answer` - The answer to try.


**Returns**:

  Its state, such as applied or refused, and the reason in words.

<a id="sas_lineage.parser.given_answers._Order"></a>

## \_Order

```python
class _Order()
```

When the code of a job runs, as far as its text tells.

A place in a macro runs where the macro is called. SAS runs the macro
code in a `* ...;` comment too, so that is in `text`.

<a id="sas_lineage.parser.given_answers._Order.__init__"></a>

#### \_\_init\_\_

```python
def __init__(code: str, shared: list[str], reached: Shared) -> None
```

Read the job's code and the shared files it uses.

**Arguments**:

- `code` - The job's own program.
- `shared` - The texts of the shared files the program uses.
- `reached` - What the shared files reach, by name.

<a id="sas_lineage.parser.given_answers._Order.many"></a>

#### many

```python
def many(name: str) -> str
```

Say why one value of `name` may not be its value everywhere.

The job reads the value wherever it reads `name`; "" where the value
is sure.

**Arguments**:

- `name` - The macro variable, without its ampersand.


**Returns**:

  The reason in words, or an empty string where the value is sure.

<a id="sas_lineage.parser.given_answers.value_told"></a>

#### value\_told

```python
def value_told(value_report: Mapping[str, list[dict]],
               answers: list[dict]) -> list[dict]
```

What became of each answer that gives a loop's count.

**Arguments**:

- `value_report` - What reading made of each count, by job.
- `answers` - The answers as loaded.


**Returns**:

  A row per answer that gives a loop's count.

<a id="sas_lineage.parser.given_answers.mark_supplied"></a>

#### mark\_supplied

```python
def mark_supplied(assembly: Assembly,
                  supplied: Mapping[str, tuple[list, set[str], str]]) -> None
```

Mark the hops into a table that a person's loop count names.

A table is named only because a person gave a loop's count.

**Arguments**:

- `assembly` - The Provenance under construction.
- `supplied` - By job, the writes a given count settles, the names written
  only because of it and what the answers say.

<a id="sas_lineage.parser.given_answers.mark_given"></a>

#### mark\_given

```python
def mark_given(assembly: Assembly, given: Given) -> None
```

Mark each hop and made column that rests on a person's answer.

**Arguments**:

- `assembly` - The Provenance under construction.
- `given` - What the answers put into the run.

<a id="sas_lineage.parser.unread_feeds"></a>

# unread\_feeds

Which columns of a step a table of no known name may feed.

<a id="sas_lineage.parser.unread_feeds.may_feed"></a>

#### may\_feed

```python
def may_feed(step: Step, in_sql: bool) -> Callable[[str | None], bool]
```

Whether an input table may give a column of the step's table.

A table that only chooses rows gives none. Passing None asks whether one
may add columns the code does not name. A set or merge step lets every
input give each column.

**Arguments**:

- `step` - The step whose table's columns are asked about.
- `in_sql` - Whether the step's code is SQL rather than a set or merge.


**Returns**:

  A function that takes a column name, or None, and returns whether an
  input may feed it.

<a id="sas_lineage.parser.known_shape"></a>

# known\_shape

Every column of each table one job reads: its known shape.

<a id="sas_lineage.parser.known_shape.ShapeSource"></a>

## ShapeSource

```python
class ShapeSource(Enum)
```

Who gave a shape.

Not the ranks of a column's facts.

<a id="sas_lineage.parser.known_shape.Shape"></a>

## Shape

```python
@dataclass(frozen=True)
class Shape()
```

A table's columns as they can be relied on at one read of it.

**Attributes**:

- `names` - The columns in order; empty where nothing is known.
- `source` - Who gave them; None where nobody did.
- `partial` - Whether they rest only on INSERT lists.

<a id="sas_lineage.parser.known_shape.Shape.certain"></a>

#### certain

```python
@property
def certain() -> list[str] | None
```

Every column of the table.

**Returns**:

  The names, or None where they are partial or not known.

<a id="sas_lineage.parser.known_shape.ShapeReport"></a>

## ShapeReport

```python
@dataclass(frozen=True)
class ShapeReport()
```

What one job's run said of shapes, and what it could not answer.

**Attributes**:

- `differences` - Per table, what the code and the columns export say
  differently of its columns.
- `declared` - The shapes this job's code or a person's answer gave.
- `unknown` - The tables read before this job wrote them.

<a id="sas_lineage.parser.known_shape.KnownShapes"></a>

## KnownShapes

```python
class KnownShapes()
```

The shapes of one job run.

The order of known shapes (ADR 0006) lives only here.

<a id="sas_lineage.parser.known_shape.KnownShapes.__init__"></a>

#### \_\_init\_\_

```python
def __init__(
    key: Callable[[Table], Table],
    answers: Mapping[Table, list[str]] | None = None,
    others: Mapping[Table, tuple[list[str], bool]] | None = None,
    export: Mapping[Table, list[str]] | None = None,
    rewritten: Collection[Table] = (),
    answered: Collection[Table] = (),
    staged: Collection[Table] = ()
) -> None
```

Hold what is fixed for the run.

**Arguments**:

- `key` - Gives a table its name in upper case, under its real
  libref.
- `answers` - The columns a person gave imported tables.
- `others` - Other jobs' columns of tables, each with whether they
  are partial.
- `export` - The columns SAS held of tables, from a columns export.
- `rewritten` - The tables this job's own writes declared when it
  was last run, which `others` then holds too.
- `answered` - The tables a person has an answer of columns for,
  which the export then does not answer: its names are no
  reads of the code, to refuse the answer by.
- `staged` - The keys of SCD2 loader targets, whose writes name
  only what the loader stages. Read as it grows.

<a id="sas_lineage.parser.known_shape.KnownShapes.read"></a>

#### read

```python
def read(table: Table) -> Shape
```

The shape of a table at this place in the job.

A read this job's own writes cannot answer is remembered, so the
job can be run again with what other jobs declared.

**Arguments**:

- `table` - The libref and name.


**Returns**:

  This job's write, else another job's, else the export's, else
  an empty shape. Columns known only from INSERT lists give way
  to an export that holds them all, as do an SCD2 loader
  target's, of which the job stages only some. The export's
  are partial for a table some job writes, but not for a
  loader target.

<a id="sas_lineage.parser.known_shape.KnownShapes.widening"></a>

#### widening

```python
def widening(table: Table) -> Shape
```

The export's partial columns of a table some job writes.

Where nothing surer lists them, they widen a `*`, and are not all.

**Arguments**:

- `table` - The libref and name.


**Returns**:

  The export's partial shape, else an empty one.

<a id="sas_lineage.parser.known_shape.KnownShapes.export_lacks"></a>

#### export\_lacks

```python
def export_lacks(table: Table, name: str) -> bool
```

Whether the export lists the table and not this column of it.

**Arguments**:

- `table` - The libref and name.
- `name` - The column.


**Returns**:

  True where the export lists the table without the column.

<a id="sas_lineage.parser.known_shape.KnownShapes.listed"></a>

#### listed

```python
def listed(table: Table) -> Shape
```

The shape of an exported table, read in full.

Used where a reader must name every column.

**Arguments**:

- `table` - The libref and name.


**Returns**:

  This job's write before this place, else the export's own,
  but what other jobs' code gives where that differs. Empty
  where the export does not list the table, and where this job's
  later write replaces it: lineage then follows the read itself.

<a id="sas_lineage.parser.known_shape.KnownShapes.read_unlisted"></a>

#### read\_unlisted

```python
def read_unlisted(table: Table, sure: list[str]) -> Shape
```

The shape of a table a step of this job wrote.

Used where that write cannot list its columns.

**Arguments**:

- `table` - The libref and name.
- `sure` - Columns the write surely gives it.


**Returns**:

  The export's, partial, where it holds every one of `sure` and
  of this job's INSERT names, else an empty shape.

<a id="sas_lineage.parser.known_shape.KnownShapes.lacked"></a>

#### lacked

```python
def lacked(table: Table, name: str) -> None
```

Record a column the code reads that the export does not list.

**Arguments**:

- `table` - The libref and name.
- `name` - The column.

<a id="sas_lineage.parser.known_shape.KnownShapes.exported"></a>

#### exported

```python
@property
def exported() -> frozenset[Table]
```

The tables the export has answered.

So the hops read from them there can be marked.

<a id="sas_lineage.parser.known_shape.KnownShapes.wrote"></a>

#### wrote

```python
def wrote(table: Table,
          names: list[str] | None = None,
          *,
          partial: bool = False,
          imported: bool = False,
          staging: bool = False) -> Shape
```

Record that a step of this job wrote a table.

**Arguments**:

- `table` - The libref and name.
- `names` - Its columns in order; empty where the write cannot list
  them; None only to stop borrowing other jobs' columns.
- `partial` - The names are an INSERT's list: they add to what is
  known, and never shrink a full write.
- `imported` - PROC IMPORT wrote it, so a person's answer gives the
  names; without one nothing is recorded.
- `staging` - The step only stages an SCD2 loader's target. Any
  other full write replaces what the loader set.


**Returns**:

  The shape this job's writes now give the table, empty where
  they give none.

<a id="sas_lineage.parser.known_shape.KnownShapes.set_by_loader"></a>

#### set\_by\_loader

```python
def set_by_loader(table: Table, names: list[str]) -> None
```

Record columns an SCD2 loader sets on its target in staging.

They stay in every later shape this job's writes give the table,
as a staging step that lists the target's columns does not list
them.

**Arguments**:

- `table` - The libref and name of the loader target.
- `names` - The columns the loader sets.

<a id="sas_lineage.parser.known_shape.KnownShapes.full_write"></a>

#### full\_write

```python
def full_write(table: Table) -> Shape | None
```

The shape the last full write of a table left.

**Arguments**:

- `table` - The libref and name.


**Returns**:

  The very object that write made, so a caller can tell whether
  another has come since; None where no full write has.

<a id="sas_lineage.parser.known_shape.KnownShapes.report"></a>

#### report

```python
def report() -> ShapeReport
```

What the run said of shapes so far.

**Returns**:

  The job's own shapes, never borrowed ones, and its unknown
  reads.

<a id="sas_lineage.parser.work_alias"></a>

# work\_alias

A libref assigned to the WORK directory is WORK under another name.

The name is changed where tables are minted, never in the code, so a SQL
table alias that is spelled like the libref is left alone. It holds for a
whole job, so a libref counts only when nothing in the job, or in the text
it includes or calls, could give it or its variable another value.

<a id="sas_lineage.parser.work_alias.work_librefs"></a>

#### work\_librefs

```python
def work_librefs(code: str, others: list[str]) -> set[str]
```

Librefs of the code that point at WORK.

A libref counts only when every LIBNAME naming it points at WORK, and no
earlier LIBNAME in the job names it as another library.

**Arguments**:

- `code` - The SAS source of the job being read.
- `others` - Text the job includes or calls, read along with it.


**Returns**:

  The WORK librefs, leaving out WORK and USER, or an empty set when the
  code cannot be read fully.

<a id="sas_lineage.parser.work_alias._Text"></a>

## \_Text

```python
class _Text()
```

Source text with comments and data lines blanked.

Keeps a plain copy for matching and a masked copy where quoted strings are
blanked too, so searches cannot match inside quotes.

<a id="sas_lineage.parser.work_alias._Text.__init__"></a>

#### \_\_init\_\_

```python
def __init__(code: str) -> None
```

Prepares SAS source for pattern matching.

**Arguments**:

- `code` - The SAS source text to prepare.

<a id="sas_lineage.parser.work_alias._Text.starts_statement"></a>

#### starts\_statement

```python
def starts_statement(at: int) -> bool
```

Whether a position begins a SAS statement.

**Arguments**:

- `at` - Index into the masked text to test.


**Returns**:

  True when only blanks lie between the last semicolon before `at`
  and `at`.

<a id="sas_lineage.parser.work_alias._Text.runs"></a>

#### runs

```python
def runs(at: int) -> bool
```

Whether code at a position surely runs there.

Code inside an open block, or after a statement that may be skipped,
does not surely run.

**Arguments**:

- `at` - Index into the masked text to test.


**Returns**:

  True when the position surely runs and is not skipped.

<a id="sas_lineage.parser.pdv_step"></a>

# pdv\_step

A hand-written DATA step, as `pdv` follows it.

It follows the step in the shapes the user reader works with. A step it
cannot follow is left to the readers of the translated steps, whole, and
the reason is counted.

<a id="sas_lineage.parser.pdv_step.Followed"></a>

## Followed

```python
@dataclass(eq=False)
class Followed()
```

One table of a followed step.

`step` stands for it where the reader wants a translated step; `original`
is what the program holds.

<a id="sas_lineage.parser.pdv_step.Follower"></a>

## Follower

```python
class Follower()
```

The DATA steps of one program, each followed to the columns it writes.

A step that cannot be followed is counted in `left`, by its reason.

<a id="sas_lineage.parser.pdv_step.Follower.__init__"></a>

#### \_\_init\_\_

```python
def __init__(walker: Walker, program: Program) -> None
```

Index the DATA steps of the program by the tables they write.

**Arguments**:

- `walker` - The walker that knows the columns of the tables.
- `program` - The program whose DATA steps are followed.

<a id="sas_lineage.parser.pdv_step.Follower.answer"></a>

#### answer

```python
def answer(step: Step | Stub) -> Followed | None
```

The followed table that `step` stands for, or None.

The step is recorded as the writer of its table, for the steps that
read that table after it. A step that holds its input is not followed
here.

**Arguments**:

- `step` - A step of the program.


**Returns**:

  The followed table, or None where the step is not followed.

<a id="sas_lineage.parser.pdv_step.Follower.apply"></a>

#### apply

```python
def apply(followed: Followed, today: Frame) -> Frame
```

What the steps after this one see of its table.

`today` is the frame of the translated step, empty for a Stub.

**Arguments**:

- `followed` - The followed table, whose columns are set here.
- `today` - The frame of the translated step.


**Returns**:

  The frame that the later steps read.

<a id="sas_lineage.parser.pdv_step.Follower.columns"></a>

#### columns

```python
def columns(followed: Followed) -> list[Col]
```

What the step writes.

A column a translated step only passes on is listed, as for any such
step, where it is named or a later step asks for it.

**Arguments**:

- `followed` - The followed table of the step.


**Returns**:

  The columns the step writes.

<a id="sas_lineage.parser.builder"></a>

# builder

ProvenanceBuilder: orchestrates Walker + extractors into a Provenance.

Walks the code and logs, runs the extractors over each job, and folds the
results into one Provenance. Keeping that in one place means every reader
sees the same Statement chains.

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

<a id="sas_lineage.parser.builder.ProvenanceBuilder.__init__"></a>

#### \_\_init\_\_

```python
def __init__(code_dir: Path | None,
             log_dir: Path | None,
             estate: str,
             scope: LibrefScope | None = None,
             metadata_run: Path | None = None,
             flow_inventory: Path | None = None,
             macro_dirs: tuple[Path, ...] = (),
             columns_file: Path | None = None) -> None
```

Set up an empty builder for one estate.

The extractors are added later with register, so a builder starts
with none and only the ones registered are run.

**Arguments**:

- `code_dir` - Folder of SAS code, or None when there is none.
- `log_dir` - Folder of SAS logs, or None when there is none.
- `estate` - Name of the estate the output describes.
- `scope` - Libref scope for the tables, or None for an empty one.
- `metadata_run` - Metadata run export, or None.
- `flow_inventory` - Flow inventory file, or None.
- `macro_dirs` - Folders holding macro definitions.
- `columns_file` - Columns export file, or None.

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
        flow_inventory: Path | None = None,
        macro_dirs: tuple[Path, ...] = (),
        columns_file: Path | None = None) -> ProvenanceBuilder
```

A builder with every shipped extractor, in dispatch order.

Dispatch order matters: an earlier extractor claims a step before a
later one can see it, so the order is fixed here and not left to
the caller.

**Arguments**:

- `code_dir` - Folder of SAS code, or None when there is none.
- `log_dir` - Folder of SAS logs, or None when there is none.
- `estate` - Name of the estate the output describes.
- `metadata_run` - Metadata run export, or None.
- `flow_inventory` - Flow inventory file, or None.
- `macro_dirs` - Folders holding macro definitions.
- `columns_file` - Columns export file, or None.


**Returns**:

  A builder with all the shipped extractors registered.

<a id="sas_lineage.parser.builder.ProvenanceBuilder.register"></a>

#### register

```python
def register(extractor: StepExtractor) -> None
```

Add an extractor to the end of the dispatch order.

**Arguments**:

- `extractor` - The extractor to run on each step after the ones
  already registered.

<a id="sas_lineage.parser.builder.ProvenanceBuilder.step_edges"></a>

#### step\_edges

```python
@property
def step_edges() -> Sequence[LineageChain]
```

Column hops as extracted, one per step, before stitching.

**Returns**:

  The hops as the extractors gave them.

<a id="sas_lineage.parser.builder.ProvenanceBuilder.assembly"></a>

#### assembly

```python
@property
def assembly() -> Assembly
```

The Provenance under construction.

**Returns**:

  The Assembly of this run.

<a id="sas_lineage.parser.builder.ProvenanceBuilder.run_code"></a>

#### run\_code

```python
@property
def run_code() -> gap_answers.RunCode
```

The jobs of this run and the code behind them.

**Returns**:

  A view of them, not to be changed by the reader.

<a id="sas_lineage.parser.builder.ProvenanceBuilder.build"></a>

#### build

```python
def build() -> Provenance
```

Run every job and return the Provenance of the estate.

Jobs are read first, then the metadata, flows and gap answers are
folded in. Gaps are found after the hops are stitched, so they see
the final chains.

**Returns**:

  The Provenance of this run.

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

A SAS token with its kind, text, offsets and paren depth.

Kind is ident, open, close, comma or semi. Value is lowercased for idents
and macros, and literal for punctuation. Start and end are offsets into the
scanned text.

<a id="sas_lineage.parser.sql_tokeniser.Token.kind"></a>

#### kind

ident | open | close | comma | semi

<a id="sas_lineage.parser.sql_tokeniser.Token.value"></a>

#### value

lowercased for idents/macros; literal for punctuation

<a id="sas_lineage.parser.sql_tokeniser.blank_comments"></a>

#### blank\_comments

```python
@lru_cache(maxsize=1024)
def blank_comments(text: str,
                   *,
                   statement_start: bool = False,
                   macro_call_ends_statement: bool = False) -> str
```

Blank out SAS comments while keeping text the same length.

The one comment rule. Block comments are recognised anywhere outside a
string; an unterminated one runs to the end. Line comments that start with
an asterisk, and percent-asterisk comments, count only where a statement
starts: after a semicolon, and at the start of text when statement_start is
set, since the caller then holds whole statements. A percent-asterisk
comment also counts at the start of a line. Comments keep their newlines,
so offsets and line numbers are unchanged. The default treats text as a
fragment, where a leading asterisk is select * or multiplication.
macro_call_ends_statement also starts a statement after a statement that is
only a macro call, with no semicolon needed, but not after one inside an
open statement. Only whole SAS source may assume that.

**Arguments**:

- `text` - The SAS text to clean.
- `statement_start` - True when text holds whole statements, so a comment
  may open at its start.
- `macro_call_ends_statement` - True when text is whole SAS source, so a
  lone macro call ends a statement without a semicolon.


**Returns**:

  The text with every comment blanked, at the same length.

<a id="sas_lineage.parser.sql_tokeniser.scan_tokens"></a>

#### scan\_tokens

```python
def scan_tokens(buffer: str, *, statement_start: bool = False) -> list[Token]
```

Split SAS code into tokens with their paren depth.

Comments and string contents produce no tokens.

**Arguments**:

- `buffer` - The SAS code to tokenize.
- `statement_start` - True when buffer begins at a statement start.


**Returns**:

  The tokens of buffer, in order of appearance.

<a id="sas_lineage.parser.sql_tokeniser.statement_end"></a>

#### statement\_end

```python
def statement_end(text: str) -> int
```

Find where the statement that text starts in ends.

The text begins inside the statement. A semicolon inside a string or a
parenthesis does not end it.

**Arguments**:

- `text` - SAS code starting inside a statement.


**Returns**:

  Offset of the depth-0 semicolon that ends the statement, or the length
  of text if there is none.

<a id="sas_lineage.parser.sql_tokeniser.split_top_level"></a>

#### split\_top\_level

```python
def split_top_level(text: str) -> list[str]
```

Split a SAS list on its top-level commas.

Commas inside parentheses or strings stay within their item.

**Arguments**:

- `text` - A comma-separated SAS list.


**Returns**:

  The non-empty items, each stripped of surrounding whitespace.

<a id="sas_lineage.parser.sql_tokeniser.statement_spans"></a>

#### statement\_spans

```python
def statement_spans(text: str) -> list[tuple[int, int]]
```

Locate each SAS statement in text by start and end offset.

Comments are not words, so they never start a statement. Statements holding
nothing but whitespace or semicolons are left out.

**Arguments**:

- `text` - SAS code made of whole statements.


**Returns**:

  A (start, end) pair for each non-empty statement, from its first word
  to just past its ending semicolon.

<a id="sas_lineage.parser.sql_tokeniser.closing_paren"></a>

#### closing\_paren

```python
def closing_paren(text: str, open_at: int) -> int | None
```

Find the closing parenthesis for the one at a given offset.

**Arguments**:

- `text` - The SAS code holding the parenthesis.
- `open_at` - Offset of the opening parenthesis to match.


**Returns**:

  Offset of the matching closing parenthesis, or None if the opening one
  is never closed.

<a id="sas_lineage.parser.sql_tokeniser.qualified_column_refs"></a>

#### qualified\_column\_refs

```python
def qualified_column_refs(buffer: str) -> dict[str, set[str]]
```

Map each column name to the aliases that qualify it.

Keys are lowercase. FROM-clause lib.table refs also land here, since they
are dotted too. Callers only read specific column names, so this collision
is harmless unless a column shares its name with a table.

**Arguments**:

- `buffer` - The SAS code to search.


**Returns**:

  Map of lowercase column name to the set of qualifier aliases seen with
  it.

<a id="sas_lineage.parser.sql_tokeniser.subquery_spans"></a>

#### subquery\_spans

```python
def subquery_spans(text: str) -> list[tuple[int, int]]
```

Find the outermost (select ...) spans in text.

**Arguments**:

- `text` - The SAS code to search.


**Returns**:

  List of (start, end) offsets of the text between each outermost
  subquery's parentheses.

<a id="sas_lineage.parser.sql_tokeniser.inline_views"></a>

#### inline\_views

```python
def inline_views(text: str) -> list[tuple[int, int, str]]
```

Find the subqueries the outermost FROM list names as views.

A subquery elsewhere, such as a WHERE clause with in (select ...), is not a
view and is left out. A word that is a FROM-clause keyword does not count
as an alias.

**Arguments**:

- `text` - The SAS code to search.


**Returns**:

  List of (start, end, alias) for each view: the offsets of its query
  between the parentheses, and its alias.

<a id="sas_lineage.parser.sql_tokeniser.split_set_operations"></a>

#### split\_set\_operations

```python
def split_set_operations(query: str) -> list[str]
```

Split a query into its SELECT branches at set operators.

An OUTER before UNION stays with that operator. Modifiers after an
operator, such as ALL or CORRESPONDING, stay with it too.

**Arguments**:

- `query` - The SQL query text.


**Returns**:

  Each branch, stripped of surrounding whitespace, in order.

<a id="sas_lineage.parser.sql_tokeniser.extract_sql_tables"></a>

#### extract\_sql\_tables

```python
def extract_sql_tables(buffer: str) -> list[TableRef]
```

List every table read by FROM or JOIN clauses.

Comma-joins and nested queries are included.

**Arguments**:

- `buffer` - The SQL or SAS code to scan.


**Returns**:

  All table references found, nested ones included.

<a id="sas_lineage.parser.sql_tokeniser.extract_scoped_tables"></a>

#### extract\_scoped\_tables

```python
def extract_scoped_tables(buffer: str,
                          *,
                          group: bool = False,
                          outer: bool = True) -> list[tuple[TableRef, bool]]
```

List FROM and JOIN table refs, flagged by outermost query.

Refs from a parenthesised subquery are flagged False, so callers can tell
the outer query's tables apart from nested ones.

**Arguments**:

- `buffer` - The SQL or SAS code to scan.
- `group` - True when buffer is the inside of a join group, one table list.
  Only its own refs are returned, since the enclosing scan harvests
  its subqueries.
- `outer` - Whether buffer is in the outermost query; False inside a
  subquery.


**Returns**:

  Pairs of (table ref, True when the outermost query names it).

<a id="sas_lineage.parser.report_tables"></a>

# report\_tables

Output tables of input-reporting procedures, read from the step.

These are the procedures that report on their input: PROC UNIVARIATE, FREQ,
TABULATE, CONTENTS, COMPARE, CORR, and ODS OUTPUT.

A column is computed from the analysis variable, or from the variables of
the table request, and the WEIGHT and FREQ columns behind it, as PROC MEANS
has it (`proc_reshape`). A step, or an output, that cannot be read for
certain gives no report, so its table keeps the Gap of a step not read.

<a id="sas_lineage.parser.report_tables.read_reports"></a>

#### read\_reports

```python
def read_reports(block: str,
                 before: str = "",
                 shape: Shape = lambda table: None) -> dict[Name, Report]
```

Reads the reports of the tables a step in a block writes.

Only reports that hold columns, more text or stops are kept. Macro
variables in the block must already be filled in.

**Arguments**:

- `block` - The SAS code of the block to read, with its macro variables
  filled in.
- `before` - Code that comes before the step, read for label statements.
- `shape` - Gives the known shape of a table, or None where there is none.


**Returns**:

  The reports keyed by the table each one describes, for the tables the
  step writes.

<a id="sas_lineage.parser.report_tables.hops"></a>

#### hops

```python
def hops(report: Report, target: Table, mint: Callable[[str, str],
                                                       Table], job_id: str,
         step: str) -> tuple[list[Table], list[Column], list[LineageChain]]
```

Builds the source tables, columns and hops of a report.

Each column of the report gets a hop from every input column it is computed
from.

**Arguments**:

- `report` - The report whose columns are traced back to their inputs.
- `target` - The table that the report's columns belong to.
- `mint` - Makes the table for the name pair of an input.
- `job_id` - The ID of the job that the step belongs to.
- `step` - The name of the step within the job.


**Returns**:

  The source tables, the columns involved and the lineage chains between
  them.

<a id="sas_lineage.parser.report_tables._Analysis"></a>

## \_Analysis

```python
class _Analysis(NamedTuple)
```

The BY, CLASS, VAR, WEIGHT and FREQ lists of a procedure.

Fields are groups (BY then CLASS names, as written), variables, weights and
freq. The reads method gives the (column, logic) pairs that a statistic
reads.

<a id="sas_lineage.parser.report_tables._Analysis.groups"></a>

#### groups

BY then CLASS: written as they are

<a id="sas_lineage.parser.report_tables._Analysis.reads"></a>

#### reads

```python
def reads(statistic: str, variables: list[str],
          logic: str) -> list[tuple[str, str]]
```

Lists the columns a statistic reads from variables.

**Arguments**:

- `statistic` - The statistic name.
- `variables` - The variables the statistic reads.
- `logic` - The logic text recorded for each column read.


**Returns**:

  Each column the statistic reads, paired with the logic text.

<a id="sas_lineage.parser.report_tables._Tables"></a>

## \_Tables

```python
class _Tables(NamedTuple)
```

The variables and options of one TABLES request.

The request holds the variables of the statement's last request. The
options are the text after its slash.

<a id="sas_lineage.parser.report_tables._Tables.request"></a>

#### request

the variables of the statement's last request

<a id="sas_lineage.parser.report_tables._Tables.options"></a>

#### options

after the `/`

<a id="sas_lineage.parser.report_tables._Variables"></a>

## \_Variables

```python
class _Variables(NamedTuple)
```

Holds the column lists a correlation step reads from.

Fields: by holds the BY columns. analysed holds the VAR columns, which form
a matrix. rows holds the WITH columns, or the VAR columns when there is no
WITH. every holds the VAR and WITH columns. behind holds the PARTIAL,
WEIGHT and FREQ columns.

<a id="sas_lineage.parser.report_tables._Variables.analysed"></a>

#### analysed

VAR: the columns of a matrix

<a id="sas_lineage.parser.report_tables._Variables.rows"></a>

#### rows

WITH, else VAR: its rows

<a id="sas_lineage.parser.report_tables._Variables.every"></a>

#### every

VAR and WITH

<a id="sas_lineage.parser.report_tables._Variables.behind"></a>

#### behind

PARTIAL, WEIGHT and FREQ

<a id="sas_lineage.parser.report_tables._Variables.reads"></a>

#### reads

```python
def reads(variables: list[str], logic: str) -> list[tuple[str, str]]
```

Pairs the variables and behind variables with logic.

The behind variables are those of PARTIAL, WEIGHT and FREQ, and each
one is added to the columns read.

**Arguments**:

- `variables` - The variables read directly.
- `logic` - The logic text recorded for each column read.


**Returns**:

  Each column read, paired with the logic text, including the behind
  variables.

<a id="sas_lineage.parser.blocks"></a>

# blocks

A job's code cut into its steps, and the text rules that takes.

<a id="sas_lineage.parser.blocks.Block"></a>

## Block

```python
class Block(NamedTuple)
```

One step's code, and where it starts in the source it was cut from.

`text` has comments blanked, so `source[start : start + len(text)]` is
the same span in the original, comments intact.

<a id="sas_lineage.parser.log_listing"></a>

# log\_listing

PROC CONTENTS listings in a log: what SAS says of a table that exists.

<a id="sas_lineage.parser.log_listing.Listings"></a>

## Listings

```python
@dataclass
class Listings()
```

Every table and column that the listings of a log describe.

The listings of one log are read in turn and kept here, so that a
table's facts can be read back once the whole log is seen.

<a id="sas_lineage.parser.log_listing.Listings.type_by_name"></a>

#### type\_by\_name

```python
def type_by_name(column: str) -> str | None
```

Gives the type that rows naming a column without a table state.

CHAR or NUM where every row naming ``column`` and no table agrees.

**Arguments**:

- `column` - The column name, in any case.


**Returns**:

  CHAR or NUM, or None where the rows naming it disagree or none
  does.

<a id="sas_lineage.parser.log_listing.Echo"></a>

## Echo

```python
@dataclass
class Echo()
```

The source a log shows.

What SAS echoes, and the MPRINT lines of what macros ran.

<a id="sas_lineage.parser.log_listing.Echo.shown"></a>

#### shown

every line of it, for what is learned from the text

<a id="sas_lineage.parser.log_listing.Echo.code"></a>

#### code

the same with each step blanked that is not shown whole

<a id="sas_lineage.parser.log_listing.Echo.numbers"></a>

#### numbers

the log line of each line

<a id="sas_lineage.parser.log_listing.Echo.unrun"></a>

#### unrun

log lines of the steps the log does not say ran

<a id="sas_lineage.parser.log_listing.echoed_source"></a>

#### echoed\_source

```python
def echoed_source(log_text: str) -> Echo
```

Reads the source a log echoes, and which of its steps ran whole.

A step is whole where SAS's line numbers follow each other through it
and no line stands there that is not known: a line too long for the
log goes on without a number, and nothing says where it belongs.
MPRINT lines are left out where the log cut one off, as what follows it
is lost.

**Arguments**:

- `log_text` - The full text of the SAS log.


**Returns**:

  An Echo holding the source shown, the same source with each step
  that is not whole blanked, and the log lines of the steps the log
  does not say ran.

<a id="sas_lineage.parser.log_listing.read_listings"></a>

#### read\_listings

```python
def read_listings(log_text: str) -> Listings
```

Reads every variable row of a log's PROC CONTENTS listings.

A row belongs to the table of the last "Data Set Name" line, until the
log says something else. A format is placed by the column its header is
in: an informat looks the same. So is a label, which is last and may run
on to further lines.

**Arguments**:

- `log_text` - The full text of the SAS log.


**Returns**:

  What the listings state of each table, and of the rows that name no
  table.

<a id="sas_lineage.parser.doubted_statements"></a>

# doubted\_statements

Which columns of a step a doubtful macro value reaches.

The question is asked of the statements the value was filled into
(`Statement.doubted`), so the reader can tell which columns a doubt may
touch and which only choose rows.

<a id="sas_lineage.parser.doubted_statements._Blocks"></a>

## \_Blocks

```python
class _Blocks()
```

Track the IF conditions each statement of a DATA step stands under.

The statements are read one at a time, in order, so the blocks open at
each one are known.

<a id="sas_lineage.parser.doubted_statements._Blocks.__init__"></a>

#### \_\_init\_\_

```python
def __init__() -> None
```

Start with no open block and no ELSE to come.

The first statement of a step is read with nothing before it.

<a id="sas_lineage.parser.doubted_statements._Blocks.read"></a>

#### read

```python
def read(bare: str) -> tuple[set[str], str]
```

Read the IF and ELSE words of one statement and update the blocks.

The words of the enclosing blocks count too, since a statement
inside an IF is under that IF as well. Blocks are tracked so that
an ELSE after a DO block is read against the right IF.

**Arguments**:

- `bare` - The statement text, with comments and quoted text masked.


**Returns**:

  The words of every condition the statement stands under, and
  the statement with its IF and ELSE removed.

<a id="sas_lineage.parser.doubted_statements.Doubts"></a>

## Doubts

```python
class Doubts(NamedTuple)
```

The doubts of a step, sorted by the columns they may reach.

**Attributes**:

- `everywhere` - Doubts that may reach any column of the step.
- `columns` - Doubts by the column they reach, in lower case.

<a id="sas_lineage.parser.doubted_statements.Doubts.everywhere"></a>

#### everywhere

For every column of the step.

<a id="sas_lineage.parser.doubted_statements.Doubts.columns"></a>

#### columns

By column name in lower case.

<a id="sas_lineage.parser.doubted_statements.doubts_of"></a>

#### doubts\_of

```python
def doubts_of(statements: tuple[Statement, ...],
              names: Collection[str]) -> Doubts
```

Sort the doubts of the statements by the columns they may reach.

A doubt reaches a column when the statement assigns that column, or
when a temporary it is read into is read by a later column. Doubts that
only choose rows, or reach a column nothing writes, are left out.

**Arguments**:

- `statements` - The statements of the step, in order.
- `names` - The columns the step writes, in lower case.


**Returns**:

  The doubts that may reach any column, and those by column.

<a id="sas_lineage.parser.columns_export"></a>

# columns\_export

The columns export: ``dictionary.columns`` of a SAS session.

<a id="sas_lineage.parser.columns_export.ColumnsExportError"></a>

## ColumnsExportError

```python
class ColumnsExportError(Exception)
```

The columns export cannot be used.

The message says why, and names the file.

<a id="sas_lineage.parser.columns_export.ExportedColumn"></a>

## ExportedColumn

```python
class ExportedColumn(NamedTuple)
```

What SAS held of one column.

Each field is None where the export says nothing.

**Attributes**:

- `data_type` - The SAS type, CHAR or NUM.
- `length` - The length in bytes, or None.
- `format` - The SAS format as written, or None.
- `label` - The label, or None.

<a id="sas_lineage.parser.columns_export.Export"></a>

## Export

```python
class Export(NamedTuple)
```

Both keyed by libref and name in upper case.

**Attributes**:

- `names` - Each table's columns, in the order SAS holds them.
- `columns` - Each table's columns under their names in upper case.

<a id="sas_lineage.parser.columns_export.load"></a>

#### load

```python
def load(path: Path) -> Export
```

Each exported table's columns, in the order SAS holds them.

**Arguments**:

- `path` - A .csv, tab separated (.tsv, .txt) or .xlsx file, read by
  its header names.


**Returns**:

  The columns of each data set and view.


**Raises**:

- `ColumnsExportError` - The file cannot be read whole, a required
  header is missing or given twice, a row is short or holds an
  unusable value, a table has a hole in its ``varnum`` values,
  a table is listed twice, or the file has no rows.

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

See can_extract for the blocks accepted and extract for the lineage
each one yields.

<a id="sas_lineage.parser.extractors.data_step.DataStepExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Whether the block is a DATA step that reads no external file.

**Arguments**:

- `code_block` - The SAS code of one block.


**Returns**:

  True when the block has a DATA statement and no INFILE.

<a id="sas_lineage.parser.extractors.data_step.DataStepExtractor.extract"></a>

#### extract

```python
@names_from_calls
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Column lineage of one DATA step: its targets, inputs and hops.

Hash lookups, MODIFY, MERGE and the hand-written SCD2 loader are
handled here too. What cannot be traced becomes a flag or a Gap
rather than a hop.

**Arguments**:

- `code_block` - The SAS code of the DATA step.
- `resolver` - Resolves macro variables and known table columns.
- `step` - The step the block belongs to.
- `step_name` - The name the step is shown under.


**Returns**:

  The tables, columns, hops, flags and statement drafts found.

<a id="sas_lineage.parser.extractors.data_step._Origin"></a>

## \_Origin

```python
class _Origin()
```

Which input table a column read in the step comes from.

Its name there is given by RENAME=, which gives the step a new name for
an input column.

Holds the step's inputs, the hash lookups and the MODIFY master, and
answers where each column of the step is read from.

<a id="sas_lineage.parser.extractors.data_step._Origin.__init__"></a>

#### \_\_init\_\_

```python
def __init__(sources: list[tuple[str, list[str] | None, dict[str, str]]],
             lookups: dict[str, list[tuple[str, str]]],
             listed: bool = False,
             unlisted: set[str] | None = None,
             master: str | None = None,
             held: set[str] | None = None,
             noted: set[str] | None = None,
             appended: list[tuple[str, str, str]] | None = None,
             silent: set[str] | None = None,
             staged_into: str | None = None) -> None
```

Record the step's inputs and what is known of each.

**Arguments**:

- `sources` - Per input: table id, the names it gives (or None),
  and its RENAME= pairs as {new: old}.
- `lookups` - Column -> hash lookup hops that supply it.
- `listed` - Whether any input or target lists its columns.
- `unlisted` - Table ids whose KEEP, DROP or RENAME cannot be
  written out.
- `master` - Table id of the MODIFY master, if any.
- `held` - Columns the master is known to hold, or None.
- `noted` - Columns the master is seen to hold, all of it or not.
- `appended` - Per BY variable of rows OUTPUT adds to the master:
  (variable, table id, name there).
- `silent` - Table ids that only ``if 0 then set`` names.
- `staged_into` - Table id of the loader target this step stages.

<a id="sas_lineage.parser.extractors.data_step._Origin.whole_master"></a>

#### whole\_master

```python
def whole_master() -> bool
```

Whether every column of the MODIFY master is known.

**Returns**:

  True when the master's columns are all known.

<a id="sas_lineage.parser.extractors.data_step._Origin.writes"></a>

#### writes

```python
def writes(table_id: str, column: str) -> bool | None
```

Whether the step can write ``column`` to the table.

None when MODIFY leaves that to columns the master is not known to
have.

**Arguments**:

- `table_id` - The table the column would be written to.
- `column` - The column name as the step sees it.


**Returns**:

  True or False when known, None when MODIFY leaves it open.

<a id="sas_lineage.parser.extractors.data_step._Origin.only"></a>

#### only

```python
def only(name: str) -> list[tuple[str, str]]
```

Where `name` is read from, if the step has one input.

**Arguments**:

- `name` - The column name as the step sees it.


**Returns**:

  The (table id, name there) pairs, or an empty list.

<a id="sas_lineage.parser.extractors.data_step._Origin.of"></a>

#### of

```python
def of(column: str) -> list[tuple[str, str]]
```

The (table id, name there) pairs a column of the step is read from.

**Arguments**:

- `column` - The column name as the step sees it, upper-cased.


**Returns**:

  Every input or lookup that supplies the column, with its name
  in that input; empty when none is known.

<a id="sas_lineage.parser.extractors.data_step._Origin.has_unlisted_but"></a>

#### has\_unlisted\_but

```python
def has_unlisted_but(table_id: str) -> bool
```

Whether an input other than ``table_id`` has no listed columns.

**Arguments**:

- `table_id` - The input to leave out of the check.


**Returns**:

  True when some other input's columns are not listed.

<a id="sas_lineage.parser.extractors.data_step._Origin.looked_up"></a>

#### looked\_up

```python
def looked_up() -> list[str]
```

The columns that a hash lookup supplies.

**Returns**:

  The lookup column names, in the order they were found.

<a id="sas_lineage.parser.extractors.data_step._Origin.holds"></a>

#### holds

```python
def holds(column: str) -> bool
```

Whether a KEEP or RENAME list, or a lookup, names the column.

**Arguments**:

- `column` - The column name as the step sees it.


**Returns**:

  True when an input supplies the column.

<a id="sas_lineage.parser.extractors.data_step._Origin.lists_every_input"></a>

#### lists\_every\_input

```python
def lists_every_input() -> bool
```

Whether every input has its columns listed and none is unlisted.

**Returns**:

  True when there is at least one input and all are listed.

<a id="sas_lineage.parser.extractors.data_step._Origin.gives"></a>

#### gives

```python
def gives(table_id: str, column: str) -> bool
```

Whether this input is known to pass ``column`` on.

Any column of a listed input passes; of another input only the
named ones do.

**Arguments**:

- `table_id` - The input to check.
- `column` - The column name as the step sees it.


**Returns**:

  True when the input is known to pass the column on.

<a id="sas_lineage.parser.extractors.data_step._Origin.passthrough"></a>

#### passthrough

```python
def passthrough() -> list[str]
```

Columns a target without its own KEEP takes from its sources.

**Returns**:

  The column names in order, or an empty list when none are known.

<a id="sas_lineage.parser.extractors.data_step._Output"></a>

## \_Output

```python
@dataclass
class _Output()
```

What one target makes of the step's names.

SAS applies the KEEP, DROP and RENAME statements first, then the
target's own options, which so name the columns as the statements
leave them.

<a id="sas_lineage.parser.extractors.data_step._Output.name"></a>

#### name

```python
def name(held: str) -> str | None
```

The output column the step's `held` becomes; None if left out.

**Arguments**:

- `held` - The name the step holds the value under.


**Returns**:

  The name the target gives the column, or None when the target
  does not keep it.

<a id="sas_lineage.parser.extractors.data_step._Output.listed"></a>

#### listed

```python
def listed() -> list[str]
```

The step's names for the columns a KEEP writes out.

**Returns**:

  The names the KEEP lists, with RENAME= applied back, and
  without prefixes.

<a id="sas_lineage.parser.extractors.data_step.ds_options"></a>

#### ds\_options

```python
def ds_options(
    opt: str | None, resolver: LogResolver
) -> tuple[list[str] | None, dict[str, str], list[str] | None]
```

The KEEP list, RENAME pairs and DROP list of a data set's options.

RENAME pairs are (new -> old); DROP is None when it cannot be written
out.

**Arguments**:

- `opt` - The bracketed option text, brackets included, or None.
- `resolver` - Resolves macro variables in the lists.


**Returns**:

  The KEEP list, the RENAME pairs and the DROP list.

<a id="sas_lineage.parser.extractors.data_step.modify_keys"></a>

#### modify\_keys

```python
def modify_keys(code: str) -> list[str]
```

The BY variables of a MODIFY step that it never assigns.

Its master has each one, and keeps what it holds.

**Arguments**:

- `code` - The SAS code of the DATA step.


**Returns**:

  The BY variable names that the step does not assign.

<a id="sas_lineage.parser.extractors.data_step.modify_adds_rows"></a>

#### modify\_adds\_rows

```python
def modify_adds_rows(code: str, resolver: LogResolver) -> bool
```

Whether an OUTPUT can write a row to the master.

Such an OUTPUT names nothing, the master, or a table not known.

**Arguments**:

- `code` - The SAS code of the DATA step.
- `resolver` - Resolves macro variables in the OUTPUT names.


**Returns**:

  True when some OUTPUT may write a row to the MODIFY master.

<a id="sas_lineage.parser.extractors.data_step.modify_takes_unnamed"></a>

#### modify\_takes\_unnamed

```python
def modify_takes_unnamed(code: str, resolver: LogResolver,
                         step: StepRef) -> bool
```

A MODIFY whose transaction may bring columns the code names nowhere.

**Arguments**:

- `code` - The SAS code of the DATA step.
- `resolver` - Resolves macro variables and known table columns.
- `step` - The step the code belongs to.


**Returns**:

  True when an input other than the master may bring such columns.

<a id="sas_lineage.parser.extractors.data_step.modify_renames"></a>

#### modify\_renames

```python
def modify_renames(code: str, resolver: LogResolver) -> dict[str, str]
```

{new: old} of the RENAME= on the master of a MODIFY.

The step knows the column by the new name, and the table keeps the old
one.

**Arguments**:

- `code` - The SAS code of the DATA step.
- `resolver` - Resolves macro variables in the MODIFY statement.


**Returns**:

  The RENAME= pairs on the master, as {new: old}; empty if none.

<a id="sas_lineage.parser.extractors.data_step.modify_master"></a>

#### modify\_master

```python
def modify_master(code: str, resolver: LogResolver) -> tuple[str, str] | None
```

The table a MODIFY statement changes in place.

It gets no new column.

**Arguments**:

- `code` - The SAS code of the DATA step.
- `resolver` - Resolves macro variables in the MODIFY statement.


**Returns**:

  The upper-cased (libref, name) of the master, or None when there
  is no MODIFY statement.

<a id="sas_lineage.parser.extractors.data_step.hash_outputs"></a>

#### hash\_outputs

```python
def hash_outputs(code: str,
                 resolver: LogResolver) -> list[hash_objects.HashOutput]
```

The outputs of the hash objects the step declares.

**Arguments**:

- `code` - The SAS code of the DATA step.
- `resolver` - Resolves macro variables in the table names.


**Returns**:

  The hash output descriptions found in the code.

<a id="sas_lineage.parser.extractors.data_step.hash_lookups"></a>

#### hash\_lookups

```python
def hash_lookups(
    code: str, resolver: LogResolver
) -> tuple[dict[str, tuple[hash_objects.TableName, str]], list[str]]
```

Columns a hash lookup supplies, and why a `.find()` supplies others.

Each column maps to the table the hash is built from and its column
there. A `.find()` may supply columns not known; that is the second item.

**Arguments**:

- `code` - The SAS code of the DATA step.
- `resolver` - Resolves macro variables and known table columns.


**Returns**:

  The lookup columns, each mapped to its source table and column,
  and the reasons some columns cannot be known.

<a id="sas_lineage.parser.extractors.data_step.never_read"></a>

#### never\_read

```python
def never_read(code: str, resolver: LogResolver) -> set[str]
```

The tables that only `if 0 then set` names.

They are never read, so they give the step columns and no value.

**Arguments**:

- `code` - The SAS code of the DATA step.
- `resolver` - Resolves macro variables and table names.


**Returns**:

  The ids of the tables named only in never-run SET statements.

<a id="sas_lineage.parser.extractors.data_step_arrays"></a>

# data\_step\_arrays

A step's statements with each array element written as its variable.

Where the code settles which elements a statement touches, the array's
name is replaced by their names, a loop over constant bounds being
written out once for each turn. An element the code does not settle is
taken out of what the statement reads, and its array named in `unread`.

<a id="sas_lineage.parser.extractors.data_step_arrays.declared"></a>

#### declared

```python
def declared(st: Statement, as_read: Callable[[str], str]) -> Arrays
```

The array a statement declares.

None stands for members not listed, and an empty list for a
`_temporary_` array, whose elements are no columns.

**Arguments**:

- `st` - The statement to read.
- `as_read` - Turns the statement's text into the text as it is read.


**Returns**:

  The array name, mapped to its members, or nothing when the
  statement declares no array.

<a id="sas_lineage.parser.extractors.data_step_arrays.settle"></a>

#### settle

```python
def settle(typed: list[Statement], arrays: Arrays) -> list[Statement]
```

Name the array elements that the statements touch.

**Arguments**:

- `typed` - The statements of the step, with their kinds known.
- `arrays` - The arrays declared in the step, with their members.


**Returns**:

  The statements with the elements named, or `typed` itself when
  there are no arrays.

<a id="sas_lineage.parser.extractors.data_step_arrays._Settler"></a>

## \_Settler

```python
class _Settler()
```

Writes each array element as its variable, turn by turn.

Holds the arrays of one step and the patterns that find their use.

<a id="sas_lineage.parser.extractors.data_step_arrays._Settler.__init__"></a>

#### \_\_init\_\_

```python
def __init__(arrays: Arrays) -> None
```

Compile the patterns that find the arrays in the code.

**Arguments**:

- `arrays` - The arrays declared in the step, with their members.

<a id="sas_lineage.parser.extractors.data_step_arrays._Settler.statements"></a>

#### statements

```python
def statements(typed: list[Statement], values: dict[str,
                                                    int]) -> list[Statement]
```

Name the elements in a run of statements, unrolling constant loops.

**Arguments**:

- `typed` - The statements to name.
- `values` - The loop indexes known so far, with their values.


**Returns**:

  The statements, with each loop over constant bounds written out
  once for each turn.

<a id="sas_lineage.parser.extractors.data_step_arrays._Settler.statement"></a>

#### statement

```python
def statement(st: Statement, values: dict[str, int]) -> Statement
```

Name the elements in one statement and the ones after it.

**Arguments**:

- `st` - The statement, with any statement chained after it.
- `values` - The loop indexes known, with their values.


**Returns**:

  The statement with its elements named.

<a id="sas_lineage.parser.extractors.data_step_arrays.unsettled"></a>

#### unsettled

```python
def unsettled(typed: list[Statement]) -> list[tuple[str, str]]
```

List the elements that are not known, with the statement that has them.

**Arguments**:

- `typed` - The statements of the step, with any chained after them.


**Returns**:

  Each pair of the arrays not settled and the statement as written,
  once each.

<a id="sas_lineage.parser.extractors.proc_sort"></a>

# proc\_sort

PROC SORT extractor: a pure reorder/dedupe, so every column passes through.

The KEEP=, DROP= and RENAME= options of data= and out= apply, in place too.
Columns are those earlier steps of the job wrote to the input table, or
failing that those other jobs declared for it. If none are known, or
they rest only on INSERT column lists, the step is flagged.

<a id="sas_lineage.parser.extractors.proc_sort.ProcSortExtractor"></a>

## ProcSortExtractor

```python
class ProcSortExtractor()
```

Same-name column edges from PROC SORT's data= to its out= table.

A sort with no out= writes its input back in place, which is handled
by a separate path, so only the options of the table change.

<a id="sas_lineage.parser.extractors.proc_sort.ProcSortExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether the code block is a PROC SORT.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when the first PROC statement is SORT.

<a id="sas_lineage.parser.extractors.proc_sort.ProcSortExtractor.extract"></a>

#### extract

```python
@names_from_calls
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Traces each column of the data= table to the out= table.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - The log resolver, which replaces macro variables and
  knows the columns of each table.
- `step` - The reference of the step the code belongs to.
- `step_name` - The name of the step the code belongs to.


**Returns**:

  The hops and flags of the sort, or nothing when the step has
  no data= option.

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

A flagged call is never traced into, so the lineage through it is
left for a person to review rather than guessed at.

<a id="sas_lineage.parser.extractors.macro_call.MacroCallExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether the code block contains a macro invocation.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when the pattern for a macro call matches.

<a id="sas_lineage.parser.extractors.macro_call.MacroCallExtractor.extract"></a>

#### extract

```python
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Flags each unrecognised macro call once in a step.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - The log resolver, which knows the supplied macros.
- `step` - The reference of the step the code belongs to.
- `step_name` - The name of the step the code belongs to.


**Returns**:

  The flags for the unrecognised calls, and no lineage.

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

The inner steps keep their lineage, so a remote table is still traced to
its source, and each one is marked as running on the remote server.

<a id="sas_lineage.parser.extractors.rsubmit.RsubmitExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether a code block holds an RSUBMIT block.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when the RSUBMIT start pattern matches the block.

<a id="sas_lineage.parser.extractors.rsubmit.RsubmitExtractor.extract"></a>

#### extract

```python
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Parses the steps inside an RSUBMIT block and tags them remote.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - Resolves server names and mints table identities.
- `step` - The step the code belongs to.
- `step_name` - The name of the step, prefixed to its inner steps.


**Returns**:

  The tables, columns, lineage, flags and statements of the inner
  steps, with every table marked remote and one flag naming the
  server.

<a id="sas_lineage.parser.extractors.rsubmit.step_type_at"></a>

#### step\_type\_at

```python
def step_type_at(step_name: str, kind: StepType) -> StepType
```

Gives the RSUBMIT step type to a step named inside an rsubmit block.

**Arguments**:

- `step_name` - The name of the step.
- `kind` - The step type to keep when the step is not remote.


**Returns**:

  StepType.RSUBMIT for a step named `rsubmit_...`, otherwise `kind`.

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

Emits the source and target tables named in the macro call and raises a
flag, because the column mapping inside the macro is not traced.

<a id="sas_lineage.parser.extractors.scd2.Scd2Extractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether a code block holds an SCD2 macro call.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when the SCD2 macro pattern matches the block.

<a id="sas_lineage.parser.extractors.scd2.Scd2Extractor.extract"></a>

#### extract

```python
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Reads the source and target tables from an SCD2 macro call.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - Resolves librefs and mints table identities.
- `step` - The step the code belongs to.
- `step_name` - The name of the step.


**Returns**:

  The tables found, the target tables as outputs, and one flag
  asking a person to confirm the columns.

<a id="sas_lineage.parser.extractors.file_reader"></a>

# file\_reader

File Reader extractor: a DATA step that reads a flat file with INFILE.

The file is the source dataset (libref FILE, name = the resolved path, so
the dynamic ``&RUN_DATE`` is the day the log ran); each INPUT column maps
to the same-named column of the file. An unresolved path is flagged and
no column edge is drawn.

<a id="sas_lineage.parser.extractors.file_reader.input_names"></a>

#### input\_names

```python
def input_names(text: str) -> list[str]
```

Lists the variables an INPUT statement reads.

Numbered ranges such as `x1-x3` are expanded, and the informats,
column pointers and quoted text around the names are dropped.

**Arguments**:

- `text` - The text of the INPUT statement, after its keyword.


**Returns**:

  The variable names in upper case, each once, in the order read.

<a id="sas_lineage.parser.extractors.file_reader.variables"></a>

#### variables

```python
def variables(code_block: str,
              inputs: list[str],
              passed: tuple[str, ...] = (),
              loops: bool = False) -> list[str] | None
```

Lists the variables of the table a file-reading step writes.

None when a statement may add or remove one in a way not followed here.

INFILE and INPUT are not given to the DATA step parser, which reads
few of their forms: `inputs` holds what the INPUT statements name. A
statement that starts with a word of `passed` is left to the caller.

**Arguments**:

- `code_block` - The SAS code of one step.
- `inputs` - The variables the INPUT statements of the step name.
- `passed` - The first words of the statements the caller handles
  itself. Those statements are skipped.
- `loops` - Whether a DO loop's index counts as a variable the step
  creates.


**Returns**:

  The variables the table holds, or None when they cannot all be
  known.

<a id="sas_lineage.parser.extractors.file_reader.calculating_read"></a>

#### calculating\_read

```python
def calculating_read(
        code_block: str) -> tuple[str, list[str], set[str]] | None
```

Finds the file a step reads, and the variables that may hold more.

The file, as written, the variables of a step that reads it, before
its `keep` and `drop` statements limit the table, and those of them that
may hold more than a field as read: each one made by the step, or a field
assigned again. None for any other step, and for one whose variables
cannot all be listed.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  The file as written, its variables, and the variables that may
  hold more than a field. None for any other step.

<a id="sas_lineage.parser.extractors.file_reader.FileReaderExtractor"></a>

## FileReaderExtractor

```python
class FileReaderExtractor()
```

Column edges from a flat file to the DATA step's output table.

The file is a source dataset under the FILE libref, so a step that
reads a file is traced from that file to its output table.

<a id="sas_lineage.parser.extractors.file_reader.FileReaderExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether the code block is a DATA step with an INFILE.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when both a DATA statement and an INFILE option match.

<a id="sas_lineage.parser.extractors.file_reader.FileReaderExtractor.extract"></a>

#### extract

```python
@names_from_calls
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Traces each INPUT column from the file to the output table.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - The log resolver, which replaces macro variables and
  mints the file's dataset.
- `step` - The reference of the step the code belongs to.
- `step_name` - The name of the step the code belongs to.


**Returns**:

  The tables, hops and flags of the step. Hops are left out when
  the path does not resolve or more than one file is read.

<a id="sas_lineage.parser.extractors.proc_reshape"></a>

# proc\_reshape

PROC MEANS/SUMMARY and PROC TRANSPOSE: the procedures that reshape.

Both are traced where their statements name the columns. Where they do
not, `GenericProcExtractor` keeps the step's table edges and flag.

<a id="sas_lineage.parser.extractors.proc_reshape.trace_reshape"></a>

#### trace\_reshape

```python
def trace_reshape(procedure: str, code_block: str, resolver: LogResolver,
                  step: StepRef, step_name: str) -> ExtractResult | None
```

Column edges for one PROC step.

Only MEANS, SUMMARY and TRANSPOSE are traced, and only where the
step's statements name the columns. Other steps are left to the
generic extractor, which keeps the table edges.

**Arguments**:

- `procedure` - The PROC name, upper-cased.
- `code_block` - The source text of the whole step.
- `resolver` - Resolves macro references and the log's column lists.
- `step` - The reference the step's hops and flags point at.
- `step_name` - The step name recorded on each hop.


**Returns**:

  The traced result, or None where the step cannot be traced.

<a id="sas_lineage.parser.extractors.proc_reshape.Options"></a>

## Options

```python
class Options()
```

One data set's KEEP, DROP and RENAME options.

Names are upper-cased. A column the options leave out is not read
or written by the step, so `read` and `written` return None for it.

<a id="sas_lineage.parser.extractors.proc_reshape.Options.__init__"></a>

#### \_\_init\_\_

```python
def __init__(text: str = "") -> None
```

Read the options from the text inside their brackets.

**Arguments**:

- `text` - The options as written, without the brackets. Empty
  when the data set has none.

<a id="sas_lineage.parser.extractors.proc_reshape.Options.read"></a>

#### read

```python
def read(name: str) -> str | None
```

Find the input column that the step calls ``name``.

**Arguments**:

- `name` - The column name as the step uses it.


**Returns**:

  The input column name, or None if the options leave no such
  column.

<a id="sas_lineage.parser.extractors.proc_reshape.Options.written"></a>

#### written

```python
def written(name: str) -> str | None
```

Find the output column name for the column ``name``.

**Arguments**:

- `name` - The column name as the step uses it.


**Returns**:

  The name the output gives the column, or None if the options
  leave it out.

<a id="sas_lineage.parser.extractors.proc_reshape.options_after"></a>

#### options\_after

```python
def options_after(text: str) -> Options | None
```

Read the data set options in brackets at the start of ``text``.

**Arguments**:

- `text` - The text after the data set name, which may begin with the
  bracketed options.


**Returns**:

  The options, empty when there are no brackets, or None where they
  cannot be read for certain.

<a id="sas_lineage.parser.extractors.proc_reshape.names_of"></a>

#### names\_of

```python
def names_of(statements: list[str], keyword: str) -> list[str] | None
```

Collect the variable lists of the statements that start with a keyword.

**Arguments**:

- `statements` - The step's statements.
- `keyword` - The statement keyword to match, such as ``var``.


**Returns**:

  The variable names, upper-cased, or None when the list cannot be
  written out.

<a id="sas_lineage.parser.extractors.proc_reshape.statistic_reads"></a>

#### statistic\_reads

```python
def statistic_reads(statistic: str, variable: str, weights: list[str],
                    freq: list[str]) -> list[str]
```

List the columns that a statistic of a variable is computed from.

**Arguments**:

- `statistic` - The statistic keyword, such as ``mean``.
- `variable` - The variable the statistic is computed for.
- `weights` - The WEIGHT columns that apply to the variable.
- `freq` - The FREQ columns of the step.


**Returns**:

  The variable, then the weight and frequency columns the statistic
  uses.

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

Where the step's columns come from, as far as the walk needs.

The step's inputs and look-ups answer for the columns they supply.

<a id="sas_lineage.parser.extractors.data_step_body.Origin.holds"></a>

#### holds

```python
def holds(column: str) -> bool
```

Tells whether an input or look-up is known to supply a column.

**Arguments**:

- `column` - The name of the column asked about.


**Returns**:

  True when an input or look-up is known to supply it.

<a id="sas_lineage.parser.extractors.data_step_body.Origin.lists_every_input"></a>

#### lists\_every\_input

```python
def lists_every_input() -> bool
```

Tells whether the columns of every input are known.

**Returns**:

  True when every input's columns are listed.

<a id="sas_lineage.parser.extractors.data_step_body._Read"></a>

## \_Read

```python
@dataclass(frozen=True)
class _Read()
```

Where a statement reads its names.

It holds the place in the code, the branches and loops it stands in, and
the names an earlier write has already replaced.

<a id="sas_lineage.parser.extractors.data_step_body._Read.reached_by"></a>

#### reached\_by

```python
def reached_by(write: Assignment) -> bool
```

Tells whether a write comes before this read on its own path.

A write in another way of the same IF or SELECT chain does not reach
the read.

**Arguments**:

- `write` - The assignment that may have set the value read.


**Returns**:

  True when the write comes earlier and is on a path to the read.

<a id="sas_lineage.parser.extractors.data_step_body._Read.comes_round_to"></a>

#### comes\_round\_to

```python
def comes_round_to(name: str, write: Assignment,
                   held: set[str | tuple[int, str]]) -> bool
```

Tells whether a later turn of a loop carries a write to this read.

A later turn of a loop around both the read and the write reads what
the write set, unless this turn has replaced the name before the read.

**Arguments**:

- `name` - The name the read takes.
- `write` - The assignment that may set it.
- `held` - The names an input is known to supply.


**Returns**:

  True when a later loop turn can read the value the write set.

<a id="sas_lineage.parser.extractors.data_step_body.Assignment"></a>

## Assignment

```python
@dataclass(frozen=True)
class Assignment()
```

One assignment of the step, with the conditions it runs under.

`read` says where its inputs are read; `tests` says where each condition
it stands under reads its own names.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody"></a>

## StepBody

```python
class StepBody()
```

The assignments of one DATA step and what each one reads.

The walk runs when the object is built. Its results are the attributes
the caller reads afterwards.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.__init__"></a>

#### \_\_init\_\_

```python
def __init__(code: str,
             as_read: Callable[[str], str] = lambda text: text) -> None
```

Walks the statements of one DATA step.

**Arguments**:

- `code` - The SAS code of the step.
- `as_read` - Resolves the macro references in a statement's text into
  the text the step reads.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.created"></a>

#### created

```python
def created(origin: Origin) -> set[str | tuple[int, str]]
```

Finds the variables the step makes itself.

See the module docstring for what counts as created. Each assigned
name is also recorded as held when an input or look-up supplies it.

**Arguments**:

- `origin` - Where the step's columns come from.


**Returns**:

  The names the step creates.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.by"></a>

#### by

```python
@property
def by() -> list[str]
```

The BY variables of the step.

The names are upper-cased, in the order written.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.retains"></a>

#### retains

```python
def retains(name: str) -> bool
```

Tells whether the step retains a variable across rows.

**Arguments**:

- `name` - The variable asked about.


**Returns**:

  True when the variable is in a RETAIN statement.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.carries"></a>

#### carries

```python
def carries(name: str) -> bool
```

Tells whether a variable keeps its value from one row to the next.

**Arguments**:

- `name` - The variable asked about.


**Returns**:

  True when the variable is retained or summed.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.may_keep"></a>

#### may\_keep

```python
def may_keep(name: str, table: set[str] | set[str | tuple[int, str]]) -> bool
```

Tells whether a row can leave the step with a variable's input.

**Arguments**:

- `name` - The variable asked about, as it was read.
- `table` - The names of the table the row leaves for.


**Returns**:

  True when the variable is not yet set on entry to a row, or an
  OUTPUT for the table writes it before it is set.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.output_before_set"></a>

#### output\_before\_set

```python
def output_before_set(name: str,
                      table: set[str] | set[str | tuple[int, str]]) -> bool
```

Tells whether an OUTPUT writes a variable before it is set.

**Arguments**:

- `name` - The variable asked about.
- `table` - The names of the table the OUTPUT writes to.


**Returns**:

  True when an OUTPUT to the table, or to any table when none is
  named, writes the variable before a certain write of it.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.is_row_count"></a>

#### is\_row\_count

```python
def is_row_count(a: Assignment, created: set[str | tuple[int, str]]) -> bool
```

Tells whether an assignment copies a counter the step counts up.

**Arguments**:

- `a` - The assignment to check.
- `created` - The variables the step makes itself.


**Returns**:

  True when the assignment copies such a counter.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.sources"></a>

#### sources

```python
def sources(a: Assignment,
            created: set[str | tuple[int, str]]) -> tuple[str, ...]
```

Lists the input columns an assignment draws on.

They come from its expression or from a condition that chooses whether
it runs. A created variable's own previous value is never one of them.

**Arguments**:

- `a` - The assignment to read.
- `created` - The variables the step makes itself.


**Returns**:

  The input column names, in the order found.

<a id="sas_lineage.parser.extractors.data_step_body.StepBody.overwritten"></a>

#### overwritten

```python
def overwritten(a: Assignment, outputs: list[int]) -> bool
```

Tells whether no row is written with the value of an assignment.

This holds when a later write that every row makes, and that does not
read it, comes first.

**Arguments**:

- `a` - The assignment asked about.
- `outputs` - The offsets of the OUTPUT statements of the step.


**Returns**:

  True when the value of `a` is overwritten before any row keeps it.

<a id="sas_lineage.parser.extractors.proc_generic"></a>

# proc\_generic

Generic PROC extractor: everything that is not PROC SQL.

PROC MEANS/SUMMARY/TRANSPOSE are column-traced by `proc_reshape` where
their statements name the columns. Anything else must not be silently
dropped (flag-never-drop): capture the input (data=) and output (out=)
datasets at table level and flag the column gap for any PROC other than
SORT (a pure reorder that preserves columns unchanged).

<a id="sas_lineage.parser.extractors.proc_generic.GenericProcExtractor"></a>

## GenericProcExtractor

```python
class GenericProcExtractor()
```

Captures non-SQL PROC steps at table level; flags untraced columns.

A PROC that names its columns is traced by the reshape path. Any other
PROC keeps its input and output tables, and is flagged for review
unless it is a SORT.

<a id="sas_lineage.parser.extractors.proc_generic.GenericProcExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether the first PROC is not SQL, APPEND or SORT.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when the first PROC statement is not one of those three.

<a id="sas_lineage.parser.extractors.proc_generic.GenericProcExtractor.extract"></a>

#### extract

```python
@names_from_calls
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Captures a PROC step's tables and traces the columns it can.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - The log resolver, which replaces macro variables and
  knows the columns of each table.
- `step` - The reference of the step the code belongs to.
- `step_name` - The name of the step the code belongs to.


**Returns**:

  The tables, outputs, hops and flags of the step.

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
def keyed_pass(
        code_block: str, resolver: LogResolver
) -> tuple[tuple[str, str], tuple[str, str]] | None
```

Finds the DATA step of a surrogate key generator.

The generator's DATA step copies a table that the key table joined
into it, so the match is only kept when the key table is known.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - Resolves the tables the log has noted as keyed.


**Returns**:

  The output table and the key-join table, both as (libref, name),
  or None where the block is not a generator's DATA step.

<a id="sas_lineage.parser.extractors.skg.SurrogateKeyExtractor"></a>

## SurrogateKeyExtractor

```python
class SurrogateKeyExtractor()
```

Maps the output of a surrogate key generator back to its inputs.

Each output column is a copy from the incoming table, or from the key
table where the key table supplies the column.

<a id="sas_lineage.parser.extractors.skg.SurrogateKeyExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether a code block is a surrogate key generator's step.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when the block starts with the generator's DATA step.

<a id="sas_lineage.parser.extractors.skg.SurrogateKeyExtractor.extract"></a>

#### extract

```python
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Writes one copy hop for each column of the generated table.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - Resolves the keyed tables and their columns.
- `step` - The step the code belongs to.
- `step_name` - The name of the step, kept on each hop.


**Returns**:

  The output and input tables, their columns and the copy hops,
  with the output table as the step output. An empty result where
  the block is not a generator's step.

<a id="sas_lineage.parser.extractors.proc_sql"></a>

# proc\_sql

PROC SQL extractor.

Handles CREATE TABLE ... AS SELECT patterns. Emits the output table, source
tables, the output columns (one per SELECT-list item), the source columns they
derive from, and a column-level lineage edge per derivation carrying the
verbatim expression as transformation_logic (passwords are blanked later).

Unresolvable items (macros in the target or an expression) are flagged, never
dropped. `SELECT *` is left to schema enrichment downstream. No columns are
invented.

<a id="sas_lineage.parser.extractors.proc_sql._Optioned"></a>

## \_Optioned

```python
class _Optioned(tuple)
```

A table that one FROM reads with data set options on it.

It compares as the table it is, so it keeps the (libref, name) tuple
and carries its options beside it.

<a id="sas_lineage.parser.extractors.proc_sql._Optioned.__new__"></a>

#### \_\_new\_\_

```python
def __new__(cls, table: tuple[str, str], data_set: DataSet) -> _Optioned
```

Make the tuple and attach its data set options.

**Arguments**:

- `table` - The (libref, name) of the table.
- `data_set` - The data set options the FROM reads it with.


**Returns**:

  The table with its options attached.

<a id="sas_lineage.parser.extractors.proc_sql._Read"></a>

## \_Read

```python
class _Read(list)
```

The source columns a query reads, and the names it cannot place.

Each unplaced name maps to the tables it may be a column of.

<a id="sas_lineage.parser.extractors.proc_sql._Read.__init__"></a>

#### \_\_init\_\_

```python
def __init__() -> None
```

Start with no columns and no unplaced names.

The unplaced names are filled in as the columns are read.

<a id="sas_lineage.parser.extractors.proc_sql._Read.extend"></a>

#### extend

```python
def extend(more: Iterable[object]) -> None
```

Add more columns, and take over their unplaced names.

**Arguments**:

- `more` - The columns to add; a _Read also brings its unplaced names.

<a id="sas_lineage.parser.extractors.proc_sql.View"></a>

## View

```python
class View(NamedTuple)
```

A query's output and the candidate sources its star items expand to.

The sources are tables and views; their columns are not named here.

<a id="sas_lineage.parser.extractors.proc_sql.Views"></a>

## Views

```python
class Views(dict[str, View])
```

The inline views of one FROM clause, by alias.

The real tables that the clause names beside them are kept too.

<a id="sas_lineage.parser.extractors.proc_sql.Views.__init__"></a>

#### \_\_init\_\_

```python
def __init__(tables: list[tuple[str, str]]) -> None
```

Start with no views and the FROM clause's real tables.

**Arguments**:

- `tables` - The real tables the FROM clause names.

<a id="sas_lineage.parser.extractors.proc_sql.ProcSqlExtractor"></a>

## ProcSqlExtractor

```python
class ProcSqlExtractor()
```

Extract column-level lineage from PROC SQL statements.

Reads CREATE TABLE ... AS SELECT and the pass-through SQL that goes to a
database, one step at a time.

<a id="sas_lineage.parser.extractors.proc_sql.ProcSqlExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tell whether a code block holds a PROC SQL step.

**Arguments**:

- `code_block` - The code to look at.


**Returns**:

  True when the block has a PROC SQL step.

<a id="sas_lineage.parser.extractors.proc_sql.ProcSqlExtractor.extract"></a>

#### extract

```python
@names_from_calls
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Extract the lineage of one PROC SQL step.

Pass-through statements are read on their own, and any logic that
cannot be traced is flagged rather than dropped.

**Arguments**:

- `code_block` - The step's code.
- `resolver` - The log resolver for names and table shapes.
- `step` - The step the code belongs to.
- `step_name` - The step's name, as the log gives it.


**Returns**:

  The tables, columns, lineage, flags and statements found.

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

Each statement becomes a Library, so the builder knows which librefs
exist before it names any table.

<a id="sas_lineage.parser.extractors.libname.LibnameExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether the code block holds a LIBNAME statement.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when the pattern for a LIBNAME statement matches.

<a id="sas_lineage.parser.extractors.libname.LibnameExtractor.libraries"></a>

#### libraries

```python
def libraries(code_block: str, resolver: LogResolver) -> list[Library]
```

Reads every LIBNAME statement in a code block as a library.

Comments are ignored. The path is resolved through the log, and a
remote or database library takes its server or database name as
the path, since it has no filesystem path.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - The log resolver, which replaces macro variables.


**Returns**:

  One Library for each LIBNAME statement, in code order.

<a id="sas_lineage.parser.extractors.libname.infer_layer"></a>

#### infer\_layer

```python
def infer_layer(libref: str, path: str) -> Layer
```

Guesses the layer of a library from its libref and path.

A libref or path that names a layer such as raw or mart decides it.
A library that names none is taken as raw.

**Arguments**:

- `libref` - The libref, as written in the LIBNAME statement.
- `path` - The resolved path, server or database of the library.


**Returns**:

  The layer the name hints at, or Layer.RAW when no hint matches.

<a id="sas_lineage.parser.extractors.data_step_statements"></a>

# data\_step\_statements

DATA step statements, split and typed.

A DATA step is a bounded grammar: `;`-ended statements from the DATA
statement to `run;`. Comments and quoted literals are masked first, with
positions kept so the original text can be sliced back; the masked text is
split on `;`, and each statement is typed by its leading keyword from one
closed table. A statement no row describes is UNKNOWN: reported, never
guessed.

<a id="sas_lineage.parser.extractors.data_step_statements.Kind"></a>

## Kind

```python
class Kind(StrEnum)
```

The category of a DATA step statement.

Each row of the closed table maps one leading keyword to one Kind.
The structural words are typed by `_classify` itself.

<a id="sas_lineage.parser.extractors.data_step_statements.Statement"></a>

## Statement

```python
@dataclass(frozen=True)
class Statement()
```

One typed statement.

`expr` is the masked text it reads (a right-hand side, condition, loop
control or argument list); `logic` keeps an assignment's original text;
`then` is the statement an IF, ELSE, WHEN or OTHERWISE guards.

<a id="sas_lineage.parser.extractors.data_step_statements.split"></a>

#### split

```python
def split(code: str) -> list[Statement]
```

Splits a step into its typed statements, in order.

The lines after a DATALINES statement are not SAS code. They are kept
as one DATALINES statement, up to the line that closes them.

**Arguments**:

- `code` - The SAS code of one step.


**Returns**:

  Every statement of the step, typed, with the inline data lines
  among them.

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

A load with no KEEP= list is flagged, unless the data= table is a Table
Loader map view, whose map then gives the columns.

<a id="sas_lineage.parser.extractors.proc_append.ProcAppendExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Tells whether the code block holds a PROC APPEND.

**Arguments**:

- `code_block` - The SAS code of one step.


**Returns**:

  True when the pattern for PROC APPEND matches.

<a id="sas_lineage.parser.extractors.proc_append.ProcAppendExtractor.extract"></a>

#### extract

```python
@names_from_calls
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Traces each kept column of the data= table into the base= table.

**Arguments**:

- `code_block` - The SAS code of one step.
- `resolver` - The log resolver, which replaces macro variables and
  knows the columns of each table.
- `step` - The reference of the step the code belongs to.
- `step_name` - The name of the step the code belongs to.


**Returns**:

  The tables, hops and flags of the append, or nothing when the
  code is not a PROC APPEND.

<a id="sas_lineage.parser.extractors.sql_options"></a>

# sql\_options

Data set options on the tables of one PROC SQL statement.

Code SAS DI generated: read by `table_options`, as in hand-written code, and
applied to the columns the extractor and `step_writes` draw.

<a id="sas_lineage.parser.extractors.sql_options.Options"></a>

## Options

```python
class Options(NamedTuple)
```

The data set options of the tables one PROC SQL statement uses.

The options say which columns a table renames, keeps or drops, so the
extractor can follow a column through the table it is read from.

<a id="sas_lineage.parser.extractors.sql_options.unquoted"></a>

#### unquoted

```python
def unquoted(text: str) -> str
```

Blanks the strings and comments of a text, keeping its places.

Each string or comment becomes underscores of the same length, so every
place in the text stays where it was.

**Arguments**:

- `text` - The SQL text.


**Returns**:

  The text with each string and comment made of underscores.

<a id="sas_lineage.parser.extractors.sql_options.lift"></a>

#### lift

```python
def lift(statement: str, resolve: Resolve) -> tuple[str, Options]
```

Blanks the options that tell of columns, and reads what they say.

Every place in the statement stays where it was, and the options that
tell of columns are blanked out of it. `resolve` fills in the macro
variables that options are held in.

**Arguments**:

- `statement` - The PROC SQL statement.
- `resolve` - Fills in the macro variables that options are held in.


**Returns**:

  The statement with its options blanked, and the options found.


**Raises**:

- `Refused` - When an option is not known, or a table is read with two
  sets of options.

<a id="sas_lineage.parser.extractors.sql_options.read_as"></a>

#### read\_as

```python
def read_as(data_set: DataSet, column: str) -> str | None
```

Finds the table's own name for a column the statement calls by another.

**Arguments**:

- `data_set` - The options of the table.
- `column` - The column as the statement calls it.


**Returns**:

  The name the table gives the column, in upper case, or None when the
  options leave no such column.

<a id="sas_lineage.parser.extractors.sql_options.called"></a>

#### called

```python
def called(data_set: DataSet | None, column: str) -> str | None
```

Finds what a table calls a column, as the query that makes it does.

**Arguments**:

- `data_set` - The options of the table, or None where it has none.
- `column` - The column as the query names it.


**Returns**:

  The column as given where there are no options, otherwise the name
  the table gives it in upper case, or None when the table does not
  hold it.

<a id="sas_lineage.parser.extractors.var_lists"></a>

# var\_lists

SAS variable lists as the code writes them: `a b x1-x3 y:`.

<a id="sas_lineage.parser.extractors.var_lists.expand_ranges"></a>

#### expand\_ranges

```python
def expand_ranges(text: str) -> str
```

Writes out each numbered range of a text.

**Arguments**:

- `text` - The text of a variable list.


**Returns**:

  The text with each numbered range written out.

<a id="sas_lineage.parser.extractors.var_lists.written_out"></a>

#### written\_out

```python
def written_out(text: str) -> list[str] | None
```

Lists the names that a variable list names, prefixes kept as written.

A prefix (`x:`) is kept as written. Returns None where the code alone
does not say which names they are (`x1--x9`, `_numeric_`, a macro).

**Arguments**:

- `text` - The text of a variable list.


**Returns**:

  The words of the list, or None where the code does not say which
  names they are.

<a id="sas_lineage.parser.extractors.var_lists.has_prefix"></a>

#### has\_prefix

```python
def has_prefix(names: list[str] | None) -> bool
```

Tells whether a list of names holds a prefix, such as `x:`.

**Arguments**:

- `names` - The names of a list, or None where the list is not known.


**Returns**:

  True when one of the names ends with a colon.

<a id="sas_lineage.parser.extractors.var_lists.covers"></a>

#### covers

```python
def covers(names: list[str] | set[str], name: str) -> bool
```

Tells whether a list names a column, itself or by a prefix.

**Arguments**:

- `names` - The names and prefixes of the list.
- `name` - The column name.


**Returns**:

  True when the list names the column, itself or by a prefix.

<a id="sas_lineage.parser.extractors.var_lists.Covered"></a>

## Covered

```python
class Covered()
```

Answers `covers` for a list that is asked about many names.

The names are read once, so each question is a set lookup.

<a id="sas_lineage.parser.extractors.var_lists.Covered.__init__"></a>

#### \_\_init\_\_

```python
def __init__(names: Iterable[str] | None) -> None
```

Reads the names and prefixes of a list once.

**Arguments**:

- `names` - The names and prefixes, or None where the list is not
  known.

<a id="sas_lineage.parser.extractors.var_lists.Covered.__contains__"></a>

#### \_\_contains\_\_

```python
def __contains__(name: str) -> bool
```

Tells whether the list names a column, itself or by a prefix.

**Arguments**:

- `name` - The column name.


**Returns**:

  True when the list names the column.

<a id="sas_lineage.parser.extractors.var_lists.listed"></a>

#### listed

```python
def listed(text: str, name: str) -> bool | None
```

Tells whether a variable list holds a column.

Both are in lower case. ``_all_`` holds every column. None where the code
alone does not say: a list by type or by position, a macro.

**Arguments**:

- `text` - The text of a variable list.
- `name` - The column name, in lower case.


**Returns**:

  True or False where the code says, otherwise None.

<a id="sas_lineage.parser.extractors._factory"></a>

# \_factory

Shared Column factory and macro flagging for extractors.

Tables are minted by `resolver.mint` (see `parser.table_identity`).

<a id="sas_lineage.parser.extractors._factory.names_from_calls"></a>

#### names\_from\_calls

```python
def names_from_calls(
        extract: Callable[..., ExtractResult]) -> Callable[..., ExtractResult]
```

Wrap an extractor's `extract` so that unknown names are not taken.

A name that a built-in macro function makes is not known, and nothing is
said of it. Nor is a list by type, such as `_numeric_`, ever taken for a
column.

**Arguments**:

- `extract` - The `extract` method of an extractor.


**Returns**:

  The same method, with the names from calls left out of its result.

<a id="sas_lineage.parser.extractors._factory.flag_macro"></a>

#### flag\_macro

```python
def flag_macro(text: str,
               resolver: LogResolver,
               ref_id: str,
               flags: list[Flag],
               unknown: list[str] | None = None) -> None
```

Flag an unresolved macro, distinguishing DI autogen column names.

Resolves first (log, then code %LET fallback); a name resolved there
raises no flag. DI autogen column macros (&input_N_col_name) get the
DYNAMIC_COLUMN_NAME reason; anything else MACRO_UNRESOLVED. A value
that may not be the one in force is read, and flagged too.

**Arguments**:

- `text` - The code that holds the macro.
- `resolver` - The log resolver of the job.
- `ref_id` - The id of the step the Flag belongs to.
- `flags` - The list the Flags are added to, in place.
- `unknown` - The names the macro left unknown, if any.

<a id="sas_lineage.parser.extractors._factory.new_column"></a>

#### new\_column

```python
def new_column(table_id: str, name: str) -> Column
```

A raw Column of a table, with its type not known yet.

**Arguments**:

- `table_id` - The id of the table the column is in.
- `name` - The name of the column.


**Returns**:

  The Column, nullable, with the id made from the table and name.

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

**Arguments**:

- `code_block` - The raw text of the step.
- `tables` - The tables found.
- `columns` - The columns found.
- `lineage` - The hops found; they share one Statement.
- `flags` - The flags raised.
- `outputs` - The tables the step writes, if any.


**Returns**:

  The result, with one Statement spanning the block when there are
  hops.

<a id="sas_lineage.parser.extractors._factory.forget_columns"></a>

#### forget\_columns

```python
def forget_columns(resolver: LogResolver, table: tuple[str, str]) -> None
```

Drop the full column list an earlier write gave a table.

A later write that cannot say its columns leaves them not known.

**Arguments**:

- `resolver` - The log resolver of the job, which holds the columns.
- `table` - The (library, name) of the table written again.

<a id="sas_lineage.parser.grain"></a>

# grain

What one row of a table stands for, as its code shows it.

The columns whose values no two rows share, and the evidence.

The evidence is a primary key, `proc sort nodupkey`, `group by`,
`select distinct` or the business key of a DI loader. It holds for the table
as last written: a later step that can add rows ends it, a plain copy or a
filter keeps it. A wrong grain is far worse than none, so a step gives or
keeps one only when all of its text is read: each statement, word and data
set option is of a form listed here, and whatever is left over ends the
grain of what the step can write. The same holds of a step that is not sure
to run. `read_job` follows one program; `settle` combines what each writer
of a table leaves.

<a id="sas_lineage.parser.grain.Grain"></a>

## Grain

```python
class Grain(NamedTuple)
```

The columns that tell the rows of a table apart, and the evidence.

The columns are the ones no two rows share, and evidence names the code
that shows them.

<a id="sas_lineage.parser.grain.Grain.columns"></a>

#### columns

lower case

<a id="sas_lineage.parser.grain.Doubt"></a>

## Doubt

```python
class Doubt(NamedTuple)
```

Why no grain can be told for a table.

The reason is a short phrase that names what is not read.

<a id="sas_lineage.parser.grain.Doubt.reason"></a>

#### reason

why no grain can be told

<a id="sas_lineage.parser.grain._Table"></a>

## \_Table

```python
class _Table(NamedTuple)
```

A data set as a statement writes it, with its options.

The options are the columns kept, dropped and renamed by the statement.

<a id="sas_lineage.parser.grain._Table.ident"></a>

#### ident

None where the name cannot be told

<a id="sas_lineage.parser.grain._Table.unread"></a>

#### unread

not all of the options are understood

<a id="sas_lineage.parser.grain._Table.shape"></a>

#### shape

```python
def shape(fact: Fact) -> Fact
```

What the table keeps of a fact, given its data set options.

**Arguments**:

- `fact` - What the statement that writes the table leaves.


**Returns**:

  The fact of the rows the table holds.

<a id="sas_lineage.parser.grain._Job"></a>

## \_Job

```python
class _Job()
```

What one program leaves of each table it writes.

The job reads the statements in order, and keeps the fact of each table
it has written.

<a id="sas_lineage.parser.grain._Job.__init__"></a>

#### \_\_init\_\_

```python
def __init__(of: TableOf, is_work: Callable[[str], bool], known: dict[str,
                                                                      Grain],
             length_of: LengthOf, bodies: dict[str, list[Walked]]) -> None
```

Start a job that has read no statement yet.

**Arguments**:

- `of` - Gives the table id of a reference.
- `is_work` - Whether a table id is one that no later session reads.
- `known` - The grain of tables that other programs write.
- `length_of` - Gives the stated length of a column, where one is.
- `bodies` - The statements of each macro, by macro name.

<a id="sas_lineage.parser.grain._Job.source"></a>

#### source

```python
def source(ident: str | None) -> Fact
```

The fact of a table as the statements read so far leave it.

**Arguments**:

- `ident` - The table id, or None where the name cannot be told.


**Returns**:

  The fact of the table, or a Doubt where it is not known.

<a id="sas_lineage.parser.grain._Job.write"></a>

#### write

```python
def write(ident: str | None, fact: Fact) -> None
```

Record the fact a statement leaves of a table.

**Arguments**:

- `ident` - The table id written, or None where it cannot be told.
- `fact` - What the statement leaves of the table.

<a id="sas_lineage.parser.grain._Job.taint"></a>

#### taint

```python
def taint() -> None
```

Mark the job as tainted, and every table it has read as unread.

A tainted job leaves no table with a grain it can trust.

<a id="sas_lineage.parser.grain._Job.unsurely"></a>

#### unsurely

```python
def unsurely(run: Callable[[], None]) -> None
```

Run what may not run: nothing it writes has a grain.

**Arguments**:

- `run` - The code that may or may not run.

<a id="sas_lineage.parser.grain._Job.macro_writes"></a>

#### macro\_writes

```python
def macro_writes(name: str) -> tuple[set[str | None], bool]
```

What the macro may write, and whether that is not all of it.

**Arguments**:

- `name` - The name of the macro.


**Returns**:

  The table ids the macro may write, and whether it may write more
  than these.

<a id="sas_lineage.parser.grain._Job.call"></a>

#### call

```python
def call(name: str, sure: bool) -> None
```

Read a macro call, and what the macro writes.

**Arguments**:

- `name` - The name of the macro called.
- `sure` - Whether the call is certain to run.

<a id="sas_lineage.parser.grain._Job.data"></a>

#### data

```python
def data(steps: list[str]) -> None
```

Read a DATA step, and the tables it writes.

**Arguments**:

- `steps` - The statements of the step, the first of them `data`.

<a id="sas_lineage.parser.grain._Job.of_or_null"></a>

#### of\_or\_null

```python
def of_or_null(ref: str) -> str | None
```

The table id of a reference, or `_null_` for the null data set.

**Arguments**:

- `ref` - The reference as the statement writes it.


**Returns**:

  The table id, or None where the name cannot be told.

<a id="sas_lineage.parser.grain._Job.sort"></a>

#### sort

```python
def sort(steps: list[str]) -> None
```

Read a PROC SORT, and the table it sorts into.

**Arguments**:

- `steps` - The statements of the step, the first of them the PROC.

<a id="sas_lineage.parser.grain._Job.append"></a>

#### append

```python
def append(steps: list[str]) -> None
```

Read a PROC APPEND, and the table it adds rows to.

**Arguments**:

- `steps` - The statements of the step, the first of them the PROC.

<a id="sas_lineage.parser.grain._Job.datasets"></a>

#### datasets

```python
def datasets(steps: list[str]) -> None
```

Read a PROC DATASETS step, and the tables it changes.

**Arguments**:

- `steps` - The statements of the step, the first of them the PROC.

<a id="sas_lineage.parser.grain._Job.other"></a>

#### other

```python
def other(steps: list[str]) -> None
```

Read a PROC that is not one of the others, and what it writes.

**Arguments**:

- `steps` - The statements of the step, the first of them the PROC.

<a id="sas_lineage.parser.grain._Job.sql"></a>

#### sql

```python
def sql(text: str) -> None
```

Read one statement of PROC SQL, and the table it changes.

**Arguments**:

- `text` - The statement, without its end `;`.

<a id="sas_lineage.parser.grain.read_job"></a>

#### read\_job

```python
def read_job(statements: Sequence[Walked], of: TableOf,
             is_work: Callable[[str], bool], known: dict[str, Grain],
             length_of: LengthOf) -> dict[str, Fact]
```

Table id to what the program leaves of each table it writes.

``known`` is the grain of tables that other programs write.

**Arguments**:

- `statements` - The walked statements of the program, macros included.
- `of` - Gives the table id of a reference.
- `is_work` - Whether a table id is one that no later session reads.
- `known` - The grain of tables that other programs write.
- `length_of` - Gives the stated length of a column, where one is.


**Returns**:

  The fact of each table the program writes that is not WORK.

<a id="sas_lineage.parser.grain.settle"></a>

#### settle

```python
def settle(facts: Sequence[Fact]) -> Fact
```

One answer for a table, from what each writer of it leaves.

**Arguments**:

- `facts` - What each writer of the table leaves.


**Returns**:

  The one grain the code agrees on, or the doubt that it cannot be told.

<a id="sas_lineage.parser.grain.grain_tables"></a>

#### grain\_tables

```python
def grain_tables(assembly: Assembly, writers: set[tuple[str, str]],
                 aliases: list[LibrefAlias], job_code: Mapping[str, JobCode],
                 failures: Failures, code_dir: Path | None) -> None
```

Give each lasting table of the Assembly its grain, or the doubt.

**Arguments**:

- `assembly` - The Provenance under construction.
- `writers` - (job id, table id) of every table that a job writes.
- `aliases` - The librefs that name one library.
- `job_code` - The code each job was read from.
- `failures` - Takes a job whose program cannot be read.
- `code_dir` - The folder of the code; None where there is none.

<a id="sas_lineage.parser.pdv.compile"></a>

# compile

A step's statements as a tree, and what SAS settles before row one.

The statements are a tree of nodes. Before the first row, SAS settles the
variables, their order and what each table read holds.

<a id="sas_lineage.parser.pdv.compile.Options"></a>

## Options

```python
@dataclass
class Options()
```

Dataset options that narrow a table as it is read.

<a id="sas_lineage.parser.pdv.compile.Options.rename"></a>

#### rename

old: new

<a id="sas_lineage.parser.pdv.compile.InOrder"></a>

## InOrder

```python
class InOrder(list)
```

Every column of a table, in the order SAS has them.

<a id="sas_lineage.parser.pdv.compile.Read"></a>

## Read

```python
@dataclass
class Read()
```

A table as one statement reads it, with `columns` mapping names.

`columns` maps the name the step sees to the column of the table.

<a id="sas_lineage.parser.pdv.compile.Out"></a>

## Out

```python
@dataclass
class Out()
```

An output table a step writes, with its options.

<a id="sas_lineage.parser.pdv.compile.Node"></a>

## Node

```python
@dataclass
class Node()
```

Base for one translated statement in a step's body.

<a id="sas_lineage.parser.pdv.compile.Assign"></a>

## Assign

```python
@dataclass
class Assign(Node)
```

A node for an assignment to one variable.

<a id="sas_lineage.parser.pdv.compile.Assign.adds"></a>

#### adds

a sum statement, or `substr(x, ...) =`

<a id="sas_lineage.parser.pdv.compile.If"></a>

## If

```python
@dataclass
class If(Node)
```

A node for an IF statement and its two branches.

<a id="sas_lineage.parser.pdv.compile.Subset"></a>

## Subset

```python
@dataclass
class Subset(Node)
```

A node for a condition that drops rows failing it.

<a id="sas_lineage.parser.pdv.compile.Jump"></a>

## Jump

```python
@dataclass
class Jump(Node)
```

A node for a jump that skips or ends code.

<a id="sas_lineage.parser.pdv.compile.Goto"></a>

## Goto

```python
@dataclass
class Goto(Node)
```

A node for a GOTO to a label.

<a id="sas_lineage.parser.pdv.compile.Label"></a>

## Label

```python
@dataclass
class Label(Node)
```

A node for a label that GOTO statements can name.

<a id="sas_lineage.parser.pdv.compile.Loop"></a>

## Loop

```python
@dataclass
class Loop(Node)
```

A node for a DO loop and its controls.

<a id="sas_lineage.parser.pdv.compile.Loop.check"></a>

#### check

what runs before each test of the condition

<a id="sas_lineage.parser.pdv.compile.Table"></a>

## Table

```python
@dataclass
class Table(Node)
```

A node for a SET, MERGE or similar table read.

<a id="sas_lineage.parser.pdv.compile.Output"></a>

## Output

```python
@dataclass
class Output(Node)
```

A node for an OUTPUT statement and its tables.

<a id="sas_lineage.parser.pdv.compile.Input"></a>

## Input

```python
@dataclass
class Input(Node)
```

A node for an INPUT statement and the names it reads.

<a id="sas_lineage.parser.pdv.compile.Infile"></a>

## Infile

```python
@dataclass
class Infile(Node)
```

A node for an INFILE statement and its source.

<a id="sas_lineage.parser.pdv.compile.Infile.source"></a>

#### source

the (library, table) later INPUT statements read

<a id="sas_lineage.parser.pdv.compile.Call"></a>

## Call

```python
@dataclass
class Call(Node)
```

A node for a CALL routine that sets values.

<a id="sas_lineage.parser.pdv.compile.Step"></a>

## Step

```python
@dataclass
class Step()
```

Everything learned about one DATA step while it is read.

A Step is built up while a DATA step's statements are read. Its body holds
the translated nodes, and the other fields record names, arrays, hashes,
retained variables and anything that limits what the translator can be sure
of.

<a id="sas_lineage.parser.pdv.compile.Step.names"></a>

#### names

lower: as first written

<a id="sas_lineage.parser.pdv.compile.Step.hidden"></a>

#### hidden

_temporary_ elements

<a id="sas_lineage.parser.pdv.compile.Step.open_prefixes"></a>

#### open\_prefixes

more columns may start so

<a id="sas_lineage.parser.pdv.compile.Step.doubted"></a>

#### doubted

such names, not elements

<a id="sas_lineage.parser.pdv.compile.Step.unread"></a>

#### unread

a WHERE whose names are not known

<a id="sas_lineage.parser.pdv.compile.Step.wide"></a>

#### wide

arrays of several dimensions

<a id="sas_lineage.parser.pdv.compile.Step.found"></a>

#### found

what a hash hands back

<a id="sas_lineage.parser.pdv.compile.Step.held"></a>

#### held

names a listed table may give

<a id="sas_lineage.parser.pdv.compile.Step.loose"></a>

#### loose

only RETAIN names them

<a id="sas_lineage.parser.pdv.compile.Step.explicit"></a>

#### explicit

an OUTPUT, REPLACE or REMOVE statement

<a id="sas_lineage.parser.pdv.compile.Step.partial"></a>

#### partial

some row may leave the step early

<a id="sas_lineage.parser.pdv.compile.Step.feeds_rows"></a>

#### feeds\_rows

it reads rows, so it runs more than once

<a id="sas_lineage.parser.pdv.compile.Step.mention"></a>

#### mention

```python
def mention(name: str, exists: bool = True) -> str
```

Records a name as a step variable, lowercased.

Automatic variables, special lists and arrays are not recorded. The
name is marked as existing unless `exists` is false.

**Arguments**:

- `name` - the variable name as written
- `exists` - whether the name is known to exist in the data


**Returns**:

  the lowercased name.

<a id="sas_lineage.parser.pdv.compile.compile_step"></a>

#### compile\_step

```python
def compile_step(statements: list[Statement],
                 columns_of: Callable[[str, str], list[str] | None],
                 at: list[Statement],
                 input_from: tuple[str, str] | None = None,
                 members: set[str] | None = None,
                 proven: set[str] | None = None) -> Step
```

Reads a DATA step's statements into a Step record.

Refuses steps whose code the translator cannot follow exactly, such as a
GOTO, a label that no GOTO names, or an assignment to the input buffer.

**Arguments**:

- `statements` - the DATA step's statements, in order.
- `columns_of` - looks up the columns of a table given its library and name,
  or None when the table is unlisted.
- `at` - one-cell list that is set to the statement being read.
- `input_from` - the library and table the step reads, if known.
- `members` - names the step's members may reference, if known.
- `proven` - names already proven to exist, if known.


**Returns**:

  the Step record built from the statements.


**Raises**:

- `Refused` - when the step's code uses something the translator cannot
  follow.

<a id="sas_lineage.parser.pdv.compile._Reader"></a>

## \_Reader

```python
class _Reader(HashReader)
```

Walks a DATA step's statements one at a time.

Holds the reading state that compile_step uses, such as labels, jump
targets, and flags for loops and constant tests.

<a id="sas_lineage.parser.pdv.compile._Reader.__init__"></a>

#### \_\_init\_\_

```python
def __init__(statements: Iterable[Statement],
             columns_of: Callable[[str], list[str] | None],
             at: list[Statement | None],
             members: set[str] | None = None,
             proven: dict[str, str] | None = None) -> None
```

Sets up a reader over one DATA step's statements.

A LEAVE makes the translator refuse the step, so only the one-value
reading may take it: a value compared with a variable is let in, and
`doubts_of` flags the columns chosen by it. Elsewhere the value may
name what is read, or decide what a constant test runs.

**Arguments**:

- `statements` - the statements of the step, in code order
- `columns_of` - the lookup that gives a table's columns, if known
- `at` - a one-cell list where the current statement is kept
- `members` - the member names, if known
- `proven` - the values already proven, if any


**Returns**:

  None.

<a id="sas_lineage.parser.pdv.compile._Reader.next"></a>

#### next

```python
def next() -> tuple[Statement, lines.Line] | None
```

Gives the next statement and its line, or None.

A statement whose macro value is in doubt is refused, except where the
doubt is said beside the hops or the one-value reading allows it.

**Returns**:

  the statement and its line, or None at the end of the statements.


**Raises**:

- `Refused` - a statement's macro value is in doubt in a way that is not
  allowed.

<a id="sas_lineage.parser.pdv.compile._Reader.peek"></a>

#### peek

```python
def peek() -> str
```

The first word of the next statement, lowercased.

**Returns**:

  that word without its semicolon, or an empty string when there is
  none.

<a id="sas_lineage.parser.pdv.compile._Reader.header"></a>

#### header

```python
def header() -> None
```

Reads the DATA statement and its output tables.

Consumes the DATA statement and records its output tables on the step.

**Raises**:

- `Refused` - the step is not a DATA step, its DATA statement names no
  table, or it has an option that is not read.

<a id="sas_lineage.parser.pdv.compile._Reader.block"></a>

#### block

```python
def block(top: bool = False) -> list
```

Reads one block of statements up to its closing END.

**Arguments**:

- `top` - whether this is the outermost block of the step


**Returns**:

  the nodes read, with GOTOs written as branches where they can be.


**Raises**:

- `Refused` - an END with no DO at the top level, or a DO that is never
  closed by END.

<a id="sas_lineage.parser.pdv.compile._Reader.statement"></a>

#### statement

```python
def statement(statement: Statement, line: lines.Line) -> list
```

Turns one statement into the nodes it stands for.

Handles labels and method calls on hash objects, then the statement
itself.

**Arguments**:

- `statement` - the statement being read
- `line` - the parsed line of the statement


**Returns**:

  the nodes the statement stands for, which may be none.


**Raises**:

- `Refused` - an INFILE or FILE statement that names a label by EOF or
  HEADER.

<a id="sas_lineage.parser.pdv.compile._Reader.settle"></a>

#### settle

```python
def settle() -> None
```

Works out what a table with unknown columns holds.

A name the step names and no statement gives a value is held by the
table only if the table may hold it. Where a statement gives the value,
or another table read may hold it, the table is treated as possibly
holding it.

**Raises**:

- `Refused` - when a hash column has no defining statement, a name
  prefix covers columns that are not known, or a variable list
  cannot be resolved. An unread input's recorded error is also
  raised.

<a id="sas_lineage.parser.pdv.values"></a>

# values

What a variable holds, and how two ways of a step are joined.

<a id="sas_lineage.parser.pdv.values.Value"></a>

## Value

```python
class Value(NamedTuple)
```

What a variable holds at one point of a step.

The fields say where the value comes from, which statements make it,
whether it is a copy, and why it depends on the rows.

<a id="sas_lineage.parser.pdv.values.Value.sources"></a>

#### sources

(library, table, column)

<a id="sas_lineage.parser.pdv.values.Value.copy"></a>

#### copy

None: nothing was ever written

<a id="sas_lineage.parser.pdv.values.join"></a>

#### join

```python
def join(a: Value, b: Value) -> Value
```

Join two values, so that the result holds what either one holds.

A copy stays a copy only where both values are copies, and a value
that was never written does not decide it.

**Arguments**:

- `a` - One value.
- `b` - The other value.


**Returns**:

  The joined value.

<a id="sas_lineage.parser.pdv.values.union"></a>

#### union

```python
def union(values: Iterable[Value], copy: bool | None = False) -> Value
```

Join any number of values into one.

**Arguments**:

- `values` - The values to join.
- `copy` - Whether the result is a copy.


**Returns**:

  The joined value, marked as a copy or not as ``copy`` says.

<a id="sas_lineage.parser.pdv.values.join_states"></a>

#### join\_states

```python
def join_states(a: dict[str, Value] | None,
                b: dict[str, Value] | None) -> dict[str, Value] | None
```

Join two states of the variables of a step.

None is a way that no row takes.

**Arguments**:

- `a` - The variables of one way, or None.
- `b` - The variables of the other way, or None.


**Returns**:

  The joined variables; None only where both ways are None.

<a id="sas_lineage.parser.pdv.values.read_of"></a>

#### read\_of

```python
def read_of(source: tuple[str, ...]) -> Value
```

A value taken as it is from a table.

**Arguments**:

- `source` - The library, table and column read, as far as they are known.


**Returns**:

  A value that comes from ``source`` and is a copy.

<a id="sas_lineage.parser.pdv.values.by"></a>

#### by

```python
def by(value: Value, statement: Statement) -> Value
```

Add a statement to the statements that make a value.

**Arguments**:

- `value` - The value the statement makes or changes.
- `statement` - The statement that makes it.


**Returns**:

  The value with the statement added to its statements.

<a id="sas_lineage.parser.pdv"></a>

# pdv

One DATA step followed as SAS runs it, for column lineage.

`follow` is the whole interface: ADR 0009 says what it may settle.

<a id="sas_lineage.parser.pdv.Source"></a>

## Source

```python
@dataclass(frozen=True, order=True)
class Source()
```

A column of a table, named by its library, table and column.

The library and table are the ones the step reads or writes, and the
column is the name it has in that table.

<a id="sas_lineage.parser.pdv.Column"></a>

## Column

```python
@dataclass(frozen=True)
class Column()
```

One column that a DATA step writes, with the sources it is made from.

`copy` is true where every value is one of a source, unchanged.
`gap` says why there may be a source that is not listed. `choosing`
are the sources that only choose the value: a condition or a loop
bound reads them. `by_row` is true where the value depends on the order
of the rows, `either` lists the groups of tables of which the rows
decide the one that gives a value this is made from.

<a id="sas_lineage.parser.pdv.Table"></a>

## Table

```python
@dataclass(frozen=True)
class Table()
```

One table that a DATA step writes, with the columns it holds.

`complete` is false where a table that was read may hold columns the
step does not name. `rows` is false where no run of the step writes
one. `inputs_listed` is false where the columns of a table that was read
are neither known nor given by its `keep=`. `only_retained` names what
is a column of the table only if an input holds it.

<a id="sas_lineage.parser.pdv.Unknown"></a>

## Unknown

```python
@dataclass(frozen=True)
class Unknown()
```

A statement of a DATA step that cannot be followed.

`why` is the reason, in words that name what the step does.

<a id="sas_lineage.parser.pdv.follow"></a>

#### follow

```python
def follow(
    statements: Sequence[Statement],
    columns_of: ColumnsOf,
    input_from: tuple[str, str] | dict[int, tuple[str, str]] | None = None,
    members: Callable[[str, str], list[str] | None] | None = None,
    proven: Callable[[str, str], set[str]] | None = None
) -> list[Table] | Unknown
```

Follow one DATA step as SAS runs it, and list the tables it writes.

The tables one DATA step writes, or the statement that cannot be
followed. `statements` run from `data` to `run`, macro code worked out.
INPUT reads from `input_from`, typed-in rows or a file. `members` gives
the tables of a library with one prefix, or None where not certain.
`proven` gives the columns a table with unlisted ones surely has.

**Arguments**:

- `statements` - The statements of the step, from `data` to `run`,
  with the macro code worked out.
- `columns_of` - Gives the columns of a library and table in order, or
  None where they are not known.
- `input_from` - The (library, table) that INPUT reads, or a mapping
  from each INFILE statement's index to the table it reads, or
  None where the step has no INPUT.
- `members` - Gives the tables of a library with one prefix, or None
  where that is not certain.
- `proven` - Gives the columns that a table with unlisted columns
  surely holds.


**Returns**:

  The tables the step writes, or an Unknown naming the statement
  that cannot be followed.

<a id="sas_lineage.parser.pdv.hashes"></a>

# hashes

The hash objects of a DATA step, as its `declare` and methods say.

What they hold while the step runs. What is in a hash is every value ever
put into it, by `dataset:`, `add`, `replace` or `ref`, so a look-up in a
later turn of the step gets it back. A key used to look up is no source of
what is found.

<a id="sas_lineage.parser.pdv.hashes.Method"></a>

## Method

```python
@dataclass
class Method()
```

A call of a method of a hash object, made by one statement.

`data` holds the expressions of the `data:` arguments of `add`,
`replace` and `ref`, in the order of the columns of the hash.

<a id="sas_lineage.parser.pdv.hashes.Method.data"></a>

#### data

the `data:` arguments of `add` and `replace`

<a id="sas_lineage.parser.pdv.hashes.Hash"></a>

## Hash

```python
@dataclass
class Hash()
```

A hash object of a DATA step, as its declare and definitions say.

`args` is the text of the declare. `keys` and `data` are the arguments
of each `definekey` and `definedata` call. `definedone` fills in
`source`, `pairs` and `key_names`: the table the hash loads, the
columns it holds and the ones that make its key.

<a id="sas_lineage.parser.pdv.hashes.Hash.pairs"></a>

#### pairs

(variable, column)

<a id="sas_lineage.parser.pdv.hashes.HashReader"></a>

## HashReader

```python
class HashReader()
```

The part of the step's reader that reads hash objects.

It reads the `declare` statements of hash objects and iterators, and
the method calls made on them.

<a id="sas_lineage.parser.pdv.hashes.HashRun"></a>

## HashRun

```python
class HashRun()
```

The part of a run of the step that works hash objects.

It gives the values of a hash to the variables that retrieve them, and
keeps the values that are put into it.

<a id="sas_lineage.parser.pdv.hashes.HashRun.do_method"></a>

#### do\_method

```python
def do_method(node: Method, state: dict[str, Value]) -> dict[str, Value]
```

Run one method call of a hash object over the step's values.

A `definedone` reads the table the hash loads. A method that
retrieves joins what the hash holds into the variables. `add`,
`replace` and `ref` put in the `data:` values, or the variables
themselves, and `output` writes the hash to its table.

**Arguments**:

- `node` - The method call.
- `state` - What each variable of the step holds at the call.


**Returns**:

  The state after the call.


**Raises**:

- `Refused` - If there are fewer `data:` arguments than columns, or
  the hash output names a table not named outright.

<a id="sas_lineage.parser.pdv.hashes.HashRun.hold"></a>

#### hold

```python
def hold(node: Method, name: str, value: Value) -> None
```

Keep a value that a method call puts into the hash.

The hash holds every value ever put into it under a column, so the
value is joined with what it already holds.

**Arguments**:

- `node` - The method call that puts the value in.
- `name` - The column of the hash it goes into.
- `value` - The value, as the variable or the `data:` argument holds
  it.

<a id="sas_lineage.parser.pdv.hashes.HashRun.hash_output"></a>

#### hash\_output

```python
def hash_output(node: Method, one: Hash) -> None
```

Write the rows of a hash to the table named by its `output` call.

**Arguments**:

- `node` - The `output` call.
- `one` - The hash that is output.


**Raises**:

- `Refused` - If the table is not named outright.

<a id="sas_lineage.parser.pdv.run"></a>

# run

The step run over what feeds each variable, not over values.

A state maps a variable to the columns its present value comes from. Where
the code may take two ways, the states join. A loop, the step itself being
one, runs until nothing changes: the sets only grow, so it ends.

<a id="sas_lineage.parser.pdv.run.summed"></a>

#### summed

```python
def summed(value: Value) -> Value
```

The value with its sources marked as summed, as a sum statement leaves.

**Arguments**:

- `value` - The value that a sum statement adds to.


**Returns**:

  The value, with its sources and direct sources marked as summed.

<a id="sas_lineage.parser.pdv.run.Turns"></a>

## Turns

```python
class Turns()
```

What one loop's `leave` and `continue` statements leave behind.

<a id="sas_lineage.parser.pdv.run.Turns.__init__"></a>

#### \_\_init\_\_

```python
def __init__(control: Value) -> None
```

Start a loop with what decides how often it runs.

**Arguments**:

- `control` - What decides how often the loop runs.

<a id="sas_lineage.parser.pdv.run.Run"></a>

## Run

```python
class Run(HashRun)
```

The run of one step, over the columns that feed each variable.

Each state maps a variable to the columns its value comes from. The run
keeps the states of the output tables as it goes.

<a id="sas_lineage.parser.pdv.run.Run.__init__"></a>

#### \_\_init\_\_

```python
def __init__(step: tree.Step, at: list[Statement]) -> None
```

Prepare the run of a step.

**Arguments**:

- `step` - The compiled step to run.
- `at` - The statement the run is at, kept up to date by the run.

<a id="sas_lineage.parser.pdv.run.Run.step_loop"></a>

#### step\_loop

```python
def step_loop() -> None
```

Run the step over rows until the states it carries stop growing.

A step that reads no rows runs once.

<a id="sas_lineage.parser.pdv.run.Run.emit"></a>

#### emit

```python
def emit(tables: list[int] | None, state: dict[str, Value]) -> None
```

Join a state into the output tables it is written to.

**Arguments**:

- `tables` - The indices of the output tables, or None for all of them.
- `state` - The state written to those tables.

<a id="sas_lineage.parser.pdv.run.Run.block"></a>

#### block

```python
def block(nodes: list[tree.Node],
          state: dict[str, Value] | None) -> dict[str, Value] | None
```

Run a block of statements over a state, in order.

**Arguments**:

- `nodes` - The statements of the block.
- `state` - The state the block starts with, or None where no row
  reaches it.


**Returns**:

  The state the block leaves, or None where no row leaves it.

<a id="sas_lineage.parser.pdv.run.Run.spend"></a>

#### spend

```python
def spend(work: int) -> None
```

Count work done, and give the step up once it is too much.

**Arguments**:

- `work` - The amount of work just done.


**Raises**:

- `Refused` - When the work done is over the limit.

<a id="sas_lineage.parser.pdv.run.Run.members"></a>

#### members

```python
def members(name: str) -> list[str]
```

The elements of an array, all of which are to be touched.

**Arguments**:

- `name` - The name of the array.


**Returns**:

  The names of its elements.

<a id="sas_lineage.parser.pdv.run.Run.under"></a>

#### under

```python
def under(value: Value, statement: Statement) -> Value
```

The conditions in force once `value`, read at `statement`, chooses.

**Arguments**:

- `value` - The value that chooses between ways.
- `statement` - The statement that reads the value.


**Returns**:

  The conditions in force, with the value added where it chooses.

<a id="sas_lineage.parser.pdv.run.Run.write"></a>

#### write

```python
def write(state: dict[str, Value], name: str, value: Value,
          statement: Statement) -> None
```

Set a variable in a state, under the conditions in force.

**Arguments**:

- `state` - The state the variable is set in.
- `name` - The name of the variable.
- `value` - The value it is set to.
- `statement` - The statement that sets it.

<a id="sas_lineage.parser.pdv.run.Run.chosen"></a>

#### chosen

```python
def chosen(value: Value) -> Value
```

`value` as written under the conditions in force.

**Arguments**:

- `value` - The value written.


**Returns**:

  The value, with the sources and statements of the conditions.

<a id="sas_lineage.parser.pdv.run.Run.value"></a>

#### value

```python
def value(node: exp.Expression, state: dict[str, Value]) -> Value
```

The columns an expression's value comes from, in a state.

**Arguments**:

- `node` - The expression to read.
- `state` - The state the expression is read in.


**Returns**:

  The value the expression takes.


**Raises**:

- `Refused` - When an element is taken of a name that is no array.

<a id="sas_lineage.parser.pdv.run.Run.named"></a>

#### named

```python
def named(name: str, state: dict[str, Value]) -> Value
```

A name read in an expression: a variable, or every element of one.

**Arguments**:

- `name` - The name read.
- `state` - The state the name is read in.


**Returns**:

  The value of the name, joined over its elements where it is one.

<a id="sas_lineage.parser.pdv.run.Run.got"></a>

#### got

```python
def got(name: str, state: dict[str, Value]) -> Value
```

A variable as an expression reads it.

**Arguments**:

- `name` - The name of the variable.
- `state` - The state it is read in.


**Returns**:

  The value of the variable, with the rows that may choose it.

<a id="sas_lineage.parser.pdv.run.Run.of_the_rows"></a>

#### of\_the\_rows

```python
def of_the_rows(name: str, value: Value) -> frozenset[tuple[str, ...]]
```

Why the value of the variable `name` depends on the rows.

**Arguments**:

- `name` - The name of the variable.
- `value` - The value of the variable.


**Returns**:

  The reasons: KEPT, or the tables that may give the value.

<a id="sas_lineage.parser.pdv.run.Run.call"></a>

#### call

```python
def call(node: exp.Anonymous, state: dict[str, Value]) -> Value
```

The value of a function call, or of an array element it names.

**Arguments**:

- `node` - The call.
- `state` - The state the call is read in.


**Returns**:

  The value the call takes.


**Raises**:

- `Refused` - When the function may read values this run cannot follow.

<a id="sas_lineage.parser.pdv.run.Run.element"></a>

#### element

```python
def element(name: str, indices: list[exp.Expression],
            state: dict[str, Value]) -> Value
```

The value of an array element, or of every element it may be.

**Arguments**:

- `name` - The name of the array.
- `indices` - The subscripts the element is read at.
- `state` - The state it is read in.


**Returns**:

  The value of the element.

<a id="sas_lineage.parser.pdv.run.Run.outside"></a>

#### outside

```python
def outside(index: exp.Expression | None) -> bool
```

True for a subscript that no turn of a walked loop reaches.

**Arguments**:

- `index` - The subscript, or None.


**Returns**:

  True where the subscript is a walked loop index with a known value.

<a id="sas_lineage.parser.pdv.run.Run.const"></a>

#### const

```python
def const(node: exp.Expression | None) -> int | str | None
```

The value of `node` where the code alone gives it.

**Arguments**:

- `node` - The expression, or None.


**Returns**:

  The value as an int or a string, or None where the code does not
  give it.

<a id="sas_lineage.parser.pdv.run.Run.condition"></a>

#### condition

```python
def condition(node: exp.Expression, state: dict[str, Value],
              statements: tuple[Statement, ...]) -> Value
```

What `node` reads, where the code alone does not give it.

`statements` then decide whether what is under it is set.

**Arguments**:

- `node` - The condition.
- `state` - The state the condition is read in.
- `statements` - The statements that decide the condition.


**Returns**:

  The value of the condition, with those statements deciding.

<a id="sas_lineage.parser.pdv.run.Run.do_assign"></a>

#### do\_assign

```python
def do_assign(node: tree.Assign, state: dict[str, Value]) -> dict[str, Value]
```

Run an assignment, to a variable or to an array element.

**Arguments**:

- `node` - The assignment.
- `state` - The state it is run in.


**Returns**:

  The state after the assignment.

<a id="sas_lineage.parser.pdv.run.Run.do_if"></a>

#### do\_if

```python
def do_if(node: tree.If, state: dict[str, Value]) -> dict[str, Value] | None
```

One `if`, or a chain of `else if`, in a loop: it may be long.

**Arguments**:

- `node` - The first `if` of the chain.
- `state` - The state the chain is run in.


**Returns**:

  The state the chain leaves, or None where no row leaves it.

<a id="sas_lineage.parser.pdv.run.Run.drops"></a>

#### drops

```python
def drops(nodes: list[tree.Node]) -> bool
```

Whether no row that runs `nodes` is written afterwards or by them.

A condition that leads here chooses rows, not a value.

**Arguments**:

- `nodes` - The statements of the arm.


**Returns**:

  True where the arm drops every row it runs.

<a id="sas_lineage.parser.pdv.run.Run.only_writes"></a>

#### only\_writes

```python
def only_writes(arm: list[tree.Node]) -> bool
```

Whether every row written has run `arm`, with its values there.

The condition that leads there chooses the rows.

**Arguments**:

- `arm` - The statements of the arm.


**Returns**:

  True where every row written is written from the arm.

<a id="sas_lineage.parser.pdv.run.Run.sets_before_use"></a>

#### sets\_before\_use

```python
def sets_before_use(arm: list[tree.Node]) -> bool
```

Whether `arm` sets all it sets before it writes a row.

Nothing reads one of those names before that.

**Arguments**:

- `arm` - The statements of the arm.


**Returns**:

  True where the arm sets its names before any use of them.

<a id="sas_lineage.parser.pdv.run.Run.do_subset"></a>

#### do\_subset

```python
def do_subset(node: tree.Subset,
              state: dict[str, Value]) -> dict[str, Value] | None
```

Run a subsetting IF, which ends the row where its condition fails.

**Arguments**:

- `node` - The subsetting IF.
- `state` - The state it is run in.


**Returns**:

  The state where the row goes on, or None where it ends.

<a id="sas_lineage.parser.pdv.run.Run.do_jump"></a>

#### do\_jump

```python
def do_jump(node: tree.Jump, state: dict[str, Value]) -> None
```

Run a jump: a return, delete, leave or continue.

**Arguments**:

- `node` - The jump.
- `state` - The state the jump leaves.


**Raises**:

- `Refused` - When a leave or continue is met outside a loop.

<a id="sas_lineage.parser.pdv.run.Run.do_output"></a>

#### do\_output

```python
def do_output(node: tree.Output, state: dict[str, Value]) -> dict[str, Value]
```

Run an OUTPUT, which writes the state to its tables.

**Arguments**:

- `node` - The OUTPUT statement.
- `state` - The state written.


**Returns**:

  The state, which the row goes on with.

<a id="sas_lineage.parser.pdv.run.Run.do_infile"></a>

#### do\_infile

```python
def do_infile(node: tree.Infile, state: dict[str, Value]) -> dict[str, Value]
```

Run an INFILE, which sets the file that later INPUTs read.

**Arguments**:

- `node` - The INFILE statement.
- `state` - The state it is run in.


**Returns**:

  The state after the INFILE.

<a id="sas_lineage.parser.pdv.run.Run.do_input"></a>

#### do\_input

```python
def do_input(node: tree.Input, state: dict[str, Value]) -> dict[str, Value]
```

Run an INPUT, which sets its names from the file or table it reads.

**Arguments**:

- `node` - The INPUT statement.
- `state` - The state it is run in.


**Returns**:

  The state after the INPUT.


**Raises**:

- `Refused` - When an input may run before any INFILE has run.

<a id="sas_lineage.parser.pdv.run.Run.do_call"></a>

#### do\_call

```python
def do_call(node: tree.Call, state: dict[str, Value]) -> dict[str, Value]
```

Run a CALL routine, which sets its targets from its values.

**Arguments**:

- `node` - The CALL statement.
- `state` - The state it is run in.


**Returns**:

  The state after the CALL.

<a id="sas_lineage.parser.pdv.run.Run.do_table"></a>

#### do\_table

```python
def do_table(node: tree.Table, state: dict[str, Value]) -> dict[str, Value]
```

Run a SET, MERGE, UPDATE or MODIFY, which reads its input tables.

**Arguments**:

- `node` - The statement that reads the tables.
- `state` - The state it is run in.


**Returns**:

  The state after the tables are read.

<a id="sas_lineage.parser.pdv.run.Run.do_loop"></a>

#### do\_loop

```python
def do_loop(node: tree.Loop, state: dict[str,
                                         Value]) -> dict[str, Value] | None
```

Run a DO loop.

What decides how often a loop runs chooses the value of its index and
of all that is set in it, as the condition of an IF does.

**Arguments**:

- `node` - The loop.
- `state` - The state the loop starts with.


**Returns**:

  The state the loop leaves, or None where no row leaves it.

<a id="sas_lineage.parser.pdv.run.Run.counts"></a>

#### counts

```python
def counts(node: tree.Loop, state: dict[str, Value]) -> Value
```

What the bounds of a counted loop are fed by.

**Arguments**:

- `node` - The loop.
- `state` - The state the bounds are read in.


**Returns**:

  The value of the bounds, EMPTY where the loop has no stop.

<a id="sas_lineage.parser.pdv.run.Run.turn"></a>

#### turn

```python
def turn(node: tree.Loop, state: dict[str, Value], value: Value,
         turns: Turns) -> dict[str, Value] | None
```

The body of a loop, once.

**Arguments**:

- `node` - The loop.
- `state` - The state the turn starts with.
- `value` - The value the index takes in this turn.
- `turns` - What the loop's leave and continue statements leave.


**Returns**:

  The state the turn leaves, or None where no row leaves it.

<a id="sas_lineage.parser.pdv.run.Run.rounds"></a>

#### rounds

```python
def rounds(node: tree.Loop) -> range | None
```

The values of the index, where the code gives each of them.

**Arguments**:

- `node` - The loop.


**Returns**:

  The values, when there are few enough to run each; else None.

<a id="sas_lineage.parser.pdv.run.Run.walk_rounds"></a>

#### walk\_rounds

```python
def walk_rounds(node: tree.Loop) -> range | None
```

The values of an index that is not known to stop.

It subscripts an array in every turn, so it stays inside the array.

**Arguments**:

- `node` - The loop.


**Returns**:

  The values to walk, when there are few enough; else None.

<a id="sas_lineage.parser.pdv.run.Run.unrolled"></a>

#### unrolled

```python
def unrolled(node: tree.Loop, state: dict[str, Value], value: Value,
             rounds: range) -> dict[str, Value] | None
```

One turn for each value.

Only `leave` can end it early; what chooses that is known once it was
met, so it is run again.

**Arguments**:

- `node` - The loop.
- `state` - The state the loop starts with.
- `value` - The value the index takes.
- `rounds` - The values of the index, one turn each.


**Returns**:

  The state the loop leaves, or None where no row leaves it.

<a id="sas_lineage.parser.pdv.run.Run.walk"></a>

#### walk

```python
def walk(node: tree.Loop, state: dict[str, Value], value: Value,
         rounds: range) -> dict[str, Value] | None
```

A loop that may end after any turn, one element at a time.

**Arguments**:

- `node` - The loop.
- `state` - The state the loop starts with.
- `value` - The value the index takes.
- `rounds` - The values of the index to walk.


**Returns**:

  The state the loop leaves, or None where no row leaves it.

<a id="sas_lineage.parser.pdv.run.Run.repeated"></a>

#### repeated

```python
def repeated(node: tree.Loop, state: dict[str, Value],
             value: Value) -> dict[str, Value] | None
```

A loop run until its state stops changing.

**Arguments**:

- `node` - The loop.
- `state` - The state the loop starts with.
- `value` - The value the index takes.


**Returns**:

  The state the loop leaves, or None where no row leaves it.

<a id="sas_lineage.parser.pdv.run.Run.literal_rounds"></a>

#### literal\_rounds

```python
def literal_rounds(node: tree.Loop) -> bool
```

Whether a loop with literal bounds runs at least once.

**Arguments**:

- `node` - The loop.


**Returns**:

  True where the start is past the stop in the direction of the step.

<a id="sas_lineage.parser.pdv.run.Run.written"></a>

#### written

```python
def written() -> list[Written]
```

What each output table gets, column by column.

**Returns**:

  One entry for each output table, and for each hash written to one.


**Raises**:

- `Refused` - When two columns of a table have one name, or a hash and
  the step write the same table.

<a id="sas_lineage.parser.pdv.run.Run.only_retained"></a>

#### only\_retained

```python
def only_retained(options: tree.Options) -> tuple[str, ...]
```

The names only a RETAIN with no first value writes.

SAS writes one to the table only where an input holds it.

**Arguments**:

- `options` - The dataset options of the output table.


**Returns**:

  The names the table keeps only where an input holds them.

<a id="sas_lineage.parser.pdv.run.Run.master"></a>

#### master

```python
def master(out: tree.Out) -> tree.Table | None
```

The MODIFY statement that writes the output table, if one does.

**Arguments**:

- `out` - The output table.


**Returns**:

  The MODIFY statement whose master is the table, or None.

<a id="sas_lineage.parser.pdv.run.Run.modified"></a>

#### modified

```python
def modified(node: tree.Table,
             state: dict[str, Value] | None) -> list[tuple[str, Value]]
```

What a MODIFY writes to its master, column by column.

MODIFY adds, drops and renames no column, and a row it does not write
stays.

**Arguments**:

- `node` - The MODIFY statement.
- `state` - The state the table is written from, or None.


**Returns**:

  Each column of the master with its value.

<a id="sas_lineage.parser.pdv.run.Run.settled"></a>

#### settled

```python
def settled(
        columns: Iterable[tuple[str, Value]]) -> list[tuple[str, Value, str]]
```

The sources of each column that are sure, and why there may be more.

**Arguments**:

- `columns` - The name and value of each column.


**Returns**:

  `(name, value, gap)` for each column, where gap says why there may
  be more sources; empty where there are none.

<a id="sas_lineage.parser.pdv.run.run"></a>

#### run

```python
def run(step: tree.Step, at: list[Statement]) -> list[Written]
```

Run a compiled step, and say what each output table gets.

**Arguments**:

- `step` - The compiled step.
- `at` - The statement the run is at, kept up to date by the run.


**Returns**:

  What each output table gets, column by column.

<a id="sas_lineage.parser.column_kinds"></a>

# column\_kinds

What a column means, from what SAS stores and how it shows it.

The format names are those of `209` and `243`, by general knowledge of SAS.

<a id="sas_lineage.parser.column_kinds.kind_of"></a>

#### kind\_of

```python
def kind_of(data_type: str, format: str | None) -> Kind | None
```

What a column means, from its SAS type and format.

A CHAR column is text. Otherwise the format name decides: a name not in
_FORMATS says nothing, while the plain w.d format is a number.

**Arguments**:

- `data_type` - The SAS type of the column, CHAR or NUM.
- `format` - The SAS format of the column, or None when it has none.


**Returns**:

  The kind of the column, or None when neither the type nor the
  format says what the column means.

<a id="sas_lineage.parser.doubted_names"></a>

# doubted\_names

Flag the doubtful macro values of a DI step.

A Gap stands beside each column hop that one leads to, by the rule of
`doubted_statements.py`.

<a id="sas_lineage.parser.doubted_names.flag_doubted_names"></a>

#### flag\_doubted\_names

```python
def flag_doubted_names(block: str, resolver: LogResolver, found: ExtractResult,
                       tables: Mapping[str, Table],
                       columns: Mapping[str, Column]) -> None
```

Add a Flag to found on each column that a doubtful name leads to.

A flag that found already holds is not added again.

**Arguments**:

- `block` - The code of the block.
- `resolver` - Resolves the macro values and table names of the block.
- `found` - What the extractor found in the block; changed in place.
- `tables` - Table id to its table.
- `columns` - Column id to its column.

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

What an extractor found.

Unpacks as (tables, columns, lineage, flags); `statements` rides along
for extractors that own Statements, `outputs` for the tables the step
writes, even when no edge shows it.

<a id="sas_lineage.parser.extractor.ExtractResult.__iter__"></a>

#### \_\_iter\_\_

```python
def __iter__() -> Iterator[list[Any]]
```

Iterate over the four parts an extractor returns.

**Returns**:

  An iterator over the tables, columns, lineage and flags, in
  that order.

<a id="sas_lineage.parser.extractor.StepExtractor"></a>

## StepExtractor

```python
class StepExtractor(Protocol)
```

The interface every step-type extractor satisfies.

An extractor reads one step's code and returns what it found.

<a id="sas_lineage.parser.extractor.StepExtractor.can_extract"></a>

#### can\_extract

```python
def can_extract(code_block: str) -> bool
```

Say whether this extractor handles the code block.

**Arguments**:

- `code_block` - The raw text of one step.


**Returns**:

  True if this extractor reads the block.

<a id="sas_lineage.parser.extractor.StepExtractor.extract"></a>

#### extract

```python
def extract(code_block: str, resolver: LogResolver, step: StepRef,
            step_name: str) -> ExtractResult
```

Parse the code block and return what it holds.

Tables and Columns emitted here are incomplete candidates;
the builder deduplicates and links them into the Provenance.

**Arguments**:

- `code_block` - The raw text of one step.
- `resolver` - The log resolver of the job.
- `step` - The step being read.
- `step_name` - Its name.


**Returns**:

  The tables, columns, lineage and flags found in the block.

<a id="sas_lineage.parser.extractor.unread_flag"></a>

#### unread\_flag

```python
def unread_flag(step: StepRef, step_name: str, error: Exception) -> Flag
```

One step the reader fails on never stops the run.

**Arguments**:

- `step` - The step that was being read.
- `step_name` - Its name, as the Flag tells it.
- `error` - What was raised. Its text may quote the code, so only its
  type is told.


**Returns**:

  The Flag that says the step is not traced.

<a id="sas_lineage.parser.extractor.read_or_flag"></a>

#### read\_or\_flag

```python
def read_or_flag(extractor: StepExtractor, block: str, resolver: LogResolver,
                 step: StepRef, step_name: str) -> ExtractResult
```

What an extractor reads of a block, or the Flag that it failed.

**Arguments**:

- `extractor` - The reader to run.
- `block` - The text of the step.
- `resolver` - The log resolver of the job.
- `step` - The step being read.
- `step_name` - Its name.


**Returns**:

  The extractor's result; only the Flag where it raised.

<a id="sas_lineage.parser.typed_values"></a>

# typed\_values

Values a program types into a table that no later step changes.

Only typing makes the values, as in `data t; input a $ b; datalines;` or list
input. Anything else is None, so nothing is guessed.

<a id="sas_lineage.parser.typed_values.only_read"></a>

#### only\_read

```python
def only_read(statements: Iterable[str], name: str) -> bool
```

Whether each statement only reads a WORK table.

A statement is taken as a reader only when it does not write to the table,
so none can change its rows or how they are described. Each statement has
no comment and no semicolon.

**Arguments**:

- `statements` - Statements to check, each with no comment and no semicolon.
- `name` - Name of the WORK table, with or without the work. prefix.


**Returns**:

  True if no statement that names the table changes it, else False.

<a id="sas_lineage.parser.typed_values.Typed"></a>

## Typed

```python
class Typed(NamedTuple)
```

A WORK table's rows and labels as its program types them.

Rows holds each typed value, with a missing value as None and text cut to 8
characters, as list input does. Labelled holds the label and attrib
statements of the step that types them.

<a id="sas_lineage.parser.typed_values.Typed.rows"></a>

#### rows

A missing value is None; text is cut to 8 characters, as list input
does.

<a id="sas_lineage.parser.typed_values.Typed.labelled"></a>

#### labelled

The `label` and `attrib` statements of the step that types them.

<a id="sas_lineage.parser.typed_values.typed_table"></a>

#### typed\_table

```python
def typed_table(program: str, name: str) -> Typed | None
```

A WORK table's rows as its program leaves them.

Returns None when the table's values are not certain from the code: macros
may act, rows may be left out, a later step may change the table, or the
data lines do not type cleanly.

**Arguments**:

- `program` - SAS program text that may define the table.
- `name` - Name of the WORK table, with or without the work. prefix.


**Returns**:

  The rows and labels of the table, or None if they are not certain.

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

Infer a run frequency from the tokens of a job name.

The name is checked first because it needs no logs. A name that
carries no frequency token gives no answer, so the caller falls back
to the log timestamps.

**Arguments**:

- `job_name` - The name of the job, as written in the SAS code or log.


**Returns**:

  A tuple of the frequency label, or None when the name has no
  frequency token, and the evidence that supports the label.

<a id="sas_lineage.parser.freshness.infer_from_log_timestamps"></a>

#### infer\_from\_log\_timestamps

```python
def infer_from_log_timestamps(
        timestamps: list[datetime]) -> tuple[str | None, list[str]]
```

Infer the run cadence from the execution timestamps in the logs.

The median gap between sorted runs is used, so one late or missed run
does not change the answer. Fewer than three timestamps are not enough
for a confident inference.

**Arguments**:

- `timestamps` - The start times of the job's runs, in any order.


**Returns**:

  A tuple of the frequency label, or None when there are too few
  timestamps to tell, and the evidence that supports the label.

<a id="sas_lineage.parser.patterns"></a>

# patterns

SAS PERL regex patterns translated to Python re.

Sources:
  SPICE_v0_6.sas: Thomas Peoples (2018)
  SAS/CONNECT documentation for RSUBMIT/SIGNON patterns

<a id="sas_lineage.parser.patterns.without_literals"></a>

#### without\_literals

```python
def without_literals(expr: str) -> str
```

`expr` without the text `BARE_IDENT` would take for a name.

Quoted literals, with any date, time, name or hex letter after them, are
blanked out. An `of` that opens a variable list is dropped, so the names
after it are still seen as names.

**Arguments**:

- `expr` - A SAS expression.


**Returns**:

  The expression with those parts removed.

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

A user-written step's code between DI's markers, with its hops.

The draft is a Statement that owns the hops its header assignments
declare. Offsets are the raw code's.

**Attributes**:

- `step_name` - The name of the step, from its header.
- `meta_id` - The metadata object ID of the step, if the header has one.
- `draft` - The Statement of the step's code.

<a id="sas_lineage.parser.di_headers.DiHarvest"></a>

## DiHarvest

```python
class DiHarvest(NamedTuple)
```

What the DI step headers of one job give.

**Attributes**:

- `tables` - The tables that the headers name.
- `table_edges` - Lineage between the tables.
- `columns` - The columns that the mapping lines name.
- `column_edges` - Lineage between the columns.
- `flags` - Flags raised while harvesting.
- `regions` - The user-written regions of the job.
- `stated` - Format, length and type the code states, by column: for
  whatever reads register them.
- `declared` - The constraints the code declares, by table.

<a id="sas_lineage.parser.di_headers.io_query_aliases"></a>

#### io\_query\_aliases

```python
def io_query_aliases(sources: list[Table],
                     targets: list[Table]) -> dict[str, str]
```

Map DI's generated macro variables to the tables of a step.

`_INPUTn` is also mapped, when there are several source tables.

**Arguments**:

- `sources` - The source tables of the step.
- `targets` - The target tables of the step.


**Returns**:

  Macro variable name to table id.

<a id="sas_lineage.parser.di_headers.has_di_steps"></a>

#### has\_di\_steps

```python
def has_di_steps(code: str) -> bool
```

Tell whether the code is a DI-generated job.

**Arguments**:

- `code` - The raw code of a job.


**Returns**:

  True where the code carries DI's step banners.

<a id="sas_lineage.parser.di_headers.user_spans"></a>

#### user\_spans

```python
def user_spans(code: str) -> list[tuple[Span, str]]
```

Find where each user-written step's code sits in a job.

**Arguments**:

- `code` - The raw code of a job.


**Returns**:

  The span of the code between DI's markers, with the step's name, for
  each step that has such code.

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

**Arguments**:

- `code` - The raw code of the job.
- `job_id` - Id of the job.
- `mint` - Gives table ids; a new one is made where None.


**Returns**:

  What the headers of the job give.

<a id="sas_lineage.parser.di_headers.stated_whole"></a>

#### stated\_whole

```python
def stated_whole(code: str) -> set[tuple[str, str]]
```

Find the tables whose every column DI's generated code states.

A table counts where the code names as many columns as it counts.

**Arguments**:

- `code` - The raw code of the job.


**Returns**:

  The (library, name) of each such table, in upper case.

<a id="sas_lineage.parser.job_reading"></a>

# job\_reading

One job pair, read into one JobRun.

Its code, log, blocks, User code and Statements make up the run.

`JobReader` changes nothing the builder holds of earlier jobs; the builder
merges what a run yields.

<a id="sas_lineage.parser.job_reading.user_unread"></a>

#### user\_unread

```python
def user_unread(job: str) -> Flag
```

The Flag for a job whose one-level names could not all be read.

**Arguments**:

- `job` - The job.


**Returns**:

  The Flag.

<a id="sas_lineage.parser.job_reading.JobYield"></a>

## JobYield

```python
@dataclass
class JobYield()
```

What one reading of a job adds to what the estate's parse holds.

**Attributes**:

- `rows` - Its tables, columns and Statements, over those before it.
- `regions` - The code of each DI region, by job and region.
- `declared` - The constraints it declares.
- `unsettled` - Its writes that only a given answer can settle.
- `if_loaded` - Flags that stand only if the job loads the column.
- `followed` - The hand-written DATA steps followed.
- `left` - The DATA steps not followed, counted by reason.
- `code` - The job's code as read, to read it again for the Gaps.
- `user_code` - The job's code, where it sets the user library.
- `failed` - The program failed, so no earlier code of it stands.

<a id="sas_lineage.parser.job_reading.JobRun"></a>

## JobRun

```python
@dataclass
class JobRun()
```

One job's extraction, held until every job has run.

**Attributes**:

- `pair` - The job's code and log files.
- `given` - The columns it was given for tables it reads.
- `job` - The job.
- `resolver` - The resolver of its log and macros.
- `yields` - What it adds to the estate's parse.
- `edges` - Its hops.
- `table_edges` - Its table lineage.
- `flags` - Its Flags.
- `trail` - Its trail for the Gaps.
- `passwords` - The passwords read from its code.
- `stated` - The columns DI code states.

<a id="sas_lineage.parser.job_reading.JobRun.stated"></a>

#### stated

DI code's facts

<a id="sas_lineage.parser.job_reading.Answered"></a>

## Answered

```python
@dataclass
class Answered()
```

What a person's answers put into the reading of jobs.

**Attributes**:

- `given` - The values and columns given.
- `answers` - The answers as loaded.
- `person_tables` - Each table a person gave columns for, by job name.
- `value_report` - Written by reading: what became of each loop's count,
  by job.
- `supplied` - Written by reading: the writes a given count settles, the
  names written only because of it and what the answers say, by
  job.

<a id="sas_lineage.parser.job_reading.JobReader"></a>

## JobReader

```python
class JobReader()
```

Reads one job pair into one JobRun.

It sees the jobs before only through the `Earlier` view it is handed.
What it writes outside the run: the job's WORK librefs, table ids and
notes in the LibrefScope, the failures, the Library's per-job records
and caches, and the two reports of `Answered`.

<a id="sas_lineage.parser.job_reading.JobReader.__init__"></a>

#### \_\_init\_\_

```python
def __init__(*, scope: LibrefScope, shared: Library,
             extractors: list[StepExtractor],
             resolvers: Mapping[str, LogResolver], failures: Failures,
             meta_texts: Mapping[str, list[str]], code_dir: Path | None,
             log_dir: Path | None, export: dict[KnownTable, list[str]],
             staged: Collection[tuple[str, str]], answered: Answered) -> None
```

Take what every job's reading needs.

**Arguments**:

- `scope` - Decides which Table a libref and a name stand for.
- `shared` - The macro folders and `%include` files.
- `extractors` - The step extractors, in dispatch order.
- `resolvers` - The log resolver of each job read, filled by the
  caller.
- `failures` - The programs that failed.
- `meta_texts` - Each job's texts in the metadata.
- `code_dir` - The folder of the code; None where there is none.
- `log_dir` - The folder of the logs; None where there is none.
- `export` - The columns of the columns export, by table.
- `staged` - The keys of SCD2 loader targets, filled by the caller.
- `answered` - What a person's answers put into the reading.

<a id="sas_lineage.parser.job_reading.JobReader.new_yield"></a>

#### new\_yield

```python
def new_yield(earlier: Earlier) -> JobYield
```

An empty yield, for a job that sees `earlier`.

**Arguments**:

- `earlier` - What the job sees of the jobs before it.


**Returns**:

  The yield.

<a id="sas_lineage.parser.job_reading.JobReader.read"></a>

#### read

```python
def read(pair: JobPair, given: Shapes, rewritten: Collection[tuple[str, str]],
         earlier: Earlier) -> JobRun
```

Read one job. Its tables, columns and counts go in its run.

**Arguments**:

- `pair` - The job's code and log files.
- `given` - The columns given for tables it reads.
- `rewritten` - The tables whose columns it declared itself.
- `earlier` - What it sees of the jobs before it.


**Returns**:

  The job's run.

<a id="sas_lineage.parser.job_reading.JobReader.lose_writes"></a>

#### lose\_writes

```python
def lose_writes(job: Job, trail: JobTrail, texts: list[str], mint: TableMint,
                rows: Assembly) -> None
```

Each table a failed program writes gets a Gap.

**Arguments**:

- `job` - The job, which gains its outputs.
- `trail` - Takes the writes that were lost.
- `texts` - The failed program's code.
- `mint` - Mints the job's tables.
- `rows` - Takes the tables.

<a id="sas_lineage.parser.job_reading.JobReader.check_step_count"></a>

#### check\_step\_count

```python
def check_step_count(job_id: str, code: str, resolver: LogResolver,
                     flags: list[Flag]) -> None
```

Flag code-split steps that disagree with DATA/PROC log NOTEs.

**Arguments**:

- `job_id` - The job.
- `code` - The job's code.
- `resolver` - The job's log resolver.
- `flags` - Takes the Flag.

<a id="sas_lineage.parser.job_reading.JobReader.extract_blocks"></a>

#### extract\_blocks

```python
def extract_blocks(code: str,
                   resolver: LogResolver,
                   job_id: str,
                   edge_sink: list[LineageChain],
                   flag_sink: list[Flag] | None,
                   source: ProgramText | None = None,
                   *,
                   owner: Ownership,
                   table_sink: list[TableLineage] | None = None,
                   log: ProgramText | None = None,
                   trail: JobTrail,
                   within: frozenset[Path] = frozenset(),
                   yields: JobYield) -> None
```

Read each block of a program or of its executed log code.

Hops of a user %macro block carry none: macro handling is deferred.

**Arguments**:

- `code` - The code to read.
- `resolver` - The job's log resolver.
- `job_id` - The job.
- `edge_sink` - Takes the hops.
- `flag_sink` - Takes the Flags; None to drop them.
- `source` - The file the code is from; None for executed log code,
  whose Statements are cut from `log`.
- `owner` - Which blocks the user reader owns.
- `table_sink` - Takes the table lineage; None to drop it.
- `log` - The executed log code; None where there is none.
- `trail` - Takes the trail for the Gaps.
- `within` - The `%include`d files being read.
- `yields` - Takes what this reading adds.


**Raises**:

- `OSError` - An included file cannot be read.

<a id="sas_lineage.parser.assembly"></a>

# assembly

The Provenance under construction: its stores and their add rules.

The tables, columns, Statements, hops, table lineage, written tables and
Flags of a parse are added to and taken from through an Assembly. The
builder still sets `is_exported` on rows it gets back.

<a id="sas_lineage.parser.assembly.ProgramText"></a>

## ProgramText

```python
@dataclass
class ProgramText()
```

Text a Statement is cut from: the job's code or the code its log shows.

Either is kept with its path, relative to the code dir or the log dir.
A log also keeps the log line of each line of its code.

**Attributes**:

- `code` - The text the Statements are cut from.
- `path` - The path of the code file or the log, relative to its dir.
- `passwords` - The passwords to blank in what is cut.
- `log_lines` - The log line of each line of `code`; None for a file.
- `macros` - The job's macro values, to list beside each Statement.
- `written` - The text as written, where `edits` made `code` from it.
- `edits` - What put table names into `written`, in the order applied.

<a id="sas_lineage.parser.assembly.ProgramText.text"></a>

#### text

```python
def text(start: int, end: int) -> str
```

`code[start:end]` as it was written.

Places are mapped back through each set of edits, so the slice comes
from the text the job was written with, not from the code readers see.

**Arguments**:

- `start` - Where the slice starts in `code`.
- `end` - Where the slice ends in `code`.


**Returns**:

  The same stretch of the text as written.

<a id="sas_lineage.parser.assembly.ProgramText.location"></a>

#### location

```python
def location(start: int, end: int) -> StatementLocation
```

Where `code[start:end]` sits, in file or log line numbers.

A log's text is placed by the log line that each of its lines came
from.

**Arguments**:

- `start` - Where the slice starts in `code`.
- `end` - Where the slice ends in `code`.


**Returns**:

  The file or log location of the slice.

<a id="sas_lineage.parser.assembly.alias_rows"></a>

#### alias\_rows

```python
def alias_rows(aliases: dict[str, str]) -> list[dict]
```

The Query alias rows of a Statement, none resolved yet.

Each alias keeps the table it names. Resolving it to the real tables
comes later, once the Statement's tables are known.

**Arguments**:

- `aliases` - Table id per alias.


**Returns**:

  One row per alias, in the given order.

<a id="sas_lineage.parser.assembly.Mark"></a>

## Mark

```python
class Mark(NamedTuple)
```

The hops and the number of Flags at one point of a parse.

<a id="sas_lineage.parser.assembly.Earlier"></a>

## Earlier

```python
class Earlier(NamedTuple)
```

What a job sees of what was read before it. None of it can mint.

**Attributes**:

- `tables` - The tables by id.
- `columns` - The columns by id.
- `statements` - The Statements by id.

<a id="sas_lineage.parser.assembly._Layered"></a>

## \_Layered

```python
class _Layered()
```

Rows of one job laid over earlier rows, which are never written to.

Iterates as one dict would that had taken the same adds and pops.

<a id="sas_lineage.parser.assembly._Layered.__init__"></a>

#### \_\_init\_\_

```python
def __init__(below: Mapping[str, Row]) -> None
```

Start with no rows of its own.

**Arguments**:

- `below` - The earlier rows by id.

<a id="sas_lineage.parser.assembly._Layered.__getitem__"></a>

#### \_\_getitem\_\_

```python
def __getitem__(key: str) -> Row
```

The row under an id, the job's own first.

**Arguments**:

- `key` - The id.


**Returns**:

  The row.


**Raises**:

- `KeyError` - No row stands under the id.

<a id="sas_lineage.parser.assembly._Layered.__setitem__"></a>

#### \_\_setitem\_\_

```python
def __setitem__(key: str, row: Row) -> None
```

Put a row under an id, in this layer.

**Arguments**:

- `key` - The id.
- `row` - The row.

<a id="sas_lineage.parser.assembly._Layered.__delitem__"></a>

#### \_\_delitem\_\_

```python
def __delitem__(key: str) -> None
```

Take out the row under an id.

**Arguments**:

- `key` - The id.


**Raises**:

- `KeyError` - No row stands under the id.

<a id="sas_lineage.parser.assembly._Layered.__contains__"></a>

#### \_\_contains\_\_

```python
def __contains__(key: object) -> bool
```

Whether a row stands under an id.

**Arguments**:

- `key` - The id.


**Returns**:

  True when one does.

<a id="sas_lineage.parser.assembly._Layered.__iter__"></a>

#### \_\_iter\_\_

```python
def __iter__() -> Iterator[str]
```

The ids: the earlier ones in their order, then those added.

**Yields**:

  Each id.

<a id="sas_lineage.parser.assembly._Layered.__len__"></a>

#### \_\_len\_\_

```python
def __len__() -> int
```

The number of rows.

**Returns**:

  The count.

<a id="sas_lineage.parser.assembly._Layered.own"></a>

#### own

```python
def own(key: str) -> Row
```

The row under an id, copied into this layer to be changed.

**Arguments**:

- `key` - The id.


**Returns**:

  The row of this layer.


**Raises**:

- `KeyError` - No row stands under the id.

<a id="sas_lineage.parser.assembly._Layered.merge_into"></a>

#### merge\_into

```python
def merge_into(rows: MutableMapping[str, Row]) -> None
```

Do to other rows what was done in this layer.

**Arguments**:

- `rows` - The rows this layer was laid over.

<a id="sas_lineage.parser.assembly.Assembly"></a>

## Assembly

```python
class Assembly()
```

The stores of one parse, and the rules by which they grow.

<a id="sas_lineage.parser.assembly.Assembly.__init__"></a>

#### \_\_init\_\_

```python
def __init__(scope: LibrefScope, resolvers: Mapping[str, LogResolver]) -> None
```

Start with empty stores.

**Arguments**:

- `scope` - Decides which Table a libref and a name stand for.
- `resolvers` - The log resolver of each job, filled by the caller.

<a id="sas_lineage.parser.assembly.Assembly.tables"></a>

#### tables

```python
@property
def tables() -> Mapping[str, Table]
```

Read-only view of the tables by id.

**Returns**:

  The live view.

<a id="sas_lineage.parser.assembly.Assembly.columns"></a>

#### columns

```python
@property
def columns() -> Mapping[str, Column]
```

Read-only view of the columns by id.

**Returns**:

  The live view.

<a id="sas_lineage.parser.assembly.Assembly.statements"></a>

#### statements

```python
@property
def statements() -> Mapping[str, Statement]
```

Read-only view of the Statements by id.

**Returns**:

  The live view.

<a id="sas_lineage.parser.assembly.Assembly.hops"></a>

#### hops

```python
@property
def hops() -> Sequence[LineageChain]
```

The hops, not to be changed by the reader.

**Returns**:

  The list in force; a later replacement makes a new one.

<a id="sas_lineage.parser.assembly.Assembly.table_lineage"></a>

#### table\_lineage

```python
@property
def table_lineage() -> Sequence[TableLineage]
```

The table lineage, not to be changed by the reader.

**Returns**:

  The list in force.

<a id="sas_lineage.parser.assembly.Assembly.written"></a>

#### written

```python
@property
def written() -> Set[str]
```

Ids of the tables a step writes, not to be changed.

**Returns**:

  The live set.

<a id="sas_lineage.parser.assembly.Assembly.flags"></a>

#### flags

```python
@property
def flags() -> Sequence[Flag]
```

The Flags, not to be changed by the reader.

**Returns**:

  The list in force; a drop or rollback may make a new one.

<a id="sas_lineage.parser.assembly.Assembly.earlier"></a>

#### earlier

```python
def earlier() -> Earlier
```

What a job read from here on sees of what is held.

**Returns**:

  Read-only views, which show later merges too.

<a id="sas_lineage.parser.assembly.Assembly.merge"></a>

#### merge

```python
def merge(rows: "JobRows") -> None
```

Take in what was added to and taken from one job's rows.

The job saw what is held, so the first mint of an id has already
won in its rows.

**Arguments**:

- `rows` - Rows laid over `earlier()`, with no merge since.

<a id="sas_lineage.parser.assembly.Assembly.note_meta_id"></a>

#### note\_meta\_id

```python
def note_meta_id(table_id: str, meta_id: str | None) -> None
```

Give a held table a metadata id where it has none.

**Arguments**:

- `table_id` - Id of the table.
- `meta_id` - The metadata id.

<a id="sas_lineage.parser.assembly.Assembly.overlaid"></a>

#### overlaid

```python
def overlaid(
    tables: Iterable[Table], columns: Iterable[Column]
) -> tuple[Mapping[str, Table], Mapping[str, Column]]
```

Lays the finds of a step, not yet added, over what is held.

**Arguments**:

- `tables` - Tables to see in front of the held ones.
- `columns` - Columns to see in front of the held ones.


**Returns**:

  The tables and the columns by id. Reads only; nothing is added
  and nothing is copied from the stores.

<a id="sas_lineage.parser.assembly.Assembly.add_table"></a>

#### add\_table

```python
def add_table(table: Table) -> Table
```

Add a table; the first of an id stays.

**Arguments**:

- `table` - The table to add.


**Returns**:

  The table that stands under the id.

<a id="sas_lineage.parser.assembly.Assembly.add_column"></a>

#### add\_column

```python
def add_column(column: Column) -> Column
```

Add a column; the first of an id stays, and takes nothing.

**Arguments**:

- `column` - The column to add.


**Returns**:

  The column that stands under the id.

<a id="sas_lineage.parser.assembly.Assembly.keep_column"></a>

#### keep\_column

```python
def keep_column(column: Column) -> Column
```

Add a column; the first stays and takes what this one saw.

**Arguments**:

- `column` - The column to add.


**Returns**:

  The column that stands under the id.

<a id="sas_lineage.parser.assembly.Assembly.state_stored"></a>

#### state\_stored

```python
def state_stored(stored: dict[str, Stored], job_id: str) -> None
```

What hand-written code states, on the columns already known.

**Arguments**:

- `stored` - What the code states, by column id.
- `job_id` - The job whose code states it.

<a id="sas_lineage.parser.assembly.Assembly.replace_column"></a>

#### replace\_column

```python
def replace_column(column: Column) -> None
```

Put a column in place of the one with its id.

**Arguments**:

- `column` - The column that now stands under the id.

<a id="sas_lineage.parser.assembly.Assembly.add_statement"></a>

#### add\_statement

```python
def add_statement(statement: Statement) -> Statement
```

Add a Statement; the first of an id stays.

**Arguments**:

- `statement` - The Statement to add.


**Returns**:

  The Statement that stands under the id.

<a id="sas_lineage.parser.assembly.Assembly.reads_of"></a>

#### reads\_of

```python
def reads_of(ident: str) -> Set[str]
```

Ids of the tables a Statement reads, kept or not.

**Arguments**:

- `ident` - Id of the Statement.


**Returns**:

  The ids, empty where no reader told them.

<a id="sas_lineage.parser.assembly.Assembly.mint_statements"></a>

#### mint\_statements

```python
def mint_statements(drafts: list[StatementDraft],
                    base: int,
                    source: ProgramText,
                    reads: Sequence[str] = ()) -> None
```

Mint each draft's Statement and link its hops to it.

Draft spans are relative to `base`, where its block starts in the
source text. The block holds blanked comments but keeps the
original's offsets, so the Statement text is sliced from the
untouched source; only its passwords are blanked, before the id is
made.

**Arguments**:

- `drafts` - The Statements a block asks for.
- `base` - Where the block starts in the source text.
- `source` - The text the Statements are cut from.
- `reads` - Ids of the tables the block reads, for a draft that
  does not tell its own.

<a id="sas_lineage.parser.assembly.Assembly.table_row"></a>

#### table\_row

```python
def table_row(libref: str,
              name: str,
              job_id: str,
              flag_unresolved: bool = False) -> Table
```

The Table row for a metadata table, minted like any other.

A libref the scope cannot resolve is the normal case for a
metadata-only run, so it is not flagged as unresolved; an
inventory row names the libref itself, so there it is.

**Arguments**:

- `libref` - The libref as named.
- `name` - The table name.
- `job_id` - The job that names the table.
- `flag_unresolved` - Whether to record a libref left unresolved.


**Returns**:

  The table that stands under the id.

<a id="sas_lineage.parser.assembly.Assembly.file_row"></a>

#### file\_row

```python
def file_row(meta: MetaTable, job_id: str) -> Table
```

A flat file, named by its path as the job's log resolves it.

Code names the file by its resolved path, metadata by an object
name; keying both on the path keeps them one table.

**Arguments**:

- `meta` - The file as metadata has it.
- `job_id` - The job that names the file.


**Returns**:

  The table that stands for the file.

<a id="sas_lineage.parser.assembly.Assembly.add_hops"></a>

#### add\_hops

```python
def add_hops(hops: Iterable[LineageChain]) -> None
```

Add hops in the given order.

**Arguments**:

- `hops` - The hops to add.

<a id="sas_lineage.parser.assembly.Assembly.replace_hops"></a>

#### replace\_hops

```python
def replace_hops(hops: list[LineageChain]) -> None
```

Take a merged or reconciled list in place of the hops.

**Arguments**:

- `hops` - Every hop that now stands.

<a id="sas_lineage.parser.assembly.Assembly.touches_scd2_scratch"></a>

#### touches\_scd2\_scratch

```python
def touches_scd2_scratch(edge: LineageChain, resolver: LogResolver) -> bool
```

Whether a hop starts or ends in a scratch table of an SCD2 load.

**Arguments**:

- `edge` - The hop; its columns and their tables are held.
- `resolver` - The log resolver of the hop's job.


**Returns**:

  True when one of its two tables is such scratch.

<a id="sas_lineage.parser.assembly.Assembly.add_table_lineage"></a>

#### add\_table\_lineage

```python
def add_table_lineage(edges: Iterable[TableLineage]) -> None
```

Add table lineage in the given order.

**Arguments**:

- `edges` - The table lineage to add.

<a id="sas_lineage.parser.assembly.Assembly.mark_written"></a>

#### mark\_written

```python
def mark_written(table_ids: Iterable[str]) -> None
```

Note that a step writes these tables.

**Arguments**:

- `table_ids` - Ids of the tables written.

<a id="sas_lineage.parser.assembly.Assembly.add_flag"></a>

#### add\_flag

```python
def add_flag(flag: Flag) -> None
```

Add one Flag, after those there.

**Arguments**:

- `flag` - The Flag to add.

<a id="sas_lineage.parser.assembly.Assembly.add_flags"></a>

#### add\_flags

```python
def add_flags(flags: Iterable[Flag]) -> None
```

Add Flags in the given order.

**Arguments**:

- `flags` - The Flags to add.

<a id="sas_lineage.parser.assembly.Assembly.drop_columns"></a>

#### drop\_columns

```python
def drop_columns(column_ids: Collection[str]) -> None
```

Take out columns, with the hops into them and their Flags.

**Arguments**:

- `column_ids` - Ids of the columns to take out.

<a id="sas_lineage.parser.assembly.Assembly.discard"></a>

#### discard

```python
def discard(columns: Iterable[str] = (),
            tables: Iterable[str] = (),
            statements: Iterable[str] = ()) -> None
```

Take back rows that a reading added for its own use.

A Statement that stays no longer names a table taken out.

**Arguments**:

- `columns` - Ids of columns to take out; hops and Flags stay.
- `tables` - Ids of tables to take out.
- `statements` - Ids of Statements to take out.

<a id="sas_lineage.parser.assembly.Assembly.mark"></a>

#### mark

```python
def mark() -> Mark
```

Remember the hops and Flags before the hops are stitched.

**Returns**:

  What `rollback` needs.

<a id="sas_lineage.parser.assembly.Assembly.rollback"></a>

#### rollback

```python
def rollback(mark: Mark, dropped: Collection[LineageChain]) -> None
```

Go back to a mark, to stitch again.

**Arguments**:

- `mark` - What `mark` returned.
- `dropped` - Hops of the mark that are not to come back.

<a id="sas_lineage.parser.assembly.JobRows"></a>

## JobRows

```python
class JobRows(Assembly)
```

The rows one job yields, laid over those read before it.

Reading sees both; only `Assembly.merge` changes the earlier ones.

<a id="sas_lineage.parser.assembly.JobRows.__init__"></a>

#### \_\_init\_\_

```python
def __init__(scope: LibrefScope, resolvers: Mapping[str, LogResolver],
             earlier: Earlier) -> None
```

Start with no rows of the job's own.

**Arguments**:

- `scope` - Decides which Table a libref and a name stand for.
- `resolvers` - The log resolver of each job, filled by the caller.
- `earlier` - What the job sees of the jobs before it.

<a id="sas_lineage.parser.inheritance"></a>

# inheritance

What a column gets from the column it is copied from, unchanged.

`RULES` holds what each kind of step carries: working rules from general
knowledge of SAS, not proven in SAS. A hop says which row it is (`how`);
one that says none carries nothing. What is carried has the evidence
`copy`, the weakest, so any stated value replaces it.

<a id="sas_lineage.parser.inheritance.Rule"></a>

## Rule

```python
class Rule(NamedTuple)
```

How one kind of hop carries facts to the column it copies into.

The facts are the ones it passes on. A rule that is only creating
passes them only into a table that is not there yet, and a shown-only
rule passes a format that is only shown, with no kind.

<a id="sas_lineage.parser.inheritance.Rule.only_creating"></a>

#### only\_creating

nothing into a table that is there

<a id="sas_lineage.parser.inheritance.Rule.shown_only"></a>

#### shown\_only

the format is shown and gives no kind

<a id="sas_lineage.parser.inheritance._Held"></a>

## \_Held

```python
class _Held(NamedTuple)
```

One settled or stated value of a column fact, with its evidence.

A value of None means the fact is stated but is not one value, so it
stays unsettled. The shown flag marks a format that is only shown.

<a id="sas_lineage.parser.inheritance._Held.value"></a>

#### value

None: stated, but not one value

<a id="sas_lineage.parser.inheritance.carry"></a>

#### carry

```python
def carry(hops: Iterable[LineageChain], columns: Mapping[str, Column],
          writers: Iterable[tuple[str, str]]) -> set[str]
```

Settle what each column gets through plain copies.

See on each column what reaches it through plain copies, over every
hop to a fixed point, so that no order of files matters.

**Arguments**:

- `hops` - The lineage hops of every job in scope.
- `columns` - The columns, by column id.
- `writers` - Pairs of a job id and the table it writes.


**Returns**:

  The ids of the columns whose format was only shown to them.

<a id="sas_lineage.parser.inheritance.step_copies"></a>

#### step\_copies

```python
def step_copies(
    step: Step, held: Container[str] = ()
) -> Callable[[str], dict[_Origin, tuple[Taking, int]]]
```

Map each column of a hand-written step to the columns it copies.

For a column of a step of hand-written code: each column that its
value is taken from unchanged, with the row of `RULES` and the input's
place. ``held``: the columns the inputs are known to have, in lower
case.

**Arguments**:

- `step` - The step of hand-written code to read.
- `held` - The columns the inputs are known to have, in lower case.


**Returns**:

  A function from a column name to its origins: each (library, table,
  column) it is taken from, with the row of `RULES` and the place of
  the input.

<a id="sas_lineage.parser.inheritance._Copied"></a>

## \_Copied

```python
class _Copied(NamedTuple)
```

Which table columns a column of a query is taken from unchanged.

A stacked query (a DATA step) counts every branch of its UNION ALL, and
a summary counts the column under a maximum or a sum.

<a id="sas_lineage.parser.inheritance._Copied.stacked"></a>

#### stacked

a DATA step: its UNION ALL is one SET of every branch

<a id="sas_lineage.parser.inheritance._Copied.summary"></a>

#### summary

a maximum or a sum counts as the column it is made of

<a id="sas_lineage.parser.inheritance._Copied.listed"></a>

#### listed

of each query

<a id="sas_lineage.parser.inheritance._Copied.of"></a>

#### of

```python
def of(
    query: exp.Expression,
    name: str,
    ctes: dict[str, exp.Expression] | None = None
) -> list[tuple[str, str, str]]
```

The table columns that a query takes a column from unchanged.

**Arguments**:

- `query` - The query, or a part of one, to read.
- `name` - The column of the query to read.
- `ctes` - The common table expressions in scope, by lower-case name.


**Returns**:

  Each (library, table, column) the column is taken from.

<a id="sas_lineage.parser.macro_text"></a>

# macro\_text

What the macro processor makes of code before SAS reads it.

As far as the parser can tell, the names left in it may be columns.

<a id="sas_lineage.parser.macro_text.lets"></a>

#### lets

```python
def lets(code: str) -> list[tuple[str, str]]
```

Lists the %let statements in code, in order.

**Arguments**:

- `code` - SAS source text to scan for %let statements.


**Returns**:

  Each %let as a pair of its upper-cased name and its value as written.

<a id="sas_lineage.parser.macro_text.name_pattern"></a>

#### name\_pattern

```python
def name_pattern(
        written: str,
        resolve: Callable[[str], str | None] = lambda ref: None) -> str
```

Gives the fnmatch pattern for a name written in a %let.

Each macro call, and each reference that resolve does not give the text of,
becomes *.

**Arguments**:

- `written` - The name as written in a %let, which may hold macro calls or
  references.
- `resolve` - Gives the text of a macro reference, or None when it is not
  known.


**Returns**:

  The fnmatch pattern the name may match, with * where the text is not
  known.

<a id="sas_lineage.parser.macro_text.keeps_value"></a>

#### keeps\_value

```python
def keeps_value(name: str, code: str) -> bool
```

Tells whether running code keeps a macro variable's value.

Code that names the variable other than as &name, or sets variables
indirectly by name, may change it, so it is not kept.

**Arguments**:

- `name` - The macro variable name to check.
- `code` - The SAS code that may run.


**Returns**:

  True when running the code leaves the variable with its value.

<a id="sas_lineage.parser.macro_text.Shared"></a>

## Shared

```python
class Shared(NamedTuple)
```

The code outside a program that running it can reach.

<a id="sas_lineage.parser.macro_text.lets_run"></a>

#### lets\_run

```python
def lets_run(
    code: str,
    value_of: Lookup,
    shared: Shared = Shared(),
    start: _Reached = _Reached(),
    keep: Callable[[_Reached], None] | None = None
) -> Iterator[tuple[str, str | None]]
```

Yields the %lets that running code reaches, in run order.

A %let in a macro runs where the macro is called, and one in an included
file runs where the file is included; none runs under a false %if. The
value is None when it cannot be told what the name holds. The name * stands
for every name, and ? stands for a macro whose code is not supplied, which
may set any name. A macro or block that code leaves open is one the reader
is inside. Only the code after start is read.

**Arguments**:

- `code` - The SAS code to read.
- `value_of` - Gives the value of a macro variable, or None when it is not
  known.
- `shared` - Included files, macros and names supplied from elsewhere.
- `start` - The point to resume reading from, with the state left open
  there.
- `keep` - Called with the state at each statement end, to record a point to
  resume from.


**Yields**:

  Each (NAME, value as written), with the value None when it is not
  known.

<a id="sas_lineage.parser.macro_text.macro_end"></a>

#### macro\_end

```python
def macro_end(text: str, start: int) -> tuple[int, int] | None
```

Finds where the %mend closing a macro begins and ends.

**Arguments**:

- `text` - The code holding the macro.
- `start` - The position just after the macro's %macro statement.


**Returns**:

  The start and end offsets of the %mend statement, or None when the
  macro is not closed.

<a id="sas_lineage.parser.macro_text.substitute"></a>

#### substitute

```python
def substitute(text: str, value_of: Lookup) -> str
```

Replaces each known macro reference in text with its value.

Unknown references stay as written. Each && pair halves to one &, and what
is left is read again, up to five passes.

**Arguments**:

- `text` - The text holding macro references.
- `value_of` - Gives the value of a macro variable, or None when it is not
  known.


**Returns**:

  The text with each known reference replaced by its value.

<a id="sas_lineage.parser.macro_text.read_text"></a>

#### read\_text

```python
def read_text(text: str, value_of: Lookup,
              supplied: Callable[[str], bool]) -> tuple[str, list[str]]
```

Gives text as SAS reads it, and the parts not known.

A function that gives its argument back leaves the argument; one that
computes a value leaves nothing; so does a name holding a reference to an
unknown value. None of the text so removed can be taken for a column.

**Arguments**:

- `text` - The text to read.
- `value_of` - Gives the value of a macro variable, or None when it is not
  known.
- `supplied` - Tells whether a function name is one that SAS supplies.


**Returns**:

  The text as SAS reads it, and the unknown parts found in it.

<a id="sas_lineage.parser.macro_text.doubted"></a>

#### doubted

```python
def doubted(text: str, doubts: Mapping[str, str]) -> list[str]
```

Lists the uncertain macro values that text reads.

**Arguments**:

- `text` - The code whose macro references are read.
- `doubts` - Maps each variable name in doubt to the macro that may change
  it.


**Returns**:

  One message for each uncertain variable that the text reads.

<a id="sas_lineage.parser.macro_text.used_values"></a>

#### used\_values

```python
def used_values(statement: str, value_of: Lookup,
                shown: Callable[[str, str], str]) -> list[dict]
```

Lists the known macro values a Statement resolves.

Each variable is listed once, under the name first written. A long value is
cut short.

**Arguments**:

- `statement` - The Statement text to read the references in.
- `value_of` - Gives the value of a macro variable, or None when it is not
  known.
- `shown` - Gives the value to show for a name, with anything that must stay
  hidden blanked.


**Returns**:

  A dict holding the name first written and its value, cut when long, for
  each variable resolved.

<a id="sas_lineage.parser.macro_text.replay"></a>

#### replay

```python
def replay(code: str,
           value_of: Lookup,
           logged: Mapping[str, str],
           names: Collection[str] = (),
           shared: Shared = Shared(),
           doubts: dict[str, str] | None = None) -> dict[str, str | None]
```

Gives the value each name code sets is left with.

A name the parser cannot work out takes the value the log gives, or is
unknown. Names are those the program %lets anywhere. A name whose value a
macro not supplied may have changed is marked in doubts.

**Arguments**:

- `code` - The SAS code to replay.
- `value_of` - Gives the value of a macro variable, or None when it is not
  known.
- `logged` - The values the log gives for each name.
- `names` - Names the program %lets anywhere.
- `shared` - Included files, macros and names supplied from elsewhere.
- `doubts` - Filled with each name whose value a macro not supplied may have
  changed, mapped to that macro. None starts empty.


**Returns**:

  Maps each name the code sets, or may set, to its value, or None when
  unknown.

<a id="sas_lineage.parser.macro_text.Replay"></a>

## Replay

```python
class Replay()
```

`replay` of one program keeps what reading to a clean place leaves.

It is asked about one prefix at a time. Only what follows the clean place
is read. `read` counts the characters read.

<a id="sas_lineage.parser.macro_text.Replay.__init__"></a>

#### \_\_init\_\_

```python
def __init__() -> None
```

Starts an empty cache, with no code read yet.

The cache keeps the longest code read so far and the places in it, in
order, so that a later read can start partway in.

<a id="sas_lineage.parser.macro_text.Replay.__call__"></a>

#### \_\_call\_\_

```python
def __call__(
    code: str,
    value_of: Lookup,
    logged: Mapping[str, str],
    names: Collection[str] = (),
    shared: Shared = Shared()
) -> tuple[dict[str, str | None], dict[str, str]]
```

Replays code, giving the values it sets and their doubts.

An earlier kept point is reused when the inputs it relied on still
hold, so only code after that point is read again.

**Arguments**:

- `code` - The SAS code to replay.
- `value_of` - Looks up a macro variable's value outside the code.
- `logged` - Macro variable values from the run log.
- `names` - Names local to the macro the code belongs to.
- `shared` - Shared code and macros that the code may include or call.


**Returns**:

  A pair: the map of names to the values the code sets, None where
  unknown, and the map of names to their doubts.

<a id="sas_lineage.parser.unread"></a>

# unread

Code the DI reader takes nothing from, which must be said.

It covers a written table whose name is not known, and a `%macro` that never
closes.

<a id="sas_lineage.parser.unread.unclosed_macro_flags"></a>

#### unclosed\_macro\_flags

```python
def unclosed_macro_flags(code: str, job_id: str) -> Iterator[Flag]
```

Flags a %macro left open by the end of the code.

The code must already have its comments removed, so a %macro or %mend
inside a comment is not counted.

**Arguments**:

- `code` - SAS code of the job, without its comments.
- `job_id` - Identifier of the job the flag is attached to.


**Yields**:

  A flag naming the first %macro that is still open at the end of the
  code.

<a id="sas_lineage.parser.unread.unknown_target_flags"></a>

#### unknown\_target\_flags

```python
def unknown_target_flags(block: str, resolver: LogResolver,
                         step: StepRef) -> Iterator[Flag]
```

Flags written tables whose names use unresolved macros.

Call after `resolver.enter` for the block.

**Arguments**:

- `block` - Text of the block whose written tables are checked.
- `resolver` - Log resolver that holds the macro values in effect for the
  block.
- `step` - Step reference that the flags are attached to.


**Yields**:

  A flag for each written table whose name uses a macro variable with no
  known value.

<a id="sas_lineage.parser.metadata_steps"></a>

# metadata\_steps

Steps, tables and column maps from a metadata run's response XML.

Pure parsing: no ids are minted here. A table's libref is not in the
response, so it is looked up in the existing output by direction.

<a id="sas_lineage.parser.metadata_steps.MetaTable"></a>

## MetaTable

```python
@dataclass(frozen=True)
class MetaTable()
```

A table or file that the metadata names in a step.

It has the metadata id and name, whether it is a WORK table or a flat
file, and the file name of a flat file.

<a id="sas_lineage.parser.metadata_steps.MetaColumn"></a>

## MetaColumn

```python
@dataclass(frozen=True)
class MetaColumn()
```

A column that the metadata names, with the table it sits in.

The table is None where the metadata gives none.

<a id="sas_lineage.parser.metadata_steps.MetaMap"></a>

## MetaMap

```python
@dataclass
class MetaMap()
```

One column map of a step.

It holds the source columns, the target column, and the expression that
joins them.

<a id="sas_lineage.parser.metadata_steps.MetaStep"></a>

## MetaStep

```python
@dataclass
class MetaStep()
```

A transform step of a job, as the response gives it.

It holds the step's tables, its column maps and its stored code. The
transform type says whether the step is user-written code.

<a id="sas_lineage.parser.metadata_steps.MetaStep.is_custom"></a>

#### is\_custom

```python
@property
def is_custom() -> bool
```

Whether the step is user-written code.

The transform type of a user-written step is User Written.

<a id="sas_lineage.parser.metadata_steps.MetaFacts"></a>

## MetaFacts

```python
class MetaFacts(NamedTuple)
```

What a tables response states of one column; None where nothing.

The ordinal is the column's place in its table. The data type is CHAR or
NUM, the format its SAS format, the length its length, and the label its
description.

<a id="sas_lineage.parser.metadata_steps.read_table_columns"></a>

#### read\_table\_columns

```python
def read_table_columns(
        run_dir: Path) -> dict[tuple[str, str], dict[str, MetaFacts]]
```

The facts of each column, by its table and name.

All names upper-case. The ordinal is the 1-based `<Column>` document
order of a tables response in the run folder, the type CHAR or NUM. A
run without a tables response gives {}.

**Arguments**:

- `run_dir` - The promoted run folder.


**Returns**:

  The facts of each column, by (libref, table) and then column name.

<a id="sas_lineage.parser.metadata_steps.read_table_descriptions"></a>

#### read\_table\_descriptions

```python
def read_table_descriptions(run_dir: Path) -> dict[tuple[str, str], str]
```

The description the run gives each table, by its libref and name.

Names are upper case. A table with no description is left out.

**Arguments**:

- `run_dir` - The promoted run folder.


**Returns**:

  The description of each table, by (libref, table).

<a id="sas_lineage.parser.metadata_steps.read_steps"></a>

#### read\_steps

```python
def read_steps(run_dir: Path) -> dict[str, list[MetaStep]]
```

The steps of each job, by its metadata id.

Each job keeps its steps in the order the response lists them.

**Arguments**:

- `run_dir` - The promoted run folder.


**Returns**:

  The steps of each job, by the job's metadata id.

<a id="sas_lineage.parser.family_members"></a>

# family\_members

Names the columns a Column family stands for.

A later step or a log listing gives those names, and this module adds them.

<a id="sas_lineage.parser.family_members.join"></a>

#### join

```python
def join(assembly: Assembly, listed: set[tuple[str, str]],
         trails: dict[str, JobTrail]) -> None
```

Marks each column only a family can be the origin of as a member.

Such a column also gets copies of the family's hops.

**Arguments**:

- `assembly` - Holds the columns and hops, and takes the new ones.
- `listed` - (table id, name) for each column a log lists.
- `trails` - The trail of each job.

<a id="sas_lineage.parser.gap_notes"></a>

# gap\_notes

What the builder files about a job's code, for the Gaps.

`gap_finder` reads it once every job is done: the tables each step writes,
the macro calls no reader could follow, and what the log says of both.

<a id="sas_lineage.parser.gap_notes.note_writes"></a>

#### note\_writes

```python
def note_writes(block: Block, found: ExtractResult, resolver: LogResolver,
                step: StepRef, trail: JobTrail, locate: Locate | None,
                assembly: Assembly, code: str) -> None
```

File the writes that a DI block makes.

A table or column only the block names joins the known ones.

**Arguments**:

- `block` - The DI block.
- `found` - What the reader of the block found.
- `resolver` - Resolves the names in the block.
- `step` - The step the block belongs to.
- `trail` - The trail of the job, which takes the writes.
- `locate` - Gives the location of a span of the code, if it is known.
- `assembly` - Holds the known tables and columns, and takes the new ones.
- `code` - The code the block was cut from.

<a id="sas_lineage.parser.gap_notes.note_hidden"></a>

#### note\_hidden

```python
def note_hidden(block: Block, resolver: LogResolver, step: StepRef,
                trail: JobTrail, locate: Locate | None,
                assembly: Assembly) -> None
```

File the code inside a step that its reader does not see.

**Arguments**:

- `block` - The step's block.
- `resolver` - Resolves the names in the block.
- `step` - The step the block belongs to.
- `trail` - The trail of the job, which takes the hidden code.
- `locate` - Gives the location of a span of the code, if it is known.
- `assembly` - Takes the tables and columns only the hidden code names.

<a id="sas_lineage.parser.gap_notes.readable_dropped"></a>

#### readable\_dropped

```python
def readable_dropped(texts: list[str], folder: Path, library: Library,
                     trail: JobTrail) -> None
```

Drop the hidden code that hides nothing.

That is an `%include` of a file that is there, and a macro we have
whose code adds no name to the step's own.

**Arguments**:

- `texts` - The program, then the files it uses.
- `folder` - The folder the program is in.
- `library` - Where the files and macros are looked for.
- `trail` - The trail of the job; its hidden code is filtered in place.

<a id="sas_lineage.parser.gap_notes.missing_includes"></a>

#### missing\_includes

```python
def missing_includes(code: str, user_text: str, folder: Path, library: Library,
                     resolve: Callable[[str], tuple[str, bool]]) -> list[str]
```

List what to say of each `%include` whose file cannot be read.

What to say of each `%include` in DI's own code whose file cannot be
read. The user reader tells of those in `user_text`.

**Arguments**:

- `code` - The code of the DI step's program.
- `user_text` - The code the user reader reads, for the same lines.
- `folder` - The folder the program is in.
- `library` - Where the included files are looked for.
- `resolve` - Turns the written name into a path, and tells whether it
  resolves.


**Returns**:

  One sentence per unread include, each once, in order.

<a id="sas_lineage.parser.gap_notes.macro_call_steps"></a>

#### macro\_call\_steps

```python
def macro_call_steps(
        code: str, owner: Ownership, hopped: set[str], shared: Library,
        texts: list[str]) -> tuple[list[tuple[Block, int, str]], Ownership]
```

Cut the calls of given macros out of DI's own steps.

The calls become steps for the user reader, with the text it needs:
such a macro is code a person wrote. One whose definition in the job
already gave hops (its block is in `hopped`) is left as it is.

**Arguments**:

- `code` - The code of the DI step's program.
- `owner` - Tells which parts of the code are already owned.
- `hopped` - The names of the macro blocks that already gave hops.
- `shared` - Where the shared macros are looked for.
- `texts` - The program, then the files it uses.


**Returns**:

  The new macro steps, each with its block, position and name, and
  the ownership with the spans of those calls and their definitions.

<a id="sas_lineage.parser.gap_notes.find_unread_calls"></a>

#### find\_unread\_calls

```python
def find_unread_calls(code: str, path: str, library: Library,
                      resolver: LogResolver, is_libref: Callable[[str], bool],
                      trail: JobTrail) -> list[tuple[str, str]]
```

File the calls no reader followed, and the code run from a string.

**Arguments**:

- `code` - The code of the program.
- `path` - The path of the program, for locations.
- `library` - Where the shared macros are looked for.
- `resolver` - Resolves the names and mints the table ids.
- `is_libref` - Tells whether a name is a libref.
- `trail` - The trail of the job, which takes the calls and the named
  tables.


**Returns**:

  What cannot be seen: each as a pair of what to flag it with and its
  text.

<a id="sas_lineage.parser.gap_notes.add_log_writes"></a>

#### add\_log\_writes

```python
def add_log_writes(ran: JobTrail, trail: JobTrail, lines: dict[int, str],
                   texts: list[str]) -> None
```

File the steps only the log shows, and the calls it explains.

The log also repeats the steps of macros whose code was read: those are
left out, or one break would count twice.

**Arguments**:

- `ran` - The trail that the log reading left.
- `trail` - The trail of the job, which takes the log's writes.
- `lines` - Names the macro behind each log line.
- `texts` - All the code that was read.

<a id="sas_lineage.parser.gap_notes.stub_write"></a>

#### stub\_write

```python
def stub_write(read: StubRead, job_id: str, resolver: LogResolver,
               locate: Locate | None) -> StepWrite
```

Make the write of a step that could not be translated.

**Arguments**:

- `read` - The stub with the block its statements sit in.
- `job_id` - The id of the job that holds the step.
- `resolver` - Resolves the names and mints the table ids.
- `locate` - Gives the location of a span of the code, if it is known.


**Returns**:

  The write, marked as a stub with the reason it was not read.

<a id="sas_lineage.parser.endsas"></a>

# endsas

Where ENDSAS stops a program.

<a id="sas_lineage.parser.endsas.Stop"></a>

## Stop

```python
class Stop(NamedTuple)
```

Where a program stops under ENDSAS, and where that is in doubt.

**Attributes**:

- `code` - What SAS runs: blank after an ENDSAS that is certain.
- `doubted_after` - The line from which it is not known whether SAS goes
  on, or None when it is certain.

<a id="sas_lineage.parser.endsas.apply"></a>

#### apply

```python
def apply(code: str, library: Library) -> Stop
```

Cut a program at the ENDSAS that stops it, if one is certain.

Macros and includes may bring an ENDSAS in, so the drawn texts are
checked too. The result says where the program is still in doubt.

**Arguments**:

- `code` - The program's code.
- `library` - The shared macros and folder the program is read from.


**Returns**:

  The code SAS runs, and the line from which it is in doubt.

<a id="sas_lineage.parser.endsas.doubt"></a>

#### doubt

```python
def doubt(writes: list[StepWrite], path: str, code: str, after: int) -> None
```

A Gap on all that may be written once line `after` has run.

A step written in a macro or another file runs where it is called.

**Arguments**:

- `writes` - The tables the steps write. Their columns get the Gap.
- `path` - The file the program is read from.
- `code` - The program's code.
- `after` - The line from which SAS may have stopped.

<a id="sas_lineage.parser.procedure_step"></a>

# procedure\_step

A parsed procedure step and the table it reports.

It also says how the options that name that table are read. Both readers
of procedure output use it.

<a id="sas_lineage.parser.procedure_step.Name"></a>

#### Name

(LIBRARY, NAME)

<a id="sas_lineage.parser.procedure_step.Shape"></a>

#### Shape

Every column of a table, None where they are not all known.

<a id="sas_lineage.parser.procedure_step.Report"></a>

## Report

```python
@dataclass
class Report()
```

One output table, with what each of its columns is computed from.

Each column of `columns` maps to the `(input column, what is done to it)`
it is computed from, none of them where the step makes it up. `more` says
which columns may be there besides.
`beside` holds the other inputs a step reads the same columns from.
`stops` says why SAS stops the step, which then makes no table.

**Arguments**:

- `source` - The table the columns are read from.
- `columns` - Each column of the output, with what it is computed from.
- `more` - Why the columns may not be all, empty where they are.
- `beside` - The other inputs, each with its own reading of the columns.
- `stops` - Why SAS stops the step, empty where it does not.

<a id="sas_lineage.parser.procedure_step.stops_at_by"></a>

#### stops\_at\_by

```python
def stops_at_by(proc: str, lacking: str) -> str
```

Why SAS makes no table where a data set lacks some BY variables.

**Arguments**:

- `proc` - The procedure, in capitals.
- `lacking` - What names the data set that lacks them.


**Returns**:

  The reason, as a Gap says it.

<a id="sas_lineage.parser.procedure_step.ProcStep"></a>

## ProcStep

```python
class ProcStep(NamedTuple)
```

A procedure step, parsed as far as every reader needs.

**Arguments**:

- `proc` - The procedure, in capitals.
- `statements` - The statements of the step, the PROC statement first.
- `source` - The table `data=` names.
- `given` - The data set options of `data=`.
- `ods` - ODS table to the text of the table it goes to.
- `qualified` - ODS table to the options in its brackets.
- `before` - The program up to the step, where that is at hand.
- `shape` - Every column of a table.

<a id="sas_lineage.parser.procedure_step.first_word"></a>

#### first\_word

```python
def first_word(statement: str) -> str
```

The word a statement starts with.

**Arguments**:

- `statement` - A statement that is not empty.


**Returns**:

  The word, in lower case.

<a id="sas_lineage.parser.procedure_step.table_name"></a>

#### table\_name

```python
def table_name(ref: str) -> Name
```

The library and name of a table reference.

**Arguments**:

- `ref` - `name` or `lib.name`.


**Returns**:

  Both in capitals, with the library SAS takes where none is written.

<a id="sas_lineage.parser.procedure_step.option_at"></a>

#### option\_at

```python
def option_at(text: str, option: str) -> re.Match[str] | None
```

Where ``text`` gives the option, not inside brackets or quotes.

**Arguments**:

- `text` - The text of a statement, or of a part of one.
- `option` - A pattern of the name of the option.


**Returns**:

  The match of the name and its `=`, or None.

<a id="sas_lineage.parser.procedure_step.option_names"></a>

#### option\_names

```python
def option_names(text: str) -> list[str]
```

The options and keywords of ``text``, in lower case.

Of `name=value` only the name is kept, and nothing that is in brackets or
quotes.

**Arguments**:

- `text` - The options part of a statement.


**Returns**:

  The names, in the order written.

<a id="sas_lineage.parser.procedure_step.head_options"></a>

#### head\_options

```python
def head_options(step: ProcStep) -> list[str]
```

The options of the PROC statement.

**Arguments**:

- `step` - The procedure step.


**Returns**:

  Their names, in lower case.

<a id="sas_lineage.parser.procedure_step.output_table"></a>

#### output\_table

```python
def output_table(text: str) -> tuple[Name, Options, str] | None
```

``lib.name(options)`` at the start of ``text``.

**Arguments**:

- `text` - What follows the `=` of an option that names a table.


**Returns**:

  The table, its options, and what follows; None where no table or no
  readable options are there.

<a id="sas_lineage.parser.procedure_step.report_of"></a>

#### report\_of

```python
def report_of(step: ProcStep,
              columns: dict[str, list[tuple[str, str]]],
              options: Options,
              known: frozenset[str],
              request: str = "",
              more: str = "") -> Report | None
```

The report that the options of the input and the output give.

An option of the PROC statement or of ``request`` that is not in
``known`` may change the columns, so the Gap names it.

**Arguments**:

- `step` - The procedure step.
- `columns` - Each column of the output, with what it is computed from.
- `options` - The data set options of the output table.
- `known` - The options whose effect on the columns is accounted for.
- `request` - The options of the statement that asks for the table.
- `more` - Why the columns may not be all, as far as it is known.


**Returns**:

  The report; None where the options leave a column it reads out of the
  input.

<a id="sas_lineage.parser.procedure_step.typed_input"></a>

#### typed\_input

```python
def typed_input(step: ProcStep) -> Typed | None
```

The input of the step, where its values are typed and no row is lost.

The program types in the values of the input only where the step leaves
no row out.

**Arguments**:

- `step` - The procedure step.


**Returns**:

  The typed table, or None.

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

Raised for a partial run, a missing file, or files that disagree.

<a id="sas_lineage.parser.metadata_run.MetaJob"></a>

## MetaJob

```python
@dataclass
class MetaJob()
```

One job of a promoted run, as the run names it.

The id is the job id of the deployed file stem, the meta_id is the id
the metadata gives the job, and folder_path is its Tree path there.

<a id="sas_lineage.parser.metadata_run.JobTables"></a>

## JobTables

```python
@dataclass
class JobTables()
```

The (libref, name) tables one source says a job reads and writes.

The librefs are kept by table name, upper-cased, so that a table can be
given the libref it was read or written under.

<a id="sas_lineage.parser.metadata_run.JobTables.add"></a>

#### add

```python
def add(direction: str, libref: str, name: str) -> bool
```

Union one row into the job's inputs or outputs.

**Arguments**:

- `direction` - Either `input` or `output`.
- `libref` - The libref of the table.
- `name` - The name of the table.


**Returns**:

  True when the row was added; False when the direction is unknown.

<a id="sas_lineage.parser.metadata_run.ExistingJob"></a>

## ExistingJob

```python
@dataclass
class ExistingJob(JobTables)
```

What the copy of the existing output says about one job.

Its flow names and triggers come on top of the tables it reads and
writes.

<a id="sas_lineage.parser.metadata_run.MetadataRun"></a>

## MetadataRun

```python
@dataclass
class MetadataRun()
```

What a promoted run folder holds once it is read.

It holds the run id, the jobs, the flows, the existing output, the
libraries, and the Flags raised while the folder was read.

<a id="sas_lineage.parser.metadata_run.join_flow"></a>

#### join\_flow

```python
def join_flow(job_flows: list[str], all_flows: list[str],
              flow_name: str) -> None
```

Put a job in a flow.

Each list keeps first-seen order, with no repeats.

**Arguments**:

- `job_flows` - The flow names of the job; added to.
- `all_flows` - The flow names of the run; added to.
- `flow_name` - The flow the job is in.

<a id="sas_lineage.parser.metadata_run.two_flow_flags"></a>

#### two\_flow\_flags

```python
def two_flow_flags(flows_by_job: dict[str, list[str]]) -> list[Flag]
```

Flag each job that sits in more than one flow.

**Arguments**:

- `flows_by_job` - The flow names of each job, by job id.


**Returns**:

  One JOB_IN_TWO_FLOWS Flag for each such job.

<a id="sas_lineage.parser.metadata_run.load_run"></a>

#### load\_run

```python
def load_run(run_dir: Path) -> MetadataRun
```

Read a promoted run folder into a MetadataRun.

A folder whose name ends in `.partial` did not finish, and is refused.

**Arguments**:

- `run_dir` - The promoted run folder.


**Returns**:

  The run, with its jobs, flows, existing output and Flags.


**Raises**:

- `MetadataRunError` - For a partial run, a missing file, no response
  XML, or files that disagree on the run id.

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

<a id="sas_lineage.parser.table_identity.Library.path_resolved"></a>

#### path\_resolved

```python
@property
def path_resolved() -> str
```

The table's path, normalised unless it is remote.

**Returns**:

  The normalised local path, or the raw path for a remote table.

<a id="sas_lineage.parser.table_identity.Library.physical_libref"></a>

#### physical\_libref

```python
@property
def physical_libref() -> str
```

The libref as the physical server reaches it.

**Returns**:

  SERVER.REMOTE_LIBREF in upper case for a remote libref, else the
  libref.

<a id="sas_lineage.parser.table_identity.LibrefConflict"></a>

## LibrefConflict

```python
@dataclass(frozen=True)
class LibrefConflict()
```

A libref that two jobs bind to different libraries.

Holds the libref, the job that first assigned it, and the job that clashed
with it.

<a id="sas_lineage.parser.table_identity.MetaIdLedger"></a>

## MetaIdLedger

```python
class MetaIdLedger()
```

Metadata object ids are attributes; a name and an id pair once.

One table with two object ids, or one object id on two tables, is a
`meta_id_conflict` Flag on the table seen second. The first id wins.

<a id="sas_lineage.parser.table_identity.MetaIdLedger.__init__"></a>

#### \_\_init\_\_

```python
def __init__() -> None
```

Starts with empty id maps and no flags.

Nothing is recorded until metadata object IDs are noted.

<a id="sas_lineage.parser.table_identity.MetaIdLedger.note"></a>

#### note

```python
def note(tid: str, meta_id: str | None) -> None
```

Records a table's metadata object ID and flags clashes.

A missing ID is ignored. A flag is raised when a table has two IDs, or
when an ID names two tables.

**Arguments**:

- `tid` - Id of the table the metadata object belongs to.
- `meta_id` - Metadata object ID read for the table. Empty or None is
  skipped.

<a id="sas_lineage.parser.table_identity.find_libref_aliases"></a>

#### find\_libref\_aliases

```python
def find_libref_aliases(
        tables: Iterable[Table]) -> tuple[list[LibrefAlias], list[Flag]]
```

Finds datasets reached under two librefs on one path.

Groups local BASE tables by name and resolved path. Each pair in a group is
an alias, and each table in a pair gets a flag saying it is not merged.

**Arguments**:

- `tables` - The tables to compare. Remote and non-BASE tables are skipped.


**Returns**:

  The alias pairs, and the flags for the tables in them.

<a id="sas_lineage.parser.table_identity.LibrefScope"></a>

## LibrefScope

```python
@dataclass
class LibrefScope()
```

Every libref definition the run knows, by source.

<a id="sas_lineage.parser.table_identity.LibrefScope.real"></a>

#### real

```python
def real(libref: str, job_id: str) -> str
```

Returns WORK for a libref the job maps to WORK.

**Arguments**:

- `libref` - Libref as written in the code.
- `job_id` - Job whose WORK librefs decide the result.


**Returns**:

  WORK if the job maps the libref to WORK, otherwise the libref
  unchanged.

<a id="sas_lineage.parser.table_identity.LibrefScope.add_job_library"></a>

#### add\_job\_library

```python
def add_job_library(job_id: str, lib: Library) -> None
```

Records a job's LIBNAME and notes any estate-wide clash.

A clash is the same libref bound to a different library by another job.
Each clash is kept once.

**Arguments**:

- `job_id` - Job whose LIBNAME this is.
- `lib` - The library the job's LIBNAME defines.

<a id="sas_lineage.parser.table_identity.LibrefScope.job_libraries"></a>

#### job\_libraries

```python
def job_libraries(job_id: str) -> dict[str, Library]
```

Libraries one job's LIBNAMEs define, keyed by libref.

**Arguments**:

- `job_id` - Job to look up.


**Returns**:

  Map from libref to library. Empty for an unknown job.

<a id="sas_lineage.parser.table_identity.LibrefScope.add_metadata_library"></a>

#### add\_metadata\_library

```python
def add_metadata_library(lib: Library) -> None
```

Records a metadata library, keeping the first per libref.

**Arguments**:

- `lib` - The library read from metadata.

<a id="sas_lineage.parser.table_identity.LibrefScope.lookup"></a>

#### lookup

```python
def lookup(libref: str, job_id: str) -> Library | None
```

Finds the library a libref means for one job.

The job's own LIBNAME wins, then the estate's first definition, then
metadata.

**Arguments**:

- `libref` - Libref in any case.
- `job_id` - Job the lookup is for.


**Returns**:

  The library, or None if none is known.

<a id="sas_lineage.parser.table_identity.LibrefScope.mint_for"></a>

#### mint\_for

```python
def mint_for(job_id: str) -> TableMint
```

Creates a table minter bound to one job.

**Arguments**:

- `job_id` - Job the minted tables belong to.


**Returns**:

  A TableMint for this scope and job.

<a id="sas_lineage.parser.table_identity.TableMint"></a>

## TableMint

```python
class TableMint()
```

Mints Tables for one job, resolving librefs through the scope.

<a id="sas_lineage.parser.table_identity.TableMint.__init__"></a>

#### \_\_init\_\_

```python
def __init__(scope: LibrefScope | None = None, job_id: str = "") -> None
```

Binds the minter to a library scope and a job.

The scope may be None, in which case no library is known.

**Arguments**:

- `scope` - Library scope to resolve against, or None.
- `job_id` - Job the tables belong to. Empty if none.

<a id="sas_lineage.parser.table_identity.TableMint.file"></a>

#### file

```python
def file(path: str) -> Table
```

Table for a flat file read by INFILE.

A password in the address is blanked first, so the id is not made from
it.

**Arguments**:

- `path` - Address of the file as read.


**Returns**:

  A table with libref FILE, named by the resolved path.

<a id="sas_lineage.parser.table_identity.TableMint.database_of"></a>

#### database\_of

```python
def database_of(libref: str) -> tuple | None
```

The database this job's own LIBNAME gives a libref.

**Arguments**:

- `libref` - Libref to look up, in any case.


**Returns**:

  The database of that LIBNAME, or None if the job does not assign
  it.

<a id="sas_lineage.parser.table_identity.TableMint.database_librefs"></a>

#### database\_librefs

```python
def database_librefs(database: tuple) -> list[str]
```

This job's librefs that point at one database schema.

**Arguments**:

- `database` - Database identity to match.


**Returns**:

  List of this job's librefs whose database equals the given one.

<a id="sas_lineage.parser.table_identity.TableMint.assigns"></a>

#### assigns

```python
def assigns(libref: str) -> bool
```

Whether this job's own LIBNAME defines a libref.

**Arguments**:

- `libref` - Libref to check, in any case.


**Returns**:

  True if the job's own LIBNAME defines it, otherwise False.

<a id="sas_lineage.parser.table_identity.TableMint.id_of"></a>

#### id\_of

```python
def id_of(libref: str, name: str) -> str
```

The id `table` would mint, recording nothing.

**Arguments**:

- `libref` - Libref as written in the code.
- `name` - Table name.


**Returns**:

  The table id the minter would make, without recording it.

<a id="sas_lineage.parser.table_identity.TableMint.table"></a>

#### table

```python
def table(libref: str, name: str, meta_id: str | None = None) -> Table
```

Makes a table with its metadata object ID recorded.

**Arguments**:

- `libref` - Libref the table is read or written through, as written in
  the code.
- `name` - Name of the table within the libref.
- `meta_id` - Metadata object ID of the table, if the metadata gives
  one.


**Returns**:

  The table, with its metadata object ID noted in the scope when one
  is set.

<a id="sas_lineage.parser.table_identity.TableMint.real"></a>

#### real

```python
def real(libref: str) -> str
```

Resolves a libref to its physical libref.

**Arguments**:

- `libref` - Libref as written in the job's code.


**Returns**:

  The physical libref the name resolves to, or the input libref when
  there is no scope.

<a id="sas_lineage.parser.table_identity.table_named"></a>

#### table\_named

```python
def table_named(ref: str, mint: TableMint) -> str | None
```

The id of a table as a statement writes it.

**Arguments**:

- `ref` - The name as written, with or without a libref.
- `mint` - The job's table mint.


**Returns**:

  The id; None where a macro variable is left in the name.

<a id="sas_lineage.parser.user_library"></a>

# user\_library

With a USER library set, a one-level name is in it and not in WORK.

The name is written out in the job's code, from the setting statement on,
so that every reader sees one `lib.table`. Lines do not move.

<a id="sas_lineage.parser.user_library.qualify"></a>

#### qualify

```python
def qualify(code: str) -> tuple[str, bool]
```

Qualifies one-level table names with their library.

**Arguments**:

- `code` - The SAS code to qualify.


**Returns**:

  The code with its one-level table names written out, and whether some
  name after a USER setting could not be read.

<a id="sas_lineage.parser.user_library.qualifications"></a>

#### qualifications

```python
def qualifications(code: str) -> tuple[Edits, bool]
```

Lists the library prefixes qualify writes into code.

**Arguments**:

- `code` - The SAS code to inspect.


**Returns**:

  The insertions to make in code, and whether some name after a USER
  setting could not be read.

<a id="sas_lineage.parser.exports"></a>

# exports

The tables a step writes out to a file.

<a id="sas_lineage.parser.exports.exported_tables"></a>

#### exported\_tables

```python
def exported_tables(
        code: str,
        resolve: Callable[[str], tuple[str, bool]]) -> set[tuple[str, str]]
```

The tables a program writes out to a file.

PROC EXPORT, or `file` with `put` in a DATA step, writes out a table.
ODS writes reports, which are no exports.

**Arguments**:

- `code` - The program's code.
- `resolve` - Replaces the macro references in a block's text. Returns
  the resolved text and whether it is fully resolved.


**Returns**:

  The (library, name) of each table written out. A table with no
  library is in WORK.

<a id="sas_lineage.parser.gap_finder"></a>

# gap\_finder

Where a trail breaks: every Gap of a run.

A Gap is a hop missing from the trail. It comes from a macro that is not
supplied and names a table, from a step that writes a column and gives it no
hop, from a hop with no Statement, and from a job whose code is not there.
A column nothing read goes into is not a Gap: it is marked as made in the
job, and the trail ends at it.

<a id="sas_lineage.parser.gap_finder.MacroCall"></a>

## MacroCall

```python
@dataclass
class MacroCall()
```

A macro call whose code was not read, so its tables are not known.

The call is not supplied, or it is supplied but its code was not worked
out (`why`). `reads` are tables it only reads.

<a id="sas_lineage.parser.gap_finder.MacroCall.run_as_text"></a>

#### run\_as\_text

`call execute` or `dosubl`, when the code was run from a string.

<a id="sas_lineage.parser.gap_finder.MacroCall.not_run"></a>

#### not\_run

Why a `%do` loop that writes the table was not run.

<a id="sas_lineage.parser.gap_finder._Calls"></a>

## \_Calls

```python
class _Calls(macros.Expander)
```

Collect the macro calls left standing once the code is worked out.

Each call is kept with the values its arguments have at that place.

<a id="sas_lineage.parser.gap_finder._Calls.__init__"></a>

#### \_\_init\_\_

```python
def __init__(source: str, library: Library,
             resolve: Callable[[str], tuple[str, bool]]) -> None
```

Set up the expansion of the code of one job.

**Arguments**:

- `source` - The code to expand.
- `library` - The macro folders of the run.
- `resolve` - Replaces the macro references left in a value that the
  run has resolved.

<a id="sas_lineage.parser.gap_finder._Calls.bind"></a>

#### bind

```python
def bind(name: str,
         macro: macros.Macro,
         args: list[str],
         line: int,
         carried: dict[str, str | None] | None = None) -> object
```

Bind the arguments of a call, and note the macros it cannot bind.

When the binding is refused, the macro is kept in `unbound`, so the
tables it writes can still be found.

**Arguments**:

- `name` - The name of the macro called.
- `macro` - The definition of the macro.
- `args` - The arguments of the call, as written.
- `line` - The line of the call.
- `carried` - The values carried into the call, if any.


**Returns**:

  What the base class binds the call to.


**Raises**:

- `macros.Unsupported` - The call cannot be bound, and so the
  expansion stops here.

<a id="sas_lineage.parser.gap_finder._Calls.call"></a>

#### call

```python
def call(name: str, text: str, i: int, after: int, line0: int) -> int
```

Expand a macro call, keeping the line it sits on as its site.

**Arguments**:

- `name` - The name of the macro called.
- `text` - The code the call is in.
- `i` - The offset of the call in `text`.
- `after` - The offset just after the call's name.
- `line0` - The line the code starts on.


**Returns**:

  The offset in `text` where expansion goes on after the call.

<a id="sas_lineage.parser.gap_finder._Calls.raw"></a>

#### raw

```python
def raw(text: str,
        start: int,
        end: int,
        line0: int,
        why: str,
        branch: str = "") -> int
```

Keep a construct as written, noting its calls and any loop in it.

A `%do` loop or a `%goto` is kept in `loops`, with its line, so the
Gap for it can be shown.

**Arguments**:

- `text` - The code the construct is in.
- `start` - The offset where the construct starts.
- `end` - The offset where the construct ends.
- `line0` - The line the code starts on.
- `why` - Why the construct is not worked out.
- `branch` - The `%if` the construct is in, if it is a branch.


**Returns**:

  The offset where expansion goes on, which is `end`.

<a id="sas_lineage.parser.gap_finder._Calls.collect"></a>

#### collect

```python
def collect(text: str, start: int, end: int, line0: int, why: str) -> None
```

Record each macro call in a span of code that is kept as written.

Calls that are built in are not recorded. A call whose macro is
unbound takes the tables that its definition writes.

**Arguments**:

- `text` - The code the span is in.
- `start` - The offset where the span starts.
- `end` - The offset where the span ends.
- `line0` - The line the code starts on.
- `why` - Why the span is not worked out.

<a id="sas_lineage.parser.gap_finder._Calls.supplied"></a>

#### supplied

```python
def supplied(name: str) -> bool
```

Check whether the macro is defined in the run or its libraries.

**Arguments**:

- `name` - The name of the macro.


**Returns**:

  True when the macro has a definition the run can read.

<a id="sas_lineage.parser.gap_finder._Calls.filled"></a>

#### filled

```python
def filled(value: str) -> str
```

Replace the macro variables in a value with the ones that are known.

**Arguments**:

- `value` - The value, which may hold macro references.


**Returns**:

  The value with the known references replaced, as far as they
  can be resolved.

<a id="sas_lineage.parser.gap_finder.run_text"></a>

#### run\_text

```python
def run_text(
    code: str, library: Library, resolve: Callable[[str], tuple[str, bool]],
    table_of: Callable[..., str], place: Callable[[int], StatementLocation],
    is_libref: Callable[[str], bool]
) -> tuple[list[MacroCall], list[tuple[str, str]]]
```

Find the tables that code a job runs from a string writes and reads.

A constant string is read for the tables it names, as a macro call's text
is. Any other string cannot be seen, so it is returned as unseen.

**Arguments**:

- `code` - The code of the job that holds the run call.
- `library` - The macro folders of the run.
- `resolve` - Replaces the macro references left in a value.
- `table_of` - Gives the table for a libref and name, as
  (libref, name, is_work) does.
- `place` - Gives the location for a line of the code.
- `is_libref` - Tells whether a name is a libref of the run.


**Returns**:

  The calls the run makes, and the (what, text) of each run that
  cannot be seen.

<a id="sas_lineage.parser.gap_finder.unread_calls"></a>

#### unread\_calls

```python
def unread_calls(
    code: str, library: Library, resolve: Callable[[str], tuple[str, bool]],
    table_of: Callable[..., str], place: Callable[[int], StatementLocation],
    is_libref: Callable[[str], bool]
) -> tuple[list[MacroCall], list[tuple[str, str]]]
```

Find the macro calls of a code whose macro was not read.

Each call is kept with the tables its arguments name. A loop that was not
run also writes its tables (see `_loop_writes`), so those are included.

**Arguments**:

- `code` - The code to search.
- `library` - The macro folders of the run.
- `resolve` - Replaces the macro references left in a value.
- `table_of` - Gives the id of the table a name may mean, told whether the
  parameter is one that holds a table.
- `place` - Gives the location for a line of the code.
- `is_libref` - Tells whether a name is a libref of the run.


**Returns**:

  The calls found, and the (what, text) of each statement that cannot
  be seen.

<a id="sas_lineage.parser.gap_finder.placed_names"></a>

#### placed\_names

```python
def placed_names(target: str, inputs: list[tuple[str, list[str] | None]],
                 read: set[str]) -> set[tuple[str, str, str]]
```

Place each name a step reads on the input that holds it.

A name goes to the one known input that lists it, or else to the only
input whose columns are not known. With two unknown inputs, a name that
no known input lists stays unplaced.

**Arguments**:

- `target` - The table the step writes.
- `inputs` - Each input table with its columns, or None when not known.
- `read` - The names the step reads.


**Returns**:

  The (target, input, name) of each placed name.

<a id="sas_lineage.parser.gap_finder.JobTrail"></a>

## JobTrail

```python
@dataclass
class JobTrail()
```

Hold what one job's run left for the Gaps.

Each field records one kind of fact that a Gap is made from.

<a id="sas_lineage.parser.gap_finder.JobTrail.unread"></a>

#### unread

Writes made after an `%include` that was not read, for the Gaps:
one a table for each such statement, `more` saying why.

<a id="sas_lineage.parser.gap_finder.JobTrail.named"></a>

#### named

Tables the arguments of `calls` name, real as far as is known.

<a id="sas_lineage.parser.gap_finder.JobTrail.ran"></a>

#### ran

`macros.Expansion.ran` as the user reader read the job.

<a id="sas_lineage.parser.gap_finder.JobTrail.partly"></a>

#### partly

Lines of the steps the user reader could not put into SQL.

<a id="sas_lineage.parser.gap_finder.JobTrail.copied"></a>

#### copied

(library, tables left out) of each copy of tables not listed.

<a id="sas_lineage.parser.gap_finder.JobTrail.hashed"></a>

#### hashed

(library, table) read after a hash object wrote a table whose name
is made at run time, which may be this one.

<a id="sas_lineage.parser.gap_finder.JobTrail.supplied"></a>

#### supplied

Macros of `hidden` we have and could not work out.

<a id="sas_lineage.parser.gap_finder.JobTrail.made"></a>

#### made

Table -> columns a step's own text makes from nothing.

<a id="sas_lineage.parser.gap_finder.JobTrail.dropped"></a>

#### dropped

Columns the job writes and then takes away from the table again.

<a id="sas_lineage.parser.gap_finder.JobTrail.placed"></a>

#### placed

(table written, input, name) where a later reading of the step
found the one input that holds the name, or takes every input to.

<a id="sas_lineage.parser.gap_finder.JobTrail.log_fits"></a>

#### log\_fits

Whether the log may be taken to be of this program.

<a id="sas_lineage.parser.gap_finder.JobTrail.unnamed"></a>

#### unnamed

(step, table written) -> tables the Statement from the log reads
and the metadata draws no hop from.

<a id="sas_lineage.parser.gap_finder.JobTrail.forget"></a>

#### forget

```python
def forget(columns: set[str]) -> None
```

Drop the columns from every write, as if the job never named them.

**Arguments**:

- `columns` - The columns to drop.

<a id="sas_lineage.parser.gap_finder.blank_trail"></a>

#### blank\_trail

```python
def blank_trail(trail: JobTrail, passwords: KnownPasswords) -> None
```

Blank the passwords in the words a trail holds.

**Arguments**:

- `trail` - A job's trail; changed in place.
- `passwords` - The passwords to blank.

<a id="sas_lineage.parser.gap_finder.GapFinder"></a>

## GapFinder

```python
class GapFinder()
```

Work out the Gap that each missing or unsure part of the lineage has.

Built from the Provenance as it stands, then asked for every Gap with
`find`.

<a id="sas_lineage.parser.gap_finder.GapFinder.__init__"></a>

#### \_\_init\_\_

```python
def __init__(assembly: Assembly, jobs: dict[str, Job], trails: dict[str,
                                                                    JobTrail],
             coded: set[str], staged: set[str]) -> None
```

Index the Provenance as it stands.

**Arguments**:

- `assembly` - The Provenance under construction; `find` sets
  `generated_in` on its columns.
- `jobs` - Each job by id.
- `trails` - The trail of each job.
- `coded` - Ids of the jobs that have code.
- `staged` - Ids of the SCD2 loader targets whose columns are not
  all known.

<a id="sas_lineage.parser.gap_finder.GapFinder.find"></a>

#### find

```python
def find(stitched: set[str]) -> list[Gap]
```

Find every Gap, and set `generated_in` on the columns.

**Arguments**:

- `stitched` - The hop ids that are on a trail.


**Returns**:

  Every Gap of the lineage.

<a id="sas_lineage.parser.gap_finder.GapFinder.unsettled"></a>

#### unsettled

```python
def unsettled(writes: list[tuple[UnsettledWrite, list[str]]],
              targets: dict[UnsettledWrite, str]) -> list[UnsettledWrite]
```

Add a Gap to each column read of a table an unsettled write may be.

Run after `find`. A WORK table is looked for in its own job, a
permanent one in every job. A table that no step is shown to write
is the one an unsettled write may be.

**Arguments**:

- `writes` - Each unsettled write, with the sources it may read.
- `targets` - The table each unsettled write is the row of, if any.


**Returns**:

  The unsettled writes that no read took up.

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

**Arguments**:

- `parser_hops` - The (job, source, target) column hops the parser found.
- `excel_paths` - Workbook files, or folders of workbooks, to compare.
- `known_jobs` - Jobs to compare even where no parser hop names them.


**Returns**:

  The matches, mismatches, parser-only and Excel-only entries, the
  workbook conflicts, and the workbooks that were not matched.

<a id="sas_lineage.parser.as_written"></a>

# as\_written

Maps places between a rewritten program and the text as it was written.

The readers get a program with table names written into it, so that
each of them sees the same ones. A Statement is still cut from the text as
it was written: these map a place in the one to its place in the other.

<a id="sas_lineage.parser.as_written.edited"></a>

#### edited

```python
def edited(code: str, edits: Edits) -> str
```

Applies the edits to a program.

The last edit is made first, so that the places of the earlier ones
still hold.

**Arguments**:

- `code` - The program as it was written.
- `edits` - The replacements, in order and none overlapping.


**Returns**:

  The program with each replacement made.

<a id="sas_lineage.parser.as_written.place_before"></a>

#### place\_before

```python
def place_before(at: int, edits: Edits) -> int
```

Maps a place in the edited text back to the text before the edits.

A place inside what was put in is the end of what it stands for.

**Arguments**:

- `at` - A place in the text after the edits.
- `edits` - The replacements, in order and none overlapping.


**Returns**:

  The place in the text before the edits that `at` stands for.

<a id="sas_lineage.parser.metadata_jobs"></a>

# metadata\_jobs

The jobs of a metadata run: their tables, hops, Flows and Flags.

They come from FeatureMaps, stored code, and the Statements a log shows.

<a id="sas_lineage.parser.metadata_jobs.BlockExtractor"></a>

## BlockExtractor

```python
class BlockExtractor(Protocol)
```

Job reading's run over the blocks of one stretch of code.

The metadata run hands its blocks to this, so that the user blocks and
the DI blocks are read by the same rules as in job reading.

<a id="sas_lineage.parser.metadata_jobs.BlockExtractor.__call__"></a>

#### \_\_call\_\_

```python
def __call__(code: str,
             resolver: LogResolver,
             job_id: str,
             edge_sink: list[LineageChain],
             flag_sink: list[Flag] | None,
             source: ProgramText | None = None,
             *,
             owner: Ownership,
             trail: JobTrail) -> None
```

Read the blocks of `code`.

**Arguments**:

- `code` - The code to read.
- `resolver` - The log resolver of the job.
- `job_id` - The job the code belongs to.
- `edge_sink` - The hops found, added to.
- `flag_sink` - The Flags found, added to; None where none are kept.
- `source` - The text its Statements are cut from; None for none.
- `owner` - Which blocks the user reader takes.
- `trail` - What the run leaves for the Gaps, added to.

<a id="sas_lineage.parser.metadata_jobs.JobReading"></a>

## JobReading

```python
@dataclass(frozen=True)
class JobReading()
```

What the metadata run's jobs need from job reading.

**Attributes**:

- `extract_blocks` - Reads the blocks of code.
- `check_step_count` - Flags steps that disagree with the log's notes,
  given the job id, code, log resolver and Flags to add to.
- `lose_writes` - Gives each table a failed program writes a Gap, given
  the job, its trail, its texts and its table mint.

<a id="sas_lineage.parser.metadata_jobs.JobsSoFar"></a>

## JobsSoFar

```python
@dataclass(frozen=True)
class JobsSoFar()
```

What is known of the jobs when the metadata run is added.

**Attributes**:

- `jobs` - The jobs by id; added to and filled in.
- `trails` - Each job's trail for the Gaps; added to.
- `failures` - The programs that failed; added to.
- `passwords` - The passwords of each job read from code.
- `meta_texts` - Each job's texts in the metadata.
- `regions` - The `.sas` region of a job's step, by id or name.

<a id="sas_lineage.parser.metadata_jobs.MetadataJobs"></a>

## MetadataJobs

```python
class MetadataJobs()
```

Adds the jobs of the metadata run to what job reading found.

Each job is taken as it is known so far, then its tables, hops and
Flags are added from the metadata, and its Gaps are noted.

<a id="sas_lineage.parser.metadata_jobs.MetadataJobs.__init__"></a>

#### \_\_init\_\_

```python
def __init__(assembly: Assembly, seen: JobsSoFar, reading: JobReading,
             scope: LibrefScope, shared: Library,
             log_dir: Path | None) -> None
```

Take what the run's jobs are added to and read with.

**Arguments**:

- `assembly` - Where tables, columns, Statements, hops and Flags go.
- `seen` - What is known of the jobs.
- `reading` - What is needed from job reading.
- `scope` - Mints each job's tables.
- `shared` - The code all jobs may reach.
- `log_dir` - The folder of the logs; None for none.

<a id="sas_lineage.parser.metadata_jobs.MetadataJobs.add"></a>

#### add

```python
def add(run: MetadataRun,
        steps: dict[str,
                    list[MetaStep]]) -> tuple[list[Flow], MetadataRunMeta]
```

Add each job of the run, then merge its hops with those held.

**Arguments**:

- `run` - The metadata run.
- `steps` - The transform steps of each job, by its metadata id.


**Returns**:

  The run's Flows, and what is told of the run itself.

<a id="sas_lineage.parser.user_reader"></a>

# user\_reader

The reader of hand-written code: User programs and User-written steps.

It reads the text with the translator, so the lineage comes from the same
steps as the dbt, and turns each step into Tables, Columns and hops. A step
that has no SQL form is read again for its columns alone. A Stub is a table
for which that failed too: it still gives its tables, and is handed back so
its plain column copies can be found, flagged.

<a id="sas_lineage.parser.user_reader.writes_no_table"></a>

#### writes\_no\_table

```python
def writes_no_table(statements: Sequence[Statement]) -> bool
```

Tells whether a step's statements write no table.

A step whose first statement only shows something is judged by the tables
its text writes. Any other step writes none when every statement is silent.

**Arguments**:

- `statements` - The statements of one step, in order.


**Returns**:

  True when the step leaves no table behind.

<a id="sas_lineage.parser.user_reader.StubRead"></a>

## StubRead

```python
@dataclass
class StubRead()
```

A Stub and the block its statements sit in.

<a id="sas_lineage.parser.user_reader.UserRead"></a>

## UserRead

```python
@dataclass
class UserRead()
```

Result of reading user code: lineage, columns and flags.

<a id="sas_lineage.parser.user_reader.UserRead.stopped"></a>

#### stopped

The tables of steps SAS stops.

<a id="sas_lineage.parser.user_reader.flag_failure"></a>

#### flag\_failure

```python
@contextmanager
def flag_failure(flags: list[Flag] | None, ref_id: str,
                 label: str) -> Iterator[None]
```

Turns a failure in one step's tracing into a flag on it.

The run goes on after the failure, so one step that fails does not stop the
others.

**Arguments**:

- `flags` - The list to add the flag to, or None to add none.
- `ref_id` - The id of the step the flag is about.
- `label` - The name of the step as it reads in the flag.


**Yields**:

  Nothing. The tracing of the step runs inside the block.

<a id="sas_lineage.parser.user_reader.read_user_code"></a>

#### read\_user\_code

```python
def read_user_code(text: str,
                   file: str,
                   original: str,
                   library: Library | None,
                   resolver: LogResolver,
                   job_id: str,
                   locate: Locate,
                   regions: tuple[int, ...] = (),
                   read_stub: ReadStub = lambda _: None,
                   stops: Callable[[Stub], str] = lambda _: "") -> UserRead
```

Reads a user's code into lineage, columns and flags.

text is what the reader owns. original is the file it was cut from, and
both share offsets.

**Arguments**:

- `text` - The code the user reader owns, which may be only part of the
  file.
- `file` - The path of the file the code is read from.
- `original` - The whole file the text was cut from, with the same offsets.
- `library` - The default libref for tables the code names without one.
- `resolver` - Resolves the logs and column lists the reading relies on.
- `job_id` - The id of the job the code belongs to.
- `locate` - Names the block that holds a given line.
- `regions` - Regions of the original file the resolver is asked about.
- `read_stub` - Reads one Stub into a record, or returns None to leave it
  out.
- `stops` - Gives the reason a Stub stops SAS, or an empty string.


**Returns**:

  The lineage, columns and flags found in the code.

<a id="sas_lineage.parser.user_reader._Reading"></a>

## \_Reading

```python
class _Reading()
```

Walks a user program's steps, collecting what they show.

Built once for each program. run walks its steps in order and gives the
result.

<a id="sas_lineage.parser.user_reader._Reading.__init__"></a>

#### \_\_init\_\_

```python
def __init__(program: Program, original: str, resolver: LogResolver,
             job_id: str, locate: Callable[[int], tuple[str, int | None]],
             read_stub: ReadStub, stops: Callable[[Stub], str]) -> None
```

Sets up the reader for one job's translated program.

It keeps the job's steps, the resolver, and the callbacks that find
where a statement sits and read stub names. It also starts the walker
and follower over them.

**Arguments**:

- `program` - The program read from the job's source.
- `original` - The job's source text, as written.
- `resolver` - The resolver that holds what is known of tables and
  columns.
- `job_id` - The identifier of the job being read.
- `locate` - Gives the file name and step position for a line.
- `read_stub` - Reads the names a stub's code gives for its output, if
  any.
- `stops` - Says why a step stops SAS, or gives None if it does not.

<a id="sas_lineage.parser.user_reader._Reading.run"></a>

#### run

```python
def run() -> UserRead
```

Reads the job's program and returns what it found.

Each step is followed in program order so the columns of each table
reach the steps after it. The steps are then traced backwards to their
sources.

**Returns**:

  What was read of the job: its tables, columns, flags and
  declarations.

<a id="sas_lineage.parser.stand_in_gate"></a>

# stand\_in\_gate

The one way out: nothing that holds a stand-in name is put out.

<a id="sas_lineage.parser.stand_in_gate.without_stand_ins"></a>

#### without\_stand\_ins

```python
def without_stand_ins(found: Provenance) -> Provenance
```

Returns found without names a macro function makes.

Removing a table or column also removes what rests on it: its columns,
lineage, table lineage, statement writes and aliases, gaps, and flags. Text
that quotes a removed name is spelled out instead of dropped.

**Arguments**:

- `found` - The provenance to clean. It is changed in place and returned.


**Returns**:

  The same provenance object, with every macro-made name and what rests
  on it removed.

<a id="sas_lineage.parser.stand_in_gate.spelled_gaps"></a>

#### spelled\_gaps

```python
def spelled_gaps(gaps: list[Gap], gone: set[str]) -> list[Gap]
```

Drops gaps on gone tables or columns, cleaning the rest.

A gap on a removed table or column is no longer a trail the reader can
follow, so it is dropped. Source table IDs that were removed are taken out
of the gaps that remain.

**Arguments**:

- `gaps` - The gaps to filter and clean.
- `gone` - IDs of the tables and columns that have been removed.


**Returns**:

  The gaps that remain, with their context spelled out and removed source
  tables dropped.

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

**Attributes**:

- `job_id` - The job that runs the custom transform.
- `step` - The step that runs it.
- `target_column_ids` - The mart columns metadata says it writes.

<a id="sas_lineage.parser.edge_merge.mint_hop_ids"></a>

#### mint\_hop\_ids

```python
def mint_hop_ids(edges: list[LineageChain]) -> None
```

Give every unminted edge the hop id of its merge key.

A target written by more than one step is keyed by the writing step's
position in write order, so each step's hop stays separate while the
nth writer of one source still joins the nth writer of another. Each
run of a step is a writer: a macro called three times writes thrice.
Declared (`_OUTPUT_col` macro) edges describe the same writer as their
code twin and do not count as writers.

**Arguments**:

- `edges` - The edges to mint hop ids for, changed in place.

<a id="sas_lineage.parser.edge_merge.fold_flags"></a>

#### fold\_flags

```python
def fold_flags(flags: Sequence[Flag]) -> list[Flag]
```

Fold the flags raised on one ref and reason into one flag.

One flag per (ref, reason): the identity a flag id is hashed from.

Separate passes can raise the same finding on one ref (a hop that
disagrees with both the mapping macros and the metadata query).
Their contexts are joined, each comparison in its own words, and
their distinct snippets joined within the snippet limit, all in
the order the flags were raised.

**Arguments**:

- `flags` - The flags raised, in the order they were raised.


**Returns**:

  One flag for each (ref, reason) pair.

<a id="sas_lineage.parser.edge_merge._Sources"></a>

## \_Sources

```python
@dataclass
class _Sources()
```

The sources of one column in one job.

**Attributes**:

- `step_reads` - What the code reads, for any column of the job.
- `described` - The sources metadata lists for the column.
- `valued` - The sources that give a value, not only a choice.

<a id="sas_lineage.parser.edge_merge._Sources.step_reads"></a>

#### step\_reads

what the code reads, for any column of the job

<a id="sas_lineage.parser.edge_merge._Sources.described"></a>

#### described

by metadata

<a id="sas_lineage.parser.edge_merge._Sources.valued"></a>

#### valued

that give a value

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
because one of them is wrong. See `_only_chooses_more` for a step
that was followed.

**Arguments**:

- `edges` - The declared and code edges of one run.


**Returns**:

  The kept edges, and the flags for hops whose twins disagree.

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

**Arguments**:

- `edges` - The edges from static parsing of the code.
- `log_edges` - The edges derived from the executed log.


**Returns**:

  The merged edges, and the flags raised while merging.

<a id="sas_lineage.parser.edge_merge.merge_metadata_edges"></a>

#### merge\_metadata\_edges

```python
def merge_metadata_edges(
    edges: list[LineageChain],
    metadata_edges: list[LineageChain],
    custom_uses: Sequence[CustomUse] = (),
    work: frozenset[str] = frozenset()
) -> tuple[list[LineageChain], list[Flag]]
```

Reconcile metadata-derived hops against code- and log-derived ones.

Precedence per hop follows its own transform: a standard transform
makes metadata primary, a custom one (either edge's) makes the code
edge primary and metadata a check. The primary keeps
`evidence`; sources that agree join `confirmed_by`, a source that
derives the hop differently is flagged. A metadata-only hop is added
as is, unless the code takes the same source to the same target
through columns of `work` tables the metadata never names.

**Arguments**:

- `edges` - The edges from code and log.
- `metadata_edges` - The edges derived from metadata.
- `custom_uses` - The custom transform steps and the columns they write.
- `work` - The names of the columns of temporary (WORK) tables.


**Returns**:

  The merged edges, and the flags raised while merging.

<a id="sas_lineage.parser.edge_merge.stitch_chains"></a>

#### stitch\_chains

```python
def stitch_chains(
        edges: Sequence[LineageChain],
        intermediate: set[str]) -> tuple[list[LineageChain], list[Flag]]
```

Turn step hops into per-job provenance chains.

Within each job, every column the job writes that is not intermediate
is a terminal, and so is the last state of each intermediate (WORK)
column that no such terminal reaches. From it we walk upstream through
intermediate columns only, stopping at the persistent columns the job
reads, and emit one row per hop with `mart_column_id` fixed to the
terminal and `chain_order` the longest distance from it (1 = a hop
producing it).
The walk goes from a hop to the writes it reads (`fed_by`). Chains
never cross jobs: a table one job writes and another reads is where
they meet. Every hop gets a row: none is dropped for where its trail
ends.

**Arguments**:

- `edges` - The step hops to stitch.
- `intermediate` - The names of the intermediate (WORK) columns.


**Returns**:

  The provenance chains, and the write order flags.

<a id="sas_lineage.parser.edge_merge.resolve_temporary_tables"></a>

#### resolve\_temporary\_tables

```python
def resolve_temporary_tables(
    edges: Sequence[LineageChain], intermediate: set[str], table_of: dict[str,
                                                                          str],
    wanted: set[str], written_by_step: AbstractSet[str]
) -> tuple[dict[str, list[str]], list[Flag]]
```

Resolve the real tables behind each temporary table in `wanted`.

Each temporary table's columns are walked upstream within their own
job; the persistent tables the walk reads are its real sources, sorted.
A column several steps write gives the union of their sources and is
Flagged. A table that resolves to nothing is always Flagged, never
guessed: `literal_only_temp_table` when a step writes it (an edge
targets it, or `written_by_step` names it) yet reaches no real table;
`unreached_temp_table` when nothing in the run writes it.

**Arguments**:

- `edges` - The hops of every job.
- `intermediate` - The names of the intermediate (WORK) columns.
- `table_of` - The table name of each column id.
- `wanted` - The temporary tables to resolve.
- `written_by_step` - The tables a step writes.


**Returns**:

  The sorted real source tables of each wanted table, and the flags
  raised while resolving them.

<a id="sas_lineage.parser.di_attributes"></a>

# di\_attributes

The stored attributes a DI step's generated code states per table.

A statement's facts go to the table its step or query makes. Column
macros and the code are one source (`Source.DI_MACRO`); where the two
differ the code is taken, since it is what writes the table. What a
person wrote between DI's markers is not read here, and in such a step
the macros stand below it (`Source.DI_DESCRIBES`).

<a id="sas_lineage.parser.di_attributes.constraints_in_code"></a>

#### constraints\_in\_code

```python
def constraints_in_code(code: str, aliases: dict[str, str], mint: TableMint,
                        reader: ConstraintReader) -> None
```

Give the constraint reader each statement of a DI step's code.

What a person wrote between DI's markers is included, so the reader
sees every statement that a program runs.

**Arguments**:

- `code` - The code of the step.
- `aliases` - Maps the upper case name of a macro variable, such as
  `_OUTPUT`, to the id of the table it names.
- `mint` - Gives the id of a table from its libref and name.
- `reader` - Takes each statement.

<a id="sas_lineage.parser.di_attributes.stated_in_code"></a>

#### stated\_in\_code

```python
def stated_in_code(code: str, aliases: dict[str, str],
                   mint: TableMint) -> list[tuple[str, str, Stored]]
```

Find the stored attributes that a DI step's code states per column.

**Arguments**:

- `code` - The code of the step.
- `aliases` - Maps the upper case name of a macro variable, such as
  `_OUTPUT`, to the id of the table it names.
- `mint` - Gives the table of a libref and name.


**Returns**:

  (table id, column name, what is stated) for each statement, in the
  order of the code.

<a id="sas_lineage.parser.gap_answers"></a>

# gap\_answers

Answers a person gave to Gaps: read, checked and put into the run.

An answer is pinned to the code it was given for by a fingerprint of three
parts: the text of the step (or macro call) where the Gap is, the macro
variables that code uses, and the code of the macros it calls. Where one of
those values is not known, a fourth part covers all macro code of the job and
of the shared files it uses, in program order. Comments and white space do
not count. No AI service is called here.

An answer may instead give the count of a `%do` that the code does not say,
pinned to the text of the loop, or what `given_answers` puts into the run: any
other macro value, and the columns of an imported table.

<a id="sas_lineage.parser.gap_answers.GapAnswerError"></a>

## GapAnswerError

```python
class GapAnswerError(Exception)
```

The answers file, or the Gap asked for, cannot be used at all.

Raised with the file and the reason when the file is not JSON or does
not have the shape of the schema, and when the run has no such Gap.

<a id="sas_lineage.parser.gap_answers.Code"></a>

## Code

```python
@dataclass
class Code()
```

A piece of SAS in one file: `source.code[start:end]`.

The span is kept as offsets so that the code can be shown with its
line numbers in the file it came from.

<a id="sas_lineage.parser.gap_answers.Code.text"></a>

#### text

```python
@property
def text() -> str
```

Get the SAS text of the span.

**Returns**:

  The code between the start and end offsets.

<a id="sas_lineage.parser.gap_answers.Code.lines"></a>

#### lines

```python
def lines() -> list[tuple[int, str]]
```

Split the span into lines, each with its number in the file.

**Returns**:

  A tuple of the file line number and the text of each line of
  the span, in order.

<a id="sas_lineage.parser.gap_answers.Pinned"></a>

## Pinned

```python
@dataclass
class Pinned()
```

What one Gap's answer rests on.

It holds the step where the Gap is and everything the step's code
depends on, so that a change to any of it marks the answer stale.

<a id="sas_lineage.parser.gap_answers.Pinned.depends"></a>

#### depends

```python
@property
def depends() -> str
```

Say why the answer rests on the job's macro code.

The sentence names the first uncertain macro variable and whether
its value is known or merely not certain, for the report.

<a id="sas_lineage.parser.gap_answers.Pinned.fingerprint"></a>

#### fingerprint

```python
@property
def fingerprint() -> str
```

A short hash for each part of the pinned code, joined with dashes.

Each part is hashed on its own, so a change to one part cannot hide
behind another. Comments and white space do not count.

<a id="sas_lineage.parser.gap_answers.load"></a>

#### load

```python
def load(path: Path) -> list[dict]
```

Read the answers of a file that has the shape of the schema.

The shape is `docs/schemas/gap_answers.json`. Every answer is checked
before any is used, so a bad answer stops the whole file.

**Arguments**:

- `path` - The answers file.


**Returns**:

  The answers, each one a dict, in file order.


**Raises**:

- `GapAnswerError` - The file is not JSON, or an answer has the wrong
  shape.

<a id="sas_lineage.parser.gap_answers.supply"></a>

#### supply

```python
def supply(answers: list[dict], job: str,
           loops: list[UnsettledWrite]) -> tuple[dict[str, str], list[dict]]
```

Find the macro values the answers give `job`, and what became of each.

An answer is applied only to a loop that writes tables and whose
fingerprint still matches the loop. Any other answer is reported with
the reason it was not used.

**Arguments**:

- `answers` - Every answer in the answers file.
- `job` - The name of the job.
- `loops` - The unsettled writes of the job that have a loop count.


**Returns**:

  The values to apply, by macro name, and one report row for each
  answer for the job, with its state and the reason.

<a id="sas_lineage.parser.gap_answers.JobCode"></a>

## JobCode

```python
class JobCode(NamedTuple)
```

The code one job of a run was read from.

**Attributes**:

- `source` - The job's own program, as the Statements are cut from it.
- `resolver` - The job's macro values.
- `shared` - The texts of the shared files the program uses.
- `path` - The path of the program's file.

<a id="sas_lineage.parser.gap_answers.RunCode"></a>

## RunCode

```python
@dataclass(frozen=True)
class RunCode()
```

The jobs of one run and the code behind them.

**Attributes**:

- `jobs` - Each job by id.
- `job_code` - The code of each job that was read, by job id.
- `resolvers` - The log resolver of each job, by job id.
- `code_dir` - The folder of the programs, if code was given.
- `macro_dirs` - The folders of the shared macros.

<a id="sas_lineage.parser.gap_answers.Answering"></a>

## Answering

```python
class Answering()
```

The Gaps of one run, seen by name, and the code behind each.

An answer names its Gap by job, table, column, reason and macro, not by
id, so this class turns those names into the ids of the run and back.

<a id="sas_lineage.parser.gap_answers.Answering.__init__"></a>

#### \_\_init\_\_

```python
def __init__(assembly: Assembly, run_code: RunCode) -> None
```

Index the jobs of the run by name.

**Arguments**:

- `assembly` - The Provenance of the run.
- `run_code` - The jobs of the run and their code.

<a id="sas_lineage.parser.gap_answers.Answering.table_name"></a>

#### table\_name

```python
def table_name(ident: str) -> str
```

Give the name of a table as an answer writes it.

**Arguments**:

- `ident` - The id of the table in the Provenance.


**Returns**:

  The library and member name, in upper case, joined by a dot.

<a id="sas_lineage.parser.gap_answers.Answering.key"></a>

#### key

```python
def key(gap: Gap) -> tuple[str, ...]
```

Build the key that identifies a Gap across runs.

**Arguments**:

- `gap` - The Gap to key.


**Returns**:

  The key of the job, table, column, reason and macro of the Gap.

<a id="sas_lineage.parser.gap_answers.Answering.table"></a>

#### table

```python
def table(name: str, job_id: str) -> str | None
```

Find the id of a table that an answer names.

A temporary table of the job is looked for before a permanent one.

**Arguments**:

- `name` - The library and member name, joined by a dot.
- `job_id` - The id of the job the answer is for.


**Returns**:

  The id of the table, or None when the run has no such table.

<a id="sas_lineage.parser.gap_answers.Answering.column"></a>

#### column

```python
def column(table: str, name: str) -> str | None
```

Find the id of a column of a table that an answer names.

**Arguments**:

- `table` - The id of the table.
- `name` - The name of the column.


**Returns**:

  The id of the column, or None when the run has no such column.

<a id="sas_lineage.parser.gap_answers.Answering.pinned"></a>

#### pinned

```python
def pinned(gap: Gap, told: bool = False) -> Pinned | None
```

Read the code that the Gap's step rests on.

With `told`, the macro variables the Gap's own text names are taken
in too, as those of a `%if` around the step: what an answer that
gives a value rests on.

**Arguments**:

- `gap` - The Gap whose step is read.
- `told` - Whether to take in the variables the Gap's text names.


**Returns**:

  The step and what it rests on, or None when the run has no code
  for the Gap's step.

<a id="sas_lineage.parser.gap_answers.Settled"></a>

## Settled

```python
@dataclass
class Settled()
```

What the answers change.

It holds the hops and Gaps that the answers leave in the run, and the
report of each answer, so that the caller can show what was done.

<a id="sas_lineage.parser.gap_answers.apply"></a>

#### apply

```python
def apply(assembly: Assembly, run_code: RunCode, answers: list[dict],
          gaps: list[Gap]) -> Settled
```

The hops of the accepted answers and the Gaps that are left.

**Arguments**:

- `assembly` - The Provenance of the run; takes the columns and
  Statements the answers make.
- `run_code` - The jobs of the run and their code.
- `answers` - The answers as loaded.
- `gaps` - The Gaps of the run; the context of some is added to.


**Returns**:

  What the answers settle. `report` says of each answer whether it
  was applied, rejected, stale, not_needed or refused, and why.

<a id="sas_lineage.parser.gap_answers.Asked"></a>

## Asked

```python
@dataclass
class Asked()
```

An answer and where it lands in this run.

It is made once the answer's job, table and Gap are found, and is
checked against the other answers before any of them is applied.

<a id="sas_lineage.parser.gap_answers.show"></a>

#### show

```python
def show(assembly: Assembly, run_code: RunCode, gaps: list[Gap],
         ident: str) -> str
```

What an agent needs to propose an answer to one Gap.

**Arguments**:

- `assembly` - The Provenance of the run.
- `run_code` - The jobs of the run and their code.
- `gaps` - The Gaps of the run.
- `ident` - The id of the Gap to show.


**Returns**:

  The text to show.


**Raises**:

- `GapAnswerError` - The run has no Gap of that id.

<a id="sas_lineage.parser.model_reads"></a>

# model\_reads

Reads the columns a model procedure takes from its input.

The names in a model PROC's MODEL, FREQ, WEIGHT and WHERE statements are
columns of the table it reads, whether or not it writes a table, so that
table and the ones it was copied from have them.

<a id="sas_lineage.parser.model_reads.ask"></a>

#### ask

```python
def ask(program: Program, unmade: set[int], walker: Walker,
        writes_no_table: Callable[[tuple[Statement, ...]], bool]) -> None
```

Gives each model procedure's names to the step that wrote its input.

The step is the last one before the procedure that wrote the table it
reads, unless code that was not read may have written it again since.
Call before the columns are written.

**Arguments**:

- `program` - The program whose steps and untranslated code are asked.
- `unmade` - The ids of steps whose output was not made.
- `walker` - The walker that records the names each step must write.
- `writes_no_table` - Tells whether statements write no table.

<a id="sas_lineage.parser.step_writes"></a>

# step\_writes

What a DI-generated step writes, checked against the hops it gave.

The extractors return the hops they are sure of. This reads the same block
again and says what they left: the columns the step writes with no hop, the
ones it makes from nothing, and whether it may write more than it names. It
sees a table from the step's tokens alone, so a step no extractor reads
still counts. `gap_finder` turns what is left into Gaps.

<a id="sas_lineage.parser.step_writes.datasets_appends"></a>

#### datasets\_appends

```python
def datasets_appends(
        text: str, masked: str, head: re.Match
) -> Iterator[tuple[re.Match, dict[str, tuple[str, str]]]]
```

The APPEND statements of one PROC DATASETS.

**Arguments**:

- `text` - The code, with comments blanked.
- `masked` - `text` with its strings masked.
- `head` - The PROC DATASETS statement in `masked`.


**Yields**:

  Each statement, and `(library, name)` of its `base` and `data`
  side. A side whose library or name is not settled is left out.

<a id="sas_lineage.parser.step_writes.StepWrite"></a>

## StepWrite

```python
@dataclass
class StepWrite()
```

One table a step writes, and its `lost` columns with their reasons.

`lost` maps each column known to have no hop to why and the tables it may
come from. `more` says why the step may write columns it does not name.
`made` columns read nothing. With `makes_all`, every column does.

<a id="sas_lineage.parser.step_writes.StepWrite.modify_key"></a>

#### modify\_key

```python
def modify_key(column: str,
               adds_rows: bool,
               sources: list[str] | None = None) -> None
```

A MODIFY master's BY variable, kept unless rows are added.

Without OUTPUT the column keeps the value it holds, so it counts as
kept, not made. An OUTPUT that adds rows loses it instead.

**Arguments**:

- `column` - the id of the BY column.
- `adds_rows` - whether the step's OUTPUT adds rows.
- `sources` - the tables the column reads from, if known.

<a id="sas_lineage.parser.step_writes.StepWrite.lose"></a>

#### lose

```python
def lose(column: str,
         why: str,
         sources: list[str] | None = None,
         reason: GapReason | None = None) -> None
```

Records a column as lost, with the reason and sources.

A missing reason falls back to the writer's own reason, and missing
sources to the writer's own tables.

**Arguments**:

- `column` - the id of the column that is lost.
- `why` - why the column cannot be traced.
- `sources` - the tables it reads from; the writer's own when None.
- `reason` - the gap reason; the writer's own when None.

<a id="sas_lineage.parser.step_writes.Hidden"></a>

## Hidden

```python
@dataclass
class Hidden()
```

What a step writing `table_id` reads that its text does not show.

It is a macro call or `%include`, or else (`why`, with no `name`) a value
read by a function or a name no input could be given. `columns` are the
ones it feeds, or None when it may change any column of the table.
`written` is the call as written, or the path an `%include` names.

<a id="sas_lineage.parser.step_writes.Unseen"></a>

## Unseen

```python
@dataclass
class Unseen()
```

What `hidden_code` finds in one block.

`made` are the columns its steps make from nothing, by table.

<a id="sas_lineage.parser.step_writes.hidden_code"></a>

#### hidden\_code

```python
def hidden_code(block: str, resolver: LogResolver, step: StepRef,
                step_name: str) -> Unseen
```

What the block's steps read that no reader sees.

Reads whose table name is unknown are left out.

**Arguments**:

- `block` - one block of SAS code.
- `resolver` - resolves macro references in the code.
- `step` - the step the block belongs to.
- `step_name` - the name of that step within the job.


**Returns**:

  the reads found, with the tables and columns they name, and the names
  made.

<a id="sas_lineage.parser.step_writes.di_writes"></a>

#### di\_writes

```python
def di_writes(
        block: str,
        found: ExtractResult,
        resolver: LogResolver,
        step: StepRef,
        step_name: str,
        earlier: Iterable[Table] = (),
        later: str = "") -> tuple[list[Placed], list[Table], list[Column]]
```

The writes of one DI block, placed in its code.

The tables and columns named by the writes are returned with them.

**Arguments**:

- `block` - one block of SAS code.
- `found` - everything the extractors found in the program.
- `resolver` - resolves macro references in the code.
- `step` - the step the block belongs to.
- `step_name` - the name of that step within the job.
- `earlier` - the tables the job wrote before this block.
- `later` - the code after this block.


**Returns**:

  each write with its span in the block, and the tables and columns they
  name.

<a id="sas_lineage.parser.step_writes._Reading"></a>

## \_Reading

```python
class _Reading()
```

Tracks the writes and columns of one block of SAS code.

<a id="sas_lineage.parser.step_writes._Reading.__init__"></a>

#### \_\_init\_\_

```python
def __init__(found: ExtractResult, resolver: LogResolver,
             step: StepRef) -> None
```

Starts a step writer from what the extractor found.

**Arguments**:

- `found` - the extraction result for the job's code.
- `resolver` - resolves macro variables and reads the run log.
- `step` - the step whose writes are tracked, with its job id.

<a id="sas_lineage.parser.step_writes._Reading.block"></a>

#### block

```python
def block(block: str, name: str, at: int = 0) -> Iterator[Placed]
```

Yields each write a code block makes, with its span.

Recurses into rsubmit blocks and skips macro and globals blocks. A DATA
step, PROC SQL or other PROC is read in its own way.

**Arguments**:

- `block` - the text of the code block.
- `name` - the dotted name of the block, which tells its kind.
- `at` - the offset of the block in the whole program.


**Yields**:

  each write, with the span of code it sits in.

<a id="sas_lineage.parser.step_writes._Reading.unknown_names"></a>

#### unknown\_names

```python
def unknown_names() -> dict[str, str]
```

Maps each table and column with an unknown name to why.

**Returns**:

  the id of each table or column whose name a function makes, with
  the reason it is not known.

<a id="sas_lineage.parser.step_writes._Reading.named_writes"></a>

#### named\_writes

```python
def named_writes(placed: list[Placed], block: str) -> list[Placed]
```

Drops unknown-named writes and flags those that had one.

A write with an unknown name may have written more, so it is marked as
a step that was not read.

**Arguments**:

- `placed` - the writes with their spans.
- `block` - the code the writes came from.


**Returns**:

  the writes that name no unknown table, with their spans.

<a id="sas_lineage.parser.step_writes._Reading.hidden"></a>

#### hidden

```python
def hidden(block: str,
           name: str,
           at: int = 0) -> Iterator[tuple[Hidden, Span]]
```

Yields the writes that are hidden, with their spans.

Skips macro and globals blocks and DATA _NULL_ steps. rsubmit blocks
are walked inside.

**Arguments**:

- `block` - the text of the code block.
- `name` - the dotted name of the block, which tells its kind.
- `at` - the offset of the block in the whole program.


**Yields**:

  each hidden write, with the span of the step it sits in.

<a id="sas_lineage.parser.step_writes.report_outputs"></a>

#### report\_outputs

```python
def report_outputs(block: str) -> list[tuple[str, str]]
```

The tables a PROC step names as its output.

**Arguments**:

- `block` - one block of SAS code.


**Returns**:

  each output table as a (library, name) pair, in order and without
  repeats, with WORK when no library is named.

<a id="sas_lineage.parser.step_writes.summary_names"></a>

#### summary\_names

```python
def summary_names(block: str) -> set[str] | None
```

Columns that a PROC MEANS or SUMMARY step writes.

Returns None unless one OUTPUT statement names each statistic. _TYPE_ and
_FREQ_ are included unless that OUTPUT drops them.

**Arguments**:

- `block` - one block of SAS code.


**Returns**:

  the column names in upper case, or None when the code does not show all
  of them.

<a id="sas_lineage.parser.step_writes.kept_lists"></a>

#### kept\_lists

```python
def kept_lists(block: str,
               resolver: LogResolver) -> dict[tuple[str, str], list[str]]
```

Columns that each output data set of a procedure keeps.

**Arguments**:

- `block` - one block of SAS code.
- `resolver` - resolves macro references in the code.


**Returns**:

  the columns of each output data set whose KEEP= is written out, under
  RENAME= names, keyed by upper-case (LIBRARY, NAME).

<a id="sas_lineage.parser.step_writes.close_by_keep"></a>

#### close\_by\_keep

```python
def close_by_keep(write: StepWrite, names: list[str],
                  column: Callable[[str], str]) -> None
```

Records Gaps for untraced columns of a write's table.

A column that nothing traced is a Gap, and so is a traced column where the
step holds something not read.

**Arguments**:

- `write` - the write whose table is being closed.
- `names` - the columns the table has, and no others.
- `column` - maps a column name to its identifier.

<a id="sas_lineage.parser.step_writes.reads_nothing"></a>

#### reads\_nothing

```python
def reads_nothing(block: str, supplied: Supplied) -> bool
```

Whether a DATA step reads no table or file at all.

Its rows are typed in or made by its own code.

**Arguments**:

- `block` - one block of SAS code.
- `supplied` - the macros the program defines itself.


**Returns**:

  True when the step has no input table or file.

<a id="sas_lineage.parser.step_writes.named_variables"></a>

#### named\_variables

```python
def named_variables(block: str,
                    resolver: LogResolver) -> tuple[list[str], bool]
```

Variables a DATA step that reads no table writes.

Also says whether that list is complete, which it is not when the step uses
a BY-position range.

**Arguments**:

- `block` - the code of the DATA step.
- `resolver` - resolves macro variables and reads the run log for the step.


**Returns**:

  the variable names, and whether they are all of them.

<a id="sas_lineage.parser.step_writes.held_variables"></a>

#### held\_variables

```python
def held_variables(block: str, resolver: LogResolver) -> list[str]
```

Variables kept by a keep= on a macro-named table.

The step's table has them whichever table the macro names, unless the step
drops them. A step that renames gives none, as the names may not be the
ones written.

**Arguments**:

- `block` - the code of the step.
- `resolver` - resolves the macro variables that name the tables.


**Returns**:

  the variables the step's table holds, or an empty list when the step
  renames columns.

<a id="sas_lineage.parser.grid"></a>

# grid

Read a delimited or XLSX file as numbered rows of stripped text.

<a id="sas_lineage.parser.grid.Unusable"></a>

## Unusable

```python
class Unusable(str)
```

The text of an XLSX cell that holds a date, a time or an error.

A caller refuses such a cell, so the type tells it apart from plain
text.

<a id="sas_lineage.parser.grid.GridError"></a>

## GridError

```python
class GridError(Exception)
```

The file cannot be read whole; the message says why.

The message names the file and the line, and says what to do about
it, so the user can fix the export and run again.

<a id="sas_lineage.parser.grid.read_delimited"></a>

#### read\_delimited

```python
def read_delimited(path: Path,
                   delimiter: str = ",",
                   strict: bool = False) -> list[Row]
```

The rows of a delimited file, each under its last line's number.

A row that spans several lines is numbered by the line it ends on,
so a message can point at the place where the reader stopped.

**Arguments**:

- `path` - The file to read. UTF-8, UTF-16 with a byte order mark,
  or else cp1252.
- `delimiter` - What separates the cells.
- `strict` - Refuse broken quoting, such as a quote never closed.


**Returns**:

  One pair per row: its last line's number and its stripped cells.


**Raises**:

- `GridError` - The bytes or the quoting cannot be read.

<a id="sas_lineage.parser.grid.read_xlsx"></a>

#### read\_xlsx

```python
def read_xlsx(path: Path) -> list[Row]
```

The first sheet's rows, each padded to the first row's width.

Padding keeps every row the same length, so a column index means the
same thing on every row.

**Arguments**:

- `path` - The XLSX workbook to read.


**Returns**:

  One pair per row: its 1-based sheet row number and its cells.


**Raises**:

- `GridError` - The workbook is broken or is not one.

<a id="sas_lineage.parser.write_order"></a>

# write\_order

Which writes of a column each hop's step reads.

A column can be written many times: a table made again, a macro that runs
once per month, a step that rewrites its own table. Only a reader of the
code knows the order they run in; this records it and turns it into hop ids.

<a id="sas_lineage.parser.write_order.Written"></a>

## Written

```python
@dataclass(frozen=True)
class Written()
```

What one run of a step wrote: its table's columns and their hops.

Each column says whether its earlier value may be left in it.

<a id="sas_lineage.parser.write_order.is_same_value"></a>

#### is\_same\_value

```python
def is_same_value(logic: str, column: str) -> bool
```

Whether a hop passes the column's value on unchanged.

A blank logic string counts as unchanged.

**Arguments**:

- `logic` - The SAS expression that sets the column.
- `column` - The column name the value must match.


**Returns**:

  True if logic is blank or only names the column.

<a id="sas_lineage.parser.write_order.is_copy_of"></a>

#### is\_copy\_of

```python
def is_copy_of(logic: str, column: str) -> bool
```

Whether logic is the column itself, maybe qualified.

**Arguments**:

- `logic` - The expression text, possibly with a table prefix.
- `column` - The column name to compare against, ignoring case.


**Returns**:

  True if the bare name equals column, ignoring case.

<a id="sas_lineage.parser.write_order.is_replaced"></a>

#### is\_replaced

```python
def is_replaced(column: str,
                logic: str,
                origins: Collection,
                renames: bool,
                reads: Collection[str] = ()) -> bool
```

Whether a self-reading step drops the old column.

A bare name in a step that renames may be the rename, which leaves the old
value in rows the step does not reach.

**Arguments**:

- `column` - The column whose old value is in question.
- `logic` - The expression that writes the column in the step.
- `origins` - The columns the step reads to make the column, if any.
- `renames` - Whether the step renames columns.
- `reads` - Further column names the step reads, if any.


**Returns**:

  True if no old value of the column is left.

<a id="sas_lineage.parser.write_order.record"></a>

#### record

```python
def record(steps: Sequence[Sequence[Written]]) -> None
```

Stamps each hop with its run and the runs in force.

Each hop is stamped so that a later pass can tell which writes it read.

**Arguments**:

- `steps` - One reading's steps, in run order, each with its writes per
  table.

<a id="sas_lineage.parser.write_order.link"></a>

#### link

```python
def link(edges: Sequence[LineageChain], intermediate: set[str]) -> set[str]
```

Sets fed_by on each hop of one job from its writers.

A kept source not yet written by its step, or only added to, stands for no
earlier write, so a trail reads every write of it.

**Arguments**:

- `edges` - The hops of one job, in order, each with its step timing.
- `intermediate` - Column ids of intermediate tables, followed back through.


**Returns**:

  The hop ids whose writer in force cannot be told.

<a id="sas_lineage.parser.write_order.distances"></a>

#### distances

```python
def distances(terminal: str, last: Sequence[LineageChain],
              by_hop: dict[str, LineageChain],
              intermediate: set[str]) -> tuple[dict[str, int], set[str]]
```

Ranks hops by their longest distance from the last hops.

A chain stops at a kept column, so writes behind one are followed only for
the terminal and for a table that rewrites itself. Cycles among writes are
cut and reported.

**Arguments**:

- `terminal` - The column id the trail ends at.
- `last` - The hops at the end of the trail, where distance starts.
- `by_hop` - Every hop of the job, keyed by its id.
- `intermediate` - Column ids of intermediate tables, followed back through.


**Returns**:

  The distance of each hop, and the hop ids where a cycle was cut.

<a id="sas_lineage.parser.walker"></a>

# walker

Walk the deployed code directory and pair each job with its log.

<a id="sas_lineage.parser.walker.JobPair"></a>

## JobPair

```python
@dataclass
class JobPair()
```

Holds one job's code file and its optional log file.

<a id="sas_lineage.parser.walker.JobPair.log_path"></a>

#### log\_path

None when log is missing

<a id="sas_lineage.parser.walker.relative_path"></a>

#### relative\_path

```python
def relative_path(path: Path, code_dir: Path | None) -> str
```

A program's path as the Provenance states it.

**Arguments**:

- `path` - The file.
- `code_dir` - The folder of the code; None where there is none.


**Returns**:

  The path below `code_dir`; without one, the file's name.

<a id="sas_lineage.parser.walker.walk_pairs"></a>

#### walk\_pairs

```python
def walk_pairs(code_dir: Path, log_dir: Path | None) -> Iterator[JobPair]
```

Pairs each .sas file under a folder with its log.

**Arguments**:

- `code_dir` - Folder searched recursively for .sas files.
- `log_dir` - Folder holding the logs, or None to pair no logs.


**Yields**:

  One JobPair per .sas file, in sorted path order.

<a id="sas_lineage.parser.walker.duplicate_jobs"></a>

#### duplicate\_jobs

```python
def duplicate_jobs(pairs: list[JobPair]) -> dict[str, list[Path]]
```

Finds job ids claimed by more than one code file.

Both files run; the provenance keeps the later one in walk order.

**Arguments**:

- `pairs` - Pairs to group, as produced by walk_pairs.


**Returns**:

  Mapping from each duplicated job id to all its code paths.

<a id="sas_lineage.temporary"></a>

# temporary

Which libraries are temporary: the one place that says.

A table in one lives for its SAS session. A LIBNAME with `temp=yes` on an
SPD engine makes one too; only the run that read the LIBNAME knows it, and
marks the table `is_intermediate`.

<a id="sas_lineage.temporary.is_temporary"></a>

#### is\_temporary

```python
def is_temporary(libref: str) -> bool
```

Tells whether a libref names a temporary library.

**Arguments**:

- `libref` - The libref to check, in any letter case.


**Returns**:

  True when the libref names a temporary library.

<a id="sas_lineage.temporary.permanent_only"></a>

#### permanent\_only

```python
def permanent_only(document: dict) -> dict
```

Returns provenance with temporary-column trails removed.

Drops the trails that end in a temporary column and the Statements only
those trails use. provenance.json keeps them for `sas-trace`; every other
output is permanent only.

**Arguments**:

- `document` - The provenance document to filter.


**Returns**:

  A new document holding only the permanent trails and Statements.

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

Create the Flask app with its database and routes.

The database path comes from db_path, else the DB_PATH env var, else
lineage.db.

**Arguments**:

- `db_path` - Path to the lineage database. Overrides the DB_PATH env var
  when given.


**Returns**:

  The configured Flask application.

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



**Arguments**:

- `db` - Path to lineage.db. Falls back to the DB_PATH env var, then
  ./lineage.db.
- `port` - Port to serve on. Falls back to the FLASK_PORT env var, then
  5000.

<a id="sas_lineage.web_ui.views.flags"></a>

# flags

Flag dashboard: all flagged items grouped by reason for human review.

<a id="sas_lineage.web_ui.views.flags.flags"></a>

#### flags

```python
@flags_bp.route("/flags")
def flags() -> str
```

Shows all flags on a page, grouped by their reason.

Each reason gets its own group, so a reviewer can work through one kind of
flag at a time. The page also states the total number of flags.

**Returns**:

  The rendered HTML of the flags page, with flags grouped by reason and
  the total count.

<a id="sas_lineage.web_ui.views.lineage"></a>

# lineage

Reverse lineage view: pick source column, see all downstream MARTs.

<a id="sas_lineage.web_ui.views.lineage.lineage"></a>

#### lineage

```python
@lineage_bp.route("/lineage")
def lineage() -> str
```

Renders the mart columns a chosen source column feeds.

Takes the source column by id, or by name when that name is unambiguous,
and lists the non-intermediate mart columns it reaches, with the job and
step that carry each hop. When the name matches several columns or none has
been chosen, it shows the column picker instead.

**Returns**:

  HTML page with the lineage rows for the chosen column, or the column
  picker when no column is chosen yet or the name matches more than one
  column.

<a id="sas_lineage.web_ui.views.provenance"></a>

# provenance

Column provenance view: pick a MART column, see full upstream chain.

<a id="sas_lineage.web_ui.views.provenance.provenance"></a>

#### provenance

```python
@provenance_bp.route("/provenance")
def provenance() -> str
```

Shows the provenance chain for one mart column.

Lets a reader trace a column back to its source columns, optionally leaving
out intermediate tables. When a column name matches more than one column,
or none is given, the reader is shown a picker to choose from.

**Returns**:

  Rendered page of the column's lineage chain, or the column picker when
  no single column is identified.

<a id="sas_lineage.web_ui.db"></a>

# db

SQLite/Turso connection helper for the web UI.

<a id="sas_lineage.web_ui.db.get_connection"></a>

#### get\_connection

```python
def get_connection(db_path: Path) -> sqlite3.Connection
```

Opens a SQLite connection with named rows and foreign keys on.

Rows can be read by column name, and foreign key references are enforced on
every write made through the connection.

**Arguments**:

- `db_path` - Path to the SQLite database file to open.


**Returns**:

  An open connection to the database.

<a id="sas_lineage.web_ui.db.query"></a>

#### query

```python
def query(conn: sqlite3.Connection, sql: str,
          params: tuple = ()) -> list[dict]
```

Runs a SQL statement and returns every row as a dict.

**Arguments**:

- `conn` - Open connection to run the statement on.
- `sql` - SQL statement to execute, with ? placeholders for values.
- `params` - Values bound to the placeholders in sql, in order.


**Returns**:

  All result rows, each as a dict keyed by column name.

<a id="sas_lineage.web_ui.db.find_columns"></a>

#### find\_columns

```python
def find_columns(conn: sqlite3.Connection, name: str) -> list[dict]
```

Finds columns by name or table.name, case-insensitively.

A name containing a dot is split at its last dot, so the part before it
must match the table name and the part after it the column name. Matches
are ordered by library, table and column name.

**Arguments**:

- `conn` - Open connection to the metadata database.
- `name` - Column name, or table.name to also limit the table.


**Returns**:

  Matching columns, each as a dict with id, name, libref and table_name.

<a id="sas_lineage.models"></a>

# models

Canonical data model: mirrors provenance.json and the Turso schema.

<a id="sas_lineage.models.Layer"></a>

## Layer

```python
class Layer(StrEnum)
```

Data layer classification for SAS tables.

Each value names the layer a table sits in, from raw data to the mart.

<a id="sas_lineage.models.StepType"></a>

## StepType

```python
class StepType(StrEnum)
```

SAS step type that produced a lineage hop.

Each value names one kind of SAS step, or OTHER for any other step.

<a id="sas_lineage.models.UnmappableReason"></a>

## UnmappableReason

```python
class UnmappableReason(StrEnum)
```

Reason a column or step could not be fully resolved.

Each value says what is unsure about the column or step.

<a id="sas_lineage.models.Taking"></a>

## Taking

```python
class Taking(Enum)
```

How a step takes a value unchanged: a row of `inheritance.RULES`.

No file holds it, so it is no StrEnum.

<a id="sas_lineage.models.Taking.GONE"></a>

#### GONE

by a table that its job makes again before it is read

<a id="sas_lineage.models.NoStatementReason"></a>

## NoStatementReason

```python
class NoStatementReason(StrEnum)
```

Why a hop has no Statement.

Not an UnmappableReason, which says what is unsure about the hop itself.

<a id="sas_lineage.models.FlagReason"></a>

## FlagReason

```python
class FlagReason(StrEnum)
```

Every reason a Flag can carry: UnmappableReason plus metadata ones.

Each value names one thing a person should review.

<a id="sas_lineage.models.GapReason"></a>

## GapReason

```python
class GapReason(StrEnum)
```

Why a trail breaks at a Gap.

Each value names the reason the trail cannot go on past the Gap.

<a id="sas_lineage.models.Evidence"></a>

## Evidence

```python
class Evidence(StrEnum)
```

Where a lineage edge was derived from.

Each value names one source of evidence for the edge.

<a id="sas_lineage.models.Frequency"></a>

## Frequency

```python
class Frequency(StrEnum)
```

Inferred run cadence for a SAS job.

Each value names one how often the job runs.

<a id="sas_lineage.models.Table"></a>

## Table

```python
@dataclass
class Table()
```

A SAS dataset (libref.name) discovered during parsing.

Each table is one dataset, with its path and what is known about it.

<a id="sas_lineage.models.Table.description"></a>

#### description

What the table is, and in ``description_evidence`` who says so.

<a id="sas_lineage.models.Table.grain"></a>

#### grain

The columns whose values no two rows share.

<a id="sas_lineage.models.Table.grain_doubt"></a>

#### grain\_doubt

Why a data product has no grain.

<a id="sas_lineage.models.Table.is_exported"></a>

#### is\_exported

A step writes it out to a file.

<a id="sas_lineage.models.LibrefAlias"></a>

## LibrefAlias

```python
@dataclass
class LibrefAlias()
```

Two local tables behind different librefs on one resolved path.

The two tables are the same data, reached by two names.

<a id="sas_lineage.models.Kind"></a>

## Kind

```python
class Kind(StrEnum)
```

What a column means; `data_type` is what SAS stores.

Each value names one kind of content a column holds.

<a id="sas_lineage.models.Column"></a>

## Column

```python
@dataclass
class Column()
```

A column within a discovered SAS table.

Each column carries its name, type and the facts known about it.

<a id="sas_lineage.models.Column.nullable"></a>

#### nullable

False where a `not null` or primary key constraint says so.

<a id="sas_lineage.models.Column.ordinal"></a>

#### ordinal

1-based metadata column order; None when unknown.

<a id="sas_lineage.models.Column.generated_in"></a>

#### generated\_in

Jobs that make the column from nothing they read: a literal, a
counter, a generated key or the clock. The trail ends there.

<a id="sas_lineage.models.Column.format"></a>

#### format

The SAS format as written, such as ``DATE9.``.

<a id="sas_lineage.models.Column.format_evidence"></a>

#### format\_evidence

Where the format was seen, such as ``metadata_run``.

<a id="sas_lineage.models.Column.length"></a>

#### length

Bytes SAS stores.

<a id="sas_lineage.models.Column.label"></a>

#### label

The SAS label, without its quotes.

<a id="sas_lineage.models.Column.primary_key_position"></a>

#### primary\_key\_position

1-based place in the table's primary key; None outside it.

<a id="sas_lineage.models.Column.kind_evidence"></a>

#### kind\_evidence

Where the fact the kind rests on was seen: the type for CHAR, the
format otherwise.

<a id="sas_lineage.models.Column.stated_by_job"></a>

#### stated\_by\_job

``job_id``, ``fact`` and ``value`` of each job, for a fact that jobs
state differently and none is chosen.

<a id="sas_lineage.models.Column.seen"></a>

#### seen

What readers saw, for `column_types`; never written.

<a id="sas_lineage.models.Column.person_confirmed_in"></a>

#### person\_confirmed\_in

Jobs of `generated_in` that a person's answer put there.

<a id="sas_lineage.models.Flow"></a>

## Flow

```python
@dataclass
class Flow()
```

A DI flow named by the metadata run's existing output.

Each flow groups the jobs that run together.

<a id="sas_lineage.models.Trigger"></a>

## Trigger

```python
@dataclass
class Trigger()
```

What starts a job: type is time, file or dependency; raw text kept.

The raw text is kept as written, so the trigger can be shown as it was.

<a id="sas_lineage.models.Job"></a>

## Job

```python
@dataclass
class Job()
```

A SAS program (file stem) processed by the parser.

Each job reads and writes the tables named in its inputs and outputs.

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

A location with no path is a place in the job's own code.

<a id="sas_lineage.models.Statement"></a>

## Statement

```python
@dataclass
class Statement()
```

The whole DATA step or SQL statement that produced a hop.

Kept verbatim, but for blanked passwords.

<a id="sas_lineage.models.ChainStatement"></a>

## ChainStatement

```python
@dataclass
class ChainStatement()
```

One SAS statement of a hop's Statement chain.

Each link keeps the statement's text and where it sits in the code.

<a id="sas_lineage.models.LineageChain"></a>

## LineageChain

```python
@dataclass
class LineageChain()
```

One hop in the column-level lineage chain from source to MART.

Each hop links a mart column to the source column it is taken from.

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

<a id="sas_lineage.models.Gap"></a>

## Gap

```python
@dataclass
class Gap()
```

A hop missing from the trail.

It says where the trail breaks, why, and the tables the trail goes on to.
No `source_table_ids` means its end is unknown.

`column_id` is None when no column of the table is known.

<a id="sas_lineage.models.QualityRule"></a>

## QualityRule

```python
@dataclass
class QualityRule()
```

A data quality check extracted from a SAS job.

The rule keeps its name and definition as the job states them.

<a id="sas_lineage.models.Flag"></a>

## Flag

```python
@dataclass
class Flag()
```

An item that could not be fully parsed and needs human review.

The flag names the ref it is on, why, and a snippet of the code.

<a id="sas_lineage.models.ReconciliationResult"></a>

## ReconciliationResult

```python
@dataclass
class ReconciliationResult()
```

Summary of parser output vs Excel mapping reconciliation.

It counts the matches and lists each mismatch between the two sources.

<a id="sas_lineage.models.MetadataRunMeta"></a>

## MetadataRunMeta

```python
@dataclass
class MetadataRunMeta()
```

The metadata run behind this output; null when there was none.

It records when the run was extracted and when the output was last
modified.

<a id="sas_lineage.models.ProvenanceMeta"></a>

## ProvenanceMeta

```python
@dataclass
class ProvenanceMeta()
```

Metadata header written into every provenance.json output.

It says when the output was made, by which parser, and for which estate.

<a id="sas_lineage.models.Provenance"></a>

## Provenance

```python
@dataclass
class Provenance()
```

Root container for all lineage data emitted by the parser.

Each list holds one kind of record; the meta header describes them all.

<a id="sas_lineage.models.Provenance.to_dict"></a>

#### to\_dict

```python
def to_dict() -> dict
```

The document every output is built from, passwords blanked.

**Returns**:

  The provenance as a dict, with the fields that are empty or only
  used in memory left out.

<a id="sas_lineage.models.Provenance.to_json"></a>

#### to\_json

```python
def to_json(indent: int = 2) -> str
```

Serialise the provenance to JSON text.

**Arguments**:

- `indent` - The number of spaces each level of nesting is indented by.


**Returns**:

  The JSON text of the provenance from to_dict.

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

**Attributes**:

- `invariant` - The name of the broken invariant.
- `ref` - The ref id of the flag the violation is reported on.
- `detail` - A message saying what is broken.

<a id="sas_lineage.invariants.check_provenance"></a>

#### check\_provenance

```python
def check_provenance(p: dict) -> list[Violation]
```

Check the invariants that a provenance must satisfy.

**Arguments**:

- `p` - The provenance, as the `provenance.json` dict.


**Returns**:

  One Violation for each broken invariant, in check order.

<a id="sas_lineage.invariants.check_all"></a>

#### check\_all

```python
def check_all(p: dict) -> list[Violation]
```

Check every invariant, including those on the OpenLineage events.

Events are built only from a consistent provenance.

**Arguments**:

- `p` - The provenance, as the `provenance.json` dict.


**Returns**:

  One Violation for each broken invariant. The event checks are skipped
  when a structural check already failed.

<a id="sas_lineage.invariants.check_openlineage"></a>

#### check\_openlineage

```python
def check_openlineage(p: dict, events: list[dict]) -> list[Violation]
```

Check that each job's persistent stitched tables appear in its event.

Each job's persistent stitched tables appear in its event.

**Arguments**:

- `p` - The provenance, as the `provenance.json` dict.
- `events` - The OpenLineage job events built from the provenance.


**Returns**:

  One Violation for each table that a job reads or writes but its event
  does not list.

<a id="sas_lineage.invariants.to_flags"></a>

#### to\_flags

```python
def to_flags(violations: list[Violation]) -> list[Flag]
```

Turn violations into Flags, one Flag per ref.

One Flag per ref, as a flag id is (ref, reason).

**Arguments**:

- `violations` - The broken invariants to report.


**Returns**:

  One Flag per ref, whose context lists every violation on that ref.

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

**Attributes**:

- `job_id` - The id of the job that holds the step.
- `position` - The position of a code step in the job, or None.
- `meta_id` - The Id of a metadata step, or None.

<a id="sas_lineage.flag_refs.StepRef.__post_init__"></a>

#### \_\_post\_init\_\_

```python
def __post_init__() -> None
```

Check that a step has exactly one of a position or a Id.

**Raises**:

- `ValueError` - When both or neither of position and meta_id are set.

<a id="sas_lineage.flag_refs.ParsedRef"></a>

## ParsedRef

```python
@dataclass(frozen=True)
class ParsedRef()
```

A flag ref taken apart into its kind, its id and its step.

**Attributes**:

- `kind` - The kind of the ref, such as `column` or `step`.
- `id` - The id text after the colon.
- `step` - The step the ref names, when the kind is `step`.

<a id="sas_lineage.flag_refs.column_ref"></a>

#### column\_ref

```python
def column_ref(column_id: str) -> str
```

Return the ref of a column.

**Arguments**:

- `column_id` - The id of the column.


**Returns**:

  The ref of the column.

<a id="sas_lineage.flag_refs.table_ref"></a>

#### table\_ref

```python
def table_ref(table_id: str) -> str
```

Return the ref of a table.

**Arguments**:

- `table_id` - The id of the table.


**Returns**:

  The ref of the table.

<a id="sas_lineage.flag_refs.job_ref"></a>

#### job\_ref

```python
def job_ref(job_id: str) -> str
```

Return the ref of a job.

**Arguments**:

- `job_id` - The id of the job.


**Returns**:

  The ref of the job.

<a id="sas_lineage.flag_refs.flow_ref"></a>

#### flow\_ref

```python
def flow_ref(flow_id: str) -> str
```

Return the ref of a flow.

**Arguments**:

- `flow_id` - The id of the flow.


**Returns**:

  The ref of the flow.

<a id="sas_lineage.flag_refs.edge_ref"></a>

#### edge\_ref

```python
def edge_ref(hop_id: str) -> str
```

Return the ref of a hop.

**Arguments**:

- `hop_id` - The id of the hop.


**Returns**:

  The ref of the hop.

<a id="sas_lineage.flag_refs.mark_multi_source"></a>

#### mark\_multi\_source

```python
def mark_multi_source(edges: Iterable[LineageChain],
                      flags: Iterable[Flag]) -> None
```

Mark each hop into a column that may come from more than one table.

Say on each hop into a column that its column Flag says could come
from more than one table.

**Arguments**:

- `edges` - The hops to mark. Those into a doubted column are changed.
- `flags` - The Flags, among which the multi-source column Flags are.

<a id="sas_lineage.flag_refs.by_name_flags"></a>

#### by\_name\_flags

```python
def by_name_flags(edges: Iterable[LineageChain],
                  matches: Iterable[tuple[str, int, str]],
                  statements: Mapping[str, Statement]) -> list[Flag]
```

Flag each hop from a step that read an `%include`d file by its name.

A Flag on each hop from a step that read an `%include`d file found
by its name, or from a later one. `matches` are the program, line and
file of each. A hop of a macro, or one placed elsewhere, is flagged.

**Arguments**:

- `edges` - The hops to check.
- `matches` - The program, line and file of each `%include` found by name.
- `statements` - The statements of the program, by id.


**Returns**:

  One Flag per hop that reads a file found by its name.

<a id="sas_lineage.flag_refs.step_ref"></a>

#### step\_ref

```python
def step_ref(step: StepRef) -> str
```

Return the ref of a step, by position or by metadata Id.

**Arguments**:

- `step` - The step to name.


**Returns**:

  The ref as `step:<job>#<position>` or `step:<job>@<meta id>`.

<a id="sas_lineage.flag_refs.parse_ref"></a>

#### parse\_ref

```python
def parse_ref(ref: str) -> ParsedRef
```

Take a flag ref apart into its kind, its id and its step.

**Arguments**:

- `ref` - The ref to parse, as `<kind>:<id>`.


**Returns**:

  The kind and id of the ref, and its step when it is a step ref.


**Raises**:

- `ValueError` - When the ref or its step is malformed.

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



**Arguments**:

- `input_path` - The provenance.json that sas-parse wrote.
- `output` - A .json file that holds the array of events, or a
  directory that gets one file per job.

<a id="sas_lineage.openlineage.wraith_facets"></a>

# wraith\_facets

wraith_job and wraith_dataset facets: provenance OpenLineage lacks.

<a id="sas_lineage.openlineage.wraith_facets.FlagRouter"></a>

## FlagRouter

```python
class FlagRouter()
```

Index the flags by the job, table and column they land on.

<a id="sas_lineage.openlineage.wraith_facets.FlagRouter.__init__"></a>

#### \_\_init\_\_

```python
def __init__(provenance: dict) -> None
```

Indexes each flag of the provenance by where it lands.

A flag on a hop lands on the column that hop writes. A flag on a
flow lands on each job of that flow.

**Arguments**:

- `provenance` - The provenance document, with its flags and jobs.

<a id="sas_lineage.openlineage.wraith_facets.job_facet"></a>

#### job\_facet

```python
def job_facet(provenance: dict, job: dict, router: FlagRouter) -> dict
```

The wraith_job facet of one job: its triggers, flows and flags.

**Arguments**:

- `provenance` - The provenance document, with its meta and flows.
- `job` - The job the facet is for.
- `router` - The flags, indexed by the job they land on.


**Returns**:

  The facet, with the run id, flow and meta id where known.

<a id="sas_lineage.openlineage.wraith_facets.statements_facet"></a>

#### statements\_facet

```python
def statements_facet(provenance: dict, job: dict) -> dict | None
```

The job's Statements, each stored once, or None when it has none.

Transformations point at them by `statementId`, so the long text stays
out of the column lineage. Each Query alias also names its table as
SAS does, since a table id means nothing outside the provenance.

**Arguments**:

- `provenance` - The provenance document, with its tables and statements.
- `job` - The job whose Statements are wanted.


**Returns**:

  The facet with the job's Statements, or None when the job has none.

<a id="sas_lineage.openlineage.wraith_facets.JobTrails"></a>

## JobTrails

```python
class JobTrails()
```

What the trails of the columns a job writes say, for its facets.

<a id="sas_lineage.openlineage.wraith_facets.JobTrails.__init__"></a>

#### \_\_init\_\_

```python
def __init__(provenance: dict) -> None
```

Traces each column that a job writes to find its Gaps and trust.

Only permanent columns are traced. Their trails tell which columns
are generated, which rest on a person's answer, and which Gap breaks
which column.

**Arguments**:

- `provenance` - The provenance document, with its tables, columns,
  lineage_chain, gaps and flags.

<a id="sas_lineage.openlineage.wraith_facets.JobTrails.gaps_facet"></a>

#### gaps\_facet

```python
def gaps_facet(job_id: str) -> dict | None
```

The job's Gaps, or None when it has none.

Temporary tables are no datasets of the event, so each Gap also says
which permanent columns it breaks and which permanent tables are
behind it.

**Arguments**:

- `job_id` - The id of the job.


**Returns**:

  The wraith_gaps facet, or None when the job has no Gaps.

<a id="sas_lineage.openlineage.wraith_facets.DatasetFacets"></a>

## DatasetFacets

```python
class DatasetFacets()
```

The wraith_dataset facet of any table, as seen from one job.

<a id="sas_lineage.openlineage.wraith_facets.DatasetFacets.__init__"></a>

#### \_\_init\_\_

```python
def __init__(
    provenance: dict,
    job_id: str,
    router: FlagRouter,
    generated: frozenset[str] | set[str] = frozenset(),
    confirmed: frozenset[str] | set[str] = frozenset()
) -> None
```

Gathers the columns, evidence and flags that the job's tables show.

**Arguments**:

- `provenance` - The provenance document, with its tables, columns and
  lineage_chain.
- `job_id` - The id of the job the facets are seen from.
- `router` - The flags, indexed by the table and column they land on.
- `generated` - The ids of the columns the job makes from nothing.
- `confirmed` - The ids of the columns whose value rests on a person's
  answer.

<a id="sas_lineage.openlineage.wraith_facets.DatasetFacets.for_table"></a>

#### for\_table

```python
def for_table(table_id: str, written: bool = False) -> dict
```

The wraith_dataset facet of one table, as seen from this job.

Written tables list every column, the generated ones with no evidence.

**Arguments**:

- `table_id` - The id of the table.
- `written` - Whether the job writes the table.


**Returns**:

  The facet, with the table's flags, its fields and what is known
  of the table itself.

<a id="sas_lineage.openlineage.events"></a>

# events

Static OpenLineage JobEvents from provenance.json (ADR 0002).

<a id="sas_lineage.openlineage.events.build_job_events"></a>

#### build\_job\_events

```python
def build_job_events(provenance: dict) -> list[dict]
```

Builds one static JobEvent per job, with no run.

Only permanent tables and columns appear. Each job's inputs and outputs
come from its table edges, its metadata store and its column chains.

**Arguments**:

- `provenance` - The provenance document from sas-parse.


**Returns**:

  One JobEvent for each job, in the order of the jobs.

<a id="sas_lineage.openlineage.column_lineage"></a>

# column\_lineage

The OpenLineage ``columnLineage`` output-dataset facet (spec 68 §5).

<a id="sas_lineage.openlineage.column_lineage.build_facets"></a>

#### build\_facets

```python
def build_facets(provenance: dict, namespace: str,
                 producer: str) -> dict[str, dict[str, dict]]
```

Builds the columnLineage facet for each output dataset of each job.

Each lineage chain ends at a column of a kept table. Its routes from
the persistent source columns are grouped by job and then by the
dataset that holds the column they end at.

**Arguments**:

- `provenance` - The provenance document, with its tables, columns and
  lineage_chain rows.
- `namespace` - The OpenLineage namespace of the input datasets.
- `producer` - The producer URI written into each facet.


**Returns**:

  The facets, by job id and then by output dataset name.

<a id="sas_lineage.translator.data_step_order"></a>

# data\_step\_order

What a DATA step takes from other rows, as window functions.

`first.`, `last.`, `end=`, `lag`, `dif`, running totals, carried values and
a group's total, highest or lowest each become one column of a stage that
reads the step's input, in the order a sort left it. The step itself then
reads them as plain columns.

<a id="sas_lineage.translator.data_step_order.Rows"></a>

## Rows

```python
class Rows()
```

The helper columns of one step, and the order they rest on.

<a id="sas_lineage.translator.data_step_order.Rows.__init__"></a>

#### \_\_init\_\_

```python
def __init__(order: Order, keys: list[str]) -> None
```

Starts an empty set of helper columns.

The sort order and BY keys are kept so that every helper column is
built over the same groups.

**Arguments**:

- `order` - The sort order, as (column name, descending) pairs.
- `keys` - The BY variables, outermost first.

<a id="sas_lineage.translator.data_step_order.Rows.add"></a>

#### add

```python
def add(name: str, value: exp.Expression, why: str) -> exp.Column
```

Adds a helper column and returns a reference to it.

A repeated name gets a numeric suffix. The reason is noted on the
value, and the new column is stamped with the chain of the value it
stands for.

**Arguments**:

- `name` - The wanted name of the helper column.
- `value` - The expression the helper column holds.
- `why` - The SAS reason for the column, kept as a note on the value.


**Returns**:

  A column reference to the added helper column.

<a id="sas_lineage.translator.data_step_order.Rows.edge"></a>

#### edge

```python
def edge(key: str, last: bool) -> exp.Column
```

Returns the `first.` or `last.` flag of a BY key.

The flag is 1 on the first or last row of the group of this key and its
outer keys, otherwise 0.

**Arguments**:

- `key` - The BY variable whose group edge is flagged.
- `last` - True for the `last.` flag, False for the `first.` flag.


**Returns**:

  A column reference that is 1 on the group edge, otherwise 0.

<a id="sas_lineage.translator.data_step_order.Rows.last_row"></a>

#### last\_row

```python
def last_row(variable: str) -> exp.Column
```

Returns the `end=` flag, 1 on the last row.

**Arguments**:

- `variable` - The variable named in the `end=` option.


**Returns**:

  A column reference that is 1 on the last row of the table,
  otherwise 0.

<a id="sas_lineage.translator.data_step_order.Rows.group_sum"></a>

#### group\_sum

```python
def group_sum(value: exp.Expression, start: exp.Expression, key: str | None,
              name: str, skips: bool) -> exp.Column
```

Returns a helper column with the group's total.

The total is held by the last row of the group, or of the table when
there is no key. A missing value either adds nothing or leaves the
total missing.

**Arguments**:

- `value` - The expression to total.
- `start` - The starting value the total is added to.
- `key` - The BY variable whose groups are totalled, or None for the
  whole table.
- `name` - The name of the SAS variable the total is for.
- `skips` - True if a missing value adds nothing; False if it leaves the
  total missing.


**Returns**:

  A column reference to the total helper column.

<a id="sas_lineage.translator.data_step_order.Rows.group_extreme"></a>

#### group\_extreme

```python
def group_extreme(value: exp.Expression,
                  key: str | None,
                  name: str,
                  lowest: bool,
                  skips: bool = False,
                  start: exp.Expression | None = None) -> exp.Column
```

Returns a helper with the group's max or min.

A missing value is below every number: it never becomes the highest,
and once it is the lowest nothing replaces it.

**Arguments**:

- `value` - The expression whose highest or lowest value is kept.
- `key` - The BY variable whose groups are compared, or None for the
  whole table.
- `name` - The name of the SAS variable the extreme is for.
- `lowest` - True for the lowest value, False for the highest.
- `skips` - True to pass over missing values, as SAS max and min do.
- `start` - One more value to compare with, or None for none.


**Returns**:

  A column reference to the extreme helper column.

<a id="sas_lineage.translator.data_step_order.Rows.lag"></a>

#### lag

```python
def lag(value: exp.Expression, back: int, name: str) -> exp.Column
```

Returns a helper with the value from earlier rows.

**Arguments**:

- `value` - The expression whose earlier value is kept.
- `back` - How many rows back to look.
- `name` - The name of the SAS variable that is lagged.


**Returns**:

  A column reference to the lagged helper column.

<a id="sas_lineage.translator.data_step_order.Rows.total"></a>

#### total

```python
def total(value: exp.Expression, start: exp.Expression, key: str | None,
          name: str) -> exp.Column
```

Returns a running-total helper for a sum statement.

The total restarts for each group of the key. A missing value adds
nothing.

**Arguments**:

- `value` - The expression added to the running total.
- `start` - The starting value the running total is added to.
- `key` - The BY variable whose groups restart the total, or None for
  the whole table.
- `name` - The name of the SAS variable the total is for.


**Returns**:

  A column reference to the running-total helper column.

<a id="sas_lineage.translator.data_step_order.Rows.carried"></a>

#### carried

```python
def carried(value: exp.Expression, key: str, name: str) -> exp.Column
```

Returns a helper keeping a group's first value.

The value set on the first row of the group is kept on every row of
that group.

**Arguments**:

- `value` - The expression whose first-row value is kept.
- `key` - The BY variable whose group keeps the value.
- `name` - The name of the SAS variable that is kept.


**Returns**:

  A column reference to the kept-value helper column.

<a id="sas_lineage.translator.data_step_order.Rows.stage"></a>

#### stage

```python
def stage(source: exp.Expression, where: list) -> exp.Select
```

Selects the source with helper columns beside it.

**Arguments**:

- `source` - The table or query the helper columns are added to.
- `where` - Conditions joined with AND for the WHERE clause, or an empty
  list for none.


**Returns**:

  A SELECT over the source with the helper columns added.

<a id="sas_lineage.translator.one_value"></a>

# one\_value

Where an unknown macro value can only be one value of an expression.

It is for the lineage reading.

The value is text and may hold anything: a list of names, a whole clause, a
table. It is taken as one value only inside the quotes of an expression, or
between an operator and what can end a term.

<a id="sas_lineage.translator.one_value.stand_for"></a>

#### stand\_for

```python
def stand_for(name: str, head: str, tail: str, quoted: bool) -> str | None
```

Text a macro variable reference stands for, or None.

A macro variable's value at a step comes from the code, not the log. This
works out the text the code gives a reference and gives up when the code
leaves its value open.

**Arguments**:

- `name` - The macro variable name, without the ampersand.
- `head` - The code before the reference, as worked out so far.
- `tail` - The source after the reference.
- `quoted` - Whether the reference sits inside double quotes.


**Returns**:

  The text to substitute for the reference, or None where it may take
  more than one value.

<a id="sas_lineage.translator.refused"></a>

# refused

The one way a translation step says "not with certainty".

Lineage asks less than dbt: which columns an expression reads, not what it
computes. `for_columns` marks a second reading of a step that was refused,
made only to learn that. In it the readers keep going where a reason
concerns the value or the rows and not the columns: such a reason is given
with `refuse`, and a reason that leaves the columns unknown with
`raise Refused`. The tree of such a reading is never SQL to run.

<a id="sas_lineage.translator.refused.lineage_reading"></a>

#### lineage\_reading

```python
@contextmanager
def lineage_reading(on: bool) -> Iterator[None]
```

Sets whether a program is read for its columns only.

**Arguments**:

- `on` - True where a program is read for its columns and never for its SQL.


**Yields**:

  None, while the block runs with lineage reading set as given.

<a id="sas_lineage.translator.refused.for_lineage"></a>

#### for\_lineage

```python
def for_lineage() -> bool
```

Reports whether lineage reading is on.

**Returns**:

  True where the program is read for its columns, not its SQL.

<a id="sas_lineage.translator.refused.Refused"></a>

## Refused

```python
class Refused(Exception)
```

SAS text that has no certain SQL form.

The message is the reason a Stub carries. It names what was met, such as a
function.

<a id="sas_lineage.translator.refused.UnknownOption"></a>

## UnknownOption

```python
class UnknownOption(Refused)
```

An option the reader does not know, on a step that writes tables.

It may name one more table. The reason says so.

<a id="sas_lineage.translator.refused.UnknownOption.__str__"></a>

#### \_\_str\_\_

```python
def __str__() -> str
```

Appends a warning that the listed tables may be incomplete.

**Returns**:

  The base message followed by a note that the tables may be
  incomplete.

<a id="sas_lineage.translator.refused.for_columns"></a>

#### for\_columns

```python
@contextmanager
def for_columns() -> Iterator[None]
```

Marks a block as asking for columns only.

**Yields**:

  None, while the block runs with only columns asked for.

<a id="sas_lineage.translator.refused.only_columns"></a>

#### only\_columns

```python
def only_columns() -> bool
```

Reports whether only the columns are asked for.

**Returns**:

  True inside a for_columns block.

<a id="sas_lineage.translator.refused.refuse"></a>

#### refuse

```python
def refuse(reason: str) -> None
```

Raises Refused unless only the columns are asked for.

**Arguments**:

- `reason` - Why the request cannot be met.


**Raises**:

- `Refused` - When only the columns are not asked for.

<a id="sas_lineage.translator.columns"></a>

# columns

Which columns a `SELECT` needs of each table, and which are text.

Staging lists exactly these.

<a id="sas_lineage.translator.columns.source_tables"></a>

#### source\_tables

```python
def source_tables(tree: exp.Select) -> list[exp.Table]
```

Lists the stored tables a query reads, skipping CTE names.

A CTE name used as a bare table reference is a read of that CTE, not of a
stored table, so it is dropped.

**Arguments**:

- `tree` - Parsed query whose table reads are wanted.


**Returns**:

  Table nodes for each read in the query that is not a bare CTE
  reference.

<a id="sas_lineage.translator.columns.needed"></a>

#### needed

```python
def needed(tree: exp.Select, table: exp.Table, count: int) -> tuple
```

Columns a query reads from one table, and which are text.

The column list is None when every column is needed or the code does not
show which ones are.

**Arguments**:

- `tree` - Parsed query that reads the table.
- `table` - Table whose columns are wanted, matched by alias or name.
- `count` - Number of tables the query reads, used to judge unqualified
  columns.


**Returns**:

  A tuple of the column names read, or None for all, and a frozenset of
  the names proven to hold text.

<a id="sas_lineage.translator.columns.proves_text"></a>

#### proves\_text

```python
def proves_text(column: exp.Column) -> bool
```

Tells whether a column is proven to hold text.

The column is text when the query compares it to a string literal, tests it
against string literals, or passes it to a text function.

**Arguments**:

- `column` - Column reference to check, with its surrounding expression as
  parent.


**Returns**:

  True when the surrounding expression shows the column holds text,
  otherwise False.

<a id="sas_lineage.translator.log_check"></a>

# log\_check

A SAS log checked against the macro work, when there is one.

The log is read from the documented MPRINT, MLOGIC and SYMBOLGEN lines. It
never changes what a model says. A statement the log shows that the
worked-out code does not make, a variable the log resolved to another
value, or a log line that cannot be read becomes a flag on the program's
steps. A value the code cannot give (one that came from data) is added to
the Stub that needs it as evidence, never written into a model, since it
would be wrong on the next run.

<a id="sas_lineage.translator.log_check.Log"></a>

## Log

```python
@dataclass
class Log()
```

What a log says: executed `statements` and lines it cannot read.

`statements` are the executed statements from the MPRINT lines.
`unreadable` is `(line number, text)` for each line of a documented form
that does not fit it. `wrapped` is the line number of each MPRINT line the
log cut off. Such a line does not end its statement, and what follows is
not the next line of the macro log.

<a id="sas_lineage.translator.log_check.numbered_lines"></a>

#### numbered\_lines

```python
def numbered_lines(text: str) -> Iterator[tuple[int, str]]
```

Yields each line of text with its line number.

A page break (form feed) splits a line but does not number one.

**Arguments**:

- `text` - The text to split into lines.


**Yields**:

  Each line number and the text of that line.

<a id="sas_lineage.translator.log_check.read_log"></a>

#### read\_log

```python
def read_log(text: str) -> Log
```

Parses SAS log text into statements and macro values.

**Arguments**:

- `text` - The full text of a SAS log.


**Returns**:

  The parsed log: the statements run, the macro variable values seen, the
  %LET names, the lines that could not be read, and the numbers of
  wrapped lines.

<a id="sas_lineage.translator.log_check.Made"></a>

## Made

```python
@dataclass
class Made()
```

A worked-out statement: its text, its source and what to show.

Its normal text is a pattern when it holds the run clock.

<a id="sas_lineage.translator.log_check.Made.matches"></a>

#### matches

```python
def matches(normal: str) -> bool
```

Tells whether a normalised statement matches this one.

**Arguments**:

- `normal` - The normalised statement to test.


**Returns**:

  True when normal fully matches the pattern, or equals the text when
  there is no pattern.

<a id="sas_lineage.translator.log_check.check"></a>

#### check

```python
def check(program: Program,
          source: str,
          log: Log,
          library: object | None = None,
          known: KnownPasswords | None = None) -> Program
```

Flags program's steps where the log and code disagree.

Also adds what the log knows of a value from data to its Stubs.

**Arguments**:

- `program` - The program whose steps are checked.
- `source` - The SAS source text.
- `log` - The parsed log of the run.
- `library` - The library the program belongs to, if any.
- `known` - The known passwords, used to blank secrets.


**Returns**:

  The program, with its steps and log flags updated.

<a id="sas_lineage.translator.log_check.WithLogs"></a>

## WithLogs

```python
class WithLogs()
```

A reader that checks each program against its log, when it has one.

It is a class, so it can be sent to the reading process.

<a id="sas_lineage.translator.log_check.WithLogs.__init__"></a>

#### \_\_init\_\_

```python
def __init__(logs: dict[str, str],
             reader: Reader = read_program,
             library: object | None = None,
             known: KnownPasswords | None = None) -> None
```

Sets up the checker's logs, reader, library and passwords.

**Arguments**:

- `logs` - The log text for each file, by file name.
- `reader` - Reads a program from its file name and source.
- `library` - The library used to find each program's own macros.
- `known` - The known passwords, used to blank secrets.

<a id="sas_lineage.translator.log_check.WithLogs.__call__"></a>

#### \_\_call\_\_

```python
def __call__(file: str, source: str) -> Program
```

Reads a program and checks it against its log, if any.

A program with no log, or one that failed to read, is returned as read.

**Arguments**:

- `file` - The file name of the program.
- `source` - The SAS source text of the program.


**Returns**:

  The program as read, checked against its log when there is one.

<a id="sas_lineage.translator.data_step_totals"></a>

# data\_step\_totals

A kept value that only the last row of a group, or of the table, shows.

`total = total + x`, `if x > top then top = x` (or `<`), `top = max(top, x)`
(or `min`) and, with `end=`, a sum statement become one aggregate over the
whole group. That is right on
the last row only, so every row the step writes has to be that one. It does
not depend on how rows that tie are ordered.

Nor does a sum statement, where every row written is the last of a by group.

Anything else is left to the caller, which refuses it.

<a id="sas_lineage.translator.data_step_totals.Totals"></a>

## Totals

```python
class Totals()
```

Tracks the totals and held values of one DATA step.

Records which helper columns restart at which BY variable, and whether the
step's output depends on which row is last.

<a id="sas_lineage.translator.data_step_totals.Totals.__init__"></a>

#### \_\_init\_\_

```python
def __init__() -> None
```

Starts with no end=, gate or claim recorded.

<a id="sas_lineage.translator.data_step_totals.Totals.holds"></a>

#### holds

```python
def holds(key: str) -> bool
```

Whether key is a variable this step totals or holds.

**Arguments**:

- `key` - the lowercased variable name


**Returns**:

  True when key is totalled or held by this step.

<a id="sas_lineage.translator.data_step_totals.Totals.check"></a>

#### check

```python
def check(snapshots: list, by: list[str]) -> None
```

Every row written is the last one of what was totalled.

Chooses the gate that each output must filter on, and refuses when an
output does not carry it.

**Arguments**:

- `snapshots` - the outputs written from the step, each with its filters
- `by` - the BY variables of the step, in order


**Raises**:

- `Refused` - when a total or held value is written off the last row of
  its group, or end= is used for anything but a total on the last
  row

<a id="sas_lineage.translator.data_step_totals.Totals.look_at"></a>

#### look\_at

```python
def look_at(query: exp.Select) -> None
```

Marks the step unsettled if an output reads other columns.

The query is one output: its rows are chosen by WHERE and its columns
are listed. Running-order columns are allowed.

**Arguments**:

- `query` - one SELECT written for an output

<a id="sas_lineage.translator.data_step_totals.Totals.drop_unneeded_test"></a>

#### drop\_unneeded\_test

```python
def drop_unneeded_test(unique: list) -> None
```

Drops the no-ties claim when the gate settles the output.

If the output is not settled by a gate, and the row order is not
settled, the step cannot be translated.

**Arguments**:

- `unique` - the claims still to be proven, changed in place


**Raises**:

- `Refused` - when the row order is not settled and more than a total is
  written from the last row

<a id="sas_lineage.translator.data_step_totals.last_row"></a>

#### last\_row

```python
def last_row(run: data_step_sql.Run, name: str) -> None
```

Sets end=name to 1 on the last row, outside the output.

The variable is not a column of the output.

**Arguments**:

- `run` - the step being translated
- `name` - the end= variable name

<a id="sas_lineage.translator.data_step_totals.added"></a>

#### added

```python
def added(run: data_step_sql.Run, item: p.Assign) -> bool
```

Turns `total = total + x` into a running sum.

The total is missing from the first missing x on, as SAS does.

**Arguments**:

- `run` - the step being translated
- `item` - the sum assignment statement


**Returns**:

  True when the statement was taken as a sum, else False.

<a id="sas_lineage.translator.data_step_totals.held"></a>

#### held

```python
def held(run: data_step_sql.Run, item: p.If) -> bool
```

Turns a held max or min test into a group extreme.

Handles `if x > top then top = x`, or `<`, where `top` starts from the `x`
of the group's first row.

**Arguments**:

- `run` - the step being translated
- `item` - the IF statement


**Returns**:

  True when the statement was taken as a group extreme, else False.

<a id="sas_lineage.translator.data_step_totals.picked"></a>

#### picked

```python
def picked(run: data_step_sql.Run, item: p.Assign) -> bool
```

Turns top = max(top, x), or min, into a running extreme.

Both max and min skip a missing value.

**Arguments**:

- `run` - the step being translated
- `item` - the assignment statement


**Returns**:

  True when the statement was taken as an extreme, else False.

<a id="sas_lineage.translator.data_step_totals.summed"></a>

#### summed

```python
def summed(run: data_step_sql.Run, name: str, value: exp.Expression,
           start: exp.Expression, group: str | None) -> None
```

Adds a sum statement's value to a column in an end= step.

**Arguments**:

- `run` - the step being translated
- `name` - the variable being summed
- `value` - the expression added on each row
- `start` - the value the sum starts from
- `group` - the BY variable the sum restarts at, or None

<a id="sas_lineage.translator.tokens"></a>

# tokens

SAS text to tokens. The only module that imports `sas-lexer`.

<a id="sas_lineage.translator.tokens.Tok"></a>

## Tok

```python
@dataclass(frozen=True)
class Tok()
```

One lexed token: its kind, source text, and position.

Hidden is true for tokens on a channel other than the default, such as
comments.

<a id="sas_lineage.translator.tokens.Tok.is_semicolon"></a>

#### is\_semicolon

```python
@property
def is_semicolon() -> bool
```

True when this token is a statement-ending semicolon.

**Returns**:

  Whether the token kind is SEMI.

<a id="sas_lineage.translator.tokens.lex"></a>

#### lex

```python
def lex(source: str) -> list[Tok]
```

Lists every token of a SAS program, hidden ones too.

Never raises: source the lexer cannot read gives an empty list.

**Arguments**:

- `source` - The SAS program text to tokenise.


**Returns**:

  Every token in source order, hidden ones included, or an empty list on
  failure.

<a id="sas_lineage.translator.tokens.unclosed"></a>

#### unclosed

```python
def unclosed(source: str) -> tuple[str, int] | None
```

Finds a comment or quote the source leaves open.

Never raises: source the lexer cannot read gives None.

**Arguments**:

- `source` - The SAS program text to check.


**Returns**:

  A pair of the kind, comment or quote, and the line where it opens, or
  None when every comment and quote closes.

<a id="sas_lineage.translator.table_options"></a>

# table\_options

Data set options after a PROC SQL table, for lineage.

Example: `from t(keep=a where=(b))`.

`to_sql` cannot read them, so each table that has them is taken out of the
SAS text first and put back into the SQL as what a DATA step would read.

<a id="sas_lineage.translator.table_options.lift"></a>

#### lift

```python
def lift(text: str) -> tuple[str, dict[str, str]]
```

Swaps tables with read options for stand-in names.

Tables whose options are not read stay as they were, to be refused.

**Arguments**:

- `text` - The SQL text to rewrite.


**Returns**:

  The text with each readable table replaced by a stand-in name, and a
  map from each stand-in name to the SQL it stands for.

<a id="sas_lineage.translator.table_options.put"></a>

#### put

```python
def put(sql: str, relations: dict[str, str]) -> str
```

Puts back the SQL each stand-in name stands for.

**Arguments**:

- `sql` - The SQL text holding stand-in names.
- `relations` - Map from each stand-in name to the SQL it stands for.


**Returns**:

  The SQL with each stand-in name replaced by the SQL it stands for.

<a id="sas_lineage.translator.table_options.closing"></a>

#### closing

```python
def closing(bare: str, opened: int) -> int | None
```

Finds the index of the parenthesis closing one.

**Arguments**:

- `bare` - The SQL text with hidden spans already blanked out.
- `opened` - Index in bare of the opening parenthesis.


**Returns**:

  Index of the matching closing parenthesis, or None if it never closes.

<a id="sas_lineage.translator.table_options.column_options"></a>

#### column\_options

```python
def column_options(table: str, options: str) -> dataset_options.DataSet | None
```

Data set for a table's options that change its columns.

**Arguments**:

- `table` - Name of the table the options apply to.
- `options` - Text of the data set options inside the parentheses.


**Returns**:

  The data set for table with only the options that change its columns,
  or None when no option changes them.


**Raises**:

- `Refused` - Raised when the options cannot be split or an option is not
  read.

<a id="sas_lineage.translator.sas_rows"></a>

# sas\_rows

Changes to an expression tree where SAS gives other rows than SQL.

Nothing here knows PROC SQL: it takes any `sqlglot` tree, so the DATA step
reader and `proc sort`'s `where` call `apply` too. SAS's rules:

- A missing number is lower than every number and equal to another missing
  one, and a comparison is always true or false, never unknown.
- A blank text is missing, and a missing text is NULL everywhere: staging
  writes it so, and a text a query makes follows the same rule. Trailing
  blanks do not count in a comparison.
- Dividing by zero gives a missing value, not infinity.
- `sum`, `max` and `min` over several columns skip missing values.
- Missing values sort first.

Each rule is one entry of `RULES`. Where a rewrite changes the rows, a short
comment says so, above the clause it sits in. Where SQL already gives
SAS's rows, nothing is added.

<a id="sas_lineage.translator.sas_rows.apply"></a>

#### apply

```python
def apply(tree: exp.Expression) -> exp.Expression
```

Returns a copy of the query that keeps SAS's row meaning.

Raises Refused for a function with no certain SQL form, naming it. Where
only the columns are asked for, the rows do not matter, so the copy is
returned as it is.

**Arguments**:

- `tree` - The query to copy. It is not changed.


**Returns**:

  A copy of the query, rewritten to give SAS's rows.

<a id="sas_lineage.translator.sas_rows.Types"></a>

## Types

```python
class Types()
```

What the tree proves about its columns, and what it leaves unknown.

A column compared with a number or added up is a number. It also knows
every name the query uses, since this is the one place where the whole
query is in view, so that a name a rule makes never hides one of them.

<a id="sas_lineage.translator.sas_rows.Types.__init__"></a>

#### \_\_init\_\_

```python
def __init__(tree: exp.Expression) -> None
```

Records what the query proves about its names and types.

Collects the column names the query uses, and those it proves to be
numbers, text or dates, so later rewrites can rely on them.

**Arguments**:

- `tree` - The parsed query whose columns and comparisons are read.

<a id="sas_lineage.translator.sas_rows.Types.is_date"></a>

#### is\_date

```python
def is_date(node: exp.Expression) -> bool
```

Whether a node is a date by its column or its kind.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True where the node is known to be a date.

<a id="sas_lineage.translator.sas_rows.Types.made"></a>

#### made

```python
def made(base: str, *, each_time: bool = False) -> str
```

Picks a name for a rule's addition the query does not use.

A name for something a rule adds: base, or base_2, base_3 and so on
where the query uses it. The same name each time it is asked for, or
with each_time a new one, base_1 first.

**Arguments**:

- `base` - The name to start from.
- `each_time` - When true, a new name on every call, starting at base_1.


**Returns**:

  A name the query does not use, kept the same for repeat requests
  unless each_time is set.

<a id="sas_lineage.translator.sas_rows.Types.is_number"></a>

#### is\_number

```python
def is_number(node: exp.Expression) -> bool
```

Whether a node is known to be a number.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True where the node is known to be numeric.

<a id="sas_lineage.translator.sas_rows.Types.is_text"></a>

#### is\_text

```python
def is_text(node: exp.Expression) -> bool
```

Whether the query proves a node is text.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True where the query proves node is text: a text typed in, a column
  compared with one, or what a text function gives.

<a id="sas_lineage.translator.sas_rows.Types.not_null"></a>

#### not\_null

```python
def not_null(node: exp.Expression) -> bool
```

Whether a node is never missing.

A blank text is missing, so a coalesce that ends in one can still be.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True where the node is never missing.

<a id="sas_lineage.translator.sas_rows._Know"></a>

## \_Know

```python
class _Know()
```

What a builder in `sas_functions` may ask: the query's types.

It also has a place to say where SAS differs, at the call.

<a id="sas_lineage.translator.sas_rows._Know.__init__"></a>

#### \_\_init\_\_

```python
def __init__(types: Types, call: exp.Expression) -> None
```

Holds the type knowledge and the call being translated.

**Arguments**:

- `types` - What the query proves about its columns.
- `call` - The function call being translated, which notes are attached
  to.

<a id="sas_lineage.translator.sas_rows._Know.is_number"></a>

#### is\_number

```python
def is_number(node: exp.Expression) -> bool
```

Whether the type knowledge takes a node as a number.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True where the query proves the node is a number.

<a id="sas_lineage.translator.sas_rows._Know.is_text"></a>

#### is\_text

```python
def is_text(node: exp.Expression) -> bool
```

Whether the type knowledge takes a node as text.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True where the query proves the node is text.

<a id="sas_lineage.translator.sas_rows._Know.is_date"></a>

#### is\_date

```python
def is_date(node: exp.Expression) -> bool
```

Whether the type knowledge takes a node as a date.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True where the node is known to be a date.

<a id="sas_lineage.translator.sas_rows._Know.not_null"></a>

#### not\_null

```python
def not_null(node: exp.Expression) -> bool
```

Whether the type knowledge takes a node as never missing.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True where the node is never missing.

<a id="sas_lineage.translator.sas_rows._Know.note"></a>

#### note

```python
def note(text: str) -> None
```

Attaches a note to the call being translated.

**Arguments**:

- `text` - The note to attach.

<a id="sas_lineage.translator.sas_rows.joins_padded_text"></a>

#### joins\_padded\_text

```python
def joins_padded_text(tree: exp.Expression) -> bool
```

Tells whether a join adds text after unsettled padding.

True where `||` is followed by more text after a value whose padding the
code does not settle: a column, or `upcase`, `substr`, `coalesce` and the
like of one. A written-out text and `trim` are certain, and the last
value's padding is trailing, which does not count.

**Arguments**:

- `tree` - The query to check.


**Returns**:

  True where unsettled padding is followed by more joined text.

<a id="sas_lineage.translator.sas_rows.mixes_dates_and_datetimes"></a>

#### mixes\_dates\_and\_datetimes

```python
def mixes_dates_and_datetimes(tree: exp.Expression) -> bool
```

Tells whether the code compares dates with datetimes.

True where the code itself shows a date beside a datetime: in one
comparison, `between` or `in`, or against one column. A date is a date
literal, `today()` or `datepart()`; a datetime is a datetime literal,
`datetime()` or `dhms()`. A column that is only said to be a date, or a
datetime, elsewhere is not known to be either.

**Arguments**:

- `tree` - The query to check.


**Returns**:

  True where the code shows a date beside a datetime.

<a id="sas_lineage.translator.sas_rows.note"></a>

#### note

```python
def note(node: exp.Expression, text: str) -> None
```

Adds a comment once above the clause a node sits in.

The comment goes on the enclosing where, having or join clause, or on the
query when the node is a select. The same text is never added twice.

**Arguments**:

- `node` - The expression or select the comment is about.
- `text` - The comment text to add.

<a id="sas_lineage.translator.sas_rows.equal_with_missing"></a>

#### equal\_with\_missing

```python
def equal_with_missing(a: exp.Expression, b: exp.Expression, *,
                       join_key: bool) -> tuple[exp.Expression, str]
```

Compares values so two missing values count as equal.

join_key says the condition is a top-level and part of a join's on, of a
where over a comma join, or of a subquery's where that matches its own
table with the outer query's: the places where NULL and false both drop the
row. There it is (a = b or (a is null and b is null)), which BigQuery runs
as a hash join, where is not distinct from compares every pair of rows and
a full join is refused; however long the keys are, and whether or not their
columns say a table. Only two columns known to be of one table keep is not
distinct from. Anywhere else the first form gives NULL instead of false for
a missing side, so it is a is not distinct from b. Merge and hash look-ups
call this with join_key=True for each key of their join.

**Arguments**:

- `a` - The left-hand value.
- `b` - The right-hand value.
- `join_key` - True where the condition is a join key, with NULL and false
  both dropping the row.


**Returns**:

  The comparison expression and a comment on how SAS treats its missing
  values.

<a id="sas_lineage.translator.sas_rows.all_columns"></a>

#### all\_columns

```python
def all_columns(
        tree: exp.Expression) -> Iterator[tuple[exp.Expression, exp.Column]]
```

Yields each column a tree reads, even where SQL hides it.

A column that a rewrite replaced with TRUE or FALSE is still reported, with
the constant that replaced it as its place.

**Arguments**:

- `tree` - The expression tree to read.


**Yields**:

  Pairs of (place, column), where place is the node the column sits at,
  or the TRUE or FALSE that replaced it.

<a id="sas_lineage.translator.proc_parts"></a>

# proc\_parts

What the readers of `proc sort`, `means`, `freq` and `append` share.

A PROC block is split into its header options and statements. There is also an
answer for a PROC that only prints.

<a id="sas_lineage.translator.proc_parts.Part"></a>

## Part

```python
@dataclass(frozen=True)
class Part()
```

One PROC statement: its first word, its rest, and the statement.

The rest is given without comments and the closing semicolon.

<a id="sas_lineage.translator.proc_parts.Proc"></a>

## Proc

```python
@dataclass(frozen=True)
class Proc()
```

`options` are the header's, in order, as `(name, value or None)`.

<a id="sas_lineage.translator.proc_parts.Proc.option"></a>

#### option

```python
def option(name: str) -> str | None
```

Returns the value of a named option, or None.

**Arguments**:

- `name` - The option name to look up.


**Returns**:

  The value of the first option with that name, or None if absent.

<a id="sas_lineage.translator.proc_parts.Proc.has"></a>

#### has

```python
def has(name: str) -> bool
```

Tells whether an option is present.

**Arguments**:

- `name` - The option name to look for.


**Returns**:

  True if an option with that name is set, as a flag or with a value.

<a id="sas_lineage.translator.proc_parts.Proc.all"></a>

#### all

```python
def all(word: str) -> list[Part]
```

Returns every part of the PROC with the given word.

**Arguments**:

- `word` - The statement word to match, in lowercase.


**Returns**:

  The matching parts in order, possibly empty.

<a id="sas_lineage.translator.proc_parts.without_comments"></a>

#### without\_comments

```python
def without_comments(text: str) -> str
```

Returns the text with comments blanked out, layout kept.

**Arguments**:

- `text` - The SAS source to strip of comments.


**Returns**:

  The text, with each comment turned into one space.

<a id="sas_lineage.translator.proc_parts.parse_proc"></a>

#### parse\_proc

```python
def parse_proc(block: Block) -> Proc
```

Reads a PROC block into its header and statement parts.

Statements that do nothing, and global statements when tracing lineage, are
skipped.

**Arguments**:

- `block` - The block that starts with a PROC statement.


**Returns**:

  The PROC header and its parts, with quiet statements left out.

<a id="sas_lineage.translator.proc_parts.options_of"></a>

#### options\_of

```python
def options_of(text: str) -> tuple[tuple[str, str | None], ...]
```

Returns the options of a PROC-style statement.

Works for statements written like a PROC, such as the APPEND statement of
PROC DATASETS.

**Arguments**:

- `text` - The statement text that follows its leading keyword.


**Returns**:

  The options as (name, value) pairs, with value None for a flag.

<a id="sas_lineage.translator.proc_parts.names"></a>

#### names

```python
def names(text: str, what: str) -> list[str]
```

Returns the plain variable names in a text.

A range or special list such as _numeric_ is refused. Only the columns of a
numbered range are expanded when only columns are asked for.

**Arguments**:

- `text` - The list of variable names to read.
- `what` - What the list is, for the error message.


**Returns**:

  The variable names in order.


**Raises**:

- `Refused` - A word is not a plain variable name, or is a special list.

<a id="sas_lineage.translator.proc_parts.only_prints"></a>

#### only\_prints

```python
def only_prints(block: Block) -> Result
```

Lists a printing PROC that writes no table as untranslated.

**Arguments**:

- `block` - The block of the printing PROC.


**Returns**:

  A Result listing the block's statements as untranslated, marked with
  the printing reason.

<a id="sas_lineage.translator.proc_parts.unhandled"></a>

#### unhandled

```python
def unhandled(proc: Proc, handled: set[str], what: str) -> None
```

Refuses the first PROC statement that is not handled.

**Arguments**:

- `proc` - The PROC whose statements are checked.
- `handled` - The statement words the caller translates.
- `what` - What the PROC is, for the error message.


**Raises**:

- `Refused` - A statement of the PROC is neither handled nor quiet.

<a id="sas_lineage.translator.proc_parts.where_of"></a>

#### where\_of

```python
def where_of(proc: Proc) -> exp.Expression | None
```

Returns the condition of a PROC's where statement.

**Arguments**:

- `proc` - The PROC to read the where statement from.


**Returns**:

  The condition of the one where statement, or None if there is none.


**Raises**:

- `Refused` - The PROC has more than one where statement.

<a id="sas_lineage.translator.proc_parts._ModelTable"></a>

## \_ModelTable

```python
@dataclass(frozen=True)
class _ModelTable(TableRef)
```

A working table kept as a model, since outside steps need its rows.

A report prints its rows, or a test checks them. It is still `work.<name>`
for every label and read.

<a id="sas_lineage.translator.proc_parts._ModelTable.working"></a>

#### working

```python
@property
def working() -> bool
```

Says whether the table is a working table.

**Returns**:

  False, the value this class gives.

<a id="sas_lineage.translator.proc_parts.keep_as_model"></a>

#### keep\_as\_model

```python
def keep_as_model(step: Step) -> None
```

Makes a working output table a named model table.

A table that is not working is already a model, so it is left as it is.

**Arguments**:

- `step` - The step whose output may be working.

<a id="sas_lineage.translator.data_step_join"></a>

# data\_step\_join

`merge`, `update` and hash look-ups as joins.

Each becomes one query that the step then reads like a `set` table, so
nothing else in the step knows about joins. SAS's page for the merge
statement: within a BY group the tables are read side by side by position,
a variable read from a table is kept until it is read again, and a variable
in several tables holds the value read last. A join gives the same rows
only when at most one table repeats a key, so every other table gets a
`unique_by` test.

<a id="sas_lineage.translator.data_step_join.Side"></a>

## Side

```python
@dataclass
class Side()
```

One table of a merge; `columns` maps lower case to as written.

It is None when the code does not name them all.

<a id="sas_lineage.translator.data_step_join.side_query"></a>

#### side\_query

```python
def side_query(relation: exp.Expression, marker: str) -> exp.Select
```

Rows of a table, each marked, so a missing row shows.

**Arguments**:

- `relation` - The table or subquery whose rows are read.
- `marker` - Name of the column that marks each row.


**Returns**:

  A select of every column of the relation plus the marker column.

<a id="sas_lineage.translator.data_step_join.merged"></a>

#### merged

```python
def merged(
    sides: list[Side], keys: list[str], many: int,
    first_of_group: list[tuple[str, bool]] | None, required: list[int],
    update: bool, stage: Callable[[exp.Subquery, str], exp.Expression]
) -> tuple[exp.Select, dict[str, str] | None]
```

Builds the merge query and the merged column names.

The query gives the merge's rows. Its columns are returned only when every
table's columns are named. many is the side that may repeat a key, and
stage marks a subquery as a CTE.

**Arguments**:

- `sides` - Tables taking part in the merge, in order.
- `keys` - Names of the columns that match rows across the sides.
- `many` - Index of the side that may repeat a key.
- `first_of_group` - Column names and descending flags giving the order of
  that side's rows within a group, or None.
- `required` - Indexes of the sides whose rows an if statement keeps.
- `update` - Whether the merge is an update.
- `stage` - Callable that wraps a subquery as a named CTE and returns the
  relation.


**Returns**:

  The merge query, and the merged column map or None when a side's
  columns are unknown.

<a id="sas_lineage.translator.data_step_join._Merge"></a>

## \_Merge

```python
class _Merge()
```

Builds the select list and joins of a merge.

Holds the sides of one merge and works out each output column and its
value.

<a id="sas_lineage.translator.data_step_join._Merge.__init__"></a>

#### \_\_init\_\_

```python
def __init__(sides: list[Side], keys: list[str], many: int,
             first_of_group: list[tuple[str, bool]] | None, update: bool,
             left: bool) -> None
```

Stores the merge's sides, keys and order settings.

SAS keeps every row of the first table, so its key stands for the
merged key when left is true.

**Arguments**:

- `sides` - Tables taking part in the merge, in order.
- `keys` - Names of the columns that match rows across the sides.
- `many` - Index of the side that may repeat a key.
- `first_of_group` - Column names and descending flags giving the order
  of that side's rows within a group, or None.
- `update` - Whether the merge is an update.
- `left` - Whether the first table's rows are always kept.

<a id="sas_lineage.translator.data_step_join._Merge.column"></a>

#### column

```python
def column(i: int, name: str) -> exp.Column
```

Column reference to a name in one side's table.

**Arguments**:

- `i` - Index of the side.
- `name` - Column name.


**Returns**:

  A column qualified by that side's alias.

<a id="sas_lineage.translator.data_step_join._Merge.present"></a>

#### present

```python
def present(i: int) -> exp.Expression
```

Condition that the row from side i is present.

**Arguments**:

- `i` - Index of the side.


**Returns**:

  Condition that is true when the side's marker column is not null.

<a id="sas_lineage.translator.data_step_join._Merge.key_value"></a>

#### key\_value

```python
def key_value(key: str, among: Iterable[int]) -> exp.Expression
```

Key value taken from the given sides' columns.

With the first table always present, its key is used alone. Otherwise
the key is taken from the first side that has it.

**Arguments**:

- `key` - Name of the key column.
- `among` - Indexes of the sides to take the key from.


**Returns**:

  The key column, or a Coalesce across the sides when more than one
  is given.

<a id="sas_lineage.translator.data_step_join._Merge.holders"></a>

#### holders

```python
def holders(name: str) -> list[int]
```

Indexes of the sides that have a column.

**Arguments**:

- `name` - Column name.


**Returns**:

  Indexes of the sides whose known columns include the name.

<a id="sas_lineage.translator.data_step_join._Merge.shares"></a>

#### shares

```python
def shares(i: int) -> bool
```

Whether a side's values depend on which sides hold the row.

**Arguments**:

- `i` - Index of the side.


**Returns**:

  True when the merge is not an update and a non-key column of the
  side is held by more than one side.

<a id="sas_lineage.translator.data_step_join._Merge.value"></a>

#### value

```python
def value(name: str) -> exp.Expression
```

Expression for a column of the merged row.

Keys come from all sides. A column held by one side comes from that
side. In an update a missing value in the transaction changes nothing,
and otherwise the value is the one read last.

**Arguments**:

- `name` - Column name in the merged output.


**Returns**:

  Expression giving the value of the column in merged rows.

<a id="sas_lineage.translator.data_step_join._Merge.items"></a>

#### items

```python
def items(marked: set[int]) -> list[exp.Expression]
```

Select-list expressions in the order SAS meets columns.

**Arguments**:

- `marked` - Indexes of the sides whose rows carry a marker column.


**Returns**:

  List of select expressions, one for each column and flag.

<a id="sas_lineage.translator.data_step_join._Merge.columns"></a>

#### columns

```python
def columns() -> dict[str, str] | None
```

Column map of the merge, or None if any side is unknown.

**Returns**:

  Mapping of column name to shown name, or None when a side's columns
  are unknown.

<a id="sas_lineage.translator.formats"></a>

# formats

Formats written with PROC FORMAT, and `put` through one of them.

A program's own `value` statements are read once, before its blocks. A
format it defines becomes a `CASE`. One it never defines is looked up in the
shared catalogue, the seed `sas_formats` in the layout `proc format
cntlout=` exports; one built with `cntlin=` is looked up in that table. The
two lookups are the same query over a table: only which table differs.

<a id="sas_lineage.translator.formats.BUILT_IN"></a>

#### BUILT\_IN

fmt: skip

<a id="sas_lineage.translator.formats.Item"></a>

## Item

```python
@dataclass(frozen=True)
class Item()
```

One range of a `value` statement, from `lo` to `hi`.

Each of `lo` and `hi` is a number or text typed in, or one of `low`,
`high`, `other` or `missing`.

<a id="sas_lineage.translator.formats.Format"></a>

## Format

```python
@dataclass(frozen=True)
class Format()
```

A format's name, whether it is for text, and its ranges.

<a id="sas_lineage.translator.formats.Catalogue"></a>

## Catalogue

```python
@dataclass
class Catalogue()
```

What the program defines: a Format, or why one cannot be read.

A name is defined with both its sorts of kind under `(NAME, char)`.

<a id="sas_lineage.translator.formats.current"></a>

#### current

```python
def current() -> Catalogue
```

Gives the formats of the program being read.

**Returns**:

  The catalogue of the innermost program_formats block.

<a id="sas_lineage.translator.formats.program_formats"></a>

#### program\_formats

```python
@contextmanager
def program_formats(statements: Iterable[Statement]) -> Iterator[Catalogue]
```

Holds a program's formats while the program is read.

The formats are those its proc format blocks define, wherever in the
program they sit.

**Arguments**:

- `statements` - The program's statements, in order.


**Yields**:

  The catalogue of the formats the program defines.

<a id="sas_lineage.translator.formats.read_catalogue"></a>

#### read\_catalogue

```python
def read_catalogue(statements: Iterable[Statement]) -> Catalogue
```

Reads the formats a program's proc format blocks define.

A CNTLIN= option names a lookup table; one with data set options is marked
as unread.

**Arguments**:

- `statements` - The program's statements, in order.


**Returns**:

  The formats, lookup tables and any unread CNTLIN source found.

<a id="sas_lineage.translator.formats.tokens"></a>

#### tokens

```python
def tokens(text: str) -> list[tuple[str, str]]
```

Splits a value statement into typed tokens.

A trailing semicolon is dropped before splitting.

**Arguments**:

- `text` - The text of one value statement.


**Returns**:

  The (kind, text) pairs of the tokens, in order.


**Raises**:

- `Refused` - A part of the text that is not part of a value statement.

<a id="sas_lineage.translator.formats._Reader"></a>

## \_Reader

```python
class _Reader()
```

Reads the tokens of a value statement from left to right.

It keeps its position and whether the format labels text, and refuses what
it cannot read with certainty.

<a id="sas_lineage.translator.formats._Reader.__init__"></a>

#### \_\_init\_\_

```python
def __init__(toks: list[tuple[str, str]], char: bool) -> None
```

Sets up a reader over the tokens of one value statement.

**Arguments**:

- `toks` - Tokens of one value statement, as (kind, text) pairs in
  source order.
- `char` - True when the format is a character format, False when it is
  numeric.

<a id="sas_lineage.translator.formats._Reader.peek"></a>

#### peek

```python
def peek(text: str | None = None) -> bool
```

Tells whether the next token exists and matches text.

**Arguments**:

- `text` - Token text to match, or None to test only for a next token.


**Returns**:

  True if a token remains and, when text is given, its text equals
  text.

<a id="sas_lineage.translator.formats._Reader.take"></a>

#### take

```python
def take() -> tuple[str, str]
```

Consumes and returns the next token.

**Returns**:

  The next token as a (kind, text) pair.


**Raises**:

- `Refused` - if the value statement has no tokens left.

<a id="sas_lineage.translator.formats._Reader.expect"></a>

#### expect

```python
def expect(text: str) -> None
```

Consumes the next token, which must be text.

**Arguments**:

- `text` - Token text that must come next in the statement.


**Raises**:

- `Refused` - if the next token does not match text.

<a id="sas_lineage.translator.formats._Reader.bound"></a>

#### bound

```python
def bound() -> object
```

Reads one range bound and returns its value.

Words LOW, HIGH and OTHER stand for the open and catch-all ends of a
format, so they are returned as keywords rather than values.

**Returns**:

  The bound as unescaped text for a character format, a float for a
  number, MISSING for a dot, or the lowercase keyword LOW, HIGH or
  OTHER.


**Raises**:

- `Refused` - if the bound's type does not fit the format, a minus sign
  is not followed by a number, or the word is not a known
  keyword.

<a id="sas_lineage.translator.formats._Reader.range"></a>

#### range

```python
def range() -> tuple
```

Reads one range, a single bound or a low-high pair.

A `<` before a bound excludes that end of the range. A single value
gives the same low and high bound with neither end excluded.

**Returns**:

  A tuple (lo, hi, lo_excl, hi_excl) of the two bounds and whether
  each end is excluded.


**Raises**:

- `Refused` - if a bound sits at an end it cannot take, such as HIGH as
  a low bound, or MISSING or OTHER at either end.

<a id="sas_lineage.translator.formats.parse_value"></a>

#### parse\_value

```python
def parse_value(text: str) -> Format
```

Parses a value statement into a format.

Options other than notsorted are refused, since they may change the labels
or their length.

**Arguments**:

- `text` - The text of one value statement.


**Returns**:

  The format the statement defines.


**Raises**:

- `Refused` - The statement is not one the translator reads with certainty.

<a id="sas_lineage.translator.formats.is_user_format"></a>

#### is\_user\_format

```python
def is_user_format(shown: str) -> bool
```

Tells a user-defined format from a built-in one.

Matches name. or $name. with no width. A name ending in a number is a SAS
format with a width.

**Arguments**:

- `shown` - The format as written, such as name. or $name.


**Returns**:

  True when shown has the shape of a user format and is not built in.

<a id="sas_lineage.translator.formats.width_of"></a>

#### width\_of

```python
def width_of(shown: str) -> str | None
```

Gives the name of a user format written with a width.

For name8. this gives name.

**Arguments**:

- `shown` - The format as written, such as name8.


**Returns**:

  The format name without its width, or None when it is not a user format
  given a width.

<a id="sas_lineage.translator.formats.Lookup"></a>

## Lookup

```python
@dataclass(frozen=True)
class Lookup()
```

A format found in a table: the catalogue seed or a `cntlin=` table.

It holds the columns it is known to have. `table` is None for the catalogue
seed.

<a id="sas_lineage.translator.formats.resolve"></a>

#### resolve

```python
def resolve(shown: str) -> Format | Lookup
```

Finds what put reads its labels from.

Labels come from a format the program defines, or from the one lookup table
the program builds, if any.

**Arguments**:

- `shown` - The format as written in the put call.


**Returns**:

  The format the program defines, or a lookup on the one table it reads.


**Raises**:

- `Refused` - The format is defined in a way not translated, or the program
  builds lookups from more than one table or has unread CNTLIN
  sources.

<a id="sas_lineage.translator.formats.case_of"></a>

#### case\_of

```python
def case_of(fmt: Format, value: exp.Expression,
            note: Callable[[str], None]) -> exp.Expression
```

Builds a CASE that labels a value by a format's ranges.

The first range that holds the value gives the label. With no OTHER range,
a text format returns the value itself, and a number format returns its
text form and adds a note about how SAS writes it.

**Arguments**:

- `fmt` - The format whose ranges are used.
- `value` - The expression being labelled.
- `note` - Callable that records a note about the translation.


**Returns**:

  A CASE expression giving the label of the value.

<a id="sas_lineage.translator.formats.unmatched_number"></a>

#### unmatched\_number

```python
def unmatched_number(value: exp.Expression) -> exp.Expression
```

Writes a number as text, dropping the point when it is whole.

Whole numbers below 1e12 are written without a decimal point; others in
full.

**Arguments**:

- `value` - The number expression to write.


**Returns**:

  A text expression of the number.

<a id="sas_lineage.translator.held"></a>

# held

For lineage only: what a table holds, as the program itself says.

The columns of PROC TRANSPOSE and the variable lists that pick by type rest on
this. Rows are known where typed into the program and reach the table through
steps that keep every row and copy the values.

<a id="sas_lineage.translator.held.Variable"></a>

## Variable

```python
@dataclass(frozen=True)
class Variable()
```

`kind` is "num" or "text", and `values` has one entry per row.

`values` is None where the program does not say.

<a id="sas_lineage.translator.held.Held"></a>

## Held

```python
@dataclass
class Held()
```

A table as the program fixes it: variables, rows, labels, formats.

Variables are lower-cased names, in order. Labels and formats are those the
program states.

<a id="sas_lineage.translator.held.read_by"></a>

#### read\_by

```python
def read_by(ctx: Context, writer: Step | None, at: Statement) -> Held | None
```

What a step's output still holds at a later statement.

Gives None when a statement in between may change the table, or when an
earlier statement may drop rows, since the held state is then not known.

**Arguments**:

- `ctx` - the translation context holding every statement of the job
- `writer` - the step that wrote the table, or another value if none
- `at` - the statement that reads the table


**Returns**:

  What the table holds at that statement, or None when it is not known.

<a id="sas_lineage.translator.held.labelled_of"></a>

#### labelled\_of

```python
def labelled_of(body: str) -> set[str]
```

Lowercase names of variables a LABEL body gives labels.

**Arguments**:

- `body` - the words of a LABEL statement without its keyword


**Returns**:

  The lowercase names of the variables that have a label.

<a id="sas_lineage.translator.held.formats_of"></a>

#### formats\_of

```python
def formats_of(body: str) -> dict[str, str] | None
```

Formats each variable a FORMAT body names, or None.

A format is a word with a period in it. Names with no format after them
have their format taken away, recorded as an empty string. A body that
picks variables by a list, or does more, is not followed.

**Arguments**:

- `body` - the words of a FORMAT statement without its keyword


**Returns**:

  A mapping from lowercase variable name to format, with an empty string
  where a format is taken away, or None when not followed.

<a id="sas_lineage.translator.held.written_out"></a>

#### written\_out

```python
def written_out(words: list[str], seen: Held) -> list[str] | None
```

A variable list with special names expanded from the input.

Returns None when a name is not in the input or a kind of variable cannot
be told, since the list then cannot be written out with certainty.

**Arguments**:

- `words` - the words of the variable list as written in the code
- `seen` - the table whose variables the list names


**Returns**:

  The expanded variable names without repeats, or None when a name is not
  in the input.

<a id="sas_lineage.translator.data_step_input"></a>

# data\_step\_input

Rows typed into a DATA step, or read from a file, as a table of their own.

`lift` takes the `infile`, `input` and `datalines` statements out of a
parsed step and puts a `set` of a hidden working table in the place of the
`input`, so the rest of the step runs as it would over any table. The hidden
table is the typed rows as `select ... union all select ...`, or, for a file,
a select over the source `manual`, which holds every file a person has to
load by hand.

Two forms are read: list input, values split on blanks or on a delimiter
with `dsd`, and, on typed-in rows only, `@n name $charw.`, which takes the
columns it names. Anything SAS would read differently from the plain
reading (a short line, a value that is not a number, a `.` in a text
column) raises `Refused`, so the step is a Stub and no row is wrong without
a word.

<a id="sas_lineage.translator.data_step_input.Lifted"></a>

## Lifted

```python
@dataclass
class Lifted()
```

The hidden table a step reads, as a query, and what to say of it.

<a id="sas_lineage.translator.data_step_input.lift"></a>

#### lift

```python
def lift(step: p.DataStep) -> Lifted | None
```

Moves a step's input data into a hidden working table.

The data lines and their infile move into a working table, so the rest of
the step reads that table as it would any other.

**Arguments**:

- `step` - the DATA step to rewrite, changed in place.


**Returns**:

  The lifted data, or None when the step has no input, infile or
  datalines statement.


**Raises**:

- `Refused` - when the step reads its data in a form that cannot be
  translated with certainty.

<a id="sas_lineage.translator.data_step_input.hidden_name"></a>

#### hidden\_name

```python
def hidden_name(base: str, typed: bool) -> str
```

Names the working table that holds what INPUT reads.

The working table that holds what INPUT reads, for the step whose first
table is named by base.

**Arguments**:

- `base` - the name of the step's first output table.
- `typed` - true when the data is typed into the program, false when read
  from a file.


**Returns**:

  The working table name, ending in _datalines or _file.

<a id="sas_lineage.translator.data_step_input.source_name"></a>

#### source\_name

```python
def source_name(path: str, sheet: str = "") -> str
```

Names the table a file is loaded as in the manual source.

The table a file is loaded as, in the source `manual`: its whole path, so
two files of one name in two folders stay two tables, and the sheet when it
has one. A password in a web address is left out.

**Arguments**:

- `path` - the path or web address of the file.
- `sheet` - the sheet name, or empty when the file has none.


**Returns**:

  The lower-case table name, or file when nothing is left.

<a id="sas_lineage.translator.data_step_input.needs_loading"></a>

#### needs\_loading

```python
def needs_loading(table: str, path: str, how: str) -> Flag
```

Flags a file that must be loaded into the manual source.

**Arguments**:

- `table` - the table name the file is read as.
- `path` - the path of the file.
- `how` - how to load the file into the manual source.


**Returns**:

  A needs-loading flag telling the reader to load the file.

<a id="sas_lineage.translator.data_step_sql"></a>

# data\_step\_sql

Runs a DATA step's items, in order, to one query per table it writes.

The step is run the way SAS runs it for one row: `values` holds, for each
variable, its value at this point as an expression over the input's
columns, so an assignment sees what is set above it, and nothing is a
column of the input twice. A condition (`if`, `delete`, a subsetting `if`)
adds to `filters`, which every later `output` carries; an `output` takes a
snapshot of `values` and `filters`. A `do i = 1 to n` loop is run once for
each `i`. What SAS does with missing values and blanks is left to
`sas_rows.apply`, which every query goes through at the end.

Extending: a statement that needs more than this (`merge`, `retain`,
`first.`) is an item class in `data_step_parse` and a function in `HANDLERS`
here that changes `values`, `filters`, `order`, or adds snapshots.

<a id="sas_lineage.translator.data_step_sql.INDSNAME_LENGTH"></a>

#### INDSNAME\_LENGTH

what SAS gives the variable

<a id="sas_lineage.translator.data_step_sql.SMALL_CONSTANT"></a>

#### SMALL\_CONSTANT

nodes

<a id="sas_lineage.translator.data_step_sql.Snapshot"></a>

## Snapshot

```python
@dataclass
class Snapshot()
```

The row at one `output`: values and conditions of that moment.

<a id="sas_lineage.translator.data_step_sql.Source"></a>

## Source

```python
@dataclass
class Source()
```

What a `set` table gives: its qualifier, columns and conditions.

The name is used to qualify its columns. The columns are listed when known.
The conditions apply as the table is read. With options, `table` stands for
`relation`. `relation` is put in once the query has been through
`sas_rows.apply`. Its `where=` is SAS's rows already. `hidden` are names
the options take away from the step.

<a id="sas_lineage.translator.data_step_sql.Source.of"></a>

#### of

the table a `set` statement names

<a id="sas_lineage.translator.data_step_sql.Made"></a>

## Made

```python
@dataclass
class Made()
```

A query for one table, and what a reader should tell about it.

<a id="sas_lineage.translator.data_step_sql.ident"></a>

#### ident

```python
def ident(name: str) -> exp.Identifier
```

Builds an SQL identifier, quoted when the name needs it.

A name that is reserved or not plain SQL is quoted, so the output still
parses.

**Arguments**:

- `name` - The SAS name to write as an identifier.


**Returns**:

  An identifier, quoted unless the name is plain and not reserved.

<a id="sas_lineage.translator.data_step_sql.stage"></a>

#### stage

```python
def stage(node: exp.Expression, name: str) -> exp.Expression
```

Marks a subquery to be written as a named CTE.

The subquery is written as a CTE of the model, called by the given name.

**Arguments**:

- `node` - The subquery to mark.
- `name` - The CTE name, stored in lower case.


**Returns**:

  The same node, so the call can be chained.

<a id="sas_lineage.translator.data_step_sql.table_node"></a>

#### table\_node

```python
def table_node(name: p.Name) -> exp.Table
```

Builds a table node from a SAS name and its library.

**Arguments**:

- `name` - The SAS table name, with its library when it has one.


**Returns**:

  A table expression for the written name, with the library as its
  database when set.

<a id="sas_lineage.translator.data_step_sql.Run"></a>

## Run

```python
class Run()
```

One DATA step run over one row.

<a id="sas_lineage.translator.data_step_sql.Run.__init__"></a>

#### \_\_init\_\_

```python
def __init__(step: p.DataStep, ctx: Context, by_row: bool = False) -> None
```

Sets up the empty state a data step is walked with.

The by_row flag selects the last reading for lineage, where a kept
value is just the row before. Later statements fill in the state this
builds.

**Arguments**:

- `step` - the data step being walked.
- `ctx` - the context the step is translated in.
- `by_row` - whether to take the last reading for lineage.

<a id="sas_lineage.translator.data_step_sql.Run.stacked"></a>

#### stacked

```python
@property
def stacked() -> bool
```

True when the step reads more than one source.

**Returns**:

  whether the step has more than one source.

<a id="sas_lineage.translator.data_step_sql.Run.known"></a>

#### known

```python
@property
def known() -> bool
```

Whether every column of the input is named.

<a id="sas_lineage.translator.data_step_sql.Run.qualifier"></a>

#### qualifier

```python
@property
def qualifier() -> str
```

The name the step's columns are qualified by.

Several sources share the name 'stacked', and a step with no source has
an empty name.

**Returns**:

  'stacked' when several sources are read, else the source's
  qualifier, or an empty string.

<a id="sas_lineage.translator.data_step_sql.Run.flag"></a>

#### flag

```python
def flag(code: str, message: str) -> None
```

Records a flag for a translation issue, once per message.

**Arguments**:

- `code` - short name of the kind of issue.
- `message` - text the reader sees, used to skip a repeat of the same
  flag.

<a id="sas_lineage.translator.data_step_sql.Run.column"></a>

#### column

```python
def column(name: str) -> exp.Column
```

Builds a column reference qualified by the step's source.

When a read statement is set, the column is stamped with it, so its
lineage traces back to that read.

**Arguments**:

- `name` - name of the column as the program wrote it.


**Returns**:

  a column expression for name, qualified when the step has a source.

<a id="sas_lineage.translator.data_step_sql.Run.mention"></a>

#### mention

```python
def mention(name: str) -> None
```

Records where a name first appears among the columns.

Its place is kept only when the table's columns are known or the step
sets no column.

**Arguments**:

- `name` - The column name as the code writes it, in its original case.

<a id="sas_lineage.translator.data_step_sql.Run.declare"></a>

#### declare

```python
def declare(name: str) -> None
```

Marks a kept or sized, never-set name as an output column.

The column is taken from the input only if the input has it, otherwise
it is missing.

**Arguments**:

- `name` - The name the statement declares, as written.

<a id="sas_lineage.translator.data_step_sql.Run.size"></a>

#### size

```python
def size(name: str, size: int | None) -> None
```

Records the length a statement gives a text column.

The first statement to size a text decides its length. A length of None
marks it unsized.

**Arguments**:

- `name` - The column name, in lowercase or as written.
- `size` - The length the statement gives, or None if it gives none.

<a id="sas_lineage.translator.data_step_sql.Run.named_before"></a>

#### named\_before

```python
def named_before(early: list[str], cut: bool = True) -> None
```

Settles names that a statement before SET sets.

A length given there holds, and a value comes from the table only where
that table has the column.

**Arguments**:

- `early` - The lowercased names set by statements ahead of the SET
  statement.
- `cut` - Whether text values are cut to their declared length. Defaults
  to True.

<a id="sas_lineage.translator.data_step_sql.Run.run"></a>

#### run

```python
def run() -> list[Made]
```

Builds the output tables this data step writes.

Walks the step's body and makes one table for each listed output.

**Returns**:

  One made table for each output of the data statement, in order.

<a id="sas_lineage.translator.data_step_sql.Run.check_rows"></a>

#### check\_rows

```python
def check_rows() -> None
```

Refuses other-row values that rely on unknown columns.

Values taken from other rows are read before the step runs, so they may
use only what the table is known to hold.

**Raises**:

- `Refused` - A window partition misses a column the rows were dropped
  on, or a value reads a column the step sets that the table may
  not have.

<a id="sas_lineage.translator.data_step_sql.Run.keep_assigned_apart"></a>

#### keep\_assigned\_apart

```python
def keep_assigned_apart() -> None
```

Set variables must not be non-repeating merged table columns.

SAS would keep the value set from row to row.

<a id="sas_lineage.translator.data_step_sql.Run.prepare"></a>

#### prepare

```python
def prepare() -> None
```

Checks the data step's statements before it is walked.

Refuses step shapes whose rows it cannot model, such as more than one
set or a merge with no by.

**Raises**:

- `Refused` - The step has a shape the model cannot follow, such as two
  sets or a merge with no by statement.

<a id="sas_lineage.translator.data_step_sql.Run.prepare_kept"></a>

#### prepare\_kept

```python
def prepare_kept() -> None
```

Works out which variables carry a value from row to row.

A variable the step never changes is treated as a constant, not
carried.

**Raises**:

- `Refused` - A sum name is given twice, or a kept value is used beside
  a merge.

<a id="sas_lineage.translator.data_step_sql.Run.check_running"></a>

#### check\_running

```python
def check_running() -> None
```

Checks running values read by row are written.

Each running value must be made from itself or set to a constant.

**Raises**:

- `Refused` - A value is carried to the next row without being made from
  itself, or no running value is written.

<a id="sas_lineage.translator.data_step_sql.Run.is_written"></a>

#### is\_written

```python
def is_written(key: str) -> bool
```

Tells whether an output takes the named variable.

The answer takes the step's keep and drop statements into account.

**Arguments**:

- `key` - The lowercased name of the variable.


**Returns**:

  True when an output table takes the variable, after keep and drop.

<a id="sas_lineage.translator.data_step_sql.Run.ordered_rows"></a>

#### ordered\_rows

```python
def ordered_rows() -> data_step_order.Rows
```

Gives the order rows are read in, settled by the code.

The order comes from a sort ahead of the step, or is not needed for the
last row of the whole table.

**Returns**:

  The rows in their read order.


**Raises**:

- `Refused` - The order is not settled, is not the by order, or a set
  drops a sort key.

<a id="sas_lineage.translator.data_step_sql.Run.drop_whole_groups"></a>

#### drop\_whole\_groups

```python
def drop_whole_groups() -> None
```

Allows drops ahead of other-row reads only by whole group.

Rows dropped before a look at other rows are unseen by it, unless a
condition on by variables drops each group whole.

**Raises**:

- `Refused` - The drop is not a condition on by variables, or the code
  is for lineage.

<a id="sas_lineage.translator.data_step_sql.Run.edge"></a>

#### edge

```python
def edge(key: str) -> exp.Expression
```

Gives the first or last value of a by variable.

**Arguments**:

- `key` - The internal key naming the first or last edge of a by
  variable.


**Returns**:

  A column standing for the edge value, which is added to the helper
  columns.


**Raises**:

- `Refused` - The variable is not in the by statement.

<a id="sas_lineage.translator.data_step_sql.Run.temporary"></a>

#### temporary

```python
def temporary(name: str, kind: str) -> str
```

Records a variable a set option fills, read only.

SAS allows no by or where statement on such a variable.

**Arguments**:

- `name` - The variable's name as written.
- `kind` - The kind of the variable, such as text or number.


**Returns**:

  The lowercased key of the variable.


**Raises**:

- `Refused` - The variable is used by a by or where statement.

<a id="sas_lineage.translator.data_step_sql.Run.helper"></a>

#### helper

```python
def helper(column: exp.Column) -> None
```

Marks a helper column as not part of the output.

Helper columns are numeric and are dropped from the tables written.

**Arguments**:

- `column` - The helper column expression, named as it is in the step.

<a id="sas_lineage.translator.data_step_sql.Run.over_rows"></a>

#### over\_rows

```python
def over_rows(value: exp.Expression) -> exp.Expression
```

Copies a value so it can sit inside a window.

A value built on a column taken from other rows cannot be used.

**Arguments**:

- `value` - The expression to place inside a window.


**Returns**:

  A copy of the value.


**Raises**:

- `Refused` - The value is built on a column taken from other rows.

<a id="sas_lineage.translator.data_step_sql.Run.lag"></a>

#### lag

```python
def lag(node: exp.Expression) -> exp.Expression
```

Builds a lag or dif of an argument from earlier rows.

**Arguments**:

- `node` - The lag or dif call expression, taking one argument.


**Returns**:

  The lagged column, or for dif the value less its lag.


**Raises**:

- `Refused` - The call has other than one argument, or sits in a
  condition or loop.

<a id="sas_lineage.translator.data_step_sql.Run.reset"></a>

#### reset

```python
def reset(name: str, value: exp.Expression) -> None
```

Records a kept variable set only on a group's first row.

Only a first-row reset is something a window can give, so other
settings are refused.

**Arguments**:

- `name` - The variable's name as written.
- `value` - The expression the variable is set to.


**Raises**:

- `Refused` - The variable is set other than once, on the first row of a
  by group, or after its running total, or a summed variable is
  reset to other than a number.

<a id="sas_lineage.translator.data_step_sql.Run.row_before"></a>

#### row\_before

```python
def row_before(name: str) -> exp.Expression
```

Gives what a kept variable holds as a row starts.

For lineage only. It reads no column, and it depends on the order of
the rows.

**Arguments**:

- `name` - The kept variable's name.


**Returns**:

  An unsettled expression for the variable's value at the start of a
  row.

<a id="sas_lineage.translator.data_step_sql.Run.total"></a>

#### total

```python
def total(name: str, value: exp.Expression, path: list) -> None
```

Adds a value into a sum statement's running total.

Under a condition path the value counts only when that path holds. A
total of a text is refused, since SAS converts it silently. For
lineage, a total reads what is added, not the sort order.

**Arguments**:

- `name` - The name the sum statement adds to.
- `value` - The expression added on each row.
- `path` - The conditions above the sum statement, or an empty list.


**Raises**:

- `Refused` - A sum statement sits inside a loop, or a total starts from
  a missing value.

<a id="sas_lineage.translator.data_step_sql.Run.keep_value"></a>

#### keep\_value

```python
def keep_value(name: str, column: exp.Column) -> None
```

Records a value kept from row to row under a name.

The name is also marked as not read from any input table.

**Arguments**:

- `name` - The variable name as the code wrote it.
- `column` - The column expression that holds the kept value.

<a id="sas_lineage.translator.data_step_sql.Run.not_in_input"></a>

#### not\_in\_input

```python
def not_in_input(key: str) -> None
```

Refuses a kept variable that a table read also supplies.

A table read must not have this column, since SAS would take the value
from each row instead. Where a source's columns are not known, the name
is recorded as apart instead.

**Arguments**:

- `key` - The lowercased variable name.


**Raises**:

- `Refused` - when a read table has a column of this name.

<a id="sas_lineage.translator.data_step_sql.Run.check_output"></a>

#### check\_output

```python
def check_output(table: p.Name | None) -> None
```

Checks that an output table is listed by the data statement.

**Arguments**:

- `table` - The output table named in the code, or None when no table is
  named.


**Raises**:

- `Refused` - when the table is not among the outputs the data statement
  lists.

<a id="sas_lineage.translator.data_step_sql.Run.walk"></a>

#### walk

```python
def walk(items: list, path: list[exp.Expression]) -> None
```

Applies the matching handler to each item in order.

**Arguments**:

- `items` - The parsed items of the step, in code order.
- `path` - The conditions that enclose the items.

<a id="sas_lineage.translator.data_step_sql.Run.path_condition"></a>

#### path\_condition

```python
def path_condition(path: list[exp.Expression]) -> exp.Expression | None
```

Joins the enclosing conditions into one expression.

**Arguments**:

- `path` - The conditions that enclose a statement.


**Returns**:

  A copy of all the conditions combined with AND, or None when there
  are none.

<a id="sas_lineage.translator.data_step_sql.Run.read"></a>

#### read

```python
def read(name: str) -> exp.Expression
```

Gives the expression that holds a variable's value now.

**Arguments**:

- `name` - The variable name as the code wrote it.


**Returns**:

  A copy of the expression holding the variable's value at this
  point.


**Raises**:

- `Refused` - when the variable is read before this row sets it, or
  before any value exists for it.

<a id="sas_lineage.translator.data_step_sql.Run.points"></a>

#### points

```python
@property
def points() -> bool
```

Say whether a use points to a value held once, not a copy.

**Returns**:

  True where nothing reads the SQL of the reading.

<a id="sas_lineage.translator.data_step_sql.Run.use"></a>

#### use

```python
def use(name: str, held: exp.Expression) -> exp.Expression
```

Give what stands where a variable is read.

**Arguments**:

- `name` - The variable, as the code writes it.
- `held` - The value the variable holds.


**Returns**:

  A copy of the value, its constant, or a reference to it.

<a id="sas_lineage.translator.data_step_sql.Run.could_be_input"></a>

#### could\_be\_input

```python
def could_be_input(key: str) -> bool
```

Tells whether an input table may supply this column.

This holds only while the input's columns are not all named and no
hiding or dropping removes this column.

**Arguments**:

- `key` - The lowercased variable name.


**Returns**:

  True while an input table may supply the column, else False.

<a id="sas_lineage.translator.data_step_sql.Run.fill_held"></a>

#### fill\_held

```python
def fill_held(node: exp.Anonymous) -> None
```

Replaces a held value with the variable or with null.

A variable with no value and no possible input column becomes null.

**Arguments**:

- `node` - The held-value call in the expression, which is replaced.

<a id="sas_lineage.translator.data_step_sql.Run.substitute"></a>

#### substitute

```python
def substitute(tree: exp.Expression) -> exp.Expression
```

Returns an expression with variables replaced by their values.

Array elements are named as well, using the values they hold now.

**Arguments**:

- `tree` - The expression to substitute into; it is not changed.


**Returns**:

  A copy of the expression with each variable and array element
  replaced.

<a id="sas_lineage.translator.data_step_sql.Run.is_array_name"></a>

#### is\_array\_name

```python
def is_array_name(node: exp.Column) -> bool
```

Tells whether a column node names an array, not a value.

**Arguments**:

- `node` - The column node to check.


**Returns**:

  True when the node names a known array used as a bracket base or an
  array call argument.

<a id="sas_lineage.translator.data_step_sql.Run.whole_array"></a>

#### whole\_array

```python
def whole_array(node: exp.Column) -> exp.Expression
```

Gives the size or every member of an array named bare.

An array named with no element: hbound and lbound ask only for its
size, and any other call reads every member.

**Arguments**:

- `node` - The column node naming the array with no element.


**Returns**:

  Null for a size request, otherwise a tuple of reads of the array's
  members.

<a id="sas_lineage.translator.data_step_sql.Run.is_dim_of_array"></a>

#### is\_dim\_of\_array

```python
def is_dim_of_array(node: exp.Anonymous) -> bool
```

Tells whether a dim call names a known array.

**Arguments**:

- `node` - The anonymous call node to check.


**Returns**:

  True when the call has one argument, a column naming a known array.

<a id="sas_lineage.translator.data_step_sql.Run.replace_element"></a>

#### replace\_element

```python
def replace_element(node: exp.Expression, array: exp.Expression,
                    indexes: list[exp.Expression]) -> None
```

Replaces an array element reference with its value.

An index the code does not settle gives an unsettled value that lists
every member.

**Arguments**:

- `node` - The node holding the element reference, which is replaced.
- `array` - The node naming the array.
- `indexes` - The index expressions of the reference.


**Raises**:

- `Refused` - when the name is not an array, the reference has other
  than one index, or the index is outside the array's bounds.

<a id="sas_lineage.translator.data_step_sql.Run.element_name"></a>

#### element\_name

```python
def element_name(item: p.Assign) -> str
```

Gives the variable name that an assignment sets.

**Arguments**:

- `item` - The assignment, whose index picks an array member when it has
  one.


**Returns**:

  The variable name, or the name of the array member it sets.


**Raises**:

- `Refused` - when the item indexes a name that is not an array, or its
  index does not settle to a member of the array.

<a id="sas_lineage.translator.data_step_sql.Run.kind_given"></a>

#### kind\_given

```python
def kind_given(key: str, value: exp.Expression) -> str | None
```

Gives the kind a value takes for a variable.

The kind of a value for a variable: text where it does not show and a
statement made the variable a text.

**Arguments**:

- `key` - The lowercased variable name.
- `value` - The expression assigned to the variable.


**Returns**:

  The kind of the value, text when the variable is sized text with no
  shown kind, or None when no kind shows.

<a id="sas_lineage.translator.data_step_sql.Run.hold"></a>

#### hold

```python
def hold(name: str, value: exp.Expression) -> exp.Expression
```

Keeps a value for a variable, refusing runaway growth.

A line that uses a variable twice doubles the tree that stands for it,
so every value made from earlier ones is stored through here.

**Arguments**:

- `name` - The variable name the value is kept under.
- `value` - The expression built for the variable.


**Returns**:

  The value, to be stored as the variable's value.


**Raises**:

- `Refused` - when the value is built from earlier values too many times
  over to write as SQL.

<a id="sas_lineage.translator.data_step_sql.Run.assign"></a>

#### assign

```python
def assign(name: str,
           value: exp.Expression,
           statement: Statement | None = None) -> None
```

Set a variable to a value.

**Arguments**:

- `name` - The variable, as the code writes it.
- `value` - What it is set to.
- `statement` - The SAS statement that sets it, added to the chain.


**Returns**:

  Nothing.


**Raises**:

- `Refused` - The variable is one a merge keeps.

<a id="sas_lineage.translator.data_step_sql.Run.cut_text"></a>

#### cut\_text

```python
def cut_text(name: str, value: exp.Expression, new: bool) -> exp.Expression
```

Cuts a text value to the variable's length, as SAS does.

A text longer than the variable holds is cut, as SAS does. Where the
length is not known, a flag is recorded instead.

**Arguments**:

- `name` - The variable name as the code wrote it.
- `value` - The expression assigned to the variable.
- `new` - True when the assignment is the first to set the variable.


**Returns**:

  The value, cut to the variable's length where that length is known,
  otherwise unchanged.


**Raises**:

- `Refused` - when the variable takes its length from a format that does
  not show it.

<a id="sas_lineage.translator.data_step_sql.Run.condition"></a>

#### condition

```python
def condition(tree: exp.Expression) -> exp.Expression
```

Turns a SAS condition into a SQL boolean expression.

A condition as SAS reads it: true for a number that is neither 0 nor
missing.

**Arguments**:

- `tree` - The condition expression as the code wrote it.


**Returns**:

  A boolean expression, comparing a number with zero where the
  condition is numeric.


**Raises**:

- `Refused` - when the condition is text, which SAS does not allow.

<a id="sas_lineage.translator.data_step_sql.Run.one_output"></a>

#### one\_output

```python
@cached_property
def one_output() -> bool
```

Whether one OUTPUT writes every row, nothing kept between rows.

The conditions around it then choose rows only.

<a id="sas_lineage.translator.data_step_sql.Run.set_apart"></a>

#### set\_apart

```python
@cached_property
def set_apart() -> set[str]
```

The columns each block with its own OUTPUT sets.

<a id="sas_lineage.translator.data_step_sql.Run.snapshot"></a>

#### snapshot

```python
def snapshot(table: p.Name | None, path: list[exp.Expression]) -> None
```

Records one output row's values, refusing unsafe rows.

**Arguments**:

- `table` - The table the row is written to, or None for a row with no
  table.
- `path` - The conditions under which this row is written.


**Raises**:

- `Refused` - a kept column is not yet set, or too many rows are written
  by one read.

<a id="sas_lineage.translator.data_step_sql.Run.kind_of"></a>

#### kind\_of

```python
def kind_of(node: exp.Expression) -> str | None
```

Works out the Kind of an expression, or None if unknown.

**Arguments**:

- `node` - The expression to classify.


**Returns**:

  The Kind of the expression, text or num, or None when it is not
  known.

<a id="sas_lineage.translator.data_step_sql.Run.check"></a>

#### check

```python
def check(value: exp.Expression) -> None
```

Refuses text and number mixes SAS would convert silently.

Nothing is checked when only columns are asked for.

**Arguments**:

- `value` - The expression whose operators are checked.


**Raises**:

- `Refused` - an operator joins or compares text and numbers, or does
  arithmetic on text.

<a id="sas_lineage.translator.data_step_sql.Run.make"></a>

#### make

```python
def make(target: p.Target) -> Made
```

Builds the select for a step's output table.

Options that cannot fold into the select are kept as a separate shaping
stage.

**Arguments**:

- `target` - The output table of the step, with its options.


**Returns**:

  The output of the step, with its table, select tree and flags.


**Raises**:

- `Refused` - a rename statement and a rename= option are used together.

<a id="sas_lineage.translator.data_step_sql.Run.apply_options"></a>

#### apply\_options

```python
def apply_options(data: dataset_options.DataSet) -> None
```

Applies a table's keep, drop and rename options to a step.

**Arguments**:

- `data` - The dataset options to apply, such as keep= or rename=.


**Raises**:

- `Refused` - a named column is not in the table.

<a id="sas_lineage.translator.data_step_sql.Run.visible"></a>

#### visible

```python
def visible() -> list[str]
```

Lists the names a table keeps, in order.

A name left out by a keep or drop of the statements or options is not
listed, nor is a hidden one.

**Returns**:

  The kept names in order, with STAR where the input's own columns
  come.

<a id="sas_lineage.translator.data_step_sql.Run.select"></a>

#### select

```python
def select(snap: Snapshot, flags: list[Flag]) -> exp.Select
```

Builds the select for one snapshot of a step.

**Arguments**:

- `snap` - The snapshot of values and filters to select from.
- `flags` - The list to which this select adds its warnings.


**Returns**:

  The select query for the snapshot.


**Raises**:

- `Refused` - a step with no set statement filters rows.

<a id="sas_lineage.translator.data_step_sql.Run.put_in_relations"></a>

#### put\_in\_relations

```python
def put_in_relations(query: exp.Select) -> None
```

Puts tables read with options into the query where named.

Each such table is its relation, the read with its options, placed
where the query held its name.

**Arguments**:

- `query` - The select whose table names are replaced.

<a id="sas_lineage.translator.data_step_sql.Run.columns_to_ensure"></a>

#### columns\_to\_ensure

```python
def columns_to_ensure(query: exp.Select) -> list[str]
```

Names columns the step may set that the input may lack.

Each such column is replaced by `*` or has its old value kept in a
branch.

**Arguments**:

- `query` - The select of the step, before ensuring columns are present.


**Returns**:

  The column names to ensure, as the table spells them.

<a id="sas_lineage.translator.data_step_sql.Run.ensure_columns"></a>

#### ensure\_columns

```python
def ensure_columns(query: exp.Select, names: list[str]) -> None
```

Makes sure the input holds each named column.

SAS replaces a column the table has, and adds the others last.

**Arguments**:

- `query` - The select whose source is the input to change.
- `names` - The column names to make sure the input holds.

<a id="sas_lineage.translator.data_step_sql.Run.stack_flags"></a>

#### stack\_flags

```python
def stack_flags() -> list[Flag]
```

Flags stacked tables whose columns the code does not name.

The flag warns that text lengths follow the first table that has a
column, as in SAS.

**Returns**:

  A stack-lengths flag when the stacked tables leave columns unnamed,
  else an empty list.

<a id="sas_lineage.translator.data_step_sql.Run.after_apply"></a>

#### after\_apply

```python
def after_apply(query: exp.Select) -> list[Flag]
```

Flags a query that mixes dates and datetimes.

**Arguments**:

- `query` - The select to check for mixed dates and datetimes.


**Returns**:

  A date-and-datetime flag when the query mixes them, else an empty
  list.

<a id="sas_lineage.translator.data_step_sql.Run.input_label"></a>

#### input\_label

```python
def input_label() -> str
```

Names the input in messages, or the set tables if stacked.

**Returns**:

  The name of the input table, or the phrase for the set tables.

<a id="sas_lineage.translator.data_step_sql.Run.item"></a>

#### item

```python
def item(key: str, snap: Snapshot, rename: dict[str, str]) -> exp.Expression
```

Builds the select item that shows one column's value.

**Arguments**:

- `key` - The lowercased name of the column.
- `snap` - The snapshot whose value the column takes.
- `rename` - The renames the statements give, by lowercased name.


**Returns**:

  The value under the shown name, or the bare column when unchanged.

<a id="sas_lineage.translator.data_step_sql.Run.star"></a>

#### star

```python
def star(snap: Snapshot,
         rename: dict[str, str]) -> tuple[list[exp.Expression], bool]
```

Gives the input's own columns not named in the code.

Where the keep list names columns, they are listed; otherwise a star
with except, replace and rename options is used.

**Arguments**:

- `snap` - The snapshot whose values are replaced.
- `rename` - The renames to apply, by lowercased name.


**Returns**:

  The star or named items, and whether the column order is unknown.

<a id="sas_lineage.translator.data_step_sql.Run.input_item"></a>

#### input\_item

```python
def input_item(key: str, snap: Snapshot, rename: dict[str,
                                                      str]) -> exp.Expression
```

Builds the item for an input column named in a keep list.

**Arguments**:

- `key` - The lowercased name of the column.
- `snap` - The snapshot whose value the column may take.
- `rename` - The renames, by lowercased name, to apply to the column.


**Returns**:

  The item for the column, aliased when the code renames it.

<a id="sas_lineage.translator.data_step_sql.Run.order_from_input"></a>

#### order\_from\_input

```python
def order_from_input() -> list[str]
```

Lists the columns read from the input, sorted by name.

**Returns**:

  The names the input supplies, in sorted order.

<a id="sas_lineage.translator.data_step_sql.Run.from_clause"></a>

#### from\_clause

```python
def from_clause() -> exp.Expression | None
```

Gives the FROM source of the select, stacking if needed.

**Returns**:

  The table or stacked subquery to read, or None when there is no
  input.

<a id="sas_lineage.translator.data_step_sql.Run.input_where"></a>

#### input\_where

```python
def input_where() -> list[exp.Expression]
```

Returns copies of the first source's WHERE conditions.

The copies let callers use the conditions without changing the source's
own list. An empty list is returned when the step is stacked or has no
sources.

**Returns**:

  Copies of the first source's WHERE conditions, or an empty list
  when the step is stacked or has no sources.

<a id="sas_lineage.translator.data_step_sql.Run.assemble"></a>

#### assemble

```python
def assemble(selects: list[exp.Select], name: str) -> exp.Select
```

Combines the selects into one query under the given name.

A single select is returned unchanged. Several selects are joined with
UNION ALL and staged under the name, and the outer select names its
columns after the first select.

**Arguments**:

- `selects` - The selects to combine, in order; the first one sets the
  column names.
- `name` - Name used to label the staged union.


**Returns**:

  A select that reads the combined rows, or the only select given.

<a id="sas_lineage.translator.data_step_sql.stack"></a>

#### stack

```python
def stack(sources: list[Source]) -> exp.Expression
```

Builds a UNION that stacks the rows of several tables.

Mirrors `set a b`: each table's rows, with a column one table lacks missing
there. Falls back to stacking by name when any table's columns are unknown.

**Arguments**:

- `sources` - The tables to stack, in the order SAS reads them.


**Returns**:

  A union of one select per table, with missing columns as NULL.

<a id="sas_lineage.translator.macros"></a>

# macros

Macro code worked out into the SAS text it makes.

`expand(source)` runs a closed list of the macro language: `%let`,
`%macro` with parameters and defaults, `&var` and `&&var&i`, `%if`, `%do i =
a %to b`, nested calls, `%index` and `%sysfunc` with `today date
datetime time intnx mdy putn inputn indexw findw`. Anything else is left in
the text as written and listed as a problem with its reason, so the
statements it touches become Stubs.

Each value remembers where it came from. A number or word set by a top-level
`%let` and used only as a value in the SQL becomes a dbt variable, and so
does the run clock. Such a value is written into the text as a sentinel
number that the dbt writer replaces with `{{ var(...) }}`. A value that is
used to decide something (a condition, a loop end, a name) is frozen: a
second pass treats it as the plain text it holds, since no variable could
change that.

<a id="sas_lineage.translator.macros.Unsupported"></a>

## Unsupported

```python
class Unsupported(Exception)
```

Something outside the closed list; the message is the reason.

<a id="sas_lineage.translator.macros._Goto"></a>

## \_Goto

```python
class _Goto(BaseException)
```

A `%goto` that runs: what stands before its label is left out.

<a id="sas_lineage.translator.macros._Goto.__init__"></a>

#### \_\_init\_\_

```python
def __init__(to: int) -> None
```

Stores the target value.

**Arguments**:

- `to` - Target value to store.

<a id="sas_lineage.translator.macros.Run"></a>

## Run

```python
@dataclass(frozen=True)
class Run()
```

A run-clock value, described by `ops` and `fmt`.

`ops` are `intnx` steps as `(interval, count, align)`. `fmt` is `(strftime,
upper)` once the value has been written out as text.

<a id="sas_lineage.translator.macros.Source"></a>

## Source

```python
@dataclass(frozen=True)
class Source()
```

Where a value came from: a variable set by hand, or the run clock.

<a id="sas_lineage.translator.macros.Value"></a>

## Value

```python
@dataclass(frozen=True)
class Value()
```

A macro variable value, with where it came from.

<a id="sas_lineage.translator.macros.Value.unknown"></a>

#### unknown

The call that made it, when the reading for lineage cannot say what
it gives (`stand_in`).

<a id="sas_lineage.translator.macros.Value.unsettled"></a>

#### unsettled

It rests on `sysfunc_text.BLANKS_LEFT_OUT`.

<a id="sas_lineage.translator.macros.Value.may_be_set"></a>

#### may\_be\_set

Empty, but code that was not read ran since and may have set it.

<a id="sas_lineage.translator.macros.Variable"></a>

## Variable

```python
@dataclass(frozen=True)
class Variable()
```

A dbt variable, with its `sentinel`, `expression` and `default`.

`sentinel` is the number that stands for it in the worked-out text.
`expression` is what replaces it inside `{{ }}`. `default` is the text of a
hand-set value, or None for the run clock.

<a id="sas_lineage.translator.macros.hand_set"></a>

#### hand\_set

```python
def hand_set(name: str, default: str) -> str
```

Expression of a hand-set macro variable.

**Arguments**:

- `name` - Macro variable name.
- `default` - Value set by hand, as text.


**Returns**:

  The var expression, with a number unquoted and text quoted.

<a id="sas_lineage.translator.macros.Problem"></a>

## Problem

```python
@dataclass(frozen=True)
class Problem()
```

A 1-based line range of worked-out text that is left untranslated.

The reason it is not translated is given with the range.

<a id="sas_lineage.translator.macros.Expansion"></a>

## Expansion

```python
@dataclass(frozen=True)
class Expansion()
```

`lines[k]` gives the source line of worked-out line `k + 1`.

`lines` is empty when the text is the source.

<a id="sas_lineage.translator.macros.Expansion.doubted"></a>

#### doubted

(offset in `text`, why) of each doubtful value filled into it.

<a id="sas_lineage.translator.macros.Expansion.ran"></a>

#### ran

(macro, line) where every call of the macro that the program's own
text makes on the line ran whole, and all that it calls.

<a id="sas_lineage.translator.macros.Expansion.decided"></a>

#### decided

Stretches of `text` made because of an unsettled value.

<a id="sas_lineage.translator.macros.Expansion.imports"></a>

#### imports

(offset in `text`, place) of each `proc import`. The place is one
number for all the turns of a loop, and another for each other call of
the macro, or `%include` of the file, that holds the statement.

<a id="sas_lineage.translator.macros.Expansion.listed"></a>

#### listed

As `doubted`, where a list read from a table was filled in.

<a id="sas_lineage.translator.macros.Expansion.absent"></a>

#### absent

Stretches of `text` that run only where their table is not there.

<a id="sas_lineage.translator.macros.Macro"></a>

## Macro

```python
@dataclass
class Macro()
```

A macro definition with its parameters and body.

<a id="sas_lineage.translator.macros.Macro.elsewhere"></a>

#### elsewhere

Read from another file: its lines are not lines of the program.

<a id="sas_lineage.translator.macros.Macro.minoperator"></a>

#### minoperator

`IN` and `#` are operators in the conditions it works out.

<a id="sas_lineage.translator.macros.PastedLine"></a>

## PastedLine

```python
class PastedLine(int)
```

The line of an `%include`, and where the code it brings in stands.

<a id="sas_lineage.translator.macros.PastedLine.__new__"></a>

#### \_\_new\_\_

```python
def __new__(cls, line: int, path: Path, own: int) -> PastedLine
```

Makes a line number that also remembers its file.

**Arguments**:

- `line` - the line number in the combined text.
- `path` - the file the line was read from.
- `own` - the line number within that file.


**Returns**:

  the new line, carrying its file and its own line number.

<a id="sas_lineage.translator.macros.PastedLine.__add__"></a>

#### \_\_add\_\_

```python
def __add__(lines: int) -> PastedLine
```

Moves a pasted line on by some lines in its file.

**Arguments**:

- `lines` - how many lines to move on.


**Returns**:

  a PastedLine at the same file, moved on by the given lines.

<a id="sas_lineage.translator.macros.Out"></a>

## Out

```python
@dataclass
class Out()
```

Output text that tracks the source line of each line.

<a id="sas_lineage.translator.macros.Out.followed"></a>

#### followed

How many parts `Expander.follow` has read.

<a id="sas_lineage.translator.macros.Out.add"></a>

#### add

```python
def add(text: str, line: int, still: bool = False) -> None
```

Appends text, recording the source line of each line.

**Arguments**:

- `text` - the text to append.
- `line` - the line number where the text starts.
- `still` - whether every line of the text comes from that one line.

<a id="sas_lineage.translator.macros.Out.cut"></a>

#### cut

```python
def cut() -> None
```

Goes on in a new line, from the line of what is added next.

<a id="sas_lineage.translator.macros.Out.whole_statements"></a>

#### whole\_statements

```python
def whole_statements() -> bool
```

Tells whether the last line ends a finished statement.

**Returns**:

  True when the last line holds statements and the last one ended.

<a id="sas_lineage.translator.macros.Out.tail"></a>

#### tail

```python
def tail(size: int = 4000) -> str
```

Returns the end of the text, for checks on recent code.

**Arguments**:

- `size` - about how many characters to return, counted from the end.


**Returns**:

  about the last size characters of the text.

<a id="sas_lineage.translator.macros.Held"></a>

## Held

```python
class Held(NamedTuple)
```

What following a program's values needs besides its text.

It needs what the log gives, and which macros are SAS's own.

<a id="sas_lineage.translator.macros.Held.at"></a>

#### at

(line, values, doubts) left by code that is not in the text, to
take as that line is reached.

<a id="sas_lineage.translator.macros.Held.ran"></a>

#### ran

The macros the log shows run.

<a id="sas_lineage.translator.macros.Held.answered"></a>

#### answered

Macro values a person gave, for names the code does not set.

<a id="sas_lineage.translator.macros.Uncounted"></a>

## Uncounted

```python
class Uncounted(NamedTuple)
```

A counted `%do` whose bounds name values the code does not say.

<a id="sas_lineage.translator.macros.is_macro"></a>

#### is\_macro

```python
def is_macro(source: str, library: object | None, name: str) -> bool
```

Whether a name is a macro in the source or library.

**Arguments**:

- `source` - SAS text to search for a macro definition.
- `library` - Library to look for a macro file in, or None.
- `name` - Name of the macro.


**Returns**:

  Whether the name is a macro.

<a id="sas_lineage.translator.macros.run_time_calls"></a>

#### run\_time\_calls

```python
def run_time_calls(
    source: str, library: object | None, ran: frozenset[str] = frozenset()
) -> run_time.WrittenOut
```

Macro calls and variables the source makes at run time.

**Arguments**:

- `source` - SAS text to read.
- `library` - Library to look for macro files in, or None.
- `ran` - Names of macros already run.


**Returns**:

  The calls and variables found, as WrittenOut.

<a id="sas_lineage.translator.macros.expand"></a>

#### expand

```python
def expand(source: str,
           library: object | None = None,
           for_columns: bool = False,
           held: Held | None = None) -> Expansion
```

Source text with its macro code worked out.

Never raises: a failure is returned as a problem on the expansion.

**Arguments**:

- `source` - SAS text whose macro code is to be worked out.
- `library` - Library to find macro files in, or None.
- `for_columns` - Whether to read run-time calls, for column lineage.
- `held` - Held answers and macros already run, or None.


**Returns**:

  The expanded source, with any problems found.

<a id="sas_lineage.translator.macros.Expander"></a>

## Expander

```python
class Expander()
```

Works out macro code over one pass of a source.

Holds the output, problems and state of that pass.

<a id="sas_lineage.translator.macros.Expander.__init__"></a>

#### \_\_init\_\_

```python
def __init__(source: str,
             frozen: set[str],
             known: dict[str, Value] | None = None) -> None
```

Sets up an expansion of one piece of SAS code.

**Arguments**:

- `source` - the SAS text to expand.
- `frozen` - names of macro variables fixed for this expansion.
- `known` - values already set before the text is expanded; none by
  default.

<a id="sas_lineage.translator.macros.Expander.run"></a>

#### run

```python
def run() -> None
```

Expands the whole source text from its first line.

<a id="sas_lineage.translator.macros.Expander.result"></a>

#### result

```python
def result() -> Expansion
```

Packs the finished expansion into one result.

**Returns**:

  the expanded text with its line map, problems, and the record of
  what ran and was decided.

<a id="sas_lineage.translator.macros.Expander.ran"></a>

#### ran

```python
def ran() -> frozenset[tuple[str, int]]
```

Lists the macro calls that ran whole and without doubt.

**Returns**:

  the (name, line) pairs of calls that ran whole, with no doubt about
  a redefinition.

<a id="sas_lineage.translator.macros.Expander.traced"></a>

#### traced

```python
def traced(text: str, i: int, line0: int) -> int
```

Expands a call in the program's own text and notes it.

The call is expanded as percent does, and noted with whether it and
every macro it calls ran whole.

**Arguments**:

- `text` - the text holding the call.
- `i` - the position of the percent sign in text.
- `line0` - the line number where text starts.


**Returns**:

  the position just past the expanded call.

<a id="sas_lineage.translator.macros.Expander.stream"></a>

#### stream

```python
def stream(text: str, line0: int) -> None
```

Walks text, expanding each macro and reference token.

**Arguments**:

- `text` - the SAS text to walk.
- `line0` - the line number where text starts.

<a id="sas_lineage.translator.macros.Expander.rows"></a>

#### rows

```python
def rows(text: str, end: int, line0: int) -> int
```

Copies typed-in datalines rows unchanged.

SAS does not resolve anything in these rows, so they are copied as they
are.

**Arguments**:

- `text` - the SAS text holding the datalines statement.
- `end` - the position just past the datalines statement's semicolon.
- `line0` - the line number where text starts.


**Returns**:

  the position where the copied rows stop, or end when no rows
  follow.

<a id="sas_lineage.translator.macros.Expander.take"></a>

#### take

```python
def take(line: int) -> None
```

Applies the held values for lines reached so far.

**Arguments**:

- `line` - the line number now reached.

<a id="sas_lineage.translator.macros.Expander.hold"></a>

#### hold

```python
def hold(name: str, text: str | None) -> None
```

Sets a name to a value, or marks it as not known.

A password is never put into the text.

**Arguments**:

- `name` - the macro variable name.
- `text` - its value, or None when that is not known.

<a id="sas_lineage.translator.macros.Expander.follow"></a>

#### follow

```python
def follow(statement: str | None = None) -> None
```

Drops values that a statement may have changed.

The macro processor does not run the statement, so each value it may
change is taken away, by the one rule of macro_text.

**Arguments**:

- `statement` - the SAS text just written; when None, the text written
  since the last step.

<a id="sas_lineage.translator.macros.Expander.doubt"></a>

#### doubt

```python
def doubt(token: str) -> None
```

Records doubt for values a token's references fill.

The doubt is recorded at the place where the next text is written.

**Arguments**:

- `token` - the text whose references may be doubtful.

<a id="sas_lineage.translator.macros.Expander.doubt_in"></a>

#### doubt\_in

```python
def doubt_in(raw: str) -> str | None
```

Returns the doubt a value built from raw carries.

**Arguments**:

- `raw` - the raw text the value is built from.


**Returns**:

  the doubt of the first referenced name that has one, or None.

<a id="sas_lineage.translator.macros.Expander.copy"></a>

#### copy

```python
def copy(piece: str, text: str, at: int, line0: int) -> None
```

Writes a piece of text with the source line it came from.

**Arguments**:

- `piece` - the text to write.
- `text` - the whole text the piece was taken from.
- `at` - where the piece starts within text.
- `line0` - the line number where text starts.

<a id="sas_lineage.translator.macros.Expander.single_quote_end"></a>

#### single\_quote\_end

```python
@staticmethod
def single_quote_end(text: str, i: int) -> int
```

Finds where a single-quoted SAS string ends.

**Arguments**:

- `text` - the SAS text.
- `i` - the position of the opening quote.


**Returns**:

  the position just past the closing quote, or i + 1 when it is never
  closed.

<a id="sas_lineage.translator.macros.Expander.leave_problem"></a>

#### leave\_problem

```python
def leave_problem(text: str, i: int) -> None
```

Gives the statement at `i` a line free of any problem.

A problem covers whole lines, but SAS reads statements and not lines.

**Arguments**:

- `text` - The macro text being read.
- `i` - Position in text of the statement that must have no problem
  line.

<a id="sas_lineage.translator.macros.Expander.raw"></a>

#### raw

```python
def raw(text: str,
        start: int,
        end: int,
        line0: int,
        why: str,
        branch: str = "") -> int
```

Copies a construct as written, flagged as a problem.

The construct's lines are marked as a problem, with the reason given.

**Arguments**:

- `text` - The macro text being read.
- `start` - Start of the construct in text.
- `end` - End of the construct in text.
- `line0` - Line number of the first line of text in the source.
- `why` - The reason the construct is a problem.
- `branch` - The `%if` this construct is, which is not worked out; empty
  if none.


**Returns**:

  The position where the construct ends, which is end.

<a id="sas_lineage.translator.macros.Expander.copy_steps"></a>

#### copy\_steps

```python
def copy_steps(text: str,
               start: int,
               end: int,
               line0: int,
               branch: str = "") -> None
```

Copies code as written, bracketing DATA branches.

A DATA statement that is a whole branch gets the %do and %end that mean
the same, since without them it is not read as the start of a step. In
an %if construct, the values it cannot change are filled in.

**Arguments**:

- `text` - The macro text being read.
- `start` - Start of the span in text.
- `end` - End of the span in text.
- `line0` - Line number of the first line of text in the source.
- `branch` - The `%if` construct the span belongs to; empty if none.

<a id="sas_lineage.translator.macros.Expander.filled"></a>

#### filled

```python
def filled(piece: str, branch: str) -> str
```

Fills in known macro values that the branch may not change.

A value is filled in only when it is plain and known, and the macro
that knows it is not there when the text is read again.

**Arguments**:

- `piece` - The text, left as written, to fill in.
- `branch` - The `%if` construct that may change values; empty if none.


**Returns**:

  The piece with the known values filled in.

<a id="sas_lineage.translator.macros.Expander.named_symdel"></a>

#### named\_symdel

```python
def named_symdel(piece: str, body: str) -> str
```

Fills in known values of names that %symdel deletes.

The macro that knows the value is not there when the text is read
again.

**Arguments**:

- `piece` - The part of body to fill in, left as written.
- `body` - The whole macro text the piece belongs to.


**Returns**:

  The piece with the known values of %symdel names filled in.

<a id="sas_lineage.translator.macros.Expander.unknown_argument"></a>

#### unknown\_argument

```python
def unknown_argument(word: str, text: str, after: int) -> str | None
```

Says why a macro function call cannot be worked out.

Only an argument that no value is given for is reported.

**Arguments**:

- `word` - Name of the macro function, without the %.
- `text` - The macro text the call is in.
- `after` - Position in text just after the function name.


**Returns**:

  The reason the call cannot be worked out, or None.

<a id="sas_lineage.translator.macros.Expander.percent"></a>

#### percent

```python
def percent(text: str, i: int, line0: int) -> int
```

Handles one %-construct in macro text.

A %* comment runs to its `;`. A construct that cannot be worked out is
copied as a problem.

**Arguments**:

- `text` - The macro text being read.
- `i` - Position of the `%` in text.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position where the construct ends.


**Raises**:

- `_Returned` - A `%return` ran in a running macro.

<a id="sas_lineage.translator.macros.Expander.label_end"></a>

#### label\_end

```python
def label_end(word: str, text: str, i: int, after: int) -> int | None
```

Finds where a `%name:` statement label ends.

A label takes no `;` and makes no text.

**Arguments**:

- `word` - Lower-case macro name before the colon.
- `text` - The macro text being read.
- `i` - Position of the `%` in text.
- `after` - Position just after the name.


**Returns**:

  The position where the label ends, or None when it is not a label.

<a id="sas_lineage.translator.macros.Expander.goto"></a>

#### goto

```python
def goto(text: str, i: int, after: int, line0: int) -> int
```

Jumps to the label %goto names, when that is worked out.

Where the target is not worked out, the statement is stepped over and
what follows it is not read.

**Arguments**:

- `text` - The macro text being read.
- `i` - Position of the `%` of the goto in text.
- `after` - Position just after the word goto.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position to continue at: the end of the statement when no jump
  is made.


**Raises**:

- `_Goto` - Carries the jump target when the label is found.

<a id="sas_lineage.translator.macros.Expander.jump"></a>

#### jump

```python
def jump(label: str) -> int | None
```

Finds the body position to go on at after a %goto label.

A body that jumps back is not followed at all, since a jump ahead may
have passed over what the jump back runs.

**Arguments**:

- `label` - The label to jump to, in lower case.


**Returns**:

  The position in the body to continue at, or None when it is not
  known.

<a id="sas_lineage.translator.macros.Expander.unknown"></a>

#### unknown

```python
def unknown(word: str, text: str, i: int, after: int, line0: int) -> int
```

Handles a macro call that is not known in this program.

Tries the built-in words, then the sum call, then the library's macro
files, and otherwise refuses the macro.

**Arguments**:

- `word` - Macro name, in lower case, without the %.
- `text` - The macro text being read.
- `i` - Position of the `%` in text.
- `after` - Position just after the macro name.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position where the call ends.


**Raises**:

- `Unsupported` - When the macro is not in the closed list and no
  library holds it.

<a id="sas_lineage.translator.macros.Expander.sum_call"></a>

#### sum\_call

```python
def sum_call(word: str, text: str, i: int, after: int,
             line0: int) -> int | None
```

Writes what %eval gives for whole numbers in open code.

Left alone when it is a statement of its own, when its value is
negative, or when it is longer than nine digits.

**Arguments**:

- `word` - Macro name, which must be `eval`.
- `text` - The macro text being read.
- `i` - Position of the `%` in text.
- `after` - Position just after the macro name.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position where the call ends, or None when it is left alone.

<a id="sas_lineage.translator.macros.Expander.stand_in"></a>

#### stand\_in

```python
def stand_in(word: str, text: str, i: int, after: int,
             line0: int) -> int | None
```

Writes a stand-in for a built-in macro call not worked out.

**Arguments**:

- `word` - Name of the built-in macro function, in lower case.
- `text` - The macro text being read.
- `i` - Position of the `%` in text.
- `after` - Position just after the function name.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position where the call ends, or None when word is no such
  call.

<a id="sas_lineage.translator.macros.Expander.own_statement"></a>

#### own\_statement

```python
def own_statement(text: str, end: int) -> bool
```

Tells whether a call ends a statement of its own.

**Arguments**:

- `text` - The macro text being read.
- `end` - Position just after the call in text.


**Returns**:

  True when the call is a statement of its own, which gives the step
  no value.

<a id="sas_lineage.translator.macros.Expander.written"></a>

#### written

```python
def written(call: Unknown, head: str, tail: str) -> str
```

The text that stands for a call's result at this place.

In a quote the call text is shown without % and &. A name keeps its
marker; otherwise the call becomes a quoted string.

**Arguments**:

- `call` - The unknown call to stand in for.
- `head` - The output text just before this place.
- `tail` - The source text just after the call.


**Returns**:

  The text that stands for the call's result in this place.

<a id="sas_lineage.translator.macros.Expander.doubt_unsaid"></a>

#### doubt\_unsaid

```python
def doubt_unsaid(call: str) -> None
```

Records a call's doubt when a value it uses is unknown.

A number worked out from a value the code does not say is as unknown as
that value.

**Arguments**:

- `call` - The text of the call whose values are checked.

<a id="sas_lineage.translator.macros.Expander.built_in"></a>

#### built\_in

```python
def built_in(word: str, text: str, i: int, after: int,
             line0: int) -> int | None
```

Works out a SAS macro word for reading the column names.

Used only to learn which columns a statement names, so a value that is
not known gives None.

**Arguments**:

- `word` - Name of the macro word, in lower case.
- `text` - The macro text being read.
- `i` - Position of the `%` in text.
- `after` - Position just after the word.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position where the word ends, or None when its value is not
  known.

<a id="sas_lineage.translator.macros.Expander.text_function"></a>

#### text\_function

```python
def text_function(word: str, inner: str, line: int) -> str | None
```

Works out the text a few SAS text macro functions give.

Covers eval, sysevalf, length, substr, index, scan and their q forms;
None when the result is not certain.

**Arguments**:

- `word` - Macro function name, in lower case.
- `inner` - The text between the function's parentheses.
- `line` - Line number of the call in the source.


**Returns**:

  The text the function gives, or None when that is not certain.

<a id="sas_lineage.translator.macros.Expander.scanned"></a>

#### scanned

```python
def scanned(args: list[str], trimmed: bool = False) -> str | None
```

Gives the word %scan picks, when that is certain.

**Arguments**:

- `args` - The arguments of the %scan call, as strings.
- `trimmed` - Whether the trimmed form of the function is wanted.


**Returns**:

  The word, or None where it is not certain.

<a id="sas_lineage.translator.macros.Expander.position"></a>

#### position

```python
def position(text: str) -> int | None
```

Gives the position number of %scan or %substr, or None.

Digits are read directly; an arithmetic sum is evaluated only during
lineage reading.

**Arguments**:

- `text` - The position or length argument as written.


**Returns**:

  The whole number above 0, or None when it is not known.

<a id="sas_lineage.translator.macros.Expander.construct_end"></a>

#### construct\_end

```python
def construct_end(word: str, text: str, i: int, after: int) -> int
```

Finds where a macro construct ends, for copying it whole.

**Arguments**:

- `word` - The keyword that opens the construct, such as let or if.
- `text` - The macro text being read.
- `i` - Position of the `%` that opens the construct.
- `after` - Position just after the keyword.


**Returns**:

  The position after the construct, or the keyword's end when its
  block cannot be read.

<a id="sas_lineage.translator.macros.Expander.comment_left_open"></a>

#### comment\_left\_open

```python
def comment_left_open(body: str) -> None
```

Notes a doubt when a macro statement's comment may run on.

Checks the code after a macro statement whose body has a /* that SAS
may read as a comment running on, or a comment that runs over
statements, as a /* in a path does. Does nothing unless translating for
columns.

**Arguments**:

- `body` - The raw text of the macro statement.

<a id="sas_lineage.translator.macros.Expander.statement_end"></a>

#### statement\_end

```python
def statement_end(text: str, start: int) -> int
```

Finds the `;` that ends a macro statement.

Quotes and a `;` inside a comment do not count. In column translation,
a comment that holds both a `;` and another /* is read as text, as is
an unclosed one, with a Gap.

**Arguments**:

- `text` - The macro text being read.
- `start` - Position at which to begin looking for the end.


**Returns**:

  Index of the `;`, or -1 when there is none or a quote never closes.

<a id="sas_lineage.translator.macros.Expander.find"></a>

#### find

```python
def find(name: str) -> Value | None
```

Looks up a macro variable in the scopes, innermost first.

Finding a value also carries its unsettled mark into the running count.

**Arguments**:

- `name` - The macro variable name to look up.


**Returns**:

  The value found, or None when no scope holds the name.

<a id="sas_lineage.translator.macros.Expander.marked"></a>

#### marked

```python
def marked(before: int, value: Value) -> Value
```

Flags a value unsettled if made after unsettled reads.

The count is compared with `before`, the count taken before the value
was made.

**Arguments**:

- `before` - The unsettled count taken before the value was made.
- `value` - The value that may be unsettled.


**Returns**:

  The value itself, or a copy marked unsettled.

<a id="sas_lineage.translator.macros.Expander.chosen"></a>

#### chosen

```python
@contextmanager
def chosen(before: int) -> Iterator[None]
```

Tracks the span of output that rests on unsettled values.

Around what runs because of values read since `unsettled` stood at
`before`: all it makes and sets rests on them.

**Arguments**:

- `before` - The unsettled count taken before the decision.


**Yields**:

  Nothing; control passes to the block it wraps.

<a id="sas_lineage.translator.macros.Expander.noted"></a>

#### noted

```python
def noted(read: Callable[[str, int, int], int], text: str, i: int,
          line0: int) -> int
```

Runs a read and notes any text it leaves unsettled.

The doubt is placed at the output position where the read began.

**Arguments**:

- `read` - The reader to run, given text, i and line0.
- `text` - The macro text being read.
- `i` - Position in text at which the read starts.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position where the read ends.

<a id="sas_lineage.translator.macros.Expander.assign"></a>

#### assign

```python
def assign(name: str, value: Value, sure: bool = False) -> None
```

Sets a macro variable in the scope that already holds it.

A value made under a decision is unsettled unless `sure`. After an
unfollowed jump, or where a person's answer to a Gap applies, the value
is replaced to match.

**Arguments**:

- `name` - The macro variable name the value is stored under.
- `value` - The value to store.
- `sure` - True when the value is certain, even under a decision.

<a id="sas_lineage.translator.macros.Expander.may_set_empty"></a>

#### may\_set\_empty

```python
def may_set_empty() -> None
```

Code that is not read may have set any macro variable.

An empty value is no longer one to compare.

<a id="sas_lineage.translator.macros.Expander.lose"></a>

#### lose

```python
def lose(written: str) -> None
```

Marks variables an unsettled name may have set as lost.

The name is matched as a pattern, with references resolved where they
settle.

**Arguments**:

- `written` - The name as written in the code, not yet settled.

<a id="sas_lineage.translator.macros.Expander.resolved"></a>

#### resolved

```python
def resolved(written: str) -> str | None
```

Replaces references in a written name where they settle.

Gives None rather than a guess when a referenced value is unknown.

**Arguments**:

- `written` - The name as written, which may hold references.


**Returns**:

  The name with references replaced, or None when a value is not
  worked out.

<a id="sas_lineage.translator.macros.Expander.macro_name"></a>

#### macro\_name

```python
def macro_name(written: str) -> str | None
```

Gives the lower-case macro name a written name stands for.

A name that is not a single plain word, or does not settle, gives None.

**Arguments**:

- `written` - The name as written, which may hold references.


**Returns**:

  The lower-case name, or None when it does not settle to one word.

<a id="sas_lineage.translator.macros.Expander.let"></a>

#### let

```python
def let(text: str, i: int, after: int, line0: int) -> int
```

Reads a %let statement and sets the variable it names.

Comments are taken out of the value when SAS would read them as part of
the statement. A value that cannot be worked out is recorded as
unsettled.

**Arguments**:

- `text` - The macro text being read.
- `i` - Position of the `%` that opens the statement.
- `after` - Position just after the `%let` keyword.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position just after the statement's `;`.


**Raises**:

- `Unsupported` - When the name is not plain, the statement has no end,
  or its value cannot be worked out.

<a id="sas_lineage.translator.macros.Expander.declare"></a>

#### declare

```python
def declare(word: str, text: str, after: int) -> int
```

Creates the names of a %global or %local, empty until set.

A %let inside a macro then sets the global one, which is why the names
are made here.

**Arguments**:

- `word` - Either global or local, the keyword that opened the
  statement.
- `text` - The macro text being read.
- `after` - Position just after the keyword.


**Returns**:

  The position just after the statement's `;`.


**Raises**:

- `Unsupported` - When the statement never ends or lists something
  besides plain names.

<a id="sas_lineage.translator.macros.Expander.settable"></a>

#### settable

```python
def settable(name: str, raw: str, value: Value) -> bool
```

Says whether a %let value may be kept as plain text.

Only a plain value set outside any macro is kept. A name that is set a
second time is frozen, so its value is not kept again.

**Arguments**:

- `name` - The macro variable name being set.
- `raw` - The value's text, trimmed.
- `value` - The value worked out for the name.


**Returns**:

  True when the value may be kept as plain text.

<a id="sas_lineage.translator.macros.Expander.define"></a>

#### define

```python
def define(text: str, i: int, after: int, line0: int) -> int
```

Records a %macro definition so later calls can run it.

A redefined name is noted. The body is kept as text and read at each
call.

**Arguments**:

- `text` - The macro text being read.
- `i` - Position of the `%` that opens the definition.
- `after` - Position just after the `%macro` keyword.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position just after the `%mend` statement's `;`, or the end of
  the text.


**Raises**:

- `Unsupported` - When the name is missing, the parameter list or
  options cannot be read, or the macro never closes.

<a id="sas_lineage.translator.macros.Expander.call_args"></a>

#### call\_args

```python
def call_args(name: str, macro: Macro, text: str,
              after: int) -> tuple[list[str], int]
```

Reads a macro call's arguments and where the call ends.

A call takes its argument list in parentheses, which may follow spaces
only when the macro has parameters.

**Arguments**:

- `name` - Name of the macro being called.
- `macro` - The macro definition being called.
- `text` - The macro text being read.
- `after` - Position just after the macro name.


**Returns**:

  The argument texts, and the position just after the call.


**Raises**:

- `Unsupported` - When the argument list never closes.

<a id="sas_lineage.translator.macros.Expander.call"></a>

#### call

```python
def call(name: str, text: str, i: int, after: int, line0: int) -> int
```

Runs a macro call, binding arguments to its parameters.

The call is kept on the running and site stacks while its body runs.

**Arguments**:

- `name` - Name of the macro to call.
- `text` - The macro text being read.
- `i` - Position of the `%` that opens the call.
- `after` - Position just after the macro name.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  The position just after the call.

<a id="sas_lineage.translator.macros.Expander.run_body"></a>

#### run\_body

```python
def run_body(name: str, macro: Macro, scope: dict[str, Value],
             carried: dict[str, str | None], line: int, at: int) -> int
```

Runs a macro body in its own scope, restoring state after.

Caller state such as doubts, jumps and the operator setting is restored
afterwards. A macro marked by a shared library is added as text and not
run.

**Arguments**:

- `name` - Name of the macro being run.
- `macro` - The definition whose body runs.
- `scope` - Macro variables bound to this call's parameters.
- `carried` - Doubts that came with each argument, by parameter name.
- `line` - Line number of the call in the source.
- `at` - Position just after the call, returned as the result.


**Returns**:

  The position just after the call.


**Raises**:

- `Unsupported` - When the macro calls itself too deeply.

<a id="sas_lineage.translator.macros.Expander.bind"></a>

#### bind

```python
def bind(name: str,
         macro: Macro,
         args: list[str],
         line: int,
         carried: dict[str, str | None] | None = None) -> dict[str, Value]
```

Builds the macro variables a call binds to its parameters.

Named arguments bind by name and the others by position. An empty
argument is skipped by position. A parameter with no argument takes its
default, or is empty. Each argument's doubt is kept in carried.

**Arguments**:

- `name` - Name of the macro being called.
- `macro` - The definition the arguments are bound to.
- `args` - The argument texts, in the order written.
- `line` - Line number of the call in the source.
- `carried` - Map that receives each parameter's doubt; a new one is
  made when None.


**Returns**:

  Macro variables by name, as set for the call.


**Raises**:

- `Unsupported` - When an argument names no parameter, or there are too
  many arguments.

<a id="sas_lineage.translator.macros.Expander.run_from"></a>

#### run\_from

```python
def run_from(body: str, line0: int) -> None
```

Streams a macro body, resuming at each %goto label.

**Arguments**:

- `body` - The macro body text to stream.
- `line0` - Line number of the first line of body in the source.

<a id="sas_lineage.translator.macros.Expander.block_end"></a>

#### block\_end

```python
def block_end(word: str, text: str, i: int, after: int) -> int
```

Index after the construct that starts at i.

Works out where a %do, %else or %if construct ends.

**Arguments**:

- `word` - Keyword that opens the construct: do, else or if.
- `text` - The macro text the construct is in.
- `i` - Position of the construct's % in text.
- `after` - Position just past the keyword in text.


**Returns**:

  Index after the construct.

<a id="sas_lineage.translator.macros.Expander.do_parts"></a>

#### do\_parts

```python
def do_parts(text: str, after: int) -> tuple[str, int, int, int]
```

Splits a %do block into header, body and end positions.

**Arguments**:

- `text` - The macro text the %do is in.
- `after` - Position just past the %do keyword in text.


**Returns**:

  The header text, body start, body end and index after %end;.


**Raises**:

- `Unsupported` - when the %do has no semicolon or never closes with
  %end.

<a id="sas_lineage.translator.macros.Expander.action"></a>

#### action

```python
def action(text: str, at: int) -> tuple[int, int, int]
```

Finds the start and stop of what a %then or %else runs.

The end can lie past the stop, as it does for a %do block.

**Arguments**:

- `text` - The macro text the %then or %else is in.
- `at` - Position just past the %then or %else keyword in text.


**Returns**:

  The start and stop of the text run, and where the action ends.


**Raises**:

- `Unsupported` - when the action has no statement, or an %if in it
  could take the %else.

<a id="sas_lineage.translator.macros.Expander.if_parts"></a>

#### if\_parts

```python
def if_parts(
    text: str, after: int
) -> tuple[str, tuple[int, int, int], tuple[int, int, int] | None, int]
```

Splits a %if into its condition, branches and end.

**Arguments**:

- `text` - The macro text the %if is in.
- `after` - Position just past the %if keyword in text.


**Returns**:

  The condition text, the %then action, the %else action or None, and
  the end index.


**Raises**:

- `Unsupported` - when the %if has no %then, or its branches cannot be
  read.

<a id="sas_lineage.translator.macros.Expander.either_if"></a>

#### either\_if

```python
def either_if(text: str, then: tuple[int, int, int]) -> bool
```

Whether a %else could pair with this %if or its %then.

A %else could belong to this %if or to the %if that is the whole of its
%then.

**Arguments**:

- `text` - The macro text the %if is in.
- `then` - Start, stop and end of the %then action.


**Returns**:

  True when a %else could belong to either %if.

<a id="sas_lineage.translator.macros.Expander.if_"></a>

#### if\_

```python
def if_(text: str, i: int, after: int, line0: int) -> int
```

Streams the branch of a %if that its condition picks.

**Arguments**:

- `text` - The macro text the %if is in.
- `i` - Position of the % of the %if in text.
- `after` - Position just past the %if keyword in text.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  Index after the %if construct.


**Raises**:

- `Unsupported` - when the condition or branch cannot be settled, or a
  %else could belong to either %if.

<a id="sas_lineage.translator.macros.Expander.fetches"></a>

#### fetches

```python
def fetches(cond: str, text: str, yes: tuple[int, int, int],
            no: tuple[int, int, int] | None) -> bool
```

Whether the %if only downloads a table that is not there.

**Arguments**:

- `cond` - Condition text of the %if.
- `text` - The macro text the %if is in.
- `yes` - Start, stop and end of the %then action.
- `no` - Start, stop and end of the %else action, or None.


**Returns**:

  True when the %if only downloads a table that is not there.

<a id="sas_lineage.translator.macros.Expander.do"></a>

#### do

```python
def do(text: str, i: int, after: int, line0: int) -> int
```

Streams a %do block, unrolling a counted loop when it can.

A loop whose count is data's to say is read once.

**Arguments**:

- `text` - The macro text the %do is in.
- `i` - Position of the % of the %do in text.
- `after` - Position just past the %do keyword in text.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  Index after the %do block.


**Raises**:

- `Unsupported` - when the %do is not a counted loop, has a zero step,
  runs more than 1000 times, or its count cannot be settled.

<a id="sas_lineage.translator.macros.Expander.whole"></a>

#### whole

```python
def whole(text: str, line: int) -> int
```

Evaluates a %do bound that must be a whole number.

**Arguments**:

- `text` - The bound text to evaluate.
- `line` - Line number of the text in the source.


**Returns**:

  The bound as a whole number.


**Raises**:

- `Unsupported` - when the bound is not a whole number.

<a id="sas_lineage.translator.macros.Expander.truth"></a>

#### truth

```python
def truth(text: str, line: int) -> bool
```

Evaluates an %if condition as true or false.

**Arguments**:

- `text` - The condition text to evaluate.
- `line` - Line number of the text in the source.


**Returns**:

  True when the condition holds.


**Raises**:

- `Unsupported` - when the condition is not a number.

<a id="sas_lineage.translator.macros.Expander.reference"></a>

#### reference

```python
def reference(text: str, i: int, line0: int) -> int
```

Copies one &-reference as the text its value stands for.

**Arguments**:

- `text` - The macro text the reference is in.
- `i` - Position of the & in text.
- `line0` - Line number of the first line of text in the source.


**Returns**:

  Index after the reference.


**Raises**:

- `Unsupported` - when the value cannot be worked out and no stand-in
  applies.

<a id="sas_lineage.translator.macros.Expander.one_value"></a>

#### one\_value

```python
def one_value(name: str, head: str, tail: str, why: str) -> str | None
```

Stands in for an &name whose value is not known.

Records a doubt on what the value reaches, since it can only be one
value.

**Arguments**:

- `name` - Name of the macro variable, without &.
- `head` - Text written before the reference.
- `tail` - Text written after the reference.
- `why` - Reason the value is not known.


**Returns**:

  Stand-in text for &name, or None when none applies.

<a id="sas_lineage.translator.macros.Expander.rescanned"></a>

#### rescanned

```python
def rescanned(token: str, text: str, end: int, line: int) -> tuple[str, int]
```

Passes every && in a reference token, and where it ends.

The reference a pass leaves takes its own period from the text, as
`&&name&i..` does.

**Arguments**:

- `token` - The reference token to pass.
- `text` - The macro text the token is in.
- `end` - Position in text where the token ends.
- `line` - Line number of the token in the source.


**Returns**:

  The token with && passed, and the position where it then ends.

<a id="sas_lineage.translator.macros.Expander.collapse"></a>

#### collapse

```python
def collapse(token: str, line: int) -> str
```

One pass: && becomes &, a lone &name is replaced.

**Arguments**:

- `token` - The token to collapse.
- `line` - Line number of the token in the source.


**Returns**:

  The token after one pass.

<a id="sas_lineage.translator.macros.Expander.plain"></a>

#### plain

```python
def plain(value: Value) -> str
```

Text of a value used to decide, not as a value.

Used where a fixed text is needed, such as a name, a condition or a
loop.

**Arguments**:

- `value` - The Value to read as fixed text.


**Returns**:

  The text of the value.


**Raises**:

- `Unsupported` - when the value is made by data, is not worked out, or
  is a query or run date.

<a id="sas_lineage.translator.macros.Expander.emit"></a>

#### emit

```python
def emit(value: Value, before: str, tail: str, text: str, end: int) -> str
```

Returns the text a reference to value stands for.

**Arguments**:

- `value` - The Value the reference resolves to.
- `before` - Text written before the reference.
- `tail` - Text written after the reference.
- `text` - The macro text the reference is in.
- `end` - Position in text just after the reference.


**Returns**:

  Text to write in place of the reference.


**Raises**:

- `Unsupported` - when the value cannot be written as fixed text.

<a id="sas_lineage.translator.macros.Expander.query_text"></a>

#### query\_text

```python
def query_text(source: Source, before: str, tail: str) -> str
```

A value read from a table, as the query that reads it.

**Arguments**:

- `source` - The Source that reads the value from a table.
- `before` - Text written before the value.
- `tail` - Text written after the value.


**Returns**:

  The query text, in parentheses unless it is a list.


**Raises**:

- `Unsupported` - when the value cannot stand where a query can, or a
  list of values is not inside an IN list.

<a id="sas_lineage.translator.macros.Expander.note_read"></a>

#### note\_read

```python
def note_read(source: Source) -> None
```

Notes a read of a table that may find it empty.

**Arguments**:

- `source` - The Source whose table is read.

<a id="sas_lineage.translator.macros.Expander.rows_counted"></a>

#### rows\_counted

```python
def rows_counted(loop: re.Match, body: str) -> str
```

Folds a counted %do loop of one insert into one insert.

The loop must count the rows of a table, and its body must be one
insert ... select that never uses the loop variable.

**Arguments**:

- `loop` - The regex match of the %do header, with the loop variable,
  start, bound and any extra clause.
- `body` - The text of the loop body.


**Returns**:

  The single insert over the rows, or an empty string when the loop
  does not fit.

<a id="sas_lineage.translator.macros.Expander.variable"></a>

#### variable

```python
def variable(source: Source) -> Variable
```

Makes the macro variable that stands for a source's value.

A run date gets its value from its run expression; any other name keeps
its default. Each distinct expression gets one stable sentinel number,
so the same source reuses its variable.

**Arguments**:

- `source` - The source to make a variable for: a run date, or a named
  variable with its default.


**Returns**:

  The variable, reused when one already has the same expression.


**Raises**:

- `Unsupported` - two variables got the same code number.

<a id="sas_lineage.translator.macros.Expander.bound_value"></a>

#### bound\_value

```python
def bound_value(macro: Macro, key: str, raw: str, line: int) -> Value
```

Works out a macro call argument, keeping a quoted = as text.

Lineage reads a quoted = as text like any other, so it is kept, and the
call is refused when the macro compares or copies it.

**Arguments**:

- `macro` - The macro the argument is passed to.
- `key` - The name of the macro parameter the argument binds.
- `raw` - The argument text as written in the call.
- `line` - The line of the call in the source.


**Returns**:

  The value of the argument.


**Raises**:

- `Unsupported` - the quoted = in the key is compared or copied by the
  macro.

<a id="sas_lineage.translator.macros.Expander.value_of"></a>

#### value\_of

```python
def value_of(raw: str, line: int, trimmed: bool = False) -> Value
```

Works out the value of macro text, keeping where it came from.

A whole &name or %sysfunc(...) keeps its source; anything else is plain
text.

**Arguments**:

- `raw` - The macro text to work out.
- `line` - The line of the source the text sits on.
- `trimmed` - Whether the text is a value whose ends are stripped.


**Returns**:

  The worked-out value, keeping its source where it has one.


**Raises**:

- `Unsupported` - the text holds a macro function that is not worked
  out, and no call of a built-in macro function explains it.

<a id="sas_lineage.translator.macros.Expander.data_made"></a>

#### data\_made

```python
def data_made(raw: str) -> Unknown | None
```

Says why macro text depends on data the code does not give.

A macro that ran, according to the log, is not held back, since its log
says more than reading it once.

**Arguments**:

- `raw` - The macro text to check for references.


**Returns**:

  The reason the text is unknown, or None when it is known.

<a id="sas_lineage.translator.macros.Expander.whole_call"></a>

#### whole\_call

```python
def whole_call(raw: str) -> Unknown | None
```

Finds the built-in macro function that is all of the text.

**Arguments**:

- `raw` - The macro text to check for one call.


**Returns**:

  The unknown the call makes, or None when the text is not one such
  call.

<a id="sas_lineage.translator.macros.Expander.supplied"></a>

#### supplied

```python
def supplied(word: str) -> bool
```

Whether a macro we were given has this name.

**Arguments**:

- `word` - The lower case name of the macro.


**Returns**:

  True when a macro we were given, or one in the library, has the
  name.

<a id="sas_lineage.translator.macros.Expander.exact"></a>

#### exact

```python
def exact(word: str,
          inner: str,
          line: int,
          trimmed: bool = False) -> str | None
```

Works out a macro function of SAS on known text, or None.

**Arguments**:

- `word` - The lower case name of the macro function.
- `inner` - The text between the function's parentheses.
- `line` - The line of the source the call sits on.
- `trimmed` - Whether the blanks at the ends of the result do not count.


**Returns**:

  The text the function gives, or None when it is not sure.

<a id="sas_lineage.translator.macros.Expander.literal"></a>

#### literal

```python
def literal(raw: str,
            line: int,
            words: bool = False,
            test: bool = False,
            trimmed: bool = False) -> str
```

Works out every &name and %sysfunc in text as its text.

The words flag works out every function of EXACT, and the test flag
those of IN_A_TEST.

**Arguments**:

- `raw` - The macro text to work out.
- `line` - The line of the source the text sits on.
- `words` - Whether to work out every exact function in the text.
- `test` - Whether to work out the functions allowed in a test.
- `trimmed` - Whether the text is a value whose ends are stripped, so a
  function that is all of it is too.


**Returns**:

  The text with every reference and function worked out.


**Raises**:

- `Unsupported` - a macro function in the text is not worked out, or a
  %sysfunc never closes.

<a id="sas_lineage.translator.macros.Expander.one_plain"></a>

#### one\_plain

```python
def one_plain(found: re.Match) -> str
```

Works out one &name match as its plain text.

**Arguments**:

- `found` - The match of one &name reference in the text.


**Returns**:

  The plain text of the reference, or the match as written when the
  name is unknown.

<a id="sas_lineage.translator.macros.Expander.stream_sysfunc"></a>

#### stream\_sysfunc

```python
def stream_sysfunc(text: str, i: int, after: int, line0: int) -> int
```

Writes one %sysfunc into the stream and gives its end.

The value replaces the call where it can be given; otherwise the call's
text is copied.

**Arguments**:

- `text` - The text of the stream holding the call.
- `i` - The position in the text where the call starts.
- `after` - The position just after the function name, before its
  parentheses.
- `line0` - The line of the source that the text starts on.


**Returns**:

  The position of the closing parenthesis of the call.


**Raises**:

- `Unsupported` - the call has no parentheses, or its parentheses never
  close.

<a id="sas_lineage.translator.macros.Expander.sysfunc"></a>

#### sysfunc

```python
def sysfunc(inner: str, line: int, trimmed: bool = False) -> Value
```

Works out the value of a %sysfunc call's inner text.

**Arguments**:

- `inner` - The text inside the %sysfunc parentheses: the function and
  its format.
- `line` - The line of the source the call sits on.
- `trimmed` - Whether the blanks at the ends of the result do not count.


**Returns**:

  The value, with its source when it is a run date.


**Raises**:

- `Unsupported` - the function gives no value in SAS, such as a date or
  number out of range.

<a id="sas_lineage.translator.macros.Expander.dated"></a>

#### dated

```python
def dated(value: Value) -> str
```

Writes a macro date as a SAS date in a date comparison.

A bare day number carries no type into SQL, so the date is written out
where a date column is compared with it.

**Arguments**:

- `value` - The macro value to write, with its text and whether it is a
  date.


**Returns**:

  The date as a quoted SAS date literal, or the value's text when no
  date comparison is near.

<a id="sas_lineage.translator.macros.Expander.function"></a>

#### function

```python
def function(text: str, line: int, trimmed: bool = False) -> int | str | Run
```

Works out a function called in %sysfunc to its value.

**Arguments**:

- `text` - The function call text, with its name and arguments.
- `line` - The line of the source the call sits on.
- `trimmed` - Whether the blanks at the ends of the result do not count.


**Returns**:

  The value the call gives, or a run for functions that depend on the
  run.


**Raises**:

- `Unsupported` - the text is not a function call, or the call is not
  worked out.

<a id="sas_lineage.translator.macros.Expander.of_text"></a>

#### of\_text

```python
def of_text(name: str, written: list[str], line: int,
            trimmed: bool) -> str | None
```

Works out a character function of %sysfunc on known text.

The blanks written round a list and its delimiters may count, so they
are kept as written.

**Arguments**:

- `name` - The name of the character function, in lower case.
- `written` - The argument texts as written in the call, before any
  work.
- `line` - The line of the source the call sits on.
- `trimmed` - Whether the text is a value whose ends are stripped.


**Returns**:

  The text the function gives, or None when it is not sure.

<a id="sas_lineage.translator.macros.Expander.word_place"></a>

#### word\_place

```python
def word_place(name: str, args: list[str], line: int) -> int | None
```

Works out where a word sits in a source, as indexw does.

**Arguments**:

- `name` - The function name, indexw or findw.
- `args` - The two argument texts: the source and the word.
- `line` - The line of the source the call sits on.


**Returns**:

  The position of the word, 0 when it is absent, or None when not
  sure.

<a id="sas_lineage.translator.macros.Expander.year"></a>

#### year

```python
def year(year: int) -> int
```

Gives the full four-digit year for a two-digit year.

Years of 100 or more are already full. A two-digit year is not read
when the program sets yearcutoff, since that would change its meaning.

**Arguments**:

- `year` - The year as written, two-digit or already full.


**Returns**:

  The full year.


**Raises**:

- `Unsupported` - a two-digit year is given in a program that sets
  yearcutoff=, or the year is refused.

<a id="sas_lineage.translator.macros.Expander.word"></a>

#### word

```python
def word(text: str) -> str
```

Works out a function's word argument as plain text.

**Arguments**:

- `text` - The argument text, with any quotes around it.


**Returns**:

  The plain text of the word.

<a id="sas_lineage.translator.macros.Expander.argument"></a>

#### argument

```python
def argument(text: str, line: int) -> int | str | Run
```

Works out a numeric or text argument of a function call.

**Arguments**:

- `text` - The argument text as written.
- `line` - The line of the source the argument sits on.


**Returns**:

  The number, text or run the argument gives.

<a id="sas_lineage.translator.macros.Expander.coerce"></a>

#### coerce

```python
@staticmethod
def coerce(text: str) -> int | str
```

Turns whole-number text into an int, other text unchanged.

**Arguments**:

- `text` - The text to convert.


**Returns**:

  The int, or the text unchanged when it is not a whole number.

<a id="sas_lineage.translator.macros.Expander.number"></a>

#### number

```python
def number(text: str, line: int) -> int
```

Reads an argument that must be a whole number.

**Arguments**:

- `text` - The text of the argument to read.
- `line` - The source line the text is on.


**Returns**:

  The whole number the argument stands for.


**Raises**:

- `Unsupported` - The argument is not a whole number.

<a id="sas_lineage.translator.macros.Expander.intnx"></a>

#### intnx

```python
def intnx(args: list[str], line: int) -> int | Run
```

Works out SAS INTNX of a date or a date value.

Only the day, month and year intervals are worked out, and only on
dates, not on times or text.

**Arguments**:

- `args` - The interval, the start, the count and the optional
  alignment, as written.
- `line` - The source line of the call, for looking up names.


**Returns**:

  The shifted date as a day count, or the date value with the shift
  recorded on it.


**Raises**:

- `Unsupported` - The interval, the alignment or the start is not one
  that is worked out.

<a id="sas_lineage.translator.macros.Expander.put"></a>

#### put

```python
def put(value: Run | int, fmt: str) -> Run | str
```

Works out SAS PUT of a date with a known format.

**Arguments**:

- `value` - The date to format, as a day count or a date value.
- `fmt` - The SAS format name as written in the code.


**Returns**:

  The formatted text, or the date value with the format set on it.


**Raises**:

- `Unsupported` - The format is not worked out, or the value is not a
  plain date.

<a id="sas_lineage.translator.macros.Expander.number_read"></a>

#### number\_read

```python
@staticmethod
def number_read(text: str, width: str, places: str) -> str
```

Reads a w.d informat value into BEST12 text.

The result is text, so that it is never taken for a date.

**Arguments**:

- `text` - The text read from the source, to be turned into a number.
- `width` - The width w of the w.d informat.
- `places` - The number of decimal places d, or empty for none.


**Returns**:

  The whole number as text, when it can be worked out exactly.


**Raises**:

- `Unsupported` - The text does not read as a whole number that can be
  worked out exactly.

<a id="sas_lineage.translator.macros.Expander.inputn"></a>

#### inputn

```python
@staticmethod
def inputn(text: str, informat: str) -> int
```

Reads a date text with an informat as a day count.

**Arguments**:

- `text` - The date text to read.
- `informat` - The SAS informat name the text is written in.


**Returns**:

  The day count of the date, from the epoch the module uses.


**Raises**:

- `Unsupported` - The informat is not worked out, or the text is not a
  date in it.

<a id="sas_lineage.translator.macros.Expander.evaluate"></a>

#### evaluate

```python
def evaluate(text: str, line: int) -> int | bool | str
```

Works out a %eval condition or sum over numbers and words.

The result is an int, a bool or a str, as %eval gives it.

**Arguments**:

- `text` - The condition or sum text, as written in the code.
- `line` - The source line of the text, for looking up macro values.


**Returns**:

  The value of the condition or sum: an int, a bool or a str.


**Raises**:

- `Unsupported` - A quoted = is compared, or IN is used with
  MINDELIMITER=.

<a id="sas_lineage.translator.macros.searched"></a>

#### searched

```python
def searched(texts: list[str]) -> list[str] | None
```

Texts of a word search as SAS holds them.

Line breaks become blanks. None is returned when a text has a tab or a
comment, which SAS would drop.

**Arguments**:

- `texts` - Texts of the word search.


**Returns**:

  The texts with line breaks as blanks, or None.

<a id="sas_lineage.translator.macros.shift"></a>

#### shift

```python
def shift(day: datetime.date, interval: str, count: int,
          align: str) -> datetime.date
```

Date moved by an interval, as SAS intnx does.

Works on a date for day, month and year.

**Arguments**:

- `day` - Date to shift.
- `interval` - Unit to shift by: day, month or year.
- `count` - Number of units to shift by.
- `align` - Where to land: s keeps the day, e the last day of the period,
  else the first.


**Returns**:

  The shifted date, placed as align says.

<a id="sas_lineage.translator.macros.Condition"></a>

## Condition

```python
class Condition()
```

`%if` expressions: or, and, not, comparisons and + - * on numbers.

The operators work on whole numbers. Numbers compare as numbers when both
are, otherwise as text.

<a id="sas_lineage.translator.macros.Condition.__init__"></a>

#### \_\_init\_\_

```python
def __init__(text: str,
             minoperator: bool = False,
             empty: bool = False) -> None
```

Prepares a condition text for evaluation.

A `&name` still in the text is unknown, not empty, so `empty` does not
apply to it.

**Arguments**:

- `text` - The condition text, as written in the code.
- `minoperator` - Whether IN is read as an operator, and # as an infix
  IN.
- `empty` - A side of = or ^= with nothing in it is the value of an
  empty macro variable.


**Raises**:

- `Unsupported` - The condition text is not understood.

<a id="sas_lineage.translator.macros.Condition.run"></a>

#### run

```python
def run() -> int | bool | str
```

Works out the whole condition as one value.

**Returns**:

  The value of the condition: an int, a bool or a str.


**Raises**:

- `Unsupported` - The condition is empty, or tokens are left over after
  it.

<a id="sas_lineage.translator.macros.Condition.peek"></a>

#### peek

```python
def peek(*ops: str) -> str | None
```

Looks at the next token for one of the given operators.

**Arguments**:

- `*ops` - The operators to look for.


**Returns**:

  The next operator if it is one of ops, otherwise None.

<a id="sas_lineage.translator.macros.Condition.take"></a>

#### take

```python
def take() -> None
```

Moves on past the current token.

<a id="sas_lineage.translator.macros.Condition.or_"></a>

#### or\_

```python
def or_() -> int | bool | str
```

Works out an OR of conditions, left to right.

**Returns**:

  The value of the chain, joined by OR where one appears.

<a id="sas_lineage.translator.macros.Condition.and_"></a>

#### and\_

```python
def and_() -> int | bool | str
```

Works out an AND of conditions, left to right.

**Returns**:

  The value of the chain, joined by AND where one appears.

<a id="sas_lineage.translator.macros.Condition.not_"></a>

#### not\_

```python
def not_() -> int | bool | str
```

Passes the level of a condition down to compare.

It holds no NOT of its own; the caret is handled under atom.

**Returns**:

  The value of the comparison.

<a id="sas_lineage.translator.macros.Condition.compare"></a>

#### compare

```python
def compare() -> int | bool | str
```

Works out a comparison such as = or < on two values.

Numbers are compared as numbers when both sides are, otherwise as text.
An empty side is compared as an empty value.

**Returns**:

  The comparison result, or the left value when no operator follows.

<a id="sas_lineage.translator.macros.Condition.among"></a>

#### among

```python
def among(left: int | bool | str) -> bool
```

Works out whether a value is one of an IN list.

The list is the words, parted by blanks, up to the end, a `)`, an AND
or an OR.

**Arguments**:

- `left` - The value to look for in the list.


**Returns**:

  Whether left matches any item in the list.


**Raises**:

- `Unsupported` - The list is empty, the left side is empty, or the list
  does not end correctly.

<a id="sas_lineage.translator.macros.Condition.sum"></a>

#### sum

```python
def sum() -> int | bool | str
```

Works out a sum or difference of values, left to right.

**Returns**:

  The sum or difference, or the single value when there is none.

<a id="sas_lineage.translator.macros.Condition.product"></a>

#### product

```python
def product() -> int | bool | str
```

Works out a product of values, left to right.

**Returns**:

  The product, or the single value when there is no *.

<a id="sas_lineage.translator.macros.Condition.atom"></a>

#### atom

```python
def atom() -> int | bool | str
```

Reads one value, with any unary minus, NOT or brackets.

**Returns**:

  The value read, or the value of the bracketed part.


**Raises**:

- `Unsupported` - The condition ends early, a bracket is not closed, or
  a token is not a value.

<a id="sas_lineage.translator.macros.Condition.number"></a>

#### number

```python
@staticmethod
def number(value: int | bool | str) -> int
```

Checks a value is a whole number and returns it.

**Arguments**:

- `value` - The value to check.


**Returns**:

  The value as an int; a bool is taken as 0 or 1.


**Raises**:

- `Unsupported` - The value is text where a number is needed.

<a id="sas_lineage.translator.macros.table_value_reason"></a>

#### table\_value\_reason

```python
def table_value_reason(source: Source) -> str
```

Why a table-read macro variable is only a value.

Uses the reason recorded on the source when there is one.

**Arguments**:

- `source` - Source of the macro variable.


**Returns**:

  Why the variable cannot be used beyond a value, as text.

<a id="sas_lineage.translator.macros.data_values"></a>

#### data\_values

```python
def data_values(source: str) -> tuple[str, dict[str, Value]]
```

Takes macro values read from tables out as queries.

Macro variables SAS reads from a table. A single select ... into :name from
... statement giving one value, or a list, is taken out of the text and
becomes a query where the value is used. Every other way of filling a
variable from data is remembered with its reason, so that using it makes a
Stub.

**Arguments**:

- `source` - SAS text to read.


**Returns**:

  The text with those statements removed, and the values by name.

<a id="sas_lineage.translator.macros.written_tables"></a>

#### written\_tables

```python
def written_tables(source: str) -> list[tuple[int, str]]
```

Positions and names of the tables a program may change.

A name that cannot be known is EVERYTHING; names have no library.

**Arguments**:

- `source` - SAS text to read.


**Returns**:

  List of (position, name) for each table the program may change.

<a id="sas_lineage.translator.macros.query_refusal"></a>

#### query\_refusal

```python
def query_refusal(head: re.Match, written: set[str]) -> str
```

Reason a select query cannot be made a value query.

**Arguments**:

- `head` - Match of a select ... into statement, with its parts.
- `written` - Names of the tables the program writes.


**Returns**:

  Reason the query cannot be used, or an empty string.

<a id="sas_lineage.translator.branch_calls"></a>

# branch\_calls

The macros called in the branches of a `%if` that cannot be decided.

<a id="sas_lineage.translator.branch_calls.copy"></a>

#### copy

```python
def copy(expander: macros.Expander, text: str, i: int, end: int, line0: int,
         why: str) -> bool
```

Copies an %if construct with its macro calls expanded.

It copies the construct at text[i:end], so a step it writes keeps the same
problem as one written there.

**Arguments**:

- `expander` - The expander that writes the output and tracks the program's
  macros.
- `text` - The program source text.
- `i` - Start position of the %if construct in text.
- `end` - End position of the construct in text.
- `line0` - Line number that text starts on.
- `why` - The reason recorded with the problem for the copied lines.


**Returns**:

  True if the construct was copied. Otherwise False, with nothing
  written, when no branch calls a macro or a call ends after the
  construct.

<a id="sas_lineage.translator.shared"></a>

# shared

Macros kept in other files: found, followed, and some kept as dbt macros.

A `%include` with a quoted path is read from the program's folder, the code
folder or a `--macro-dir`; a full path of another machine is read as the
`--macro-dir` file of that name, and so, for lineage only, is a path with a
macro variable whose value is not known where the file name is written whole.
A macro the program does not define is searched for in the macro folders, in
the order given, first match wins.

A macro from a macro folder becomes a dbt macro only when its body, with
its own `%let`, `%local` and `%global` statements removed, holds no `;`,
`%if` or `%do` and the translator reads it as one SQL expression. The
program is read twice, once with such calls written out (the truth) and
once with each as a call of a placeholder function; the second is kept only
when every step is the same as the first once each call is replaced by the
macro's SQL. Anything else is worked out in place.

<a id="sas_lineage.translator.shared.Template"></a>

## Template

```python
@dataclass
class Template()
```

A macro worked out once as one SQL expression.

`tree` has a column named `PROBE + parameter` where each argument goes.
`text` is the macro file.

<a id="sas_lineage.translator.shared.NotRead"></a>

## NotRead

```python
class NotRead(macros.Unsupported)
```

An unread `%include` or macro call, listing `paths` or `texts`.

`paths` are the supplied files that could be it. `texts` is the code the
call might run.

<a id="sas_lineage.translator.shared.NotRead.__init__"></a>

#### \_\_init\_\_

```python
def __init__(
    message: str, paths: Iterable[Path] = (),
    texts: Iterable[str] = ()) -> None
```

Creates an error that names its files and texts.

**Arguments**:

- `message` - the text describing the error.
- `paths` - the files the error concerns.
- `texts` - the texts the error concerns.

<a id="sas_lineage.translator.shared.NotRead.code"></a>

#### code

```python
def code() -> list[str]
```

The code that might have run.

**Returns**:

  `texts`, then the text of each file of `paths`.


**Raises**:

- `OSError` - A file of `paths` cannot be read.

<a id="sas_lineage.translator.shared.Ambiguous"></a>

## Ambiguous

```python
class Ambiguous(NotRead)
```

More than one supplied file could be the one an `%include` names.

<a id="sas_lineage.translator.shared.Library"></a>

## Library

```python
class Library()
```

Where shared macros are searched for, and macros kept as dbt macros.

They are those kept while one program was read.

<a id="sas_lineage.translator.shared.Library.__init__"></a>

#### \_\_init\_\_

```python
def __init__(code_dir: Path | None = None,
             macro_dirs: tuple[Path, ...] = (),
             here: Path | None = None,
             mark: bool = False) -> None
```

Creates a library of SAS macros for reading code.

**Arguments**:

- `code_dir` - the folder of the code being read, if known.
- `macro_dirs` - the folders that hold macro files.
- `here` - the folder of the program being read, if known.
- `mark` - whether the library marks its output.

<a id="sas_lineage.translator.shared.Library.unread"></a>

#### unread

```python
def unread() -> Library
```

A fresh library with nothing read, sharing name notes.

Its name matches and unread-file notes are the same lists as this
one's, so both record into them.

**Returns**:

  a new library that has read no macros, sharing this library's notes
  of files matched by name.

<a id="sas_lineage.translator.shared.Library.for_program"></a>

#### for\_program

```python
def for_program(file: str) -> Library
```

A copy of this library set up for one program.

**Arguments**:

- `file` - the program's file, relative to the code folder.


**Returns**:

  a copy placed in the program's folder, with no macro templates used
  yet.

<a id="sas_lineage.translator.shared.Library.marking"></a>

#### marking

```python
def marking() -> Library
```

A copy of this library with marking turned on.

**Returns**:

  a copy with marking turned on and no macro templates used yet.

<a id="sas_lineage.translator.shared.Library.macro_file"></a>

#### macro\_file

```python
def macro_file(name: str, pass_unreadable: bool = False) -> Path | None
```

Finds the file that defines a macro of a name.

**Arguments**:

- `name` - the macro name to look up.
- `pass_unreadable` - whether to skip files that cannot be read while
  the index is built.


**Returns**:

  the path of the file that defines the macro, or None when no
  indexed file does.

<a id="sas_lineage.translator.shared.Library.disputed"></a>

#### disputed

```python
def disputed(name: str) -> list[Path]
```

Files that define one macro in more than one way.

Among them are the files an unread `%include` could have named, and the
macro folder file SAS would otherwise run.

**Arguments**:

- `name` - The macro, in lower case.


**Returns**:

  Those files, or none where the `%include`d files do not define
  the macro or one definition can be taken for it.


**Raises**:

- `OSError` - A file that could be the one named cannot be read.

<a id="sas_lineage.translator.shared.Library.supplied"></a>

#### supplied

```python
def supplied(texts: Iterable[str]) -> Callable[[str], bool]
```

Tells whether a macro name is given to a program.

A macro counts as given when the program's texts define it or a macro
folder does. The texts are the program and the files it uses.

**Arguments**:

- `texts` - the program's text and the texts of the files it uses.


**Returns**:

  a function that takes a macro name and tells whether it is given.

<a id="sas_lineage.translator.shared.Library.in_macro_dir"></a>

#### in\_macro\_dir

```python
def in_macro_dir(path: Path) -> bool
```

Tells whether a path lies inside a macro folder.

**Arguments**:

- `path` - the path to check.


**Returns**:

  True when the path is inside one of the macro folders.

<a id="sas_lineage.translator.shared.Library.include_file"></a>

#### include\_file

```python
def include_file(written: str,
                 here: Path | None,
                 at: tuple[str, int] | None = None) -> Path | None
```

Finds the file that an %include statement names.

The at argument, the program and line that read it, notes a file
matched by name.

**Arguments**:

- `written` - the path as the %include statement writes it.
- `here` - the folder of the program that includes the file, if known.
- `at` - the program and line of the statement, used when a file is
  matched by name.


**Returns**:

  the path of the included file, or None when no file is found.


**Raises**:

- `NotRead` - the file lies outside the program, code and macro folders.

<a id="sas_lineage.translator.shared.Library.stated_by_name"></a>

#### stated\_by\_name

```python
def stated_by_name(texts: Iterable[str]) -> list[str]
```

Reads macro-folder files an %include may match by name.

The files are read to learn passwords from. Nothing is read unless a
text's %include path holds macro code.

**Arguments**:

- `texts` - the program texts whose %include paths are checked.


**Returns**:

  the text of each readable macro-folder file that such an %include
  may match by name.

<a id="sas_lineage.translator.shared.Library.texts_used"></a>

#### texts\_used

```python
def texts_used(code: str, here: Path) -> list[str]
```

Collects the macro and include files a program uses.

A file that cannot be read counts as not found.

**Arguments**:

- `code` - the text of the program.
- `here` - the folder the program is in.


**Returns**:

  the text of each such file, including the files those files use in
  turn.

<a id="sas_lineage.translator.shared.Library.allowed"></a>

#### allowed

```python
def allowed(path: Path) -> bool
```

Tells whether a file lies inside an allowed folder.

**Arguments**:

- `path` - the file to check.


**Returns**:

  True when the path is inside the program, code or macro folders.

<a id="sas_lineage.translator.shared.follow"></a>

#### follow

```python
def follow(ex: macros.Expander, word: str, text: str, i: int, after: int,
           line0: int) -> int
```

Runs the macro `%word` that the program does not define.

An `%include` is read in place. Other macros are loaded from the macro
folders; when none defines them, or the call cannot be worked out, it is
refused.

**Arguments**:

- `ex` - The expander at the call.
- `word` - The macro, in lower case.
- `text` - The code that calls it.
- `i` - Index of the call.
- `after` - Index after the macro's name.
- `line0` - The line `text` starts on.


**Returns**:

  The index where the call or `%include` ends.


**Raises**:

- `macros.Unsupported` - The macro cannot be worked out or loaded.
- `NotRead` - The macro is not read, and its Gaps are noted.

<a id="sas_lineage.translator.shared.as_written"></a>

#### as\_written

```python
def as_written(body: str) -> str
```

What an `%include` names, to tell it from others.

It is used on its line.

**Arguments**:

- `body` - The text an `%include` holds.


**Returns**:

  The text with its surrounding spaces and quotes removed.

<a id="sas_lineage.translator.shared.note_unread_includes"></a>

#### note\_unread\_includes

```python
def note_unread_includes(ex: macros.Expander, text: str, start: int, end: int,
                         line0: int) -> None
```

Notes `%include`s in code that may not run, for Gaps.

It may run in SAS, so its file, found or not, is owed a Gap.

**Arguments**:

- `ex` - The expander at the code.
- `text` - The code to scan.
- `start` - Start of the span to scan.
- `end` - End of the span to scan.
- `line0` - The line `text` starts on.

<a id="sas_lineage.translator.shared.mark"></a>

#### mark

```python
def mark(ex: macros.Expander, name: str, macro: macros.Macro,
         scope: dict) -> str | None
```

Placeholder call when the macro is kept as a dbt macro.

Otherwise None, so the call is worked out in place.

**Arguments**:

- `ex` - The expander at the call.
- `name` - The macro, in lower case.
- `macro` - Its definition.
- `scope` - The values the call binds to its parameters.


**Returns**:

  The placeholder call text, or None to work the call out in place.

<a id="sas_lineage.translator.shared.registered"></a>

#### registered

```python
@contextmanager
def registered(used: dict[str, Template]) -> Iterator[None]
```

Registers placeholder functions while one program is read.

The functions are removed on exit.

**Arguments**:

- `used` - The templates whose placeholder functions to register.


**Yields**:

  Nothing, while the functions are registered.

<a id="sas_lineage.translator.shared.same"></a>

#### same

```python
def same(truth: Program, marked: Program, used: dict[str, Template]) -> bool
```

Whether marked steps match truth, placeholders expanded.

Each placeholder call in `marked` is replaced by the macro's SQL before the
steps are compared.

**Arguments**:

- `truth` - The program read with its macros worked out.
- `marked` - The program read with placeholder calls.
- `used` - The templates behind the placeholder calls.


**Returns**:

  True when the programs' steps match, otherwise False.

<a id="sas_lineage.translator.shared.macro_files"></a>

#### macro\_files

```python
def macro_files(programs: Iterable[Program]) -> dict[str, str]
```

Maps dbt macro file paths to the macros in programs.

Each macro is keyed by its file path, so every dbt macro gets its own file
under a shared SAS prefix.

**Arguments**:

- `programs` - the programs whose dbt macros are collected.


**Returns**:

  a dict from each macro file path to that macro's text.

<a id="sas_lineage.translator.sas_sql_text"></a>

# sas\_sql\_text

SAS's words and literals in a query, written as plain SQL text.

This runs before `sqlglot` sees the query, because for these `sqlglot` gives
a wrong query and no error: `'x'n` becomes the text `x` under the name `n`,
`calculated c` becomes `calculated AS c`, `"abc"` becomes a column, `?` is
passed through. Each rule is one entry of `RULES`, in the order they run.

What SAS does with the rows is not decided here; see `sas_rows`.

Where only the columns of a step are asked for, `column_text` runs passes of
its own through the same `to_sql`.

<a id="sas_lineage.translator.sas_sql_text.to_sql"></a>

#### to\_sql

```python
def to_sql(text: str, rules: Iterable[Pass] | None = None) -> str
```

Converts SAS query text to plain SQL, or refuses it.

SAS with no certain SQL form is refused, and the error names it. The rules
given run in place of RULES.

**Arguments**:

- `text` - The SAS query text to convert.
- `rules` - Rules to run in place of RULES, in order, or None to use RULES.


**Returns**:

  The query as plain SQL text.


**Raises**:

- `Refused` - The text could not be read, or it holds SAS with no certain
  SQL form.

<a id="sas_lineage.translator.sas_sql_text.expand_table_ranges"></a>

#### expand\_table\_ranges

```python
def expand_table_ranges(text: str, backwards: bool = True) -> str
```

Writes each numbered data set range out in full.

A range that SAS would refuse stays as written.

**Arguments**:

- `text` - A data set list that may contain numbered ranges.
- `backwards` - Whether a range written from last to first is also expanded.


**Returns**:

  The data set list with each expandable range written out as its names.

<a id="sas_lineage.translator.sas_sql_text.name_range"></a>

#### name\_range

```python
def name_range(first: str, last: str) -> list[str]
```

Lists the names in a numbered variable range.

The zero padding of the first name is kept, so `x08-x10` gives `x08`, `x09`
and `x10`.

**Arguments**:

- `first` - The first name in the range, such as `x1`.
- `last` - The last name in the range, such as `x3`.


**Returns**:

  The names from first to last, in order, with the same stem as the
  range.


**Raises**:

- `Refused` - The names do not share a stem and number, or the range is too
  long.

<a id="sas_lineage.translator.column_text"></a>

# column\_text

The text of a step that is read only for its columns.

Lineage asks which columns an expression reads, not what it computes
(`refused.for_columns`). `to_sql` then runs the passes of `RULES`: those of
`sas_sql_text`, with a looser one in place of each that refuses for what an
expression computes. Every call is named `CALL` + its SAS name, so that
`sqlglot` never takes it for one of its own, and each select item carries its
SAS text (`written`). In any other reading `to_sql` is `sas_sql_text.to_sql`.

<a id="sas_lineage.translator.column_text.unsettled"></a>

#### unsettled

```python
def unsettled(reason: str,
              *read: exp.Expression,
              by_row: bool = False) -> exp.Expression
```

Makes a value that the code does not settle.

The value reads `read`, and may read more or less than that. `reason` says
why the code does not settle it. With `by_row`, `read` is all it reads and
only the order of the rows is open.

**Arguments**:

- `reason` - Why the code does not settle the value.
- `*read` - The expressions the value reads.
- `by_row` - Whether only the order of the rows is open.


**Returns**:

  An expression marking the value as unsettled.

<a id="sas_lineage.translator.column_text.only_orders"></a>

#### only\_orders

```python
def only_orders(column: exp.Expression) -> bool
```

Whether a column only sets row order in a window.

`first.k` counts as `k`, whatever else orders or groups the rows.

**Arguments**:

- `column` - The column expression to check.


**Returns**:

  True when the column is in a window's ORDER BY or is a leading
  partition key.

<a id="sas_lineage.translator.column_text.by_row_order"></a>

#### by\_row\_order

```python
def by_row_order(node: exp.Expression) -> bool
```

Whether a node is a by-row unsettled value.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True when the node is a by-row unsettled value.

<a id="sas_lineage.translator.column_text.why_unsettled"></a>

#### why\_unsettled

```python
def why_unsettled(node: exp.Expression) -> str | None
```

The reason an expression is unsettled, if it is.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  The reason the value is unsettled, or None if it is settled.

<a id="sas_lineage.translator.column_text.called"></a>

#### called

```python
def called(node: exp.Expression) -> str
```

The name of a call as SAS spells it.

The name is returned in lower case.

**Arguments**:

- `node` - The call expression.


**Returns**:

  The lower-case SAS name of the call, without its marker.

<a id="sas_lineage.translator.column_text.written"></a>

#### written

```python
def written(value: exp.Expression, text: str) -> exp.Expression
```

Records the SAS text a value was written as.

**Arguments**:

- `value` - The expression to annotate.
- `text` - The SAS text the value was written as.


**Returns**:

  The same value, now carrying its SAS text.

<a id="sas_lineage.translator.column_text.keep_text"></a>

#### keep\_text

```python
def keep_text(new: exp.Expression, old: exp.Expression) -> exp.Expression
```

Gives a replacement the SAS text of the value it replaces.

**Arguments**:

- `new` - The expression that takes the place of old.
- `old` - The expression being replaced.


**Returns**:

  new, with the SAS text of old if old has any.

<a id="sas_lineage.translator.column_text.shown"></a>

#### shown

```python
def shown(value: exp.Expression) -> str
```

Text of a value for a person to read.

A column shows its name. Other values show the SAS text of each part that
has one, and SQL for the rest.

**Arguments**:

- `value` - The expression to show.


**Returns**:

  A string a person can read.

<a id="sas_lineage.translator.column_text.unwrap"></a>

#### unwrap

```python
def unwrap(tree: exp.Expression) -> exp.Expression
```

Keeps each select item's SAS text on its value.

Refuses a call where a table should be, since options after its name cannot
be read.

**Arguments**:

- `tree` - The parsed tree to rewrite.


**Returns**:

  The tree, with the SAS text of each select item kept on its value.


**Raises**:

- `Refused` - When a call stands where a table should, with options after
  it, or a written value is not one expression.

<a id="sas_lineage.translator.column_text.list_names"></a>

#### list\_names

```python
def list_names(text: str) -> list[str] | None
```

Names the variables of a SAS list, or None when it cannot.

Ranges such as `x1-x3` expand to each name in them. Special lists such as
`_ALL_` give None, since their names are not in the text.

**Arguments**:

- `text` - The SAS variable list to read, such as `x1-x3 y a{*}`.


**Returns**:

  The variable names in order, or None where the text is not a plain list
  of names.

<a id="sas_lineage.translator.column_text.uses_an_sql_name"></a>

#### uses\_an\_sql\_name

```python
def uses_an_sql_name(text: str) -> bool
```

Tells whether SAS names something that SQL also names.

Such a name, such as a user's `convert` or a column `current_date`, makes
sqlglot read the SQL function or column instead. The columns read are then
not the SAS's.

**Arguments**:

- `text` - The SAS code to check.


**Returns**:

  True if a SAS function or column in the text has an SQL word as its
  name.

<a id="sas_lineage.translator.column_text.to_sql"></a>

#### to\_sql

```python
def to_sql(text: str, in_sql: bool = True) -> str
```

Returns the SQL text of a SAS query for one reading.

Table options are lifted out before translation when reading a query, and
put back after, so they do not disturb the SQL.

**Arguments**:

- `text` - The SAS query text to translate.
- `in_sql` - False for an expression of a DATA step, put after a select;
  true for a query.


**Returns**:

  The SQL text for the reading under way.

<a id="sas_lineage.translator.statements"></a>

# statements

Tokens to statements, and statements to blocks.

<a id="sas_lineage.translator.statements.Block"></a>

## Block

```python
@dataclass(frozen=True)
class Block()
```

Statements that belong together.

A PROC or DATA step from its opener to its `run`/`quit`, or one statement
of open code.

`kind` is `"proc sql"`, `"proc sort"`, `"data"` or `"open"`.

<a id="sas_lineage.translator.statements.split_statements"></a>

#### split\_statements

```python
def split_statements(file: str, source: str) -> list[Statement]
```

Splits source into its statements, in order.

A last statement missing its semicolon still counts.

**Arguments**:

- `file` - Name of the file the statements come from.
- `source` - SAS source text to split.


**Returns**:

  Statements of source, in source order.

<a id="sas_lineage.translator.statements.split_blocks"></a>

#### split\_blocks

```python
def split_blocks(statements: list[Statement]) -> list[Block]
```

Groups statements into the blocks they form.

A RUN statement after rows stays with the step it ends. Statements outside
any step stand alone as open blocks.

**Arguments**:

- `statements` - Statements of one file, in order.


**Returns**:

  Blocks covering the statements, in order.

<a id="sas_lineage.translator.statements.paren_end"></a>

#### paren\_end

```python
def paren_end(text: str, start: int) -> int
```

Finds the parenthesis that closes an opening one.

Quoted strings and block comments are skipped.

**Arguments**:

- `text` - SAS code to search.
- `start` - Index of the opening parenthesis.


**Returns**:

  Index of the matching closing parenthesis, or -1 if there is none.

<a id="sas_lineage.translator.statements.without_comments"></a>

#### without\_comments

```python
def without_comments(text: str) -> str
```

Replaces each block comment outside a string with a space.

**Arguments**:

- `text` - SAS code that may hold comments.


**Returns**:

  Text with each such comment replaced by one space.

<a id="sas_lineage.translator.statements.without_strings"></a>

#### without\_strings

```python
def without_strings(text: str) -> str
```

Replaces strings and block comments with spaces.

**Arguments**:

- `text` - SAS code that may hold strings and comments.


**Returns**:

  Text with each string and block comment replaced by one space.

<a id="sas_lineage.translator.statements.is_global"></a>

#### is\_global

```python
def is_global(text: str) -> bool
```

Whether text is a global statement.

**Arguments**:

- `text` - Text of one SAS statement.


**Returns**:

  True if the statement is global, so it changes no table of the step.

<a id="sas_lineage.translator.statements.split_commas"></a>

#### split\_commas

```python
def split_commas(text: str) -> list[str]
```

Splits text at top-level commas outside quotes.

Commas inside parentheses or quotes do not split.

**Arguments**:

- `text` - Text to split, such as a list of columns.


**Returns**:

  Parts between top-level commas, in order.

<a id="sas_lineage.translator.run_time_names"></a>

# run\_time\_names

Tables that a hash object writes under a name made at run time (`289`).

No reading can name them. What is read later under a name the text can match is
not to be taken for a source.

<a id="sas_lineage.translator.run_time_names.may_be_hashed"></a>

#### may\_be\_hashed

```python
def may_be_hashed(
        statements: tuple[Statement, ...]) -> frozenset[tuple[str, str]]
```

Tables read after a hash step that may have written them.

Only reads after a DATA block whose hash objects may have made the table
are reported. Whether the code writes the table some other way is for the
caller.

**Arguments**:

- `statements` - The statements of the code to scan, in their original
  order.


**Returns**:

  The (library, table) pairs that are read after a hash may have written
  them.

<a id="sas_lineage.translator.readers.data_step"></a>

# data\_step

DATA steps that work row by row.

They use `set`, `where`, assignments, `if`/`else`, `output`,
`keep`/`drop`/`rename`, fixed arrays and loops.

The statements are read by `data_step_parse` and run by `data_step_sql`;
this module only joins them to the program. Whatever they refuse makes the
step a Stub that names it.

<a id="sas_lineage.translator.readers.data_step.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Reads a data step, adding hashed output tables for lineage.

**Arguments**:

- `block` - The code block to read, which may be a data step.
- `ctx` - The translation context, which says whether lineage is wanted.


**Returns**:

  The steps and untranslated parts read, or None if the block is not a
  data step.

<a id="sas_lineage.translator.readers.proc_sort"></a>

# proc\_sort

PROC SORT: a plain sort is a copy of the same rows.

The order is kept only where a later `nodupkey` needs it. `nodupkey` keeps the
first row of each key in the input's order. SQL tables do not have that order,
so the step says when the code leaves it open.

<a id="sas_lineage.translator.readers.proc_sort.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Translates a PROC SORT block, else returns None.

**Arguments**:

- `block` - The block to check and translate; only proc sort blocks are
  handled.
- `ctx` - The translation context, which records steps and stubs.


**Returns**:

  The translated sort step, or None if the block is not a proc sort. A
  refused sort becomes a stub.

<a id="sas_lineage.translator.readers.proc_freq"></a>

# proc\_freq

PROC FREQ, for each `tables` statement with `out=`.

What SAS writes, from its documentation (the FREQ procedure):

- One row per combination of the tabled variables that occurs, with the
  variables, `COUNT` and `PERCENT`: the percentage of the table's total.
- A row with a missing value of a tabled variable is still written, with
  its `COUNT` ("The TABLES statement OUT= data set includes an observation
  that contains the missing value frequency", the Missing Values page,
  statug_freq_sect016), but its `PERCENT` is missing and it is not in the
  total the others are a percentage of. With `missing`, missing is a level
  like any other.
- A `weight` statement makes `COUNT` the sum of the weights. A row with a
  missing or zero weight is left out. With a negative weight SAS shows the
  frequencies but computes no percentages, so `PERCENT` is missing.
- A `by` statement makes one table, and one total, for each by group.

A PROC with no `out=` only prints, so it writes no table.

<a id="sas_lineage.translator.readers.proc_freq.PRINT_ONLY"></a>

#### PRINT\_ONLY

fmt: skip

<a id="sas_lineage.translator.readers.proc_freq.Table"></a>

## Table

```python
@dataclass(frozen=True)
class Table()
```

One TABLES request that writes an output dataset.

Built by _table from a tables statement that has out=.

<a id="sas_lineage.translator.readers.proc_freq.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Translates a proc freq block to lineage steps.

A block that writes no output dataset is only printed. A block that cannot
be translated becomes a stub.

**Arguments**:

- `block` - The proc freq block to translate.
- `ctx` - The translation context.


**Returns**:

  The steps made from the output tables, the printed result of a block
  that writes nothing, or None when the block is not proc freq.

<a id="sas_lineage.translator.readers.lineage_reports"></a>

# lineage\_reports

For lineage only: the PROC steps whose output tables `parser` lists.

`parser` traces from the step itself (`parser.report_tables`). No SQL is
written for them, so each table is a Stub. This also holds where the
translator's scan of the step does not see its option (`outhistogram=`).
`sas-dbt` never comes here.

<a id="sas_lineage.translator.readers.lineage_reports.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Stubs a block whose written tables no reader lists.

Only runs for lineage. Blocks that write tables the readers do not cover,
such as PROC CONTENTS with out2= or ODS OUTPUT, become Stubs so the trail
does not miss them.

**Arguments**:

- `block` - The block to check for tables it writes.
- `ctx` - The translation context, which says whether lineage is wanted.


**Returns**:

  A Stub when the block writes a table no reader lists, otherwise None.

<a id="sas_lineage.translator.readers.proc_copy"></a>

# proc\_copy

PROC COPY, for lineage only: each table `select` names is a plain copy.

Its source is the one in the `in=` library. Without that list, the tables the
program has written there, or reads there later, are Stubs of the `out=`
library.

<a id="sas_lineage.translator.readers.proc_copy.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Turns a PROC COPY block into lineage steps.

Only a proc copy in a lineage run is read. A copy that is not fully
understood becomes a Stub or an untranslated result, so the trail does not
look complete.

**Arguments**:

- `block` - The block holding the proc copy and its statements.
- `ctx` - Shared translation state, including whether lineage is wanted.


**Returns**:

  Lineage steps for the selected tables, a Stub or untranslated result,
  an empty result for a catalogs-only copy, or None when the block is not
  read here.

<a id="sas_lineage.translator.readers.proc_copy.catalogs_only"></a>

#### catalogs\_only

```python
def catalogs_only(memtype: str | None) -> bool
```

True when a proc copy moves catalogs alone.

Whether the copy moves catalogs alone, and so no table.

**Arguments**:

- `memtype` - The memtype= value of the copy, or None when not given.


**Returns**:

  True when memtype names only catalogs, so the copy writes no table.

<a id="sas_lineage.translator.readers.proc_copy.whole"></a>

#### whole

```python
def whole(statements: tuple[Statement, ...],
          ctx: Context,
          source: str,
          target: str,
          why: str,
          left_out: list[str] = (),
          memtype: str | None = None) -> Result
```

Stubs each table an unlisted copy may replace.

A copy of tables that are not listed may replace any table of the out=
library, so each one the program has written there, or reads there later
on, is a Stub, unless exclude names it. WORK holds what the program wrote,
so its tables are listed, unless code not seen ran before the copy.

**Arguments**:

- `statements` - The statements of the copy block, which the Stub covers.
- `ctx` - Shared translation state holding the statements and the tables
  seen.
- `source` - The in= library of the copy, as written.
- `target` - The out= library of the copy, as written.
- `why` - The reason the copy cannot be read, given to the Stub or result.
- `left_out` - Bodies of the exclude statements, naming tables the copy
  skips.
- `memtype` - The memtype= value of the copy, or None when not given.


**Returns**:

  A Stub over the tables found, or an untranslated result when none are
  found.

<a id="sas_lineage.translator.readers.proc_report"></a>

# proc\_report

PROCs that print, plot or export, and PROC CONTENTS, write no table.

They are listed as not translated. What they show is a separate matter. A
report reads `data=`; when that is a working table the program made, the table
is kept as a model named after it, so the rows a report shows are rows the
project builds.

A `report`, `tabulate` or `contents` with `out=` writes a table, and is a
Stub. A report with no `data=` shows the last table made, which the code
does not name, so it is only listed.

<a id="sas_lineage.translator.readers.proc_report.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Translates a report PROC that reads, not writes, tables.

Report PROCs print their input and write no table of their own, so only
their printed output counts for lineage. A PROC with an output option that
writes a table is stubbed, because that table's contents cannot be traced
from the printed code. When the PROC reads a table written earlier in the
job, the step that wrote it is kept as the model for that table.

**Arguments**:

- `block` - The block of SAS code that holds the PROC step.
- `ctx` - The translation context, used to find the step that wrote the
  table the PROC reads and to stub the block when it writes a table.


**Returns**:

  None when the block is not a report PROC. Otherwise the Result for the
- `PROC` - its printed output, or a Stub when it writes a table.

<a id="sas_lineage.translator.readers.proc_transfer"></a>

# proc\_transfer

PROC DOWNLOAD and PROC UPLOAD, for lineage only, make plain copies.

The table on one side is a copy of the other's. `data=` without `out=` writes a
WORK table of the same name. The `inlib=` form is read as PROC COPY reads a
library.

<a id="sas_lineage.translator.readers.proc_transfer.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Maps a copy-type PROC step to lineage, else None.

Only runs when lineage is wanted and the block is a known copy kind. A step
that cannot be read is stubbed instead of guessed.

**Arguments**:

- `block` - The SAS block to read, which may be a copy procedure step.
- `ctx` - The translation context, which says whether lineage is wanted and
  builds the result.


**Returns**:

  The lineage Result, a stub when the step cannot be read, or None when
  this block is not traced.

<a id="sas_lineage.translator.readers.proc_means"></a>

# proc\_means

PROC MEANS and PROC SUMMARY, for each `output out=` they write.

What SAS writes, from its documentation (the MEANS procedure):

- A row for each level of each requested type. Without `types`, `ways` or
  `nway`, every combination of the class variables is a type; `_TYPE_` is
  the binary number of the active class variables, the first `class`
  variable the highest bit.
- `_FREQ_` counts the rows of the level, whether or not the analysis
  variable is missing there. A row whose class variable is missing is out
  of every level, also of the overall one, unless `missing` is set.
- A statistic skips missing values; `sum` of only missing values is
  missing, `n` is 0, `std` of one value is missing. `std` and `var` divide
  by `n - 1`, the default of `vardef=` (`df`).
- An `output` with no statistic named has one row per statistic, `N`,
  `MIN`, `MAX`, `MEAN` and `STD`, in `_STAT_`.

A PROC with no `output` statement only prints, so it writes no table.

For lineage only, the columns are also listed of forms that have no SQL
here: WEIGHT and FREQ, IDGROUP, more AUTONAME statistics, and fewer names
than variables. A column that SAS is not shown to name is left unread.

<a id="sas_lineage.translator.readers.proc_means.NO_SQL"></a>

#### NO\_SQL

fmt: skip

<a id="sas_lineage.translator.readers.proc_means.PRINT_ONLY"></a>

#### PRINT\_ONLY

fmt: skip

<a id="sas_lineage.translator.readers.proc_means.Spec"></a>

## Spec

```python
@dataclass(frozen=True)
class Spec()
```

One `statistic(variables)=names` of an output statement.

<a id="sas_lineage.translator.readers.proc_means.Output"></a>

## Output

```python
@dataclass(frozen=True)
class Output()
```

A PROC MEANS OUTPUT statement and what it writes.

The picked field holds the columns IDGROUP makes, each with the variable it
reads, or None for a column that reads no source.

<a id="sas_lineage.translator.readers.proc_means.Setup"></a>

## Setup

```python
@dataclass(frozen=True)
class Setup()
```

What the PROC statement and the other statements say.

<a id="sas_lineage.translator.readers.proc_means.Setup.reads"></a>

#### reads

```python
def reads(statistic: str, variable: str) -> list[str]
```

Lists the columns a statistic reads for a variable.

A variable's own weight is used when it has one, and the shared weight
otherwise.

**Arguments**:

- `statistic` - the statistic keyword, such as mean or sum.
- `variable` - the variable the statistic is taken over.


**Returns**:

  the column names the statistic reads, including its weight and FREQ
  columns.

<a id="sas_lineage.translator.readers.proc_means.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Translates a PROC MEANS or SUMMARY block for lineage.

**Arguments**:

- `block` - The DI block to translate.
- `ctx` - The translation context for this job.


**Returns**:

  A Result for the block, or None if it is not a PROC MEANS or SUMMARY.

<a id="sas_lineage.translator.readers.proc_rank"></a>

# proc\_rank

PROC RANK, from SAS's pages for the RANK procedure.

See
https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a000146840.htm.
Also see its pages for the RANKS, VAR and BY statements and for Results.

- Values are ranked from smallest to largest; `descending` "reverses the
  direction of the ranks. With DESCENDING, the largest value receives a rank
  of 1".
- `ties=`: "Default: MEAN (unless the FRACTION option or PERCENT option is in
  effect)". `high` is the largest of the tied ranks, `low` the smallest,
  `mean` their mean, `dense` treats tied values as one value, so ranks
  are consecutive integers.
- "Missing values are not ranked and are left missing when ranks or rank
  scores replace the original values in the output data set."
- `groups=k`: "assigns group values ranging from 0 to number-of-groups minus
  1", by FLOOR(rank * k / (n + 1)), "n is the number of observations that
  have nonmissing values of the ranking variable" (the formula is a picture
  on the page; the page's text for NPLUS1 and NORMAL= says the same n).
  Tied values are in one group because the rank used is the one `ties=`
  gives. With `ties=dense` n is the number of unique values, which a window
  cannot count on BigQuery, so that pair is a Stub.
- `by`: "Produces a separate set of ranks for each BY group"; a missing BY
  value is a group like another.
- `ranks`: "If you omit the RANKS statement, the rank values replace the
  original variable values in the output data set." The output holds "all
  the variables from the input data set plus the variables named in the
  RANKS statement".

`fraction`, `percent`, `nplus1`, `normal=`, `savage` and a missing `out=`
are Stubs. A rank variable that must be text is a SAS error, not read here.

Lineage is read of those scores all the same, and of the other forms that
change only values or rows, never columns: the RANKS variables hold "the
ranks for the variable(s) listed in the VAR statement", and without VAR
every numeric variable is ranked in place. No formula is shown for a value
that is not translated, only a call that names it, such as PERCENT(x). The
tree of such a step is never run.

<a id="sas_lineage.translator.readers.proc_rank.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Translates a proc rank block, or returns None for others.

A block that cannot be translated is kept as a stub.

**Arguments**:

- `block` - the block of code to read
- `ctx` - the translation context


**Returns**:

  the translated result, a stub when it cannot be translated, or None
  when the block is not proc rank

<a id="sas_lineage.translator.readers.proc_transpose"></a>

# proc\_transpose

PROC TRANSPOSE, wide to long, from SAS's pages for it.

See
https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a000063662.htm.
Also see the pages for its statements, Results and Example 4.

What is read: `by` groups with one row each and a `var` that names the
columns. SAS then writes "one observation for each variable that it
transposes" in each group ("BY Statement": PROC TRANSPOSE does not
transpose BY groups), the variables in the order the `var` statement names
them (Example 4), and:

- the BY variables, copied; then `_NAME_` "whose values are the names of
  the variables that are transposed" (`name=` renames it, "Default: _NAME_");
  then `COL1`, since "the maximum number of observations in any BY group"
  is one. `prefix=` gives `prefix1` instead ("PREFIX= ... the names of the
  variables are VAR1, VAR2"). Any other variable of the input is dropped
  without a `copy` statement.
- a missing value is kept: Example 4 shows `Eagle Lake 02JUN95 Length4 .`.
- a BY group that holds more than one row would write `COL2` and more, so
  the rows of a group must be one: the step does not run unless that is so.
  When the table was made by a `nodupkey` sort on the same key (or part of
  it) it is; otherwise a `unique_by` test is generated on the model it
  reads, or on its staging view, and a working table that is not a model yet
  becomes one so it can carry the test. A failing test stops what reads it.

A Stub: no `by` (the columns would be named by the number of rows), an `id`,
`copy`, `idlabel` or `let` option, `suffix=`, `delimiter=`, a range or
`_numeric_` in `var`, no `var` (SAS takes "all numeric variables"),
`notsorted`, a `name=`, `label=` or `prefix=` that clashes with a BY
variable ("the output data set does not contain a variable whose values are
the names or labels"), and a table that is a Stub.

Flagged, since the code cannot show it: `_LABEL_` ("a character variable
whose values are the variable labels ... if any of the variables ... have
labels") is a column of SAS's table only when a variable has a label; if
any transposed variable is text, "all transposed variables will be
character variables"; `_NAME_` holds the name as the data set spells it,
and this writes it as the `var` statement does; and an input variable
called `_NAME_` would, without `prefix=`, give the names of the new
variables.

<a id="sas_lineage.translator.readers.proc_transpose.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Reads a proc transpose block as lineage steps.

Lineage mode tries the column-family forms first. A refusal becomes a Stub
that states its reason, so the gap stays visible.

**Arguments**:

- `block` - The statement block to read.
- `ctx` - The translation context for the run.


**Returns**:

  The steps or a stub result, or None when the block is not a proc
  transpose.

<a id="sas_lineage.translator.readers.proc_sql"></a>

# proc\_sql

PROC SQL: `create table <target> as <select>`.

<a id="sas_lineage.translator.readers.proc_sql.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Turns a PROC SQL block into steps and untranslated code.

Statements that only set constraints are set aside. A table emptied by a
delete and never loaded again is stubbed.

**Arguments**:

- `block` - The block to read, which must be a PROC SQL block.
- `ctx` - The translation context for the program being read.


**Returns**:

  The steps and untranslated parts found, or None when the block is not
  PROC SQL.

<a id="sas_lineage.translator.readers.proc_import"></a>

# proc\_import

`proc import` of an Excel or CSV file is read from the source `manual`.

The file has to be loaded by hand (see `data_step_input`). SAS reads all the
file's own columns, so the step selects them all. The types SAS guessed from
the first rows are left for the loader to guess, and the step says so.

For lineage only, a CSV file that the program itself exported holds the
columns of the table exported.

<a id="sas_lineage.translator.readers.proc_import.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Lineage for a PROC IMPORT, or None if it is not one.

A refusal becomes a stub that keeps the block's statements.

**Arguments**:

- `block` - The DI block to check and translate.
- `ctx` - The translation context, which holds the job's statements and
  settings.


**Returns**:

  A Result for the import, or None when the block is not a PROC IMPORT.

<a id="sas_lineage.translator.readers.proc_format"></a>

# proc\_format

PROC FORMAT writes no table, so the block is listed.

A format it defines is applied where `put` uses it (see `formats`). The formats
it could not read are listed too. `cntlout=` writes a table of formats, which
is not read.

<a id="sas_lineage.translator.readers.proc_format.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Reads a PROC FORMAT block, or stubs its CNTLOUT form.

Formats are applied where they are used, so this step records the columns
of each CNTLIN catalogue and reports the formats not read. A CNTLOUT= write
is stubbed, since the formats it writes are not read here.

**Arguments**:

- `block` - The block to read; only a PROC FORMAT block is handled.
- `ctx` - The translation context, used to stub the step and to look up the
  columns of each CNTLIN dataset.


**Returns**:

  The stub or untranslated record for a PROC FORMAT block, or None for
  any other block.

<a id="sas_lineage.translator.readers.proc_append"></a>

# proc\_append

PROC APPEND adds the rows of `data=` to `base=`.

SAS matches columns by name, so the step lists the columns of `base=` and reads
each from both.

- A base the program made earlier: the step is the whole table, the base's
  rows and the added ones. `keep=`, `drop=` and `rename=` on `data=` apply
  before the names are matched. Both column lists must be known and the same.
- A base the program never makes: the step is only the added rows, named
  column by column, and says `appends`; the rows already in the base are
  not in the model, so it is flagged. A second append to such a table
  stacks the new rows on the first step's, and is marked the same way.
- `force`, a column in one table only, or columns not known is a Stub,
  since SAS then fills, cuts or refuses.

<a id="sas_lineage.translator.readers.proc_append.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Step for a PROC APPEND block, or None for others.

**Arguments**:

- `block` - the block to read, of any kind
- `ctx` - the translation context


**Returns**:

  The append's step, a stub if it is refused, or None when the block is
  not a PROC APPEND.

<a id="sas_lineage.translator.readers.proc_append.append_from"></a>

#### append\_from

```python
def append_from(proc: Proc, statements: tuple[Statement, ...],
                ctx: Context) -> Result
```

Step for an append from PROC APPEND or DATASETS.

Used for a PROC APPEND and for an APPEND statement of PROC DATASETS, so the
options are those of either.

**Arguments**:

- `proc` - the parsed options of the append
- `statements` - the statements the step is made from
- `ctx` - the translation context


**Returns**:

  The step for the append, as a result.


**Raises**:

- `Refused` - when the append cannot be translated with certainty
- `UnknownOption` - when the append has an option that is not translated

<a id="sas_lineage.translator.readers.proc_datasets"></a>

# proc\_datasets

PROC DATASETS: housekeeping on a library, so most of it writes nothing.

- `delete` is skipped: dbt builds a model whether or not SAS removed the
  table at the end, and what was deleted is not read again.
- `change old=new` renames a table, so it is a step that copies `old` to
  `new`; later reads of `new` follow it. The old name is still built when
  it is a model of its own, which the step says. A lineage reading drops
  the pair when NOWARN is set, the statement is the step's first and `old` is
  certain to be missing from WORK.
- `append base= data=` is read exactly like PROC APPEND (the same code),
  in the library the procedure names.
- `modify` with `rename` renames columns where the table stands. A lineage
  reading follows it as a step that copies the table onto itself; a new
  name that the table has, or had before an earlier rename, is not followed.
- A statement that cannot be translated makes a Stub of each table it
  would write or change, so what reads them waits: `append base=`, a
  `modify` that renames, `exchange` (both), `age` (all), a refused `change`
  (the new name), `copy out=` with a `select` (the selected tables). A
  `modify` with only `label`, `format`, `informat` or `index` changes no
  rows or names. A statement that changes tables it does not name (`copy`
  with no `select`, `kill`, `save`, `repair`) is listed as not translated.

<a id="sas_lineage.translator.readers.proc_datasets.read"></a>

#### read

```python
def read(block: Block, ctx: Context) -> Result | None
```

Translates a PROC DATASETS block into lineage steps.

Returns None for any other block, so the caller can try another reader. A
block that is refused becomes Stubs with the reason.

**Arguments**:

- `block` - The block of SAS statements to translate.
- `ctx` - The translator context that holds the state of the run.


**Returns**:

  The steps and untranslated statements of the block, or None if it is
  not PROC DATASETS.

<a id="sas_lineage.translator.tables"></a>

# tables

Which tables a statement writes and reads, from its tokens alone.

This is what a Stub knows: no query is needed, so an unknown PROC or a
DATA step no reader handles still names its tables. A name with a macro
variable in it cannot be known yet, so it is returned as an `Unknown`.

<a id="sas_lineage.translator.tables.Table"></a>

#### Table

`(library, name, name as written)`, the first two lower case.

<a id="sas_lineage.translator.tables.Scan"></a>

## Scan

```python
class Scan(NamedTuple)
```

Some statements' tables; a macro-variable name is never guessed.

Such a name is in `unknown_writes` or `unknown_reads`, with its text as
written.

<a id="sas_lineage.translator.tables.clean"></a>

#### clean

```python
def clean(statement: str) -> str
```

Strips comments and blanks literals from a statement.

Literals are emptied so that nothing inside them is taken for a table.

**Arguments**:

- `statement` - The SAS statement text to clean.


**Returns**:

  The statement with comments removed and string and name literals
  emptied.

<a id="sas_lineage.translator.tables.scan"></a>

#### scan

```python
def scan(statements: tuple[Statement, ...]) -> Scan
```

Lists the tables the statements write and read.

Each table appears once, in the order it first appears.

**Arguments**:

- `statements` - The statements to scan, in code order.


**Returns**:

  A Scan of the tables written and read, with unknown names kept apart.

<a id="sas_lineage.translator.tables.read_first"></a>

#### read\_first

```python
def read_first(statements: Sequence[Statement], library: str) -> list[str]
```

Lists library tables read before being written.

A DATA step reads before it writes, so its reads count first.

**Arguments**:

- `statements` - The statements to scan, in code order.
- `library` - The library whose tables are listed.


**Returns**:

  The names of those tables, in the order they are first read.

<a id="sas_lineage.translator.tables.scan_each"></a>

#### scan\_each

```python
def scan_each(texts: list[str]) -> list[Scan]
```

Gives the Scan of each statement in turn.

A statement's meaning depends on the PROC or DATA step it sits in.

**Arguments**:

- `texts` - The cleaned statement texts, in code order.


**Returns**:

  One Scan per text, in the same order as the texts.

<a id="sas_lineage.translator.tables.unbracketed"></a>

#### unbracketed

```python
def unbracketed(text: str) -> str
```

Removes bracketed text, such as data set options.

Bracketed options such as rename=(out=c) name no table, so they are
dropped, nested ones too.

**Arguments**:

- `text` - The text to strip of its bracketed parts.


**Returns**:

  The text with every bracketed part replaced by a space.

<a id="sas_lineage.translator.di_job"></a>

# di\_job

A DI job that holds a User-written step, cleaned for the translator.

DI wraps every step in generated scaffolding: performance statistics,
return codes, record counts, library statements and deletes of working
tables. Those lines are blanked here (lines stay where they are). A form
that is not in the lists below stays in the text, so the translator
stubs it with its own reason. Generated joins and mappings stay too, with
DI's column `length`, `format` and `label` clauses cut off, and a replace
load becomes one `create table`.

A DI job with no User-written step is out of scope: `prepare` says so.

<a id="sas_lineage.translator.di_job.Prepared"></a>

## Prepared

```python
@dataclass
class Prepared()
```

What `prepare` made of one file: its `text` and `kind`.

`text` is what the translator reads. `kind` is plain (not a DI job), user
(a DI job with a User-written step) or generated (skipped). `user_lines`
are the (first, last) lines of each User-written block.

<a id="sas_lineage.translator.di_job.Prepared.skipped_forms"></a>

#### skipped\_forms

```python
def skipped_forms() -> dict[str, int]
```

Counts removed forms that belong to known categories.

Only categories listed in CATEGORIES are reported.

**Returns**:

  The count of removed forms, keyed by category name.

<a id="sas_lineage.translator.di_job.Prepared.skipped"></a>

#### skipped

```python
@property
def skipped() -> str
```

Gives the reason a job was not converted, or ''.

Broken jobs give their own reason. Generated jobs give the shared skip
reason.

**Returns**:

  The reason the job was skipped, or an empty string.

<a id="sas_lineage.translator.di_job.prepare"></a>

#### prepare

```python
def prepare(source: str) -> Prepared
```

Prepares a job's SAS source for conversion.

Plain and generated jobs pass through. Jobs with User Written steps are
cleaned to their user code, and broken markers are reported.

**Arguments**:

- `source` - The job's SAS source text.


**Returns**:

  The Prepared result, holding the source and what was removed or
  skipped.

<a id="sas_lineage.translator.di_job._Cleaner"></a>

## \_Cleaner

```python
class _Cleaner()
```

Blanks non-user SAS code in a job, keeping user spans.

It works on a copy of the source, so line numbers stay the same.

<a id="sas_lineage.translator.di_job._Cleaner.__init__"></a>

#### \_\_init\_\_

```python
def __init__(source: str, spans: list[Span]) -> None
```

Keeps the source as characters and records the user spans.

Removed counts and problems start empty and fill as the cleaner runs.

**Arguments**:

- `source` - The job's SAS source text.
- `spans` - The user-written spans of the source, each with start and
  end offsets.

<a id="sas_lineage.translator.di_job._Cleaner.text"></a>

#### text

```python
def text() -> str
```

Joins the current characters into the cleaned source.

**Returns**:

  The source as it stands after the cleaning so far.

<a id="sas_lineage.translator.di_job._Cleaner.run"></a>

#### run

```python
def run() -> None
```

Runs every cleaning pass over the source in order.

Loads are rewritten first, then the blanking and column passes run.

<a id="sas_lineage.translator.proc_sql_set"></a>

# proc\_sql\_set

PROC SQL set operators: `union`, `except`, `intersect`, `outer union`.

They come with and without `corr`.

Rules, from SAS: columns line up by place, or by name with `corr`, where
the columns not on both sides are dropped; `outer union corr` keeps every
column of every side and every row, and a side's missing columns are
missing. Without `all` the rows are made distinct, and missing values count
as equal, as `distinct` does in SQL.

<a id="sas_lineage.translator.proc_sql_set.Operator"></a>

## Operator

```python
class Operator(NamedTuple)
```

A set operator: its kind, and whether ALL or CORR.

The kind is the lowercase keyword, such as union or except. The all and
corr fields record the modifiers.

<a id="sas_lineage.translator.proc_sql_set.Operator.text"></a>

#### text

```python
@property
def text() -> str
```

The operator's text, with ALL and CORR after the kind.

**Returns**:

  The kind, then all and corr where set, joined by spaces, such as
  `except all`.

<a id="sas_lineage.translator.proc_sql_set.Parts"></a>

## Parts

```python
class Parts(NamedTuple)
```

A set statement cut into its head, sides and operators.

The order field holds the trailing order by that sorts the whole result.

<a id="sas_lineage.translator.proc_sql_set.split"></a>

#### split

```python
def split(text: str) -> Parts | None
```

Cuts a statement at its set operators outside brackets.

The head is the text before the query, such as create table x as. The order
is what follows a final order by, which sorts the whole result.

**Arguments**:

- `text` - The SAS statement to cut.


**Returns**:

  The head, the sides, the operators and the order, or None when there is
  no set operator.


**Raises**:

- `Refused` - a set operator in a statement that is not `as` a query.

<a id="sas_lineage.translator.proc_sql_set.combine"></a>

#### combine

```python
def combine(
        parts: Parts,
        parse: Callable[[str],
                        exp.Expression]) -> tuple[exp.Select, list[Flag]]
```

Joins the sides of a set statement into one query.

The one query gives the table, with what a person should check. The parse
argument reads SAS text as a SQL tree.

**Arguments**:

- `parts` - The statement cut at its set operators.
- `parse` - Reads SAS text as a SQL tree.


**Returns**:

  The one query that gives the table, and the flags a person should
  check.


**Raises**:

- `Refused` - the statement mixes set operators, or uses one that SAS or
  BigQuery does not run the same way.

<a id="sas_lineage.translator.proc_sql_set.union_all"></a>

#### union\_all

```python
def union_all(sides: list[exp.Select],
              columns: list[str] | None = None) -> exp.Select
```

Stacks the rows of several selects into one select.

The columns argument gives the names the result takes. Where they are not
known, a star stands in.

**Arguments**:

- `sides` - The selects whose rows are stacked, in order.
- `columns` - The names the result gives, or None where they are not known.


**Returns**:

  One select over the stacked rows.

<a id="sas_lineage.translator.hash_objects"></a>

# hash\_objects

What the `declare` and the methods of a hash object say.

The one reader of their arguments, for both readers of code. It says what a
call says, or raises `Refused` with why that is not known. A caller turns
that into a Gap: it never guesses and never stays silent.

<a id="sas_lineage.translator.hash_objects.Listed"></a>

## Listed

```python
class Listed(NamedTuple)
```

Columns a hash lists by name, and whether it lists all.

<a id="sas_lineage.translator.hash_objects.Listed.every"></a>

#### every

`all:'yes'`

<a id="sas_lineage.translator.hash_objects.dataset_text"></a>

#### dataset\_text

```python
def dataset_text(args: str) -> str | None
```

The one quoted text `dataset:` gives, or None.

**Arguments**:

- `args` - the arguments of a hash or output call


**Returns**:

  the stripped quoted name, or None when there is none

<a id="sas_lineage.translator.hash_objects.output_name"></a>

#### output\_name

```python
def output_name(args: str) -> str | None
```

The table an output call writes, where the code gives it.

Taken from one quoted text, or from an expression of constants only.

**Arguments**:

- `args` - the arguments of an output call


**Returns**:

  the table name, or None when the code does not give it

<a id="sas_lineage.translator.hash_objects.made_names"></a>

#### made\_names

```python
def made_names(code: str) -> list[tuple[str, bool]]
```

Finds outputs of a step whose table is named at run time.

Each entry gives the lower-case text the name is known to start with, and
whether that is the whole name before its options.

**Arguments**:

- `code` - the SAS code of one step


**Returns**:

  for each such output, its lower-case leading text and whether that is
  the whole name

<a id="sas_lineage.translator.hash_objects.listed"></a>

#### listed

```python
def listed(args: str) -> Listed
```

Reads the columns one definekey or definedata names.

**Arguments**:

- `args` - the arguments of one definekey or definedata call


**Returns**:

  the names listed, and whether all columns are listed


**Raises**:

- `Refused` - an argument is neither a column name nor all:'yes'

<a id="sas_lineage.translator.hash_objects.loaded_columns"></a>

#### loaded\_columns

```python
def loaded_columns(ds: DataSet, known: list[str] | None) -> list[str]
```

Lists every column a hash loads, after its own options.

**Arguments**:

- `ds` - the data set the hash loads from
- `known` - the table's known columns, or None when not known


**Returns**:

  the columns the hash loads, after its dataset options


**Raises**:

- `Refused` - the columns of the data set are not known

<a id="sas_lineage.translator.hash_objects.HashObject"></a>

## HashObject

```python
@dataclass
class HashObject()
```

A hash object in a step, with what its calls say.

<a id="sas_lineage.translator.hash_objects.HashObject.keys"></a>

#### keys

each call's arguments

<a id="sas_lineage.translator.hash_objects.HashObject.loaded"></a>

#### loaded

```python
def loaded(resolve: Resolve) -> tuple[TableName, DataSet]
```

The table a hash loads from, as a data set.

**Arguments**:

- `resolve` - function that expands macro references in text


**Returns**:

  the table name and its data set


**Raises**:

- `Refused` - the hash is not loaded from a table named outright

<a id="sas_lineage.translator.hash_objects.HashObject.pairs"></a>

#### pairs

```python
def pairs(calls: list[str], resolve: Resolve,
          columns_of: ColumnsOf) -> tuple[TableName, list[tuple[str, str]]]
```

Pairs each named column with its column in the loaded table.

Refusals name the hash, so a reader sees which one could not be
checked.

**Arguments**:

- `calls` - arguments of each definekey or definedata call
- `resolve` - function that expands macro references in text
- `columns_of` - function giving a table's known columns, or None


**Returns**:

  the loaded table, and each name with the column of that table it
  holds


**Raises**:

- `Refused` - the listed columns cannot be checked against the table

<a id="sas_lineage.translator.hash_objects.read"></a>

#### read

```python
def read(code: str) -> dict[str, HashObject]
```

The hash objects of one step, by lower-case name.

**Arguments**:

- `code` - the SAS code of one step


**Returns**:

  the hash objects keyed by lower-case name

<a id="sas_lineage.translator.hash_objects.HashOutput"></a>

## HashOutput

```python
class HashOutput(NamedTuple)
```

One `.output()`: a table holding what the hash was loaded with.

`columns` are (written, read). With `why` set, where they come from cannot
be said. `table` is None when not even that is known.

<a id="sas_lineage.translator.hash_objects.outputs"></a>

#### outputs

```python
def outputs(code: str, resolve: Resolve,
            columns_of: ColumnsOf) -> list[HashOutput]
```

Lists what each hash output in a step writes, or why not.

**Arguments**:

- `code` - the SAS code of one step
- `resolve` - function that expands macro references in text
- `columns_of` - function giving a table's known columns, or None


**Returns**:

  one output per output call, with its table and columns or a reason

<a id="sas_lineage.translator.data_step_parse"></a>

# data\_step\_parse

A DATA step's statements as items, in the order they are written.

This reads what SAS says and decides nothing about SQL; `data_step_sql` runs
the items. A statement or option that is not read raises `Refused`, naming
it, so the step becomes a Stub and nothing is dropped.

To teach it a statement, add its first word to `PARSERS`: a function from a
`Reader` and the statement's `Line` to an item. `data_step_sql.HANDLERS` says
what an item does.

<a id="sas_lineage.translator.data_step_parse.Name"></a>

## Name

```python
@dataclass(frozen=True)
class Name()
```

A table as written: `library` and `name` lower case.

<a id="sas_lineage.translator.data_step_parse.Target"></a>

## Target

```python
@dataclass
class Target()
```

A table as written in a `data` or `set` statement, and its options.

<a id="sas_lineage.translator.data_step_parse.Set"></a>

## Set

```python
@dataclass
class Set()
```

A SET statement that reads one or more source tables.

<a id="sas_lineage.translator.data_step_parse.Set.typed"></a>

#### typed

the rows of `datalines`, texts cut as SAS does

<a id="sas_lineage.translator.data_step_parse.Merge"></a>

## Merge

```python
@dataclass
class Merge()
```

Kind of merge: `merge`, or `update` when `update` is true.

`flags` holds each table's `in=` variable.

<a id="sas_lineage.translator.data_step_parse.By"></a>

## By

```python
@dataclass
class By()
```

A BY statement that names the variables grouping rows.

<a id="sas_lineage.translator.data_step_parse.Hash"></a>

## Hash

```python
@dataclass
class Hash()
```

A hash object loaded once from `table`.

<a id="sas_lineage.translator.data_step_parse.Hash.every"></a>

#### every

`definedata(all:'yes')`

<a id="sas_lineage.translator.data_step_parse.Find"></a>

## Find

```python
@dataclass
class Find()
```

The statement `rc = name.find();`.

<a id="sas_lineage.translator.data_step_parse.Assign"></a>

## Assign

```python
@dataclass
class Assign()
```

An assignment to a variable or one of its elements.

<a id="sas_lineage.translator.data_step_parse.If"></a>

## If

```python
@dataclass
class If()
```

An IF statement and the branches it can take.

<a id="sas_lineage.translator.data_step_parse.Subset"></a>

## Subset

```python
@dataclass
class Subset()
```

A subsetting IF that keeps rows meeting a condition.

<a id="sas_lineage.translator.data_step_parse.Delete"></a>

## Delete

```python
@dataclass
class Delete()
```

A DELETE statement that drops the current row.

<a id="sas_lineage.translator.data_step_parse.Output"></a>

## Output

```python
@dataclass
class Output()
```

An OUTPUT statement that writes the current row.

<a id="sas_lineage.translator.data_step_parse.Group"></a>

## Group

```python
@dataclass
class Group()
```

A DO group that runs its items as one block.

<a id="sas_lineage.translator.data_step_parse.MissingAll"></a>

## MissingAll

```python
@dataclass
class MissingAll()
```

`call missing(of _all_)`: the step says which variables it has.

<a id="sas_lineage.translator.data_step_parse.Loop"></a>

## Loop

```python
@dataclass
class Loop()
```

An iterative DO loop over a range of values.

<a id="sas_lineage.translator.data_step_parse.Array"></a>

## Array

```python
@dataclass
class Array()
```

An ARRAY declaration that names a list of variables.

<a id="sas_lineage.translator.data_step_parse.Length"></a>

## Length

```python
@dataclass
class Length()
```

A LENGTH statement that sets the size of variables.

<a id="sas_lineage.translator.data_step_parse.Mention"></a>

## Mention

```python
@dataclass
class Mention()
```

Names a `format` or other non-changing statement puts in the step.

Their place among the columns is fixed by these names. A text format also
gives its variable a length, if nothing did before. `sizes` has it by lower
case name, or None where the format does not show it.

<a id="sas_lineage.translator.data_step_parse.Keep"></a>

## Keep

```python
@dataclass
class Keep()
```

A KEEP statement or clause naming the variables kept.

<a id="sas_lineage.translator.data_step_parse.Keep.bare"></a>

#### bare

the clause of a then, not in a block

<a id="sas_lineage.translator.data_step_parse.Drop"></a>

## Drop

```python
@dataclass
class Drop()
```

A DROP statement or clause naming the variables dropped.

<a id="sas_lineage.translator.data_step_parse.Drop.bare"></a>

#### bare

the clause of a then, not in a block

<a id="sas_lineage.translator.data_step_parse.Rename"></a>

## Rename

```python
@dataclass
class Rename()
```

A RENAME statement that maps old names to new names.

<a id="sas_lineage.translator.data_step_parse.Retain"></a>

## Retain

```python
@dataclass
class Retain()
```

`retain a b 0;`: each name with the value it starts from, or None.

<a id="sas_lineage.translator.data_step_parse.Sum"></a>

## Sum

```python
@dataclass
class Sum()
```

The statement `name + value;`.

<a id="sas_lineage.translator.data_step_parse.Where"></a>

## Where

```python
@dataclass
class Where()
```

A WHERE statement that keeps rows meeting a condition.

<a id="sas_lineage.translator.data_step_parse.Infile"></a>

## Infile

```python
@dataclass
class Infile()
```

An `infile` source: `datalines` or a file path.

`options` holds the options by lower case name.

<a id="sas_lineage.translator.data_step_parse.Input"></a>

## Input

```python
@dataclass
class Input()
```

Each variable, whether it is text, and `columns` if fixed-width.

`columns` holds the first and the width of each one `@n name $charw.`
reads. It is None for list input.

<a id="sas_lineage.translator.data_step_parse.Datalines"></a>

## Datalines

```python
@dataclass
class Datalines()
```

The lines typed in after `datalines;`.

<a id="sas_lineage.translator.data_step_parse.Ignored"></a>

## Ignored

```python
@dataclass
class Ignored()
```

A statement with no effect on any table.

<a id="sas_lineage.translator.data_step_parse.DataStep"></a>

## DataStep

```python
@dataclass
class DataStep()
```

A DATA step with its output tables and its body.

<a id="sas_lineage.translator.data_step_parse.Line"></a>

## Line

```python
@dataclass
class Line()
```

A statement's significant tokens, without its semicolon.

`every` holds all tokens, with white space and comments too, to cut text
from.

<a id="sas_lineage.translator.data_step_parse.Line.word"></a>

#### word

```python
@property
def word() -> str
```

The first token of the line, lowercased, or empty.

**Returns**:

  the text of the first token in lower case, or an empty string when
  the line has no tokens

<a id="sas_lineage.translator.data_step_parse.Line.closes"></a>

#### closes

```python
@property
def closes() -> bool
```

`end;` closes a block; `end = '8';` sets a variable.

<a id="sas_lineage.translator.data_step_parse.Line.after"></a>

#### after

```python
def after(i: int) -> Line
```

Returns the rest of this line from token i on.

**Arguments**:

- `i` - index of the first token to keep


**Returns**:

  a new line starting at token i, with the same statement and source

<a id="sas_lineage.translator.data_step_parse.Line.text"></a>

#### text

```python
def text(i: int = 0, j: int | None = None) -> str
```

Source text of tokens i to j, with SAS braces as [].

Hidden tokens inside the span are written as single spaces.

**Arguments**:

- `i` - index of the first token in the span
- `j` - index after the last token in the span, or None for the end of
  the line


**Returns**:

  the source text of the span, or an empty string when it has no
  tokens

<a id="sas_lineage.translator.data_step_parse.Line.source"></a>

#### source

```python
def source(i: int, j: int) -> str
```

Source of tokens i to j as written, comments removed.

Each comment in the span is replaced by a single space.

**Arguments**:

- `i` - index of the first token in the span
- `j` - index after the last token in the span


**Returns**:

  the source text of the span as it is written

<a id="sas_lineage.translator.data_step_parse.make_line"></a>

#### make\_line

```python
def make_line(statement: Statement) -> Line
```

Lexes a Statement into a Line of meaningful tokens.

**Arguments**:

- `statement` - The Statement to lex.


**Returns**:

  The Line of the statement's tokens, without a final semicolon.

<a id="sas_lineage.translator.data_step_parse.parse"></a>

#### parse

```python
def parse(statements: tuple[Statement, ...]) -> DataStep
```

Parses a DATA step's statements into its items.

Its data and run statements are not items. For lineage, global statements
are skipped and last-row calls are dropped.

**Arguments**:

- `statements` - The Statements of one DATA step, in order.


**Returns**:

  The step's output tables and its items.


**Raises**:

- `Refused` - The first statement is not a DATA step.

<a id="sas_lineage.translator.data_step_parse.Reader"></a>

## Reader

```python
class Reader()
```

Turns the lines after `data` into items, with `do` and `if` nested.

<a id="sas_lineage.translator.data_step_parse.Reader.__init__"></a>

#### \_\_init\_\_

```python
def __init__(lines: list[Line], unused: frozenset[str] = frozenset()) -> None
```

Starts reading the step's lines from the first one.

Reading begins at the first line and moves forward as lines are
consumed.

**Arguments**:

- `lines` - the lines of one step, in order
- `unused` - end= and indsname= variables that nothing in the step uses

<a id="sas_lineage.translator.data_step_parse.Reader.peek"></a>

#### peek

```python
def peek() -> Line | None
```

The next unread line, or None at the end.

**Returns**:

  the line at the current position, or None when no lines are left

<a id="sas_lineage.translator.data_step_parse.Reader.block"></a>

#### block

```python
def block(top: bool = False) -> list
```

Reads items up to the end closing this block.

The outermost block, at top level, reads to the last line. Any other
block must find its end.

**Arguments**:

- `top` - True for the outermost block, which has no end statement


**Returns**:

  the items read, in order


**Raises**:

- `Refused` - an end statement with no do, or a do statement that is
  never closed by end

<a id="sas_lineage.translator.data_step_parse.Reader.statement"></a>

#### statement

```python
def statement(line: Line) -> object
```

Reads one line as a step item, or refuses it.

**Arguments**:

- `line` - the line to read as one statement


**Returns**:

  the item the line stands for, or an Ignored item for an empty line


**Raises**:

- `Refused` - an else with no if before it, or a statement that is not
  translated or not read

<a id="sas_lineage.translator.data_step_parse.held"></a>

#### held

```python
def held(name: str) -> exp.Expression
```

Builds a tree node holding a column's previous value.

**Arguments**:

- `name` - Name of the column.


**Returns**:

  An anonymous call to the held marker on that column.

<a id="sas_lineage.translator.data_step_parse.expression"></a>

#### expression

```python
def expression(line: Line, i: int, j: int) -> exp.Expression
```

Parses the SAS expression in a token range into a tree.

One SAS expression as a tree.

**Arguments**:

- `line` - The statement being read.
- `i` - Index of the first token of the expression.
- `j` - Index after the last token of the expression.


**Returns**:

  The expression tree, with the row counter marked when only columns are
  read.


**Raises**:

- `Refused` - the range is empty or is not one expression.

<a id="sas_lineage.translator.data_step_parse.reads_as_element"></a>

#### reads\_as\_element

```python
def reads_as_element(name: str) -> bool
```

Whether name(1) is left to an array of that name.

The name of a SAS function is not left to an array.

**Arguments**:

- `name` - Name to test, without brackets.


**Returns**:

  True when the name is left for an array to claim.

<a id="sas_lineage.translator.data_step_parse.columns_read"></a>

#### columns\_read

```python
def columns_read(text: str) -> tuple[list[str], str]
```

Lists the column names a SAS expression reads.

Names are in lower case and in order of first use, whatever functions the
expression calls.

**Arguments**:

- `text` - The SAS expression text.


**Returns**:

  The names read, and the reason more may be read, or an empty string.


**Raises**:

- `Refused` - the expression uses an automatic variable other than a row
  counter.

<a id="sas_lineage.translator.data_step_parse.make_line_of"></a>

#### make\_line\_of

```python
def make_line_of(text: str) -> Line
```

Lexes text into a Line, leaving out hidden and blank tokens.

**Arguments**:

- `text` - SAS text of one statement.


**Returns**:

  A Line holding the visible tokens and all of the tokens of the text.

<a id="sas_lineage.translator.data_step_parse.attrib_names"></a>

#### attrib\_names

```python
def attrib_names(line: Line) -> list[Length | Mention]
```

Lists the names an attrib statement declares.

With a length the names make variables; without one they only describe
them.

**Arguments**:

- `line` - The attrib statement, without its keyword.


**Returns**:

  Length items for names with a size, and Mention items for bare names.


**Raises**:

- `Refused` - an attrib statement with a name that is not plain.

<a id="sas_lineage.translator.data_step_parse.parse_array"></a>

#### parse\_array

```python
def parse_array(line: Line) -> Array
```

Reads an array statement into its members, or refuses it.

An array is refused where its members are not listed.

**Arguments**:

- `line` - The array statement, with its keyword.


**Returns**:

  The Array of its name, members, and whether it holds text.


**Raises**:

- `Refused` - an array with initial values, a special list, several
  dimensions, a text length, a size that is not a whole number or
  star, or a count that differs from its members.

<a id="sas_lineage.translator.data_step_parse.retained_sizes"></a>

#### retained\_sizes

```python
def retained_sizes(item: Retain) -> dict[str, int]
```

Gives the text length a retain statement sets.

Only a string literal value sets a length; other values give none.

**Arguments**:

- `item` - The Retain item read from a retain statement.


**Returns**:

  Each retained name in lower case to its text length, at least 1.

<a id="sas_lineage.translator.data_step_parse.set_in_every_block"></a>

#### set\_in\_every\_block

```python
def set_in_every_block(body: list) -> list
```

Finds column assignments that every output block repeats.

Where every OUTPUT stands in its own top-level IF .. THEN DO block, these
are the assignments of the columns each block sets before it writes and
nothing reads earlier. There the conditions choose rows only. Takes the
nodes of either reader, which share their names.

**Arguments**:

- `body` - The nodes of one program body, from either reader.


**Returns**:

  The Assign nodes whose conditions only choose rows, or an empty list
  when the shape does not hold.

<a id="sas_lineage.translator.history_load"></a>

# history\_load

A history load (SCD2) written in SAS: a table of versions.

A changed row closes its current version and adds a new one. The new surrogate
keys continue from the highest one held.

The program is five parts, found by the statement that reads the highest key
into a macro variable:

1. `select max(sk) into :m from t`
2. `update t set <end> = ..., <flag> = 'N' where <flag> = 'Y' and key in
   (select s.key from src as s inner join t on s.key = t.key where
   t.<flag> = 'Y' and (s.a ne t.a or ...))`: the closing, and which
   columns are tracked
3. `create table w as select s.key, ... from src as s where s.key not in
   (select key from t where <flag> = 'Y') order by ...`: the new versions
   and the order their keys are given in
4. `data v; set w; retain n &m; n + 1; sk = n; <col> = <value>; drop n;`
5. `proc append base=t data=v;`

All of it becomes one step on `t` that is `incremental`, and says how
(`Step.history`). Anything that departs from this, or a part that is missing,
makes a Stub that says which. Reading it as something else would give rows
that are wrong with no word about it.

<a id="sas_lineage.translator.history_load.Group"></a>

## Group

```python
@dataclass
class Group()
```

The blocks of one history load, by index, and their statements.

`problem` gives the reason it cannot be read, when a part is missing.

<a id="sas_lineage.translator.history_load.Group.last"></a>

#### last

```python
@property
def last() -> int
```

Index of the last block in the group.

**Returns**:

  The index of the last block.

<a id="sas_lineage.translator.history_load.find"></a>

#### find

```python
def find(blocks: list[Block]) -> list[Group]
```

Finds every history load in a program's blocks.

One load is found for each statement that reads the highest key of a table
into a macro variable. Blocks already in a load are skipped.

**Arguments**:

- `blocks` - The blocks of the program, in order.


**Returns**:

  One group for each history load found, in program order.

<a id="sas_lineage.translator.history_load.read"></a>

#### read

```python
def read(group: Group, blocks: list[Block], ctx: Context) -> Result
```

Reads one history load into a step or Stubs.

The step for the whole load, or a Stub for each table it writes. When the
load cannot be read with certainty, its statements are stubbed instead.

**Arguments**:

- `group` - The load to read.
- `blocks` - All blocks of the program.
- `ctx` - The translation context.


**Returns**:

  A result holding the load's step, or the Stubs for its statements.

<a id="sas_lineage.translator.history_load.Closing"></a>

## Closing

```python
@dataclass
class Closing()
```

The closing update of a history load and what it closes.

Holds the query that gives the changed rows, the key and flag columns, the
current-row test and the columns the closing sets.

<a id="sas_lineage.translator.history_load.Added"></a>

## Added

```python
@dataclass
class Added()
```

The table a history load creates, with its columns.

<a id="sas_lineage.translator.proc_sql_change"></a>

# proc\_sql\_change

PROC SQL statements that change a table the program made.

The statements are `insert`, `update`, `delete` and `alter table`. The two ways
of making an empty table are `create table ... like` and `create table (...)`.
Each is one more step on the table, so the next read sees it.

<a id="sas_lineage.translator.proc_sql_change.emptied"></a>

#### emptied

```python
def emptied(ctx: Context) -> set[tuple[str, str]]
```

The tables a delete emptied that no insert has loaded.

**Arguments**:

- `ctx` - The translation context whose emptied tables are wanted.


**Returns**:

  The set of (library, table) pairs that a delete emptied and nothing has
  loaded since.

<a id="sas_lineage.translator.proc_sql_change.Emptied"></a>

## Emptied

```python
class Emptied()
```

`delete from <table>` of a table the program never makes.

It is not a step of its own. The insert that loads the table takes it over.

<a id="sas_lineage.translator.proc_sql_change.Emptied.__init__"></a>

#### \_\_init\_\_

```python
def __init__(key: tuple[str, str], statement: Statement) -> None
```

Stores the emptied table key and its statement.

**Arguments**:

- `key` - The library and lowercase name of the table that is emptied.
- `statement` - The statement that empties the table.

<a id="sas_lineage.translator.proc_sql_change.read"></a>

#### read

```python
def read(statement: Statement, ctx: Context) -> Step | Emptied | str | None
```

A step, or the reason there is none, for a statement.

A step, or the reason there is none, for a statement this module reads;
None for any other.

**Arguments**:

- `statement` - The statement to read, with its keyword and text.
- `ctx` - The translation context the statement is read in.


**Returns**:

  A Step for a statement this module reads, the reason it cannot be read,
  or None for any other statement.

<a id="sas_lineage.translator.value_chain"></a>

# value\_chain

The SAS statements a value of a DATA step rests on, carried on its tree.

A stamped node says it for all below it: the statements that make the value,
and the ones that only decide whether it is set.

<a id="sas_lineage.translator.value_chain.Chain"></a>

## Chain

```python
class Chain(NamedTuple)
```

The statements of a tree, shared by every copy of it, not copied.

A copy of the statements at each use would cost more than the tree.

**Attributes**:

- `making` - The statements that make the value.
- `deciding` - The statements that only decide whether it is set.

<a id="sas_lineage.translator.value_chain.Chain.__deepcopy__"></a>

#### \_\_deepcopy\_\_

```python
def __deepcopy__(memo: dict) -> "Chain"
```

Returns this chain itself, since chains are never copied.

Chains are treated as immutable, so a deep copy can safely share the
original.

**Arguments**:

- `memo` - The memo dict of objects already copied; unused, since no
  copy is made.


**Returns**:

  This chain, not a copy.

<a id="sas_lineage.translator.value_chain.chain_of"></a>

#### chain\_of

```python
def chain_of(tree: exp.Expression) -> Chain
```

Reads the chain of a value.

**Arguments**:

- `tree` - The tree of the value.


**Returns**:

  The statements of everything `tree` reads.

<a id="sas_lineage.translator.value_chain.stamp"></a>

#### stamp

```python
def stamp(
    node: exp.Expression,
    making: Iterable[Statement | None] = (),
    deciding: Iterable[Statement | None] = ()
) -> None
```

Sets the chain of a value, in place of what stands below `node`.

**Arguments**:

- `node` - The tree of the value.
- `making` - The statements that make it; None is left out.
- `deciding` - The statements that only decide it; None is left out.

<a id="sas_lineage.translator.value_chain.add"></a>

#### add

```python
def add(node: exp.Expression,
        making: Iterable[Statement | None] = (),
        deciding: Iterable[Statement | None] = (),
        only_decides: bool = False) -> None
```

Adds statements to the chain a value already has.

**Arguments**:

- `node` - The tree of the value.
- `making` - Statements that make it too.
- `deciding` - Statements that only decide it too.
- `only_decides` - Whether what made `node` now only decides, as in the
  condition of an `if`.

<a id="sas_lineage.translator.di_lineage"></a>

# di\_lineage

The lineage `sas-parse` already gives a generated DI step.

It is held against what the translator read for that step.

<a id="sas_lineage.translator.di_lineage.parsed_sources"></a>

#### parsed\_sources

```python
def parsed_sources(source: str) -> dict[str, set[str]]
```

Maps each table a job writes to the tables it reads.

Names are lower-cased as `library.name`. A failure sas-parse hit on the job
is raised instead of returned.

**Arguments**:

- `source` - the SAS source text of one job.


**Returns**:

  a dict from each written table to the set of tables it is read from.


**Raises**:

- `Exception` - the first error sas-parse recorded for the job.

<a id="sas_lineage.translator.di_lineage.flag_differences"></a>

#### flag\_differences

```python
def flag_differences(program: Program, prepared: Prepared,
                     source: str) -> None
```

Flags generated steps whose inputs differ from sas-parse.

Steps in a User-written block are not compared, since that is the user
reader's.

**Arguments**:

- `program` - the generated program whose steps may receive flags.
- `prepared` - the prepared job, including its User-written block line
  ranges.
- `source` - the SAS source text of the job, read again by sas-parse.

<a id="sas_lineage.translator.di_lineage.stub_bad_loaders"></a>

#### stub\_bad\_loaders

```python
def stub_bad_loaders(program: Program, prepared: Prepared) -> None
```

Makes a Stub of each loader the cleaner could not read.

The Stub carries the reason, whatever the translator would have said of the
loader's pieces.

**Arguments**:

- `program` - the program whose steps are replaced in place.
- `prepared` - the prepared job listing loader line ranges and their
  problems.

<a id="sas_lineage.translator.run_time"></a>

# run\_time

Macro calls and macro variables a DATA step makes from values.

They are `call execute`, `dosubl` and `call symputx`.

`written_out` puts them after the step, as macro text the expander can work
out. Where the code alone settles the values (a loop over constants, rows
typed in) each call and each `%let` is written. Where it does not, a call is
written once, with `&zqmade.` for what only data says, and the variables are
named, so that the expander can read what they feed once. A `%let` in the text
of a call runs as the step does, so it is written after the step as well;
where the code does not settle it, the names it can set are not known.

<a id="sas_lineage.translator.run_time.Made"></a>

## Made

```python
@dataclass(frozen=True)
class Made()
```

The macro variables the code alone does not give a value, and why.

Why: by name, or by how the name starts.

<a id="sas_lineage.translator.run_time.WrittenOut"></a>

## WrittenOut

```python
@dataclass(frozen=True)
class WrittenOut()
```

Source with DATA-step macro calls written out.

Returned by written_out. It keeps the line numbers, so each statement's
position still holds.

<a id="sas_lineage.translator.run_time.WrittenOut.settled"></a>

#### settled

Where each statement is whose call has every run written out.

<a id="sas_lineage.translator.run_time.WrittenOut.set_here"></a>

#### set\_here

The macro variables a `%let` written here sets.

<a id="sas_lineage.translator.run_time.WrittenOut.built"></a>

#### built

`(line, code, call)` of code a call makes from data and runs, other
than calls of macros.

<a id="sas_lineage.translator.run_time.written_out"></a>

#### written\_out

```python
def written_out(source: str, defined: Callable[[str], bool],
                ran_in_log: Callable[[str],
                                     bool], written_once: Callable[[str],
                                                                   bool],
                unsettled_from: int) -> WrittenOut
```

Writes DATA-step macro calls into open code.

Macro calls that run inside DATA steps cannot be read as they stand.
Writing them out after each step lets later passes see what they do. Lines
are kept so that positions still hold.

**Arguments**:

- `source` - the SAS source text to write out
- `defined` - tells whether a macro name is one the tool knows
- `ran_in_log` - tells whether the run log shows that a macro ran
- `written_once` - tells whether one statement alone writes a WORK table
- `unsettled_from` - the position where the first write that may be to any
  table can run


**Returns**:

  the source with its calls written out, and what they settle, set, make
  and build.

<a id="sas_lineage.translator.run_time._Step"></a>

## \_Step

```python
class _Step()
```

A DATA step worked out statement by statement.

Any statement it does not know in full leaves the whole step unsettled.

<a id="sas_lineage.translator.run_time._Step.__init__"></a>

#### \_\_init\_\_

```python
def __init__(tables: dict[str, _Rows], limited: bool) -> None
```

Starts an empty record of one DATA step's run.

It tracks the calls, variables, padding, lengths and values the step
leaves, and how many loop runs it may still make.

**Arguments**:

- `tables` - rows of each table the tool knows, by lower-case name
- `limited` - whether an option may leave the step with fewer rows than
  are typed

<a id="sas_lineage.translator.run_time._Step.run"></a>

#### run

```python
def run(statements: list[str]) -> None
```

Runs a DATA step over its rows, recording what it leaves.

**Arguments**:

- `statements` - the text of each statement in the step, the first being
  its DATA head


**Raises**:

- `_Unsettled` - when the step has a form that is not modelled
- `_TooLong` - when it would read more rows than the loop limit allows

<a id="sas_lineage.translator.run_time._Step.execute"></a>

#### execute

```python
def execute(body: list[str]) -> None
```

Runs the statements of a step body in order.

**Arguments**:

- `body` - the statements of the body, in order


**Raises**:

- `_Unsettled` - when a statement is not one the tool can run

<a id="sas_lineage.translator.run_time._Step.loop"></a>

#### loop

```python
def loop(found: re.Match, body: list[str]) -> None
```

Runs a DO loop's body once per index value.

**Arguments**:

- `found` - the match of the DO statement, giving the index name and its
  bounds and step
- `body` - the statements the loop repeats


**Raises**:

- `_Unsettled` - when the loop never runs, which still fixes lengths and
  is not followed, or when the body changes the index
- `_TooLong` - when the loop would exceed the run limit

<a id="sas_lineage.translator.run_time._Step.symput"></a>

#### symput

```python
def symput(arguments: str, *, strips: bool) -> None
```

Records a SYMPUT call's macro variable and value.

**Arguments**:

- `arguments` - the call's arguments as text: name, value, and an
  optional scope
- `strips` - whether the value's blanks are removed, as SYMPUTX does


**Raises**:

- `_Unsettled` - when the name is not a plain identifier, the value is
  unsafe, or the scope is not local

<a id="sas_lineage.translator.run_time._Step.value"></a>

#### value

```python
def value(expression: str) -> tuple[str | int, int | None]
```

Works out an expression with the step's current values.

**Arguments**:

- `expression` - the SAS expression text


**Returns**:

  the value, and the length SAS gives it where known.

<a id="sas_lineage.translator.run_time._Step.assign"></a>

#### assign

```python
def assign(name: str, value: str | int, length: int | None) -> None
```

Sets a step variable, keeping its length fixed.

**Arguments**:

- `name` - the variable name
- `value` - the new value, text or number
- `length` - the fixed length for text, or None for a number


**Raises**:

- `_Unsettled` - when the value's type or length does not fit the
  variable's fixed length, or a new text value has no length

<a id="sas_lineage.translator.run_time._Expression"></a>

## \_Expression

```python
class _Expression()
```

Reads one SAS expression into its value.

It takes the expression's tokens one at a time, against the macro values it
may use, and stops when it meets something not modelled.

<a id="sas_lineage.translator.run_time._Expression.__init__"></a>

#### \_\_init\_\_

```python
def __init__(tokens: list, values: dict | None) -> None
```

Holds the tokens still to read, and the known values.

**Arguments**:

- `tokens` - the (kind, text) pairs still to read
- `values` - known macro values, or None so that unwritten parts are
  holes

<a id="sas_lineage.translator.run_time._Expression.take"></a>

#### take

```python
def take() -> tuple[str, str]
```

Removes and returns the next token to read.

**Returns**:

  the next (kind, text) pair.


**Raises**:

- `_Unsettled` - when no tokens are left

<a id="sas_lineage.translator.run_time._Expression.next_is"></a>

#### next\_is

```python
def next_is(mark: str) -> bool
```

Tells whether the next token is the given mark.

**Arguments**:

- `mark` - the token text to look for


**Returns**:

  True when a token is left and its text equals the mark, otherwise
  False.

<a id="sas_lineage.translator.run_time._Expression.joined"></a>

#### joined

```python
def joined() -> tuple[str | int, int | None]
```

Joins terms with the SAS concatenation operator.

Each join adds the next term to the value and tracks the combined
length. The value is refused once it grows past the limit.

**Returns**:

  the joined value, and its length, or None when the length is not
  known.


**Raises**:

- `_Unsettled` - when the joined value is longer than the limit.

<a id="sas_lineage.translator.run_time._Expression.term"></a>

#### term

```python
def term() -> tuple[str | int, int | None]
```

Reads one term and works out its value and length.

A term is a quoted text, a number, or a name. A name is looked up in
the known values, and a function call is worked out by the call reader.
Anything the tool cannot settle with certainty is refused.

**Returns**:

  the value, which is text or an integer, and its length, or None
  when the length is not known.


**Raises**:

- `_Unsettled` - when the term is not text, a number or a name, a name
  has no known value, or quoted text is run when the step
  compiles.

<a id="sas_lineage.translator.run_time._Expression.call"></a>

#### call

```python
def call(name: str) -> tuple[str | int, int | None]
```

Works out a known SAS string or put function call.

Only the functions cats, cat, catx, strip, trim and put are worked out.
Any other function is skipped as unread, since its result cannot be
known.

**Arguments**:

- `name` - the function name, lower-cased


**Returns**:

  the value and its length, where put's result comes from its own
  reader.


**Raises**:

- `_Unsettled` - when the arguments are missing, of the wrong count or
  type, or the result is too long.

<a id="sas_lineage.translator.run_time._Expression.unread"></a>

#### unread

```python
def unread() -> tuple[str, None]
```

Skips an unknown function call, leaving a hole.

The call's tokens are read past without being worked out, and a hole
marks the unknown value. This is only allowed when no values are known,
since the call might change them.

**Returns**:

  a hole marker and no length, once the call's tokens are skipped.


**Raises**:

- `_Unsettled` - when values are known, since the unknown call could
  change them.

<a id="sas_lineage.translator.data_step_update"></a>

# data\_step\_update

An `update` of a table the program never makes, with rows already held.

Example: `data t; update t trans; by key; run;`, where the program never makes
`t`. The table already holds rows. SAS changes the rows whose key is in the
transaction and adds the others. The step is only the transaction's rows, with
`existing` set to `merge`. The model keeps the rest of the table.

<a id="sas_lineage.translator.data_step_update.read"></a>

#### read

```python
def read(parsed: p.DataStep, statements: tuple[Statement, ...],
         ctx: Context) -> Step | None
```

Translates an in-place DATA step that updates a table.

Returns None when the step is not an in-place update of one table. Raises
Refused when it is one but cannot be translated with certainty, since the
rows the table already holds or the columns of the transaction are not
known.

**Arguments**:

- `parsed` - The parsed DATA step to inspect.
- `statements` - The SAS statements that make up the step, kept as its
  Statement.
- `ctx` - The translation context, for the writers and column lists of
  tables read so far.


**Returns**:

  The translated step, or None when the step is not an in-place update.


**Raises**:

- `Refused` - when the step is an in-place update that cannot be translated,
  such as one with unsupported options, an unknown key or a Stub
  transaction.

<a id="sas_lineage.translator.dataset_options"></a>

# dataset\_options

A SAS data set as written in code, read once for every reader.

The forms are `lib.name(where=(...) keep=a b)` and the `where` statement.

    ds = dataset_options.parse("work.trips(where=(delay > 5) keep=a b)")
    source = ds.relation(["a", "b"], where_statement=cond)
    out = ds.shape(select)      # options written on an output data set

`parse` raises `Refused` naming an option it cannot translate. `relation`
gives what a `FROM` reads: the table itself when no option changes it, or
a subquery that applies `keep=`/`drop=`, `rename=` and `where=` in this
order, as SAS's page for RENAME= says (the same page for an output data
set): "If you use RENAME= with WHERE processing such as a WHERE statement
or a WHERE= data set option, the new name is applied before the data is
processed. You must use the new name in the WHERE expression." and "The
DROP= and KEEP= data set options are applied before RENAME=. You must use
the old name in the DROP= and KEEP= data set options."
https://support.sas.com/documentation/cdl/en/ledsoptsref/69751/HTML/default/p09ikb01zz9knnn16y401utyq4un.htm
A `where` on an old, renamed name is not valid SAS and is refused.
A `rename=` on a table whose columns the code does not name is written as
`select * rename (old as new)`, which keeps each column's place. DuckDB
reads it; BigQuery has no `RENAME` in a star. Columns of the result are
referred to as `<alias>.<name>`, with the new names.

A `where=` and a where statement on one table: the DATA step takes the
option (the WHERE statement page, a000202951); a PROC has no stated rule,
so `relation` refuses unless called with `data_step=True`.

Options that change no column and no source (`label=`, `index=`, ...) are
read and dropped. `harmless()` says which; the reading for lineage takes
more of them than `sas-dbt` does. `obs=` and `firstobs=` need a row order
that SQL does not have, so they are refused, except `obs=max`. The reading
for lineage passes over them: they pick rows and change no column.

<a id="sas_lineage.translator.dataset_options.DataSet"></a>

## DataSet

```python
@dataclass(frozen=True)
class DataSet()
```

The table and what its options do, with `keep` and `where`.

`keep` is None when the option is not given. `where` is the condition as
SAS's rows, written with the names the step sees, after `rename=`.

<a id="sas_lineage.translator.dataset_options.DataSet.library"></a>

#### library

```python
@property
def library() -> str
```

The SAS library name of the step's table.

**Returns**:

  The library name that the table's database maps to.

<a id="sas_lineage.translator.dataset_options.DataSet.name"></a>

#### name

```python
@property
def name() -> str
```

The lower-case name of the step's table.

**Returns**:

  The table name in lower case.

<a id="sas_lineage.translator.dataset_options.DataSet.known_columns"></a>

#### known\_columns

```python
def known_columns() -> tuple[str, ...] | None
```

Column names the step sees, when keep= lists them.

**Returns**:

  The new names of the keep= columns, or None without keep=.

<a id="sas_lineage.translator.dataset_options.DataSet.columns_after"></a>

#### columns\_after

```python
def columns_after(columns: tuple[str, ...]) -> tuple[str, ...]
```

Names left after keep=, drop= and rename= apply.

SAS itself refuses a rename= that gives two columns one name, so that
case is refused here.

**Arguments**:

- `columns` - The column names of the input table, in order.


**Returns**:

  The surviving column names in their new spelling, in order.


**Raises**:

- `Refused` - rename= gives two columns the same new name.

<a id="sas_lineage.translator.dataset_options.DataSet.hidden"></a>

#### hidden

```python
def hidden() -> set[str]
```

Names the options take away from the step.

**Returns**:

  Lower-case names the step cannot use.

<a id="sas_lineage.translator.dataset_options.DataSet.check"></a>

#### check

```python
def check(names: list[str]) -> None
```

Refuses a name the options leave out of the step.

**Arguments**:

- `names` - The column names the step uses, in any case.


**Raises**:

- `Refused` - a name is outside keep=, or is dropped or renamed away.

<a id="sas_lineage.translator.dataset_options.DataSet.relation"></a>

#### relation

```python
def relation(columns: list[str] | None = None,
             where_statement: exp.Expression | None = None,
             data_step: bool = False) -> exp.Expression
```

Builds the read of the table with options applied.

None for columns means every column. The options apply in SAS's order:
keep= and drop=, then rename=, then where= and the where statement,
which therefore use the new names. With both a where= and a where
statement in a DATA step, the option wins; a PROC has no stated rule,
so it is refused.

**Arguments**:

- `columns` - The names the step uses; None means every column.
- `where_statement` - The where statement of the step, if it has one.
- `data_step` - True when a DATA step reads the table, so where= wins
  over a where statement.


**Returns**:

  The table itself, or a subquery that applies the options and
  condition.


**Raises**:

- `Refused` - a PROC reader has both a where= option and a where
  statement.

<a id="sas_lineage.translator.dataset_options.DataSet.shape"></a>

#### shape

```python
def shape(select: exp.Select,
          columns: tuple[str, ...] | None = None) -> exp.Select
```

Shapes a select as an OUTPUT data set would.

The options apply in the order of an input data set: keep= and drop=,
then rename=, then where= on the new names. A select of * is shaped
without its column names; a select of named columns is checked against
them.

**Arguments**:

- `select` - The select the output data set is built from.
- `columns` - The columns of a star select, where known, for prefix
  lists to apply to.


**Returns**:

  The select over the shaped output, or select unchanged when no
  option is set.


**Raises**:

- `Refused` - a named option is not a column of the select, or a rename=
  clashes.

<a id="sas_lineage.translator.dataset_options.parse"></a>

#### parse

```python
def parse(text: str, prefixes: bool = False) -> DataSet
```

Reads a SAS data set name and its options.

Only a caller that hands the result to shape may set prefixes, because the
reading for lineage otherwise cannot honour the x: form.

**Arguments**:

- `text` - The data set name, optionally followed by an option group.
- `prefixes` - Whether x: prefixes are accepted in keep= and drop=.


**Returns**:

  The data set with its options applied.


**Raises**:

- `Refused` - The name is not a plain table, or an option has no certain SQL
  form.

<a id="sas_lineage.translator.dataset_options.harmless"></a>

#### harmless

```python
def harmless(name: str, value: str, lineage: bool) -> bool
```

Tells whether an option changes no column or source.

With replace=no a table that already exists is not written, so that option
is never harmless.

**Arguments**:

- `name` - The option name.
- `value` - The option value.
- `lineage` - Whether the reading is for lineage.


**Returns**:

  True when the option is harmless for that reading.

<a id="sas_lineage.translator.dataset_options.telling_options"></a>

#### telling\_options

```python
def telling_options(text: str) -> list[tuple[str, str]]
```

Lists the data set options that change the read.

This is split_options without the options that are harmless.

**Arguments**:

- `text` - The option text inside the brackets.


**Returns**:

  The name and value pairs of the options that are not harmless.

<a id="sas_lineage.translator.dataset_options.split_options"></a>

#### split\_options

```python
def split_options(text: str) -> list[tuple[str, str]]
```

Splits data set options into name and value pairs.

Every rename= is kept, so repeated rename= options come back as one list.

**Arguments**:

- `text` - The option text, such as a=1 b=(x y) keep=p q.


**Returns**:

  Each option with its value, with repeated rename= joined.


**Raises**:

- `Refused` - Text is left over that is not a read option.

<a id="sas_lineage.translator.dataset_options.take_dataset"></a>

#### take\_dataset

```python
def take_dataset(text: str, pos: int) -> tuple[str, int]
```

Reads a data set name and its options at a position.

A bracket group may follow the name after blanks.

**Arguments**:

- `text` - The text being read.
- `pos` - The position where the data set name starts.


**Returns**:

  The name and options as written, and the position where they end.


**Raises**:

- `Refused` - No data set name is at that position.

<a id="sas_lineage.translator.dataset_options.condition"></a>

#### condition

```python
def condition(text: str) -> exp.Expression
```

Turns a SAS where condition into an SQL expression.

The expression keeps SAS's row rules.

**Arguments**:

- `text` - The text of the where condition.


**Returns**:

  The condition as an SQL expression.


**Raises**:

- `Refused` - The condition has no certain SQL form.

<a id="sas_lineage.translator.stand_in"></a>

# stand\_in

The worked-out text for an unknown built-in macro function's result.

It stands in the text, in the reading for lineage only.

Such a function reads no column. Where its result is a value, a literal
holding the call stands for it. Where it is a table or column name, or a
part of one, a marker name stands for it. A marker is never put out:
`unknown_call` tells a reader of names which function made it, so that a
Gap is left there. A reader of the raw text of a step, which no expander
has worked out, puts the markers in itself with `mask`.

<a id="sas_lineage.translator.stand_in.Unknown"></a>

## Unknown

```python
class Unknown(NamedTuple)
```

A call of a built-in macro function whose result is not known.

<a id="sas_lineage.translator.stand_in.Unknown.word"></a>

#### word

"scan", "sysfunc"

<a id="sas_lineage.translator.stand_in.Unknown.call"></a>

#### call

as written

<a id="sas_lineage.translator.stand_in.Unknown.inner"></a>

#### inner

for `%sysfunc`, the function it calls

<a id="sas_lineage.translator.stand_in.Unknown.may_name"></a>

#### may\_name

its result may be a name the code does not show

<a id="sas_lineage.translator.stand_in.Unknown.is_data"></a>

#### is\_data

```python
@property
def is_data() -> bool
```

Whether this call is one of the estate's data functions.

**Returns**:

  True when this call is one of the estate's own data functions

<a id="sas_lineage.translator.stand_in.Unknown.marker"></a>

#### marker

```python
@property
def marker() -> str
```

The marker name that stands for this call.

**Returns**:

  the marker name for this call

<a id="sas_lineage.translator.stand_in.Unknown.doubt"></a>

#### doubt

```python
@property
def doubt() -> str
```

Why the value of this call is not known.

**Returns**:

  a sentence saying what the value is made of and that it may name a
  column

<a id="sas_lineage.translator.stand_in.unknown"></a>

#### unknown

```python
def unknown(word: str, call: str, args: list[str]) -> Unknown
```

Builds the Unknown record for an unread macro call.

**Arguments**:

- `word` - the name of the macro function that was called
- `call` - the call as written in the code
- `args` - those of the call, split at its commas


**Returns**:

  the Unknown record, with the inner function of a sysfunc call and
  whether the value may name a column

<a id="sas_lineage.translator.stand_in.ahead"></a>

#### ahead

```python
def ahead(text: str, end: int) -> str
```

Text after a position, up to the end of its statement.

**Arguments**:

- `text` - the code the position is in
- `end` - the position to read from


**Returns**:

  the text from that position to the next semicolon, or to the end of the
  text when there is none

<a id="sas_lineage.translator.stand_in.is_name"></a>

#### is\_name

```python
def is_name(head: str, tail: str) -> bool
```

Whether the gap between two parts is part of a name.

**Arguments**:

- `head` - the worked-out text so far
- `tail` - the source after it


**Returns**:

  True when the text between head and tail is a name or a part of one

<a id="sas_lineage.translator.stand_in.is_dropped"></a>

#### is\_dropped

```python
def is_dropped(head: str) -> bool
```

Whether the name after a point is in a drop list.

**Arguments**:

- `head` - the worked-out text so far


**Returns**:

  True when the name that comes next is in a drop list

<a id="sas_lineage.translator.stand_in.unknown_call"></a>

#### unknown\_call

```python
def unknown_call(name: str) -> str | None
```

Why a name is unknown, and the function that makes it.

**Arguments**:

- `name` - a table or column name


**Returns**:

  why the name is not known, or None for a name the code shows

<a id="sas_lineage.translator.stand_in.spelled"></a>

#### spelled

```python
def spelled(text: str) -> str
```

Describes a text's markers in words, with none left.

**Arguments**:

- `text` - text that may quote a name


**Returns**:

  the text with each marker replaced by a plain description of the name
  it makes

<a id="sas_lineage.translator.stand_in.mask"></a>

#### mask

```python
def mask(code: str,
         supplied: Callable[[str], bool] = lambda name: False) -> str
```

Replaces name-making macro calls with markers in code.

Lines and places stay where they were.

**Arguments**:

- `code` - the SAS code, as written
- `supplied` - whether a macro of the given name is one of the estate's own


**Returns**:

  the code with each name-making call replaced by its marker, or by its
  text where it only keeps the name

<a id="sas_lineage.translator.context"></a>

# context

What a reader may ask of the program it is reading.

<a id="sas_lineage.translator.context.Context"></a>

## Context

```python
class Context()
```

Tracks which step last wrote each table, so reads see that version.

A read is bound to the version of the table that existed at that point of
the program.

`for_lineage` asks a reader to read a step it refuses once more, only
for its columns (`refused.for_columns`).

<a id="sas_lineage.translator.context.Context.__init__"></a>

#### \_\_init\_\_

```python
def __init__(for_lineage: bool = False,
             outside: Outside | None = None) -> None
```

Starts an empty program reader, optionally for lineage.

The outside lookup supplies a table's columns from the columns export
when the program has not written that table.

**Arguments**:

- `for_lineage` - whether the reader is building lineage.
- `outside` - lookup returning a library table's columns from the
  columns export, or None; no lookup is given by default.

<a id="sas_lineage.translator.context.Context.make_step"></a>

#### make\_step

```python
def make_step(target: exp.Table, tree: exp.Select,
              statements: tuple[Statement, ...]) -> Step
```

Builds the step that writes one table from one SELECT.

Also records the step as the latest writer of its table.

**Arguments**:

- `target` - the table the step writes.
- `tree` - the SELECT that makes the step's rows.
- `statements` - the SAS statements the step is made from.


**Returns**:

  the step that writes the table.

<a id="sas_lineage.translator.context.Context.make_steps"></a>

#### make\_steps

```python
def make_steps(made: list[tuple[exp.Table, exp.Select]],
               statements: tuple[Statement, ...]) -> list[Step]
```

Builds one step per written table, all reads bound first.

Every read is bound before any step is registered, so a table both read
and written by the same statements is read as it was.

**Arguments**:

- `made` - pairs of target table and SELECT, one for each table the
  statements write.
- `statements` - the SAS statements the steps come from.


**Returns**:

  one step for each pair, in the same order.

<a id="sas_lineage.translator.context.Context.record_order"></a>

#### record\_order

```python
def record_order(step: Step, order: tuple[tuple[str, bool], ...]) -> None
```

Remembers the sort order a step left its table in.

A later nodupkey uses this order to settle which row it keeps.

**Arguments**:

- `step` - the step that wrote the table.
- `order` - the columns the table is sorted by, as (column, descending)
  pairs.

<a id="sas_lineage.translator.context.Context.order_of"></a>

#### order\_of

```python
def order_of(library: str, name: str) -> tuple[tuple[str, bool], ...] | None
```

Sort order the last writer of a table left it in, or None.

**Arguments**:

- `library` - the library of the table.
- `name` - the table's name.


**Returns**:

  the (column, descending) pairs in sort order, or None if the last
  writer did not sort it.

<a id="sas_lineage.translator.context.Context.writer_of"></a>

#### writer\_of

```python
def writer_of(library: str, name: str) -> Step | Stub | None
```

The step or stub that last wrote a table, or None.

Only writes made earlier in this program count.

**Arguments**:

- `library` - the library of the table.
- `name` - the table's name.


**Returns**:

  the last writer in this program, or None if it has not written the
  table.

<a id="sas_lineage.translator.context.Context.columns_of"></a>

#### columns\_of

```python
def columns_of(library: str,
               name: str,
               *,
               export: bool = True) -> tuple[str, ...] | None
```

Column names of a table as the program last left it.

A table the program has not written gets the columns export's names
instead, unless export is False.

**Arguments**:

- `library` - the library of the table.
- `name` - the table's name.
- `export` - whether to fall back to the columns export for a table this
  program has not written.


**Returns**:

  the column names, or None when they are not known.

<a id="sas_lineage.translator.context.Context.written_in"></a>

#### written\_in

```python
def written_in(library: str) -> list[str]
```

Tables this program has written in a library so far.

**Arguments**:

- `library` - the library to look in.


**Returns**:

  the names of the tables written there, as a list.

<a id="sas_lineage.translator.context.Context.read_later"></a>

#### read\_later

```python
def read_later(library: str) -> list[str]
```

Tables of a library that later blocks read before writing.

Reads only the blocks after the one being read.

**Arguments**:

- `library` - the library whose tables are wanted.


**Returns**:

  the names of those tables, as a list.

<a id="sas_lineage.translator.context.Context.stubbed"></a>

#### stubbed

```python
def stubbed(statements: tuple[Statement, ...],
            reason: str,
            found: Scan | None = None) -> Result
```

Stubs for the tables that untranslatable statements write.

A written name that holds a macro variable is listed as untranslated
with its text, and so are the statements when they write no table at
all. Later reads of the stubbed tables bind to these stubs.

**Arguments**:

- `statements` - the SAS statements that could not be translated.
- `reason` - why the statements could not be translated.
- `found` - a scan of the statements already made, if the caller has
  one.


**Returns**:

  a Result holding the stubs as steps, and any untranslated entries.

<a id="sas_lineage.translator.context.step_columns"></a>

#### step\_columns

```python
def step_columns(step: Step) -> tuple[str, ...] | None
```

Columns a step writes, or None if a star read is unknown.

**Arguments**:

- `step` - the step whose written columns are wanted.


**Returns**:

  the column names in order, or None when a `*` reads a table whose
  columns are not known.

<a id="sas_lineage.translator.transpose_columns"></a>

# transpose\_columns

For lineage: PROC TRANSPOSE columns the program itself states.

Only for lineage. The new columns are named by the values of the ID variables,
or counted by the rows of a BY group. They are listed only where the rows are
typed into the program and reach the step through steps that keep every row and
copy the values (`held`). `sas-dbt` never comes here.

`step` answers with a step whose query names every column, or with None:
it says so for any form whose names SAS's pages do not settle, and for any
the pages and a run of SAS-like software give differently.

<a id="sas_lineage.translator.transpose_columns.step"></a>

#### step

```python
def step(block: Block, ctx: Context) -> Step | None
```

The step with every column of its output named, or None.

**Arguments**:

- `block` - The DI step to translate.
- `ctx` - The translation context of the job.


**Returns**:

  The step, or None where its output columns cannot be named.

<a id="sas_lineage.translator.transpose_columns.family"></a>

#### family

```python
def family(block: Block, ctx: Context) -> Step | None
```

The step whose new columns only the rows name.

Its new columns form one Column family. None is returned where the code
does not list what gives the values and the names.

**Arguments**:

- `block` - The DI step to translate.
- `ctx` - The translation context of the job.


**Returns**:

  The step with its Column family, or None.

<a id="sas_lineage.translator.program"></a>

# program

One SAS file to a Program: runs the readers over its blocks.

<a id="sas_lineage.translator.program.find_readers"></a>

#### find\_readers

```python
def find_readers() -> list[Reader]
```

The read of every reader module, in name order.

**Returns**:

  The read function of each module in readers, in name order.

<a id="sas_lineage.translator.program.unclosed_text"></a>

#### unclosed\_text

```python
def unclosed_text(source: str) -> str
```

Describes a block left open at the end of the source.

**Arguments**:

- `source` - The SAS source text to check for an unclosed block.


**Returns**:

  A description of the unclosed block, or an empty string when none is
  open.

<a id="sas_lineage.translator.program.read_program"></a>

#### read\_program

```python
def read_program(file: str,
                 source: str,
                 library: shared.Library | None = None,
                 for_lineage: bool = False,
                 held: macros.Held | None = None,
                 partial: bool = False,
                 outside: Outside | None = None) -> Program
```

Reads a SAS program into steps, never raising.

A block no reader takes, or one that fails, is listed as untranslated with
its reason. With a shared.Library, macros kept in other files are followed,
and some are kept as dbt macros.

**Arguments**:

- `file` - The name of the file the program comes from.
- `source` - The SAS source text of the program.
- `library` - The library of macros kept in other files, or None to follow
  none.
- `for_lineage` - Set when a reader wants columns and not SQL, so an
  uncertain step stays a Step where its columns are certain.
- `held` - Macro values already known for the program, or None.
- `partial` - Set when some code of the program is left out of the source.
- `outside` - The columns of tables that no step of the program wrote, or
  None.


**Returns**:

  The program for the file, with dbt macros recorded when the library's
  macros were followed.

<a id="sas_lineage.translator.program.read_program_once"></a>

#### read\_program\_once

```python
def read_program_once(file: str,
                      source: str,
                      library: shared.Library | None = None,
                      for_lineage: bool = False,
                      held: macros.Held | None = None,
                      partial: bool = False,
                      outside: Outside | None = None) -> Program
```

Reads one pass of a program into steps.

read_program uses this to read the program once with the library's macros
and once without them.

**Arguments**:

- `file` - The name of the file the program comes from.
- `source` - The SAS source text of the program.
- `library` - The library of macros kept in other files, or None to follow
  none.
- `for_lineage` - Set when a reader wants columns and not SQL, so an
  uncertain step stays a Step where its columns are certain.
- `held` - Macro values already known for the program, or None.
- `partial` - Set when some code of the program is left out of the source.
- `outside` - The columns of tables that no step of the program wrote, or
  None.


**Returns**:

  The Program for the file, read from the statements of the source.

<a id="sas_lineage.translator.program.no_reader_reason"></a>

#### no\_reader\_reason

```python
def no_reader_reason(block: Block) -> str
```

Gives the reason no reader takes a block.

A pattern in the block's text gives the reason when one matches; otherwise
the block's kind does.

**Arguments**:

- `block` - The block that no reader takes.


**Returns**:

  The reason the block could not be read.

<a id="sas_lineage.translator.proc_sql_query"></a>

# proc\_sql\_query

What only PROC SQL does to a `select`: `calculated`, and remerging.

Rules that hold for any SAS expression are in `sas_rows`.

<a id="sas_lineage.translator.proc_sql_query.settle"></a>

#### settle

```python
def settle(tree: exp.Select) -> exp.Select
```

Rewrites a select as SAS evaluates it, or refuses it.

Applies the calculated names, the ungrouping of a group by without summary,
and the remerge written as windows. Where only the columns are asked, which
rows come out does not matter, so the row-changing steps are skipped.

**Arguments**:

- `tree` - The query tree to rewrite.


**Returns**:

  The rewritten tree.


**Raises**:

- `Refused` - What it cannot place with certainty.

<a id="sas_lineage.translator.written_names"></a>

# written\_names

Which tables a name the program writes, as it is written, can be.

<a id="sas_lineage.translator.written_names.filled"></a>

#### filled

```python
def filled(written: str, at: int, source: str) -> list[str]
```

Lists the values a macro parameter reference can take.

A parameter's default, or the value each call passes, is used where the
text shows every value it can take. Otherwise `written` is returned
unchanged.

**Arguments**:

- `written` - The text to expand; only a bare macro parameter reference
  changes.
- `at` - Offset in `source` where `written` occurs.
- `source` - The SAS code holding the macro definition and its calls.


**Returns**:

  The values in lower case, or `written` alone when they cannot all be
  known.

<a id="sas_lineage.translator.written_names.may_be"></a>

#### may\_be

```python
def may_be(written: str, library: str, table: str) -> bool
```

Tells whether macro code can name the given library table.

Any macro reference counts as a match. A part the code writes out must
agree with the table name.

**Arguments**:

- `written` - SAS code that may hold macro references and names.
- `library` - Library name, in lower case.
- `table` - Table name, in lower case.


**Returns**:

  True when the code can name that table, False otherwise.

<a id="sas_lineage.translator.sysfunc_text"></a>

# sysfunc\_text

Character functions of `%sysfunc` that text loops use, on known text.

They are worked out. None is returned wherever what SAS gives is not sure.

<a id="sas_lineage.translator.sysfunc_text.worked"></a>

#### worked

```python
def worked(name: str, args: list[str]) -> str | None
```

Value of string function `name` on worked-out args.

Each argument is already worked out as text, so the result is one text, or
None where the call is not supported or not certain.

**Arguments**:

- `name` - the string function to apply, such as `upcase` or `tranwrd`.
- `args` - the arguments of the call, each already worked out as text.


**Returns**:

  The resulting text, or None where it cannot be worked out with
  certainty.

<a id="sas_lineage.translator.sysfunc_text.compressed"></a>

#### compressed

```python
def compressed(args: list[str], written: list[str],
               trimmed: bool) -> tuple[str | None, bool]
```

Result of `compress` on arguments, with its doubt flag.

The second value is set when the result depends on whether blanks written
round the characters to remove are kept. Only lineage uses it, and it is
marked with BLANKS_LEFT_OUT.

**Arguments**:

- `args` - the arguments of the call, each already worked out as text.
- `written` - the same arguments as written in the source, where a quote
  mark is an ordinary character inside %sysfunc.
- `trimmed` - whether blanks at the ends of the result do not count.


**Returns**:

  The text left, or None where it cannot be worked out, and whether the
  result is unsure.

<a id="sas_lineage.translator.sysfunc_text.nth_word"></a>

#### nth\_word

```python
def nth_word(text: str,
             given: str | None,
             k: int,
             trimmed: bool = False,
             lineage: bool = True) -> str | None
```

Word `k` of `text`, or None where it is not certain.

`trimmed` drops the blanks at the ends of the word, as %let does.

**Arguments**:

- `text` - the text to cut into words.
- `given` - the delimiters to cut at, or None for the default delimiters.
- `k` - the word position, counted from the end when negative.
- `trimmed` - whether to drop blanks at the ends of the word, as %let does.
- `lineage` - whether to read the text as lineage code, where comments and
  line ends are not characters. False reads the text as it stands.


**Returns**:

  The word, an empty string where there is no such word, or None where
  the readings disagree.

<a id="sas_lineage.translator.steps"></a>

# steps

What the readers make and everything after them uses.

Plain data. Nothing here knows dbt.

<a id="sas_lineage.translator.steps.read_as_work"></a>

#### read\_as\_work

```python
@contextmanager
def read_as_work(librefs: set[str]) -> Iterator[None]
```

Reads the given librefs as WORK inside the block.

Two spellings of one table then link as one name, so lineage is not split
across them.

**Arguments**:

- `librefs` - The librefs to read as WORK, in any letter case.


**Yields**:

  Nothing; the caller's block runs while the librefs are read as WORK.

<a id="sas_lineage.translator.steps.library_of"></a>

#### library\_of

```python
def library_of(written: str) -> str
```

Returns the library a table name belongs to.

A name with no library, or one read as WORK, is placed in WORK, the one
place that is said.

**Arguments**:

- `written` - The libref part of a table name as written, or an empty string
  when there is none.


**Returns**:

  The lowercase libref, or work when there is none or it is read as WORK.

<a id="sas_lineage.translator.steps.Statement"></a>

## Statement

```python
@dataclass(frozen=True)
class Statement()
```

One SAS statement, from its first word to its semicolon.

`comment` is the SAS comment written just above it, on one line.

<a id="sas_lineage.translator.steps.Statement.doubted"></a>

#### doubted

(offset in `text`, why) of each doubtful macro value filled in.

<a id="sas_lineage.translator.steps.Statement.listed"></a>

#### listed

The same for each list read from a table: no doubt on the code, but
a column chosen by it has a Gap.

<a id="sas_lineage.translator.steps.Statement.import_place"></a>

#### import\_place

Of a PROC IMPORT that macro code wrote, `macros.Expansion.imports`.

<a id="sas_lineage.translator.steps.Statement.keyword"></a>

#### keyword

```python
@property
def keyword() -> str
```

The leading SAS keyword of the statement, lowercased.

**Returns**:

  The first word of the text in lowercase, without a trailing
  semicolon, or an empty string when the text is blank.

<a id="sas_lineage.translator.steps.Statement.types_rows"></a>

#### types\_rows

```python
@property
def types_rows() -> bool
```

The last statement of its step, which types the rows in.

`lines = 3;` only sets a variable.

<a id="sas_lineage.translator.steps.Flag"></a>

## Flag

```python
@dataclass(frozen=True)
class Flag()
```

Something a person should look at, with the reason.

<a id="sas_lineage.translator.steps.TableRef"></a>

## TableRef

```python
@dataclass(frozen=True)
class TableRef()
```

A table, with `library` and `name` lower-cased for matching.

`written` is the name as the code spells it. On a read, `writer` is the
step that last wrote it, or None for a table that comes from outside.

<a id="sas_lineage.translator.steps.TableRef.working"></a>

#### working

```python
@property
def working() -> bool
```

Tells whether the table sits in a working library.

**Returns**:

  True when the library is one of the working libraries.

<a id="sas_lineage.translator.steps.TableRef.label"></a>

#### label

```python
@property
def label() -> str
```

Library-qualified name that identifies the table.

Uses the name as written when there is one, otherwise the resolved
name.

**Returns**:

  The library and the name joined with a dot, such as work.orders.

<a id="sas_lineage.translator.steps.Located"></a>

## Located

```python
class Located()
```

Where in the source a step or Stub sits.

<a id="sas_lineage.translator.steps.Located.file"></a>

#### file

```python
@property
def file() -> str
```

The source file the table's code comes from.

**Returns**:

  The file that holds the first statement.

<a id="sas_lineage.translator.steps.Located.first_line"></a>

#### first\_line

```python
@property
def first_line() -> int
```

The earliest line any statement starts on.

**Returns**:

  The smallest start line among the statements.

<a id="sas_lineage.translator.steps.Located.last_line"></a>

#### last\_line

```python
@property
def last_line() -> int
```

The last line any statement ends on.

**Returns**:

  The largest end line among the statements.

<a id="sas_lineage.translator.steps.Located.place"></a>

#### place

```python
@property
def place() -> str
```

Human-readable source location for messages.

**Returns**:

  The file and one line number, or the file and a line range when the
  statements span several lines.

<a id="sas_lineage.translator.steps.History"></a>

## History

```python
@dataclass(frozen=True)
class History()
```

A table of versions: a changed row closes one and adds another.

A changed row closes its current version and adds a new one. `key` finds a
row's versions. `flag` is the column that says which is current, as
`current`. `changed` is a condition over `final` (the incoming row) and
`held` (the current version). `closed` sets columns of a version it closes.
`new` sets the columns of a version it adds that the source does not give.
New versions take `surrogate` from the highest one held plus one, in
`order`, as `(column, descending)`.

<a id="sas_lineage.translator.steps.Step"></a>

## Step

```python
@dataclass(eq=False)
class Step(Located)
```

One table made from others by one `SELECT`.

`appends` is true when the step only adds its rows to what the table
already holds: `tree` is then just the rows it adds. `key` names the
columns a step matches rows on (an update or merge by key). Two
programs writing one table are added together only when every one
appends and none has a key. `existing` says how the rows meet the ones
the table already holds: `append` adds them, `merge` replaces the rows
with the same key and adds the others, `history` closes the versions
that changed and adds new ones (`history` says how).

<a id="sas_lineage.translator.steps.Unknown"></a>

## Unknown

```python
@dataclass(frozen=True)
class Unknown()
```

A table whose name holds a macro variable, with `text` and `macro`.

`text` is the name as written. `macro` is the first variable in it.

<a id="sas_lineage.translator.steps.Stub"></a>

## Stub

```python
@dataclass(eq=False)
class Stub(Located)
```

A table SAS writes that could not be translated, from tokens alone.

It has no tree, and it fails when built. `siblings` are the other tables
the same statements write.

<a id="sas_lineage.translator.steps.Untranslated"></a>

## Untranslated

```python
@dataclass(frozen=True)
class Untranslated()
```

Statements no reader turned into a step.

<a id="sas_lineage.translator.steps.Result"></a>

## Result

```python
@dataclass
class Result()
```

What a reader hands back for one block.

<a id="sas_lineage.translator.steps.Program"></a>

## Program

```python
@dataclass
class Program()
```

One SAS file: each statement is a step, a Stub or untranslated.

`failure` says why the whole file could not be read; its Stubs then come
from a plain scan of the text. `unclosed` says where the text ends inside a
comment or quote that never closes, so everything after it was not read.

<a id="sas_lineage.translator.steps.Program.ran"></a>

#### ran

`macros.Expansion.ran` of the file.

<a id="sas_lineage.translator.steps.Program.copied"></a>

#### copied

`context.Context.copied` of the file.

<a id="sas_lineage.translator.steps.Program.hashed"></a>

#### hashed

`run_time_names.may_be_hashed` of the file.

<a id="sas_lineage.translator.sas_functions"></a>

# sas\_functions

SAS functions as SQL that runs the same on DuckDB and BigQuery.

`FUNCTIONS` at the bottom is the map: one line per SAS function, with how it
is written and what it gives for a missing argument. To add a function, write
its builder (or a one-line lambda) and add a line. A call that has no certain
SQL form raises Refused, naming it, and becomes a Stub.

What a SAS function gives is settled by SAS's own documentation, the page
"SAS Functions and CALL Routines: Reference" for each name, and the choice
that follows is written next to the builder. Text is missing as NULL here, so
a blank result is turned into NULL. Where DuckDB and BigQuery spell a thing
differently the builder makes a macro call, which the printer writes as a
call of a macro in the project; those macros are in
`templates/static/macros/sas_functions.sql`.

<a id="sas_lineage.translator.sas_functions.program_options"></a>

#### program\_options

```python
@contextmanager
def program_options(statements: list[Statement]) -> Iterator[None]
```

Tracks whether a program's options set yearcutoff=.

Holds while the program is read. Only the program's own options statement
is seen; an autoexec or the command line, which may set it too, is not.
Also applies the program's formats.

**Arguments**:

- `statements` - the statements of the program, scanned for a yearcutoff=
  option.


**Yields**:

  Nothing; the program's formats and the yearcutoff flag apply while it
  is open.

<a id="sas_lineage.translator.sas_functions.full_year"></a>

#### full\_year

```python
def full_year(year: int) -> int
```

The year a typed two-digit year means, or Refused.

The one place where a typed two-digit year (mdy, a date or datetime
literal, an informat) is read. SAS reads it in the 100-year window that
starts at YEARCUTOFF=, and the window depends on the release (see
DEFAULT_CUTOFFS). Where every default window gives the same year that year
is written, which assumes SAS's default is in force: 40 to 99 are 19yy and
00 to 19 are 20yy. The years in between differ by release, so they are not
guessed. A program that sets yearcutoff= itself gets no year at all.

**Arguments**:

- `year` - the year as typed; a value of 100 or more is already a full year
  and is returned as is.


**Returns**:

  The full four-digit year.


**Raises**:

- `Refused` - when the program sets yearcutoff=, or when the default windows
  disagree on the year.

<a id="sas_lineage.translator.sas_functions.Know"></a>

## Know

```python
class Know(Protocol)
```

What a builder may ask of the query it works in.

<a id="sas_lineage.translator.sas_functions.Know.is_number"></a>

#### is\_number

```python
def is_number(node: exp.Expression) -> bool
```

Tells whether an expression is known to be a number.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True when the expression is known to be a number.

<a id="sas_lineage.translator.sas_functions.Know.is_text"></a>

#### is\_text

```python
def is_text(node: exp.Expression) -> bool
```

Tells whether an expression is known to be text.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True when the expression is known to be text.

<a id="sas_lineage.translator.sas_functions.Know.is_date"></a>

#### is\_date

```python
def is_date(node: exp.Expression) -> bool
```

Tells whether an expression is known to be a date.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True when the expression is known to be a date.

<a id="sas_lineage.translator.sas_functions.Know.not_null"></a>

#### not\_null

```python
def not_null(node: exp.Expression) -> bool
```

Tells whether an expression is known never to be null.

**Arguments**:

- `node` - The expression to check.


**Returns**:

  True when the expression is known never to be null.

<a id="sas_lineage.translator.sas_functions.Know.note"></a>

#### note

```python
def note(text: str) -> None
```

Records a note about the translation.

**Arguments**:

- `text` - The note text.

<a id="sas_lineage.translator.sas_functions.Function"></a>

## Function

```python
@dataclass(frozen=True)
class Function()
```

`build` writes the call; `kind` is what it gives.

`missing` is what it gives where the argument `sample` names (`s` text, `t`
text, `n` number, `m` number, `d` date) is missing. It gives None for a
missing value, or NO_ARGUMENT.

<a id="sas_lineage.translator.sas_functions.translate"></a>

#### translate

```python
def translate(name: str, args: list[exp.Expression],
              know: Know) -> exp.Expression
```

SQL for the SAS call name(args), or Refused.

**Arguments**:

- `name` - the SAS function name, with or without a sas_ prefix.
- `args` - the SQL expressions passed to the function, in order.
- `know` - what is known of the columns the call reads.


**Returns**:

  The SQL expression that the SAS call translates to.


**Raises**:

- `Refused` - when the function has no certain SQL form yet, or is called
  with an argument count it does not take.

<a id="sas_lineage.translator.sas_functions.known"></a>

#### known

```python
def known(name: str) -> bool
```

Whether a SAS function has a known SQL form.

**Arguments**:

- `name` - the SAS function name, with or without a sas_ prefix.


**Returns**:

  True when the function has a known SQL form, otherwise False.

<a id="sas_lineage.translator.sas_functions.cut_length"></a>

#### cut\_length

```python
def cut_length(args: list, know: Know) -> exp.Expression
```

Cuts text to length=n, leaving numbers and unknown types.

A number is stored whole whatever its length above two bytes, so it is
left; a value whose type the code does not prove is left and flagged.

**Arguments**:

- `args` - The value and the length n, in that order.
- `know` - Facts the translator holds about the columns, such as type and
  nulls.


**Returns**:

  The value cut to n characters if it is text, otherwise the value
  unchanged.

<a id="sas_lineage.translator.sas_functions.days_between"></a>

#### days\_between

```python
def days_between(earlier: exp.Expression,
                 later: exp.Expression) -> exp.Expression
```

Gives the whole days from one date to a later one.

`later - earlier` for two dates, in whole days on both databases.

**Arguments**:

- `earlier` - The earlier date expression.
- `later` - The later date expression.


**Returns**:

  A datediff expression for the days between, typed as a number.

<a id="sas_lineage.translator.safe"></a>

# safe

Reading programs so that no single one can stop the run.

Each program is read in a separate process that is killed when it passes
its time limit, which also stops a regex that never returns. That works on
every platform, unlike an alarm signal. A program that fails, hangs or
kills its process becomes a Stub for each table a plain scan of its text
finds being written.

<a id="sas_lineage.translator.safe.Failed"></a>

## Failed

```python
class Failed(Exception)
```

The reader did not give a program back; the message says why.

<a id="sas_lineage.translator.safe.Reading"></a>

## Reading

```python
class Reading()
```

One worker process that reads programs one after another.

It is replaced whenever it has to be killed.

<a id="sas_lineage.translator.safe.Reading.__init__"></a>

#### \_\_init\_\_

```python
def __init__(reader: Reader, seconds: float) -> None
```

Sets the reader and time limit for each read.

**Arguments**:

- `reader` - Function that reads one program's text.
- `seconds` - Time limit for each read, in seconds.

<a id="sas_lineage.translator.safe.Reading.__enter__"></a>

#### \_\_enter\_\_

```python
def __enter__() -> Reading
```

Returns the Reading for use in a with block.

**Returns**:

  This object, so the block can call read.

<a id="sas_lineage.translator.safe.Reading.__exit__"></a>

#### \_\_exit\_\_

```python
def __exit__(kind: type[BaseException] | None, error: BaseException | None,
             trace: TracebackType | None) -> None
```

Stops the reading process when the block ends.

**Arguments**:

- `kind` - Type of exception leaving the block, if any.
- `error` - Exception leaving the block, if any.
- `trace` - Traceback of that exception, if any.

<a id="sas_lineage.translator.safe.Reading.read"></a>

#### read

```python
def read(file: str, source: str) -> Program
```

Reads one program in the child, within its time limit.

Starts the reading process on first use. A process that stops or passes
the time limit is stopped and reported as Failed.

**Arguments**:

- `file` - Name of the program file.
- `source` - Full text of the program.


**Returns**:

  The program read from source.


**Raises**:

- `Failed` - The read passed the time limit, the process stopped, or the
  reader failed.

<a id="sas_lineage.translator.safe.read_programs"></a>

#### read\_programs

```python
def read_programs(sources: dict[str, str],
                  seconds: float = DEFAULT_TIME_LIMIT,
                  reader: Reader = read_program) -> list[Program]
```

Reads each program, turning failures into Stubs.

A read that fails or passes the time limit gives a Stub instead. It never
raises.

**Arguments**:

- `sources` - Map of file name to program text.
- `seconds` - Time limit for each read, in seconds.
- `reader` - Function that reads one program's text.


**Returns**:

  A Program for each source, in the same order.

<a id="sas_lineage.translator.safe.failed_program"></a>

#### failed\_program

```python
def failed_program(file: str, source: str, reason: str) -> Program
```

Builds a Stub program for a file that could not be read.

A Stub is made for each table a plain scan finds written. The other
statements are listed with the reason.

**Arguments**:

- `file` - Name of the program file.
- `source` - Full text of the program.
- `reason` - Why the program could not be read.


**Returns**:

  A Program holding Stubs and the statements, each with the reason.

<a id="sas_lineage.schema_mapper.loader"></a>

# loader

Load provenance.json into a SQLite/Turso database.

Rebuilds the database from turso.sql on every load.

<a id="sas_lineage.schema_mapper.loader.ProvenanceLoader"></a>

## ProvenanceLoader

```python
class ProvenanceLoader()
```

Load provenance.json entities into a SQLite/Turso database.

The database is a derived cache: it is rebuilt from the DDL into a temp
file and swapped over ``db_path`` on ``close()``, so there are no
migrations, orphan rows or stale CHECK lists.

<a id="sas_lineage.schema_mapper.loader.ProvenanceLoader.__init__"></a>

#### \_\_init\_\_

```python
def __init__(db_path: Path, ddl_path: Path = _DEFAULT_DDL) -> None
```

Store the database and schema paths for later use.

**Arguments**:

- `db_path` - Path of the SQLite database file to write.
- `ddl_path` - Path of the SQL schema file that defines the tables.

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

**Arguments**:

- `provenance` - Path to a provenance.json file, or a parsed dict of the
  same content.


**Raises**:

- `AssertionError` - If connect() has not been called first.
- `Exception` - Any error raised while inserting; the temporary database
  is discarded and the error is re-raised.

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
@click.option(
    "--servers",
    default=None,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Optional CSV of where each library lives "
    "(libref,server,type,project,dataset,database,schema).",
)
def main(provenance: Path, db: Path, contracts_dir: Path, gaps: Path,
         diff: Path, owners: Path | None, params: Path | None,
         servers: Path | None) -> None
```

Load provenance into a database and generate ODCS data contracts.



**Arguments**:

- `provenance` - Path to the provenance.json written by sas-parse.
- `db` - SQLite database path for lineage queries.
- `contracts_dir` - Directory for the generated ODCS YAML contracts.
- `gaps` - Path for the gaps report.
- `diff` - Path for the intended-versus-executed lineage diff report.
- `owners` - Optional owner and domain CSV, applied to matching jobs.
- `params` - Optional quality rules CSV, replacing the provenance's quality
  rules.
- `servers` - Optional CSV of where each library lives.

<a id="sas_lineage.schema_mapper.diff"></a>

# diff

Intended-vs-executed diff: compare static-parse lineage against the log.

Edges parsed from code or DI metadata are the *intended* lineage; edges
the MPRINT log confirmed (or revealed) are the *executed* lineage. The
gap between them is where an estate lies to you.

Output: lineage_diff.json

<a id="sas_lineage.schema_mapper.diff.generate_diff_report"></a>

#### generate\_diff\_report

```python
def generate_diff_report(provenance: dict, output_path: Path) -> dict
```

Writes a diff of intended versus executed lineage edges.

Only permanent lineage chains are compared. An edge counts as executed when
its evidence or confirmations show execution, and as unattributed when it
has no evidence. Executed edges whose hop comes from hand-written code seen
only in the run log are reported as executed but not intended.

**Arguments**:

- `provenance` - The provenance dict holding the lineage chains and their
  flags.
- `output_path` - The file the diff is written to as JSON.


**Returns**:

  The diff dict, with summary counts and the intended-not-executed and
  executed-not-intended edge lists.

<a id="sas_lineage.schema_mapper.gaps"></a>

# gaps

Gaps report missing owners, domains, quality rules and flagged columns.

It also reports skipped rows of the manual CSVs.

Output: mapping_gaps.json

<a id="sas_lineage.schema_mapper.gaps.generate_gaps_report"></a>

#### generate\_gaps\_report

```python
def generate_gaps_report(provenance: dict, output_path: Path,
                         unplaced_rules: list[dict],
                         skipped_owners: list[dict],
                         skipped_rules: list[dict]) -> dict
```

Write the gaps report to a JSON file.

Quality rules that no contract carries are listed as unmapped, since only
the writer of the contracts can tell which those are. The skipped rows are
those of the manual CSVs that gave nothing.

**Arguments**:

- `provenance` - Provenance data with the tables, jobs and flags to report
  on.
- `output_path` - File the JSON report is written to.
- `unplaced_rules` - Quality rules that no contract carries.
- `skipped_owners` - Rows of the manual owners CSV that gave nothing.
- `skipped_rules` - Rows of the manual quality rules CSV that gave nothing.


**Returns**:

  The gaps report that was written, as a dict.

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

What writes one table: its jobs and its edge ids.

Jobs: (id -> flow id). Edge ids: (id -> writing job id). Routes job, step,
flow and edge Flags.

<a id="sas_lineage.schema_mapper.odcs.table_scopes"></a>

#### table\_scopes

```python
def table_scopes(data: dict) -> dict[str, TableScope]
```

Maps each written table to the jobs that write it.

The first job in a scope owns the table, so the order is the order of
trust: column lineage, then table lineage, then the jobs' outputs.

**Arguments**:

- `data` - The provenance document, as a dict, to scan for writes.


**Returns**:

  The scope of each written table, keyed by table id.

<a id="sas_lineage.schema_mapper.odcs.route_flag"></a>

#### route\_flag

```python
def route_flag(flag: dict, table_id: str, column_ids: set[str],
               scope: TableScope) -> dict | None
```

Places a flag on one table's contract, or drops it.

Job-keyed flags carry a `jobRef`.

**Arguments**:

- `flag` - A flag record whose ref_id says what it is about.
- `table_id` - Id of the table whose contract is being built.
- `column_ids` - Ids of the columns of that table.
- `scope` - The jobs and edges that write that table.


**Returns**:

  The flag, with a jobRef when it is keyed by a job, or None when it
  belongs to another table.

<a id="sas_lineage.schema_mapper.odcs.Written"></a>

## Written

```python
class Written(NamedTuple)
```

The contracts written, and what of the input none of them carries.

<a id="sas_lineage.schema_mapper.odcs.write_contracts"></a>

#### write\_contracts

```python
def write_contracts(data: dict,
                    output_dir: Path,
                    servers: Servers | None = None) -> Written
```

Writes an ODCS contract YAML for each table.

Uses ODCS v3.2.0. A rule with a column goes on that column, whichever job
it names; one without goes on every table its job writes.

**Arguments**:

- `data` - The provenance document, as a dict.
- `output_dir` - Directory the contract files are written into.
- `servers` - Server definitions by libref, or None to omit servers.


**Returns**:

  The paths written, plus the flags, rules and librefs that were not
  placed.

<a id="sas_lineage.schema_mapper.enrich"></a>

# enrich

Manual Tool 2 inputs: owner/domain and the quality-rule parameters table.

Both are CSV, keyed by job name (the clean, readable form the plan calls for).
Neither overwrites parser output. They add the human-supplied facts the parser
cannot know. Both loaders return what the file gives, then the rows that give
nothing and why, for the gaps report.

  owners.csv   : job,owner,domain
  params.csv   : job,rule_name,rule_definition,column_id   (column_id optional)

<a id="sas_lineage.schema_mapper.enrich.load_owners"></a>

#### load\_owners

```python
def load_owners(
        path: Path, jobs: list[dict]
) -> tuple[dict[str, dict[str, str | None]], list[dict]]
```

Maps known jobs to owner and domain from a CSV.

Rows naming a job that is not in jobs are returned as skipped rows with the
reason, so the caller can report them instead of losing them.

**Arguments**:

- `path` - CSV file with job, owner and domain columns.
- `jobs` - Job dicts, each with a name key.


**Returns**:

  Owners keyed by job name, and the CSV rows naming unknown or missing
  jobs.

<a id="sas_lineage.schema_mapper.enrich.load_quality_rules"></a>

#### load\_quality\_rules

```python
def load_quality_rules(path: Path,
                       jobs: list[dict]) -> tuple[list[dict], list[dict]]
```

Builds quality rule dicts keyed to jobs from a CSV.

Each rule gets its ID from its job, rule name and column. Rows with no rule
name, or naming an unknown or missing job, are skipped and returned with
the reason.

**Arguments**:

- `path` - CSV file with job, rule name, rule definition and column ID
  columns.
- `jobs` - Job dicts, each with name and id keys.


**Returns**:

  Rule dicts, and the skipped rows with the reason each was skipped.

<a id="sas_lineage.schema_mapper.lineage"></a>

# lineage

The logic behind a contract's table, said by name.

Its reader may not have `provenance.json`, so no id stands for a table or a
column.

The trails are `sas_lineage.trace`'s, over the whole document: the hops
through temporary tables are part of the logic.

<a id="sas_lineage.schema_mapper.lineage.ContractLineage"></a>

## ContractLineage

```python
class ContractLineage()
```

One document, indexed once; asked per column and per table.

<a id="sas_lineage.schema_mapper.lineage.ContractLineage.__init__"></a>

#### \_\_init\_\_

```python
def __init__(document: dict) -> None
```

Loads a lineage contract document into a tracer.

A contract is written from less than a trail needs, and the marks a
sparse document leaves out say nothing, so defaults are filled in.

**Arguments**:

- `document` - Lineage contract as a dict; a missing section counts as
  empty.

<a id="sas_lineage.schema_mapper.lineage.ContractLineage.column"></a>

#### column

```python
def column(column_id: str) -> tuple[list, list, list]
```

Traces where a column comes from and what is missing.

**Arguments**:

- `column_id` - Identifier of the column to trace.


**Returns**:

  Source columns outside working tables, sorted; hops nearest first;
  and the missing links on the trail.

<a id="sas_lineage.schema_mapper.lineage.ContractLineage.table"></a>

#### table

```python
def table(table_id: str, column_ids: list) -> tuple[list, list]
```

Lists the Statements and table-level Gaps for a table.

A Statement that feeds no hop is still included when it writes the
table, since it chooses or removes rows.

**Arguments**:

- `table_id` - Identifier of the table.
- `column_ids` - Identifiers of the columns whose trails are gathered.


**Returns**:

  A pair of the Statements behind the table and the Gaps that have no
  column.

<a id="sas_lineage.schema_mapper.servers"></a>

# servers

Where each library lives: the `--servers` CSV file.

A row maps a libref to one ODCS `servers` entry, and the row with libref `*`
to the entry of every other library. No SAS source states any of this.

<a id="sas_lineage.schema_mapper.servers.ServersError"></a>

## ServersError

```python
class ServersError(ValueError)
```

Why the servers file cannot be used, in words for its writer.

<a id="sas_lineage.schema_mapper.servers.Server"></a>

## Server

```python
@dataclass(frozen=True)
class Server()
```

Where one library lives.

<a id="sas_lineage.schema_mapper.servers.Servers"></a>

## Servers

```python
@dataclass(frozen=True)
class Servers()
```

The rows of a servers file, by upper-cased libref.

<a id="sas_lineage.schema_mapper.servers.Servers.of"></a>

#### of

```python
def of(libref: str) -> Server | None
```

Returns the server for a libref, or None if it has none.

A library's own row takes precedence over the default row.

**Arguments**:

- `libref` - The libref to find the server for; matched
  case-insensitively.


**Returns**:

  The server for the library from its own row or the default row, or
  None when neither exists.

<a id="sas_lineage.schema_mapper.servers.load_servers"></a>

#### load\_servers

```python
def load_servers(path: Path, librefs: set[str]) -> Servers
```

Reads and checks the whole server file before use.

Every row is checked before anything is written from the file, so a partly
valid file yields no result.

**Arguments**:

- `path` - The server CSV file to read.
- `librefs` - The librefs the run uses; the file may name only these and the
  default row.


**Returns**:

  The checked server rows, keyed by upper-case libref.


**Raises**:

- `ServersError` - A row has no libref or repeats one, the file has no rows,
  or a libref is not in the run.
