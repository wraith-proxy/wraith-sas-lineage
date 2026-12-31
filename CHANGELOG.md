# Changelog

All notable changes to `wraith-sas-lineage` are documented here.

## v1.6.0 (2026-12-31)

### Bug Fixes

- a refused call or unread include keeps its PROC DATASETS APPEND and unsettled writes (#497) [skip ci]
- column losses after append, SCD2 loads and clashing macro definitions leave hops or a Gap (#494) [skip ci]
- a Statement from a log names only kept tables and leaves a Gap for the rest (#495) [skip ci]
- a relative --code-dir keeps an include while a loop-count answer is applied (#496) [skip ci]
- find the workbook's Gap id column by its heading (#481) [skip ci]
- an include under a %if or %do that is not worked out leaves a Gap (#470) [skip ci]
- a hop the columns export takes away is flagged, whichever step form reads the name (#475) [skip ci]
- an include that may not be read leaves a Gap for the tables after it (#470) [skip ci]
- wrap a long docstring line (#469) [skip ci]
- a write with nothing known of its name has no pattern row (#469) [skip ci]
- an include with an unknown folder is read by its file name, with a Flag (#470) [skip ci]
- a write under a name that never settles has a table row and a Gap (#469) [skip ci]

### Features

- release 1.6.0 (#466)' (#498) from feature/TJP-29121 into main
- release 1.6.0 (#466)
- docstrings and type hints across src, checked by ruff and a test (#483) [skip ci]
- the Modules table lists every parser module (#493) [skip ci]
- the small clusters are functions over the Assembly (#492) [skip ci]
- JobReader reads one job pair into one JobRun (#491) [skip ci]
- a JobRun carries everything a job yields (#490) [skip ci]
- MetadataJobs adds the jobs of the metadata run (#489) [skip ci]
- StubReader reads one job's Stubs (#488) [skip ci]
- readers of the built Provenance take the Assembly and the run's code, not the builder (#487) [skip ci]
- the Assembly owns the Provenance under construction (#486) [skip ci]
- move the shared procedure step into its own module, no import cycle between the readers (#485) [skip ci]
- the lineage path holds each DATA step value once and gives its Statement chain (#482) [skip ci]
- ADR 0011, why the assigning program is not run yet (#479) [skip ci]
- a hop of a DATA step shows its Statement chain (#481) [skip ci]
- each DATA step assignment knows its SAS statement (#480) [skip ci]
- the bus estate run with and without a columns export (#477) [skip ci]
- docs, README and viewer script for the columns export (#476) [skip ci]
- a Flag names both where the code, a Gap answer and the columns export disagree (#475) [skip ci]
- the columns export fills later reads of an unknown write and feeds proc append (#474) [skip ci]
- --columns reads TSV and XLSX and refuses a half or mistyped export (#473) [skip ci]
- sas-parse reads a columns export for tables no job writes (#472) [skip ci]
- one module knows every column of each table read (#471) [skip ci]

## v1.5.0 (2026-12-29)

### Bug Fixes

- regenerate docs/api.md from the docstrings for the #311 release (#341)' (#484) from feature/TJP-24121 into main
- regenerate docs/api.md from the docstrings for the #311 release (#341)
- a MERGE or SET under an unknown %if keeps the names known on its inputs (#468) [skip ci]
- a copy under a name prefix array keeps every column its input is known to have (#467) [skip ci]
- a column set under an IF that tests a column made from an unknown macro value has a Gap (#462) [skip ci]
- a download under %if not exist with a log-only %else gets its hop (#460) [skip ci]
- a download that runs only where its table is not there is read, with a Gap (#460) [skip ci]
- PROC TABULATE reads TABLES as TABLE, as SAS does (#465) [skip ci]
- a number worked out from an unknown macro value leaves a Gap (#464) [skip ci]
- a condition on a macro list filled by SELECT INTO leaves a Gap (#456) [skip ci]
- a WORK rewrite without a column keeps the earlier hop (#455) [skip ci]
- PERCENT of PROC FREQ OUT= reads only the weight (#463) [skip ci]
- a LEAVE step with an unknown macro value in a comparison keeps its hops (#454) [skip ci]
- ODS OUTPUT ParameterEstimates of PROC LOGISTIC and REG is traced from MODEL (#452) [skip ci]
- an array over name prefix lists is read where each element is set from itself (#453) [skip ci]
- a DATA step of several unlisted inputs carries the names known in each (#451) [skip ci]
- codespell ignores the split word in a char(?:acter)? pattern [skip ci]
- one test for whether a step may have made a name (#450) [skip ci]
- a name read through a copy of an unlisted input is known in the input, so every other copy of it takes the column (#450) [skip ci]
- the fill of #430 leaves single quotes alone past an apostrophe, and a name a branch makes local at run time (#430) [skip ci]
- a known macro value is filled into a step inside a %if that is not worked out (#430) [skip ci]
- a column a step surely leaves out, an IN= name too, is drawn by no later step (#438) [skip ci]
- a %goto that runs passes over its code, and a label named as a macro is a label (#439) [skip ci]
- a libref assigned to the WORK directory is read as WORK (#444) [skip ci]
- %sysfunc(inputn()) with a numeric informat is worked out (#447) [skip ci]
- call missing(of _all_) no longer drops the data step (#448) [skip ci]
- a column assigned from itself no longer grows without limit (#442) [skip ci]
- each scan of a delayed macro reference takes its own period (#446) [skip ci]
- a comment in a %let value is not read as words of the list (#441) [skip ci]
- a marker column is named in no Gap, and a Gap for a name an unlisted input may hold is expected (#440) [skip ci]
- MERGE and SET of unlisted tables with RENAME= or KEEP= draw every table that may hold the name (#436) [skip ci]
- IN under MINOPERATOR is worked out, and a step after a macro label is read (#431, #437) (#431) [skip ci]
- a word operator after an array element in square brackets or braces is read (#426) (#426) [skip ci]
- blanks round the arguments of %sysfunc(compress()) are read as not part of them, with a Gap (#435) [skip ci]
- SET and MERGE over a numbered range of tables read every table of the range (#428) [skip ci]
- a name no listed input holds is placed in the one input that is not listed (#423) [skip ci]
- DROP and KEEP inside a block hold for the whole step (#427) [skip ci]
- blocks that each set and write a column take nothing from their conditions (#433) [skip ci]
- a model procedure that writes a table still reads its MODEL, FREQ and WEIGHT names (#434) [skip ci]
- a step that keeps a value for the next row carries the columns an earlier step named (#422) [skip ci]
- a merge of unlisted inputs takes a column from the input another step reads it from (#420) [skip ci]
- a whole copy carries the columns another step reads by name from the same input (#419) [skip ci]
- a sort in place under an unknown condition does not cut the columns of its table (#418) [skip ci]
- a loop with a carried sum leaves the other columns (#417) [skip ci]
- compress in %sysfunc reads its characters and modifiers (#416) [skip ci]
- a condition around the only OUTPUT of a step chooses rows and is no source (#415) [skip ci]
- a %symdel of a name held in a macro variable forgets only that name (#425) [skip ci]
- a column only a later step names is carried through a followed DATA step (#421) [skip ci]
- unknown macro text that may be a whole condition, or stands behind a column, is told (#414) [skip ci]
- an %else after a condition that is never set draws no hop, held by tests (#413) [skip ci]
- a macro not supplied that CALL EXECUTE runs beside a %let is told (#409) [skip ci]
- a DATA step straight after %then or %else under an unknown condition leaves a Gap (#410) [skip ci]
- a step with a very long array is read quickly (#383) [skip ci]
- %symdel of a made name puts only that name in doubt (#401) [skip ci]
- a step on the line of a macro call that is not supplied is read (#393) [skip ci]
- a step in a macro called under an undecided %if is listed with a Gap (#392) [skip ci]
- each INPUT reads from the INFILE that ran before it, in a step with two files (#397) [skip ci]
- a TABLES statement in PROC TABULATE leaves a Gap for the statistic columns of OUT= (#405) [skip ci]
- a name only RETAIN writes is named in a Gap and no hop is guessed for it (#396) [skip ci]
- names a model procedure reads are columns of its input (#403) [skip ci]
- ODS OUTPUT of a name that PROC FREQ, MEANS or SUMMARY has not makes no table (#363) [skip ci]
- a %scan or %substr position written as a whole-number sum is worked out for lineage (#390) [skip ci]
- every module can be imported first, a test holds it (#400) [skip ci]
- table options held in a macro variable are read under a DI step header too (#412) [skip ci]
- a quoted equals sign in a macro argument loses no step (#411) [skip ci]
- a name range (x--y) in KEEP or DROP follows the order the names are met in (#376) [skip ci]
- a name prefix in DROP= or KEEP= on the OUT= table of a procedure is read (#400) [skip ci]
- a test holds both writes of a column family where the later one may not run (#406) [skip ci]
- a member of a column family is read from the family's write in force, also after the step follower (#406) [skip ci]
- nothing after a certain ENDSAS is traced, and what one may have stopped has a Gap (#408) [skip ci]
- data set options on the tables of a PROC SQL statement are read, and lose no hop (#402) [skip ci]
- a column assigned in an earlier step keeps every input that holds it, and several OUTPUTs are joined by name (#399) [skip ci]
- a DATA step the translator refuses is answered by the step follower, also when its input is not listed (#406) [skip ci]
- a comment before %ELSE loses nothing, and a chain of %ELSE %IF is followed inside a step too (#388) [skip ci]
- a %LET in the text of CALL EXECUTE changes the macro variable (#398) [skip ci]
- PROC FREQ with several table requests lists the last one in OUT=, and the last table made is known only where the code shows it (#372) [skip ci]
- a blank round the list or a line end in it does not stop %SCAN and COUNTW (#387) [skip ci]
- a total over tied BY rows is accepted where only the last row of the group is written (#381) [skip ci]
- a global statement inside a step is no part of it (#367) [skip ci]
- a procedure's output named _NULL_ is no table (#364) [skip ci]
- the test of a sort's hops expects its Statement (#311) [skip ci]
- a %LET whose name is built from macro variables sets that name, or leaves no value (#385) [skip ci]
- data set options that change no column do not stop a step (#375) [skip ci]
- the Gap of a LENGTH name made by a macro function names the function again; two tests follow #332 (#311) [skip ci]
- a column of an earlier version of a table made anew stays listed (#378) [skip ci]
- CHANGE of a member that was certainly never made gives no table (#365) [skip ci]
- the viewer keeps the keyboard focus on what Enter opens (#382) [skip ci]
- MODIFY adds no column; one it may hold is in the Gap (#366) [skip ci]
- the signs ! and broken bar are read as OR, and doubled as concatenation (#370) [skip ci]
- the DI snapshot holds the WORK trails kept since #332 (#311) [skip ci]
- _NAME_ of PROC TRANSPOSE has no source (#359) [skip ci]
- a BY variable of PROC RANK is not a source of the rank (#360) [skip ci]
- an alias that repeats a column of * does not replace it (#358) [skip ci]
- expect the look-up Gap only where the hop is drawn (#331) [skip ci]
- a looked-up name the main table may not hold has a Gap (#331) [skip ci]
- a name only the unlisted input can hold has no Gap (#331) [skip ci]
- an else delete keeps no old value in a traced step (#356) [skip ci]
- a list by type on the data PROC APPEND reads leaves a Gap (#328) [skip ci]
- a double-quoted constant with length= is not a column (#357) [skip ci]
- PROC REG OUTEST= puts no hop into its names, counts and dependent (#354) [skip ci]
- a column a later step makes is not put on earlier tables (#355) [skip ci]
- read an included file where it stands in a hand-written program, and show its own code (#268) [skip ci]
- read the steps of an included file in a hand-written program, and close what the last review found (#268) [skip ci]
- follow a hash look-up whose tables are not listed, however its load block is written (#268) [skip ci]
- take no value from a table that only if 0 then set names, and place a name no other input can hold (#268) [skip ci]
- leave a name an unlisted input may hold unplaced, with its Gap (#268) [skip ci]
- make the pages say what the code does (#268) [skip ci]
- give a Gap to what may be the key of a set read by index (#268) [skip ci]
- say that an if 0 then set in a hash load block is not read (#268) [skip ci]
- a column every other input lacks comes from the one that is not listed (#268) [skip ci]
- follow a DATA step with indsname=, whose variable has no source (#268) [skip ci]
- follow a DATA step that writes several tables, one table at a time (#268) [skip ci]
- list no column for of, a prefix list or a value the step holds (#268) [skip ci]
- a value that nothing sets, or a list in IN, costs no column where it picks rows (#268) [skip ci]
- read the data set options after a table in PROC SQL for lineage (#268) [skip ci]
- a written name that cannot be the table a list was read from leaves the list known (#268) [skip ci]
- an unknown macro value that can only be one value costs only what it may change (#268) [skip ci]
- a %do loop that is not run gives a Gap to the tables it names, and a flag for the names it makes (#268) [skip ci]
- work out countw and the other text functions of %sysfunc, so a loop over a list is run (#268) [skip ci]
- no Gap for a copy whose tables are known, as from WORK or of views (#289) [skip ci]
- name a hash table made of constants, and give a Gap to what may read one named at run time (#289) [skip ci]
- a table a hash object writes before the step ever starts again holds no later value (#289) [skip ci]
- keep IN= flags local in generated DATA steps and the hops of an element set by an earlier statement of an earlier turn (#289) [skip ci]
- keep the sources past a continue, an element set by an earlier turn and a column renamed from end= in generated DATA steps (#283) [skip ci]
- give a Gap to a table read from a library that a copy without a list writes (#289) [skip ci]
- list a hash table written to work, read setcur, and give the hash objects a module of their own (#289) [skip ci]
- read lines and cards as variables where they are, and lines; as typed-in rows everywhere (#283) [skip ci]
- list no table for a prefix list in SET (#296) [skip ci]
- list the DATAn table of PROC RANK and TRANSPOSE with no out= (#296) [skip ci]
- a LABEL statement in PROC APPEND adds no column (#296) [skip ci]
- DUPOUT= of PROC SORT is listed whatever option picks the rows (#296) [skip ci]
- a global statement inside a PROC step changes no column of the lineage (#296) [skip ci]
- BY groups with no missing typed value have no pair counts from PROC CORR (#296) [skip ci]
- a histogram with no VAR statement gives the ODS tables of its curves (#296) [skip ci]
- follow do over for an array with a size too (#296) [skip ci]
- read the bare name of an array with no size as its element, in and out of do over (#296) [skip ci]
- say in the docs what a step with no row lists (#296) [skip ci]
- follow an array with no size and a do over, and list no column named after the array (#296) [skip ci]
- list the columns of a table that a STOP leaves with no row (#296) [skip ci]
- record the bus score with the new job, and cut a report name through the one cut (#290) [skip ci]
- a digit in a name is no first value of a retain (#290) [skip ci]
- keep the column of a table with unknown columns that a retain only orders (#290) [skip ci]
- leave a DATA step over a budget of statements and array elements, and walk a long chain without recursion (#290) [skip ci]
- a return chooses values, and what is made from a kept or either-table value depends on the rows (#290) [skip ci]
- keep both columns where a rename statement clashes, as SAS does (#290) [skip ci]
- use plain words for a long name in a test (#296) [skip ci]
- expect the AUTONAME names a run shows (#296) [skip ci]
- list the columns past a FORMAT in PROC APPEND, an empty statement in PROC SORT and a data set label (#296) [skip ci]
- list only the score columns and copies the program settles, and keep Statements as written (#296) [skip ci]
- keep a test line short (#296) [skip ci]
- give no BY column to a side of PROC COMPARE or PROC SCORE that lacks it (#296) [skip ci]
- read the skew, kurt and q2 spellings of a PROC UNIVARIATE output statistic (#296) [skip ci]
- list the percentile limits of PROC UNIVARIATE and keep the table for a point with no name (#296) [skip ci]
- name the score columns of PROC SCORE and the DATAn of a procedure with no out= (#296) [skip ci]
- take no column from a SET whose tables a macro chooses, and switch the CONTENTS rule off where it now lives (#283) [skip ci]
- list the columns of PROC TRANSPOSE only where every step before it is followed in full (#295) [skip ci]
- list the BY, COPY and _NAME_ columns of a PROC TRANSPOSE with no var statement (#295) [skip ci]
- stop no column of PROC MEANS for nway with no class or a format (#295) [skip ci]
- say in the Gap of PROC IMPORT that the columns are in the file (#295) [skip ci]
- list no COL1 where a renamed or kept _NAME_ names the columns of PROC TRANSPOSE (#295) [skip ci]
- list what options of the statistics procedures add, and give a Gap for the ones that are not followed (#294) [skip ci]
- list the table OUTSIM= of PROC SIMNORMAL names (#294) [skip ci]
- take the last BY statement, list _RIDGE_ and _PCOMIT_, and give _YPASS_ a Gap (#294) [skip ci]
- list no ODS table for a CORR, MEANS or SUMMARY step that prints nothing, and take no name out of the options of one (#293) [skip ci]
- list no ods output table that SAS does not make, and say why in a flag (#293) [skip ci]
- settle a typed shape only from rows no step changed, and name what MNULLRATIO=, OUTLEVEL and WARN=OUTPUT add (#293) [skip ci]
- read a CLASS statement of PROC UNIVARIATE with options (#293) [skip ci]
- take `end` for the end of a block only where it stands alone, so a variable called end is traced (#283) [skip ci]
- write the catalog option out in full in both places (#283) [skip ci]
- write the catalog option out in full (#283) [skip ci]
- close the review findings on silent forms: joined symput uses, copies read later, values read out of sight in queries (#283) [skip ci]
- show a column with no source in the table view, and its Gaps in the drawer (#283) [skip ci]
- show no other write behind a read of a column last written with a constant (#283) [skip ci]
- keep the blanks call symput leaves round a value, and name no table from one joined to text (#283) [skip ci]
- see the step behind a macro call that has no semicolon when its run-time calls are read (#283) [skip ci]
- let a copy of tables it does not list replace what was written, and mark a copy in a DI step (#283) [skip ci]
- give a value read at run time a Gap in a query too, and whatever a mapping says (#283) [skip ci]
- look for the options of a procedure outside brackets and quotes, and give OUT2= of PROC DATASETS a Gap (#292) [skip ci]
- list the Intercept column SSCP adds to outp= (#292) [skip ci]
- take no line of a log for a page head but SAS's own (#285) [skip ci]
- take a Statement from a log only where the log shows the step whole, and mark no step that did not run (#285) [skip ci]
- give a staged column a Gap when its source is not known, and read OUTPUT and BY only as statements (#285) [skip ci]
- take the Statements of a job with no .sas file from the source its log shows (#285) [skip ci]
- the rows OUTPUT adds in a MODIFY give its BY variable a hop from the transaction (#285) [skip ci]
- trace the bus estate columns that the inputs can trace (#285) [skip ci]
- count the procedures that make a DATAn table (#291) [skip ci]
- read a SET that names no table as the last table made (#291) [skip ci]
- read data; and _last_ as the table the code shows (#291) [skip ci]
- stop only the program the tool fails on, and read a cut-off rsubmit (#291) [skip ci]
- let the spell checker pass two SAS statistic names (#286) [skip ci]
- list the FREQ statistics as the SAS documentation has them and drop what NOCUM and NOPERCENT drop (#286) [skip ci]
- list only the report columns SAS writes and name what is not known in a Gap (#286) [skip ci]
- flag a one-level name that stays in WORK though the USER library is set (#288) [skip ci]
- treat SPDSWORK as temporary and name one-level tables by the USER library (#288) [skip ci]
- read on after a SET that names no table (#291) [skip ci]
- drop what a table held when SQL or SET makes it again (#281) [skip ci]
- keep what a table held when a step reads it and does not show it replaced (#281) [skip ci]
- expect the first load behind an UPDATE one write further back (#281) [skip ci]
- read all tables of one step as they were before it, and name the writes in force behind a kept table (#281) [skip ci]
- follow each hop to the write its step reads, so no hop between two writes is skipped (#281) [skip ci]
- settle only the run-time calls the reader models in full (#284) [skip ci]
- read PROC COPY as a copy of each table it selects (#282) [skip ci]
- list the columns of a hand-written PROC MEANS with no VAR (#282) [skip ci]
- take a dropped column out of the star of a created table or view (#282) [skip ci]
- import the name the shared-line reading uses (#282) [skip ci]
- read each step of a shared line as its own (#282) [skip ci]
- keep the flag on a created table whose options are read for its columns (#282) [skip ci]
- close a step that only chooses rows, and give a Gap where a variable is left out (#282) [skip ci]
- read table options by the grammar of the statement, and apply those of a created table (#282) [skip ci]
- list every column of a PROC MEANS table with no VAR (#282) [skip ci]
- treat a table with an unlisted write as of unknown shape for every reader (#282) [skip ci]
- say why a transposed table has a Gap (#282) [skip ci]
- keep a variable named in, and say when a table gets a Gap (#282) [skip ci]
- carry an unlisted table through copies, and read more options that name a table (#282) [skip ci]
- give every table a step writes a Gap unless all its columns are shown to be listed (#282) [skip ci]
- end a step with the rows typed into it (#282) [skip ci]
- a refused step that copies every known column hands them on (#272) [skip ci]
- give the columns a step keeps one owner, which reads every KEEP and DROP list, and tidy the step readers (#268) [skip ci]
- flag table and column names that cannot be followed, and give no hop through them or from strings (#261) [skip ci]
- older tests name the sources of a value kept from the row before, where they expected a Gap (#273) [skip ci]
- read loop values from an earlier turn, renames in a sort in place, tables only looked at, and tables made before the first step (#261) [skip ci]
- the gitignore test passes with the local skill links in place (#267) [skip ci]
- say which parts of the DI parser split statements with sas-lexer (#266) [skip ci]
- the Answering a Gap link in the README is a full link, so it works on PyPI (#265) [skip ci]
- the viewer draws a job that reads nothing, a row for a column with no source, and a line back on its own track (#271) [skip ci]
- the viewer draws each job as one box, with a row for each column it writes (#271) [skip ci]
- a refused step keeps the value of each output, and the columns a condition leaves alone (#273) [skip ci]
- a file step with keep or drop is traced, and a long refused step is read fast (#273) [skip ci]
- a step not translated keeps the sources of the columns it calculates (#273) [skip ci]
- the viewer lists steps on many paths as a list, and each hop id is hashed once (#277) [skip ci]
- a column with many paths from a source lists each hop once, not each path (#277) [skip ci]
- the expansion that makes the hops records which macro calls ran whole (#275) [skip ci]
- a macro run inside a hand-written step leaves no Gap (#275) [skip ci]
- macro code inside a statement ends the trace, and a word search takes a line break as a blank (#274) [skip ci]
- a word search in a %if is worked out, and an undecided %if costs only the columns it may change (#274) [skip ci]
- a test asks for the Gap of an unknown PROC MEANS output (#270) [skip ci]
- a quantile in PROC MEANS is traced to the variable it reads (#270) [skip ci]
- blanks beside the * do not split a PROC FREQ table request (#276) [skip ci]
- the facet test knows that no event holds a WORK table (#269) [skip ci]
- a file step keeps its columns and its Gaps, and no mapping or keep list hides a doubt (#269) [skip ci]
- the architecture notes say how a partly read step is traced (#269) [skip ci]
- a step whose tables are named by macro variables is traced (#269) [skip ci]
- a partly read step claims a table Gap and columns only where they are true (#269) [skip ci]
- a step that is not translated hides no column behind a macro variable (#269) [skip ci]
- a slash inside brackets does not end a SET statement (#279) [skip ci]
- the options of a set or merge statement are no input tables (#279) [skip ci]
- a step that reads a file lists no column SAS does not write (#272) [skip ci]
- a copy gets the columns of a table that a step not translated made (#272) [skip ci]

### Features

- an answer gives a macro value or the columns of an imported table, with its source (#458, #457) [skip ci]
- a %if that compares an empty macro value with = or ^= is worked out, unless unread code may have set it (#432) [skip ci]
- a SET of the tables one looped PROC IMPORT makes takes a column from every one, with a Gap (#443) [skip ci]
- an answer may give a loop's count, and an uncounted loop has a Gap (#445) [skip ci]
- KEEP= on a procedure's output says all the columns the table has (#394) [skip ci]
- a DATA step that assigns carries the columns its input is known to hold (#391) [skip ci]
- RENAME in a MODIFY of PROC DATASETS is followed (#373) [skip ci]
- rename= on a table made from * is followed (#374) [skip ci]
- PROC FREQ grouped table requests are read (#371) [skip ci]
- end= over several tables, a kept max or min and a filter on BY variables become models (#380) [skip ci]
- obs= and firstobs= pick rows and stop no lineage (#368) [skip ci]
- PROC RANK keeps the RANKS columns whatever score it makes (#369) [skip ci]
- PROC FREQ OUTPUT leaves out a statistic nothing asked for, with a test (#362) [skip ci]
- Emptier than santas sack on Boxing Day [skip ci]
- INFILE with a fileref no quoted path settles keeps the INPUT columns, with a Gap (#361) [skip ci]
- a refused macro call keeps no column hop, only its Gap (#330) [skip ci]
- a Column family is shown as one in the viewer, trace and contract (#338) [skip ci]
- later names join a Column family (#339) [skip ci]
- a Column family from PROC TRANSPOSE (#337) [skip ci]
- carry the lineage in the ODCS contract (#336) [skip ci]
- mark and show exported tables (#334) [skip ci]
- merge ticket branch (#335) [skip ci]
- keep row-only Statements and write the choosing mark (#335) [skip ci]
- merge ticket branch [skip ci]
- show WORK trails in the viewer, marked temporary (#333) [skip ci]
- merge ticket branch [skip ci]
- a step with a label no goto names keeps its Gap (#330) [skip ci]
- follow goto, _infile_, prefix lists and modify rename, or keep the Gap (#330) [skip ci]
- merge ticket branch [skip ci]
- GLMMOD keeps a Gap when a CLASS value is missing (#329) [skip ci]
- name procedure columns from typed rows; read TPSPLINE SCORE and KRIGE2D OUTNBHD (#329) [skip ci]
- code skipped by %return or %goto sets no value (#323) [skip ci]
- keep WORK trails and show them in sas-trace (#332) [skip ci]
- a step over the reader's budget keeps every merge key hop (#322) [skip ci]
- a Flag where code and log disagree (#321) [skip ci]
- run-time code gives no wrong table and no silent table (#318) [skip ci]
- a table name that does not settle is never silent (#319) [skip ci]
- read PROC LOGISTIC output, ROC, score and estimate tables (#325) [skip ci]
- write out an a--c list where SQL gave the column order (#327) [skip ci]
- pin MEANS and SUMMARY output names made by a list loop (#324) [skip ci]
- read PROC UPLOAD as PROC DOWNLOAD is read (#351) [skip ci]
- a comment in a macro call or parameter list loses no parameter (#352) [skip ci]
- read %INCLUDE of another machine's path by file name (#353) [skip ci]
- carry the columns an earlier step named through a copy (#346) [skip ci]
- read a step with CALL SYMPUT under IF on END= (#348) [skip ci]
- read a PROC SQL format with no = (#350) [skip ci]
- work out %UPCASE in an %IF condition (#349) [skip ci]
- apply every RENAME= in one option list (#345) [skip ci]
- keep a macro's own values after a missing %INCLUDE (#344) [skip ci]
- resolve macro variable paths in %INCLUDE (#343) [skip ci]
- read every table of a numbered range in SET and MERGE (#347) [skip ci]
- work out %SCAN with a delimiter argument (#342) [skip ci]
- write name lists once; PROC COPY of WORK reads alike (#316) [skip ci]
- a star over a join takes a shared name from the first table (#320) [skip ci]
- test PROC DOWNLOAD follows dataset options (#326) [skip ci]
- list every table a refused step reads and writes (#317) [skip ci]
- read PROC DOWNLOAD for lineage (#326) [skip ci]
- say what a Column family is (#303) [skip ci]
- say what a Hop and a Silent miss are (#302) [skip ci]
- make the API page anew for the release (#268)
- show that every hash method is read and that added rows are sources (#289) [skip ci]
- read the file a fileref names in an INFILE statement (#296) [skip ci]
- count the new bus mart in the answer key, and leave a rename statement that clashes to the old readers (#290) [skip ci]
- do not take a variable called end for the end of a select block (#290) [skip ci]
- keep both columns where a rename clashes, and keep the table of a format made from one (#290) [skip ci]
- follow DATA steps with typed-in rows or a file, naming their sources as before (#290) [skip ci]
- carry out the rulings on followed DATA steps: look-up keys are no source, and a condition-only source is no disagreement (#290) [skip ci]
- take only a sum statement for a value kept from row to row (#290) [skip ci]
- flag values kept from row to row, keep the hop of a column with two sources of one name, MODIFY's BY values and run-time macro text (#290) [skip ci]
- keep the written case of names, follow a step whose inputs keep= lists, and take no value from a condition that only deletes (#290) [skip ci]
- check followed DATA steps at the command line: outputs, options, retain, FIRST. and a self-overwrite (#290) [skip ci]
- say where a DATA step is followed and where it is left to the old readers (#290) [skip ci]
- read hand-written DATA steps by following them as SAS runs them, with the old readers as the fallback (#290) [skip ci]
- count what ends a loop, what a SET keeps and hash keys as sources in the program data vector (#290) [skip ci]
- stop a SELECT that matches nothing and keep unread WHERE text to rows (#290) [skip ci]
- read INPUT, PUT, long condition chains and MODIFY in the program data vector reader (#290) [skip ci]
- follow merges, loops, arrays, updates and hash objects in the program data vector (#290) [skip ci]
- follow a DATA step through its program data vector (#290) [skip ci]
- list the columns of PROC MEANS with chartype, completetypes or descendtypes (#296) [skip ci]
- list the columns of PROC MEANS forms that have no SQL (#296) [skip ci]
- list the columns of a CSV the program exports and then imports (#296) [skip ci]
- say which columns of PROC TRANSPOSE and MEANS are listed (#295) [skip ci]
- list the columns of PROC MEANS with ID, DESCENDING, variable lists, LEVELS and WAYS (#295) [skip ci]
- list the columns of except all and intersect all (#295) [skip ci]
- name the columns of PROC TRANSPOSE from rows typed into the program (#295) [skip ci]
- read PROC SIMNORM as SIMNORMAL, and say which procedure tables are listed (#294) [skip ci]
- list the output tables of the statistics procedures and of PROC FORMAT CNTLOUT= (#294) [skip ci]
- settle the Label and pair count columns of PROC CORR from typed rows, and keep its tables under NOPRINT as before (#293) [skip ci]
- say which report tables are listed now (#293) [skip ci]
- settle the shape of a PROC FREQ table from typed values, and give WARN_PCHI a Gap (#293) [skip ci]
- list the partial correlation tables of PROC CORR (#293) [skip ci]
- list the fit, bin and missing value tables of PROC UNIVARIATE (#293) [skip ci]
- list the test, limit and Monte Carlo tables PROC FREQ sends to ods output (#293) [skip ci]
- list outplc= and outpls= of PROC CORR, also from a macro call (#293) [skip ci]
- say which report procedures are listed (#292) [skip ci]
- list the columns PROC CORR writes (#292) [skip ci]
- list the columns PROC COMPARE writes (#292) [skip ci]
- list the columns PROC CONTENTS writes (#292) [skip ci]
- say which report tables are read for their columns (#286) [skip ci]
- list the report columns the real runs showed were missing (#286) [skip ci]
- list and trace ODS OUTPUT, TABULATE and MEANS Summary tables (#286) [skip ci]
- list and trace the tables PROC FREQ writes (#286) [skip ci]
- list and trace the tables PROC UNIVARIATE writes (#286) [skip ci]
- check the column count in the log against the columns listed (#287) [skip ci]
- trace macro calls made by call execute, dosubl and call symputx (#284) [skip ci]
- move the settle-stub and settle-gap skills to .agents/skills, for any agent tool (#267) [skip ci]
- translate a running total, a held highest or lowest value, end= totals and indsname= to SQL (#278) [skip ci]

## v1.4.1 (2026-12-24)

### Bug Fixes

- ship the table definitions with the package, so sas-map runs once installed (#263)' (#264) from feature/TJP-19121 into main
- ship the table definitions with the package, so sas-map runs once installed (#263)

## v1.4.0 (2026-12-23)

### Bug Fixes

- say which shared files teach passwords and that unreadable ones are skipped (#211)
- pass over files that cannot be read when learning passwords (#211)
- learn passwords from macro arguments, defaults, shared macros and log parameters (#211)
- read unclosed comments in linear time and state exactly what passwords are learned (#211)
- blank passwords in file addresses, and learn only real password values (#211)
- blank a known password after a stray apostrophe (#211)
- name every CI action by its commit, as steps hold the release tokens (#210)
- read manual CSVs saved by Excel and test flags on output-only tables (#206, #207)
- keep same-named rules on different columns and report skipped CSV rows (#206, #208)
- count a job's outputs and table lineage as writes, so such tables get its owner and rules (#207)
- blank log secrets, check both ways, match run clock by shape, report step-less programs (#171)
- keep includes inside allowed folders, escape braces in text, roll back refused includes (#170)
- run macro code in comment statements, turn failures into Problems, make intnx tested in both places (#168)

### Features

- read an input statement only where a statement starts (#209)' (#262) from feature/TJP-19121 into main
- read an input statement only where a statement starts (#209)
- fix what a second reader found: outputs in any case, columns made again, text lengths, renamed tables (#209)
- keep both sources past a jump, and a key that only one reader of a job states (#256)
- write the API pages again and clear the spelling and secret hooks (#260)
- drop a column that a sort in place takes away, and name the tables a report reads (#256)
- read a wide step and a ring of copies in time that grows with their size (#256)
- carry nothing from a table that is made again, and no format past format _all_ (#256)
- read not null in modify, and let a constraint go when another job makes the table again (#256)
- read brackets of any depth, the names of an input statement and a value set again (#256)
- read a label with no quotes or no equals sign (#256)
- give a variable the length and place its first statement gives it, and keep two minus signs apart (#255)
- look ahead to the end of the statement, with no cut (#259)
- name the code that leaves a table with no grain, never quote it (#258)
- pass over an empty statement when a grain is read (#257)
- point a link at the heading it means (#230)
- write the API pages again (#230)
- link the questions page from the README (#230)
- state a grain only from code that is all read (#224)
- keep bus contracts with descriptions and grain valid ODCS (#224)
- check each stated grain against the bus answer key (#224)
- say a table's description and grain in OpenLineage and the docs (#224)
- give a table the grain its code shows, or say why not (#224)
- describe a table from its SAS label, metadata or job header (#224)
- read a name inside two such functions (#230)
- leave a macro of the estate's own that is called like one of SAS alone (#230)
- put a Gap on its own step's table, read a name inside %upcase, and never state a length shorter than the data (#230)
- name grain and impact, and say why a kind is never guessed (#230)
- show how to run a question with Python alone (#225)
- add six checked questions and their SQL over lineage.db (#225)
- settle copies a circle at a time, and copy no format or label that a step takes away (#220)
- check every invariant on one reading of the bus estate (#220)
- read the bus estate once for the tests of the invariants (#220)
- expect what a copy carries, give two bus columns the length their code makes, and take no coalesce in a query for a copy (#220)
- say what a plain copy carries (#220)
- give nothing by an assignment into a column that is read, nor a format by one (#220)
- carry type, format, length and label through plain copies (#220)
- drop a listing of a table that the log then shows made again (#220)
- let the writer win, and flag two kinds that jobs state for one column (#220)
- keep what every job states of a column, so a file's name changes nothing (#220)
- refuse a row of the servers file with more cells than its header (#223)
- document `sas-map --servers` and what a person still states (#223)
- give each library a warehouse location with `sas-map --servers` (#223)
- leave a Stub where %eval gives a negative number, or an earlier statement sets the length of a typed-in column (#227)
- read a numbered range in keep and drop, with its leading zeros (#227)
- read `@n name $charw.` typed-in rows, and datalines4 (#227)
- work out %eval of whole numbers in open code (#227)
- name the argument of a macro function that is not known (#227)
- count the Stubs on the public programs by reason (#227)
- put a job as far as what it reads, and list the jobs that only read a table (#229)
- document the impact page (#229)
- add the impact page to the viewer, read and copied by keys (#229)
- list the columns, tables, jobs and flows a column reaches, and as text (#229)
- check the way down against the bus answer key (#229)
- walk down from a column, the trail back turned round (#229)
- make the trail walk one walk with a direction (#229)
- leave a Gap beside the hops where a table of no known name may feed a column, and put no stand-in name out (#226)
- never take a list by type for a column, and let keep=_all_ leave nothing out (#226)
- say how a name made by a macro function is read (#226)
- leave a Gap where a macro function makes a table or column name, and keep the other hops (#226)
- take no table option or query for a constraint, nor an unknown library for WORK (#221)
- read constraints for lineage only, so sas-dbt keeps its Stub for a table that refuses rows (#221)
- read not null and primary keys, and say them in contracts (#221)
- translate a table that declares a not null or primary key constraint, and stop it being a Stub (#221)
- let go of a job's kept places once it is read, and end nothing inside an open macro header (#254)
- record what sas-parse was measured to take (#254)
- blank comments, make tokens and cut steps once for a text already seen (#254)
- read the macro values on from the last statement end, not from the top of the program (#254)
- take no heading for a label, and keep a single-quoted label as written (#222)
- expect the label that read_stored now reads in two of its cases (#222)
- show a column's SAS label as its description, with its evidence (#222)
- read SAS labels of columns, and stop a format's decimals making phantom columns (#222)
- read MMDDYY as a date, DOLLAR and Z as numbers (#243)
- read sort options with nested brackets, a select into with a semicolon in a string, and what a sum adds to (#253)
- expect what set a column where a later statement reads it (#253)
- a read of a column the step has set draws on what set it (#253)
- say in the usage page where an include and a column name made at run time are told (#253)
- read PROC APPEND and PROC SORT tables named by macro variables (#253)
- keep the gap of a column name made at run time beside a mapping's hop (#253)
- do not list a job's own target as read for a select into it, and count job reads in the bus test (#253)
- list a table read only into a macro variable as read by its job (#253)
- give later steps only the columns a sort in place kept (#253)
- read PROC APPEND with data= first, and tell of an %include in DI code that cannot be read (#253)
- a gap for each column that a keep list by type may leave out (#253)
- keep the hop of a column a short password name is set to through a macro (#253)
- expect the column a scanned word names, and no Gap for a number (#226)
- leave a Gap for a formatted text made by a macro function, and ask in one place whether a macro was supplied (#226)
- work out %qsubstr as %substr, and leave a call of its own refused (#226)
- give a value read from a table only the next character of the text (#226)
- keep a step's hops when a value comes from a built-in macro function (#226)
- name the four bus columns no input finds in the test of kinds (#243)
- turn SAS formats into the kind of a column and its contract type (#243)
- give each column of the bus answer key its kind (#243)
- read a selected list of columns, a WHERE with a subquery, and tests around an output (#249)
- record the score of the bus estate with the new jobs (#252)
- list in one place what the bus tests miss, and drop the hops into a MODIFY BY variable (#252)
- bring the bus tests in line with the eight new jobs (#252)
- put the SAS forms no bus job used into the bus estate (#252)
- take the look-up key back out of the answer key (#249)
- treat a look-up key as a join key, read a quoted text selected into a variable, and keep a master's own value (#249)
- keep the hops of created tables with options, of blocks that write their row, and of look-up keys (#249)
- let a look-up's return code rest on its key (#249)
- name each PROC SQL table with the value set just before it, and show its whole statement (#249)
- take a condition that chooses a value as a source of it (#249)
- use no old %let value in the dbt conversion after into (#249)
- import the data set options reader where PROC APPEND is read (#249)
- follow a rename into PROC APPEND and do not double a hop two steps write (#249)
- wrap a long line in a test (#249)
- read the steps of an included file as part of the program that includes it (#249)
- keep the libref of a table named with a macro variable, and read known values in names (#249)
- read hash look-ups of every column, outputs inside an IF, and return codes (#249)
- read a hash object's arguments in one place, and give a Gap where they are not known (#249)
- list the columns a step leaves once, so a long chain of steps reads quickly in hand code (#249)
- show a macro variable by its name, not its code number, in Stubs, reports and lineage (#249)
- flag a constant UPDATE in hand code as DI code is flagged (#249)
- keep every column for keep _all_, and give a Gap where call sortn or sortc moves values (#249)
- trace MODIFY with a transaction table in hand code as DI code is traced (#249)
- trace INTERSECT and EXCEPT in hand code by position (#249)
- trace what a hash object writes out and looks up, in both readers (#249)
- ask one rule in all readers which columns a doubtful value reaches (#250)
- leave a doubtful value in a row filter as a flag, in both readers (#250)
- keep the DI reader's own rule for a doubtful name outside an assignment (#250)
- put a Gap beside each hop of a DI step that used a doubtful value outside an assignment (#250)
- carry a doubtful macro value with its statement, and name code that is not traced (#250)
- give the text inside User Written markers the job's macro values and macros (#250)
- one rule for what a macro variable holds in both readers, and two-part macro names in DI code (#250)
- flag every statement the hand reader cannot turn into a step (#250)
- accept only a column the line reads, and show an open table Gap in the workbook (#241)
- tidy the list of hop columns in the usage docs (#241)
- mark a person's hops in the viewer and show the Gap id in the views (#241)
- match an answer to its step, settle only the columns it names, and apply answers in any order (#241)
- remove the two hop fields nothing fills (#248)
- write the step types and reasons a hop was missing (#248)
- draw no hop into a master for a column that MODIFY only reads (#251)
- make no column of an array element with no variable, forget stale column lists, and keep the certain hops of MODIFY, arrays and mixed inputs (#251)
- keep the old source of a column changed by substr on the left (#251)
- let MODIFY write only the master's columns (#251)
- read DI array elements and numbered lists as the columns they stand for (#251)
- name every output of a DATA statement the same way, so a macro in it is resolved (#251)
- copy the known columns of an input with no keep list, and leave a Gap where they are not known (#251)
- read a hash lookup among several inputs, and flag a step the reader fails on (#251)
- keep column definitions with modifiers, put user written code above DI column macros, and merge stated facts in one place (#219)
- give no type by column name from a listing whose table is known (#219)
- keep a certain hop when an answer removes a doubtful one, and see more ways a value can change (#241)
- put back a comma the rebase lost in the provenance schema (#241)
- judge an answer's macro values as the run does, and settle a Gap beside a hop (#241)
- let a person's answer settle a Gap, pinned to the code it was given for (#241)
- read types, lengths and formats from hand-written code and PROC CONTENTS (#219)
- keep a step's formats when its output has options, and say nothing of an unknown format (#218)
- keep a format written with a macro variable and two dots (#218)
- say that DI job code gives lengths and formats (#218)
- read lengths, formats and types from deployed DI job code (#218)
- read stored types, lengths and formats from one statement (#218)
- say where a password stands, and do not learn past a comparison (#247)
- a Gap beside each hop a doubtful table name or column list leads to (#247)
- one function says where a password stands, and bind parameters by their macro (#247)
- say what is learned as a password from macro references (#247)
- all that a password reference stands for is a password, and draw the hop with a Gap after an unsupplied macro (#247)
- use a macro value only when it is known to be in force, and never write one that is a password (#247)
- say which %lets set a macro value (#247)
- still blank a password a %let that does not run sets (#247)
- show each Statement's macro values in the trace workbook (#247)
- set no macro value from a %let that does not run (#247)
- follow renamed outputs, rows written early and included macros (#247)
- name an unknown macro variable set later or read in a condition (#247)
- never read a macro value or macro text as a column in a DI step, and list each Statement's macro values (#247)
- always write the length and format columns in the workbook (#217)
- give each column and source its length and format in the workbook (#217)
- show type, length and format beside each column on the trail (#217)
- put each column's format and length in lineage.db and the dataset facet (#217)
- read each column's format and length, with its evidence (#217)
- wrap a line in column_types (#216)
- settle a column's type in one place (#216)
- remove the container build script, there is no container (#215)
- keep only the settings sas-ui reads (#215)
- remove two functions nothing calls (#215)
- drop the old design specs and research notes (#215)
- run pydoc-markdown with uvx, not from the dev extra (#215)
- print instead of typer in tasks.py (#215)
- share the test helpers that were copied (#215)
- one reader of a PROC where statement (#215)
- remove regexes nothing uses (#215)
- correct the note on SAS formats after its review (#213)
- a note on SAS formats, attributes and lineage tools (#213)
- a chain of kept values that is reset in a group still leaves a Gap (#246)
- a total takes nothing from the sort, and a value kept from the row before is a Gap where it is not read whole (#246)
- column definitions with options leave no column out (#246)
- call sort, of lists, in lists in a sum, and a Gap for an unknown call routine (#246)
- work out a macro function in a %let value, or leave it unknown (#246)
- describe the declarations, inserts and running values now read (#246)
- trace declarations before set, arrays named as functions, update reads, inserted values and running values (#246)
- describe the statements now read, and test the built-in Gap with words still unread (#246)
- read macro words, select, in sums, call routines and substr into a variable for lineage (#246)
- learn from the shared files of stored code too (#245)
- a job's passwords cover all that belongs to it (#245)
- a list of table names is no text to blank (#245)
- blank a SAS comment before it is wrapped (#245)
- blank a text whole before it is cut short (#245)
- name a fault of sas-trace itself (#240)
- take whole libraries, say what is left out and refuse in one line (#240)
- describe sas-trace in the docs (#240)
- export the trace to Excel, one row per hop (#240)
- keep the order of the macro variables that cannot be read (#244)
- do not flag a known column named like a SQL word (#244)
- write the same output on every run, whatever the hash seed (#244)
- keep a row order apart from an uncertain source, so it is a Flag and no Gap (#233)
- force the fallback reader with a step that still needs it (#233)
- keep a BY key renamed on input certain, and count a filter on the row counter only where it reads it (#233)
- flag the copies when the row counter or nodupkey chooses the rows (#233)
- trace a step that only a dbt model has to refuse, and flag what depends on row order (#233)
- fix five small faults on the trail page (#239)
- tidy the step-back page after a look at it and describe it (#239)
- add the page that steps back from a column to its source (#239)
- note the trail link in the viewer design (#239)
- check the trail of every mart column of the bus key (#239)
- work out the trail back from a column in the viewer core (#239)
- trace SCD Type 1, Key Effective Date and Data Validation (#238)
- give no false Gap for a SQL write that makes its value (#234)
- say where and why a trail stops (#234)
- read a keep, drop or rename list in one place and flag a column it may hold (#232)
- keep the certain hop of a merge and flag the input that may hold it too (#232)
- keep the hop of a column a step before surely wrote, and give none to a dropped one (#232)
- say which columns of an unlisted table get a hop (#232)
- give a hop to every column a step names, and guess no input for one (#232)
- take the names of a numbered range from the one place that gives them (#232)
- read a column named like a word of SQL, and let one bad step not end the run (#232)
- keep the column of a test against a missing value that is always true (#232)
- say in the docs how a step with no SQL form is traced (#232)
- trace a column through any function, even one with no SQL form (#232)
- flag a union inside a skipped subquery (#237)
- flag SQL logic that no hop shows, and drop two false flags (#237)
- describe the SQL group jobs and mark their transforms covered (#237)
- flag a column written as a name literal (#237)
- keep the certain columns beside a prefix or a renamed range (#237)
- test the SQL write shapes and stop reading a format as a column (#237)
- trace Insert Rows, Update, Create Table, Merge and Execute, unfinished (#237)
- apply name prefixes and read a star by its alias (#236)
- expand or flag every star and variable list (#236)
- pass through the columns of every SET input (#236)
- follow data set options and weights in means and transpose (#236)
- keep set operator positions and expand or flag a star (#236)
- add bus jobs that append, union, summarise and transpose (#236)
- trace PROC MEANS, PROC TRANSPOSE and set operators by name (#236)
- blank a known password wherever a quote could put it in a string (#242)
- blank a password that any reading of the quotes puts in a string (#242)
- blank passwords in variable values and in log text before it is cut (#242)
- sas-dbt blanks every password the programs state (#242)
- record the trace score with Statements from the log (#235)
- call a log line cut only when its statement runs over (#235)
- take nothing but tables from a step the log wrapped (#235)
- show the code from the log when that is all there is (#235)
- stop the trace score reading too high and print it on every run (#231)
- score the trace of every mart column on each test run (#231)
- list the transforms DI Studio ships and what each does to columns (#214)
- name a missing hop a Gap in the glossary (#212)
- blank passwords in everything sas-parse writes, with the function sas-dbt uses (#211)
- keep a named schema test over every bus contract (#189)
- skip dbt's yml-named directories in the contract check (#189)
- give rule and flag placement one home in odcs and validate every test contract (#189)
- match the docs to the contract names, required and Jinja spacing (#192)
- name contracts by library and table, keep Jinja openers apart and write required only when true (#192)
- sas-map writes ODCS v3.2.0 contracts and the v2.3.0 layout is gone (#192)
- put a table rule on every table its job writes (#191)
- report every quality rule that no contract carries (#191)
- write valid ODCS v3.2.0 contracts from sas-map (#190)
- give the final sas-dbt test time on the dbt speed page (#205)
- add the coverage timing to the dbt speed page (#193)
- run the sas-dbt hook when its fixtures or settings change, say which command checks coverage (#193)
- add a docs page on making dbt faster (#193)
- start the slow test files first, collect garbage less often, measure coverage with sys.monitoring (#200)
- turn on dbt's own test cache in the sas-dbt tests (#199)
- sas-dbt looks for long lines only in models that have one (#193)
- merge dbt run in process (#199)
- trim the dbt helper tests and import dbt late (#199)
- run dbt in process in the sas-dbt tests (#199)
- merge the shared dbt helper (#198)
- call the shared dbt helper from the macro data tests (#198)
- start dbt in sas-dbt tests only through the shared helper (#198)
- merge the publish workflow (#195)
- publish to PyPI only, with no test index (#195)
- publish a named tag from its own workflow, safe to repeat (#195)
- merge the package check (#194)
- build and check the package in the test run, ship only tracked files in the sdist (#194)
- run tests in parallel by file, measure coverage only in CI, split the pre-commit tests, build the badge on ghost-runner and publish to PyPI after the bump (#193)
- a failed build undoes its name claims from a log instead of copying every claim before each target (#184)
- pin what a Stub reads when a table is rewritten, and assert on its inputs (#184)
- follow back only a Stub writer's own program, keep the fate lookup strict, drop the mocked guard test (#184)
- a Stub never reads its own table's earlier version, and a stray stub read skips instead of crashing (#184)
- the failed-build test looks in staging only (#187)
- a failed build leaves no staging view, source or name claim (#187)
- one fate per step, owned by the Plan; the report counts are a tally over fates (#186)
- merge the several-writers fix (#185)
- join repoints reads of a Stubbed table's Step writers to the Stub (#185)
- test that a table with several writers is never folded into a reader (#185)
- the step count counts only steps a model holds; the not-proven list is complete (#153)
- bring in the DATA step, macro and history review fixes (#153)
- the run clock pattern in a log check maps time and short-year tokens (#153)
- DI column length, format and label clauses are reported as skipped (#153)
- sqrt of a negative is missing, not an error in the warehouse (#153)
- catt strips only trailing blanks of a typed-in text (#153)
- a %else after a bare nested %if is a Stub (#153)
- a not in a macro condition binds tighter than a comparison (#153)
- a two-digit year in %sysfunc(mdy) follows the year cutoff rule (#153)
- a datalines number too large for a double is a Stub, not inf (#153)
- a drop, retain or length of a column the table may lack adds it missing instead of failing or vanishing (#153)
- an array with a text length is a Stub, the length was dropped (#153)
- firstobs on datalines is a Stub, not extra rows (#153)
- history load numbering needs the counter added to before the key is taken (#153)
- count as translated only the statements a model holds (#153)
- find a set operator after an outer join, stub an unnamed first column (#153)
- keep the space before a length= item, stub length= on an unnamed expression (#153)
- char defaults to 8, an added column keeps its type for later changes (#153)
- stub a read of a table an earlier delete emptied (#153)
- tidy the utf-8 read test (#153)
- read programs and logs as UTF-8, falling back to latin-1 (#153)
- double a dollar sign in a text column name (#153)
- pick another code number when the SAS holds the same number (#153)
- never mark a long line inside a quoted text (#153)
- blank an unquoted password to the next space or semicolon (#153)
- keep a file edited after an interrupted run (#153)
- keep the second test password out of the secret scan (#153)
- mark the two test secrets for the secret scan (#153)
- pass the push hooks: end the snapshot with a newline, allow three words, mark two test secrets (#153)
- write the web address rule without a credential-shaped example (#180)
- document sas-dbt, the translator, security and what is not proven, credit sas-lexer, add ADRs for steps beside provenance.json and sas-lexer (#180)
- refuse silent history edits, trim trailing blanks, guard full refresh, test the surrogate key (#176)
- leave a max-key read alone when nothing closes or adds versions, check the digest on BigQuery text (#176)
- keep history and surrogate keys the way SAS wrote them: close old versions, add new, keys from the highest held (#176)
- say unbalanced markers, stub a replace load that keeps other columns, clean metadata-run errors, not-comparisons, list skipped forms (#175)
- convert DI jobs that hold a User-written step, skip fully generated ones, add --metadata-run (#175)
- add the depot_incidents invented program with hand-agreed tables (#175)
- restore legacy parser tests on user programs, pin DI flag texts, viewer and OpenLineage check (#174)
- trace stubbed DATA steps, parenthesised joins, statement spans and alias scopes (#174)
- acceptance test over the invented MI programs (#174)
- keep written column case, macro flag reasons for stubs (#174)
- user steps named after the DI step, rsubmit flag, inferred columns flagged; legacy extractor tests run as DI jobs (#174)
- user reader traces scalar subqueries, drops ambiguous columns with a flag (#174)
- read hand-written code with the translator, one owner per block, --macro-dir (#174)
- failing tests for user-program column lineage and one owner per block (#174)
- snapshot DI-generated hops before the user reader (#174)
- unproven with an open attack left, show a skipped dependent model (#179)
- settle-stub by-hand trial, evidence and skill fixes (#179)
- settle-stub trial case files after round 4 (#179)
- settle-stub trial case files, work in progress (#179)
- merge feature/TJP-19121, keep one rule for macro dates (#170)
- fail the build on a missing update key, test update and append edge cases (#173)
- append to and update tables that already hold data (#173)
- merge #170 into #171
- merge #169 into #171
- check macro work against a SAS log with --log-dir (#171)
- read the complaint summary value from data, refuse only later writes, write macro dates as dates (#169)
- build the fuel_pair fixture with --macro-dir, declare %global and %local, write macro dates as date literals (#170)
- add the fuel_pair invented programs (#170)
- merge feature/TJP-19121 into wt/170 (#170)
- add the complaint_summary invented program (#169)
- refuse rewritten and multi-table reads, flag empty reads, one query for a same-body loop (#169)
- replace macro values read from data with queries (#169)
- follow shared macros through %include and --macro-dir, write one-expression macros as dbt macros (#170)
- add the region_delays invented program (#166)
- flag personal columns by keyword, refuse infile options, one manual table per file path (#167)
- typed-in rows and files become steps, seeds and the manual source (#167)
- write unmatched numbers the same on every route, test a seed for overlapping ranges (#166)
- formats used as lookups become a CASE or a lookup in the shared seed or a cntlin table (#166)
- work out macro code, and turn a month set by hand and the run date into dbt variables (#168)
- cut text to its declared length, refuse text-number mismatches in changes, flag unproven set operator types and widths (#181)
- translate PROC SQL set operators, views and insert, update, delete and alter on a working table (#181)
- stub a row written before a kept value is set, and a sort or lag column the table may not have (#163)
- translate first., last., retain, lag and the sum statement as window functions (#163)
- translate DATA step merge, update and hash look-ups, keep replace beside except in a star (#162)
- DATA step models as CTEs with one case per column and no needless star (#183)
- merge rank, transpose, report procs and PROC DATASETS (#165)
- stub every table a refused PROC DATASETS statement changes, say when a transpose test cannot be placed (#165)
- merge feature/TJP-19121 (#165)
- report procs keep their data as a model, PROC DATASETS delete, change and append (#165)
- unique_by test for a transpose's groups when the code does not prove them (#165)
- tests for RANK ties, descending, groups and missing values, and for TRANSPOSE (#165)
- PROC RANK and PROC TRANSPOSE from wide to long, with the vehicle_km program (#165)
- merge plain DATA steps (#161)
- add every set column the table may lack, name the length used, one-row source for by-name stubs (#161)
- merge SAS functions, dates and types (#160)
- round with a relative allowance, stub a date beside a datetime and input of a date (#160)
- merge several programs into one project (#172)
- a read after an append in a table another program writes is a Stub; readers of an appended-only table are flagged (#172)
- merge feature/TJP-19121 (#172)
- the parts of added writers are in work, so twice-appended tables build (#172)
- merge feature/TJP-19121 into several programs (#172)
- report says which Stub a target waits for, shared table names checked by model name, real build statuses (#172)
- several writers proven from real PROC APPEND, a Stub writer is named (#172)
- merge PROC APPEND into several programs (#172)
- several writers and loops between programs make Stubs that name them (#172)
- programs of a folder read each other's tables through ref (#172)
- read PROC SQL column modifiers and quoted labels (#160)
- round to a unit gives SAS's answer on halves, one macro (#160)
- merge feature/TJP-19121 (#160)
- two-digit years in one rule, date minus date, exclude, rename and by name as macros, round to any unit (#160)
- a flag never quotes a text of the query (#160)
- trim and coalesce stay with sqlglot, text proof ignores || (#160)
- a print that differs with no macro is flagged, tested (#160)
- tests for SAS functions, dates and types; report lists date columns (#160)
- SAS functions as one table, dates and types for both databases (#160)
- drop a stray DuckDB file and ignore them (#182)
- DATA step reads data set options with dataset_options, a bare name is a table in work, rename= works on unnamed columns (#161)
- merge feature/TJP-19121 into tkt/161 (#161)
- merge bare names as tables in work (#182)
- a program that sets user is flagged on every step (#182)
- proc steps read a bare name as the table in work (#182)
- a table name with no library is the same table as in work (#182)
- merge the missing level of PROC FREQ (#164)
- PROC FREQ writes the missing level without a percent, tests that used PROC SORT as an untranslated PROC use proc survey (#164)
- merge sorting, summaries and appends (#164)
- repeated appends to an outside table stay marked, data= options in PROC APPEND, rename clashes and case-only renames (#164)
- data set options apply keep, rename, where in SAS's order; output options build; autoname std is a Stub (#164)
- PROC APPEND, appends flag on Step, data set option tests (#164)
- PROC FREQ with tables out= (#164)
- PROC MEANS and PROC SUMMARY with output out= (#164)
- PROC SORT, with nodupkey, dupout and the shared data set options (#164)
- a column a step may or may not replace is written as replace over a subquery that makes sure it exists, in place of a test on the staging view; a where= option wins over the where statement (#161)
- a step over unnamed columns tests the staging views, a declared text is cut, rename and set of unnamed tables are written (#161)
- three Stub tests check the exact reason (#161)
- tests for column order and for columns not named in the code (#161)
- stack tables by name, arrays, loops, nobs and the Stubs for what is not read (#161)
- a DATA step that works row by row is read and written as SQL (#161)
- merge the settle-stub skill (#179)
- a failing matches_sas needs no link or quote in the translator's rulings either (#179)
- close the unchecked row, one rule for mends, stricter name test (#179)
- settle-stub flow in one table of states and rulings (#179)
- one yml per settled model and how to undo it, one trap list, open rulings for unchecked links (#179)
- declare sources only a Stub reads, one yml per Stub, skill steps for the view and the checks (#179)
- README says how to get the settle-stub skill into a project (#179)
- settle-stub skill, its case file and the guard test (#179)
- merge one model per final table (#157)
- a comment above a CTE's query is indented with the query (#157)
- merge tkt/158b into tkt/157 (#157)
- keep column requalification as one step the SAS-rows tests can switch off (#157)
- a name too long for a CTE name is never cut, README says what disagreeing means (#157)
- test that lists reading working tables fold with their step and lint clean (#157)
- merge tkt/158b into tkt/157 (#157)
- a step keeping one or two columns is named for them, more is selected_columns (#157)
- merge feature/TJP-19121 into tkt/157 (#157)
- README for the invented programs and their hand-worked answers (#157)
- CTE names tell libraries apart, mark earlier versions of a target, and list the columns a plain choice keeps (#157)
- SQLFluff AL04 off, a subquery may read the same working table as its outer query (#157)
- a Stub is needed by what reads it through working tables, and says what a working table it reads is (#157)
- group names drop _id and _name (#157)
- a star with EXCEPT or REPLACE is not a plain copy (#157)
- tests for folding, SAS comments over steps, unread working tables in the report, column order kept (#157)
- tests follow the fold: a working table is folded, only an unread older write is skipped (#157)
- merge feature/TJP-19121 into tkt/157 (#157)
- fold working tables into named steps inside the mart that needs them (#157)
- merge SAS's answers in PROC SQL (#158)
- a summary only in the order by is a Stub, as SAS's grouping there is not certain (#158)
- a select alias in a having that becomes a where is its expression, a name that is also a column it reads is a Stub (#158)
- the in-list docstring and the date flag say what is true (#158)
- a column the lexer gives a keyword kind (id, label) ends a value, so ne after it is an operator (#158)
- a subquery's where that matches the outer query is a join key, written (a = b or (a is null and b is null)) (#158)
- a name made for an in (select ...) never hides a table, alias, CTE or column the query uses; the reviewer's cases run as tests (#158)
- a having with a summary and a loose column stays a Stub, with tests (#158)
- a group by with no summary only sorts the rows, a having with no summary filters (#158)
- a join key is always written (a = b or (a is null and b is null)), whatever its length, unless both columns are known to be of one table (#158)
- name the two _text helpers for what they make (#158)
- print is not null, never not x is null (#158)
- flag a step that compares a date with a datetime where the code shows both (#158)
- a summary remerged in a having is refused with its reason, not sent to dbt (#158)
- a coalesce that ends in a blank text can still be missing, so it is compared as any column is (#158)
- in (select ...) and not in (select ...) give SAS's rows with a CTE, and no subquery that refers to the outer query (#158)
- a join matches a missing key with (a = b or (a is null and b is null)), so BigQuery uses a hash join (#158)
- the exists for in (select ...) uses the same kind of reference as the column it tests, so the lint finds nothing (#158)
- flag a step that joins text with || before a value whose padding the code does not settle (#158)
- comments true where they stand: lower than any value, what a missing dot tests, no test that can never matter, not contains (#158)
- ne, eq, lt, contains and the like are columns unless they sit between two values (#158)
- a power or square root with no real answer, and mod by zero, give a missing value, not NaN, inf or an error (#158)
- in and not in over a select give SAS's rows, with exists and is not distinct from where a missing value is possible (#158)
- a missing text is NULL, read in staging and made by a query, so no condition tests for the empty text (#158)
- group by calculated is a group, not a remerge (#158)
- bracket every or that SAS rows add, one place makes them, with a test over every condition under and, or and not (#158)
- merge safe reruns (#177)
- keep this run's file counts on the screen only, so a rerun's report is the same (#177)
- count files wrote, kept and removed, never overwrite a person's report, list paths in the way, keep an unusable record (#177)
- sort imports (#177)
- keep the hash of every written file, leave edited and foreign files alone on a rerun (#177)
- say what kind of query a create table holds when it is not a select (#158)
- merge robustness over borrowed SAS (#178)
- wrap a long line in the borrowed SAS test (#178)
- borrowed SAS fixtures, hook exclusions, test that both commands finish and account for it (#178)
- format (#158)
- refuse table options, into :macro and outer union with their own reasons, Command is a Stub (#158)
- SAS name literals in the older test programs, as SAS reads them (#158)
- tests for SAS rows in PROC SQL, no library warnings, true reasons for unreadable queries (#158)
- SAS words to SQL, SAS row rules shared module, calculated and remerge, column qualifier, formatter keeps meaning (#158)
- merge Stubs, report and password blanking (#159)
- scan returns known and unknown tables, unknown reads shown, unknown writes listed (#159)
- name pass-through queries, list tables named by macro variables instead of guessing (#159)
- wip SAS rewrites (#158)
- Stub header for skipped writers, colon form only for password names, isolate write faults, one flag count (#159)
- blank whole quoted passwords, only password names, flag unclosed comment or quote, one-line origin (#159)
- keep skipped lines on screen, fix tests (#159)
- flag blanked models, one report PROC list, tests (#159)
- Stubs, report, time limit, password blanking, wip (#159)
- merge the check against SAS output (#156)
- say exactly what the tolerance allows (#156)
- short README for the SAS check, rules moved to the macro, long lines wrapped (#156)
- matches_sas compares numbers without rounding the SAS side, tolerance capped at half the last digit written (#156)
- helper column named so no SAS column can clash (#156)
- matches_sas test on every target, text codes read as text (#156)
- merge sas-dbt thin slice (#155)
- plain dbt names with SAS names kept as alias, report unparsable models, quote SQL words, mark unsplittable long lines (#155)
- one model per target, keep SAS spelling, show skipped steps and unformatted models (#155)
- merge parser hang and datalines4 fixes (#154)
- make time-limit tests fail on the old patterns (#154)
- fix option-list backtracking and datalines4 masking (#154)
- write a dbt project from a one-query User program (#155)
- add User-written step to the glossary
- add User program, Utility macro and Stub to the glossary

## v1.3.0 (2026-12-15)

### Features

- document the local viewer commands and the modelgen contract gap' (#130) from feature/TJP-14123 into main
- document the local viewer commands and the modelgen contract gap
- build a local viewer page from inputs/ beside the bus one

## v1.2.0 (2026-12-14)

### Bug Fixes

- run sas-ui without the Flask debugger

### Features

- build the docs with Zensical instead of MkDocs' (#128) from feature/TJP-14122 into main
- build the docs with Zensical instead of MkDocs
- add one-flow inputs folders and bring README and docs up to date

## v1.1.0 (2026-12-14)

### Features

- document --flow-inventory, inventory_tables and new flag reasons (#119)' (#127) from feature/TJP-14121 into main
- document --flow-inventory, inventory_tables and new flag reasons (#119)
- merge synthetic large-estate benchmark (#125)
- shorten benchmark docstring (#125)
- benchmark sas-parse on a synthetic estate (#125)
- merge many mapping workbooks per run (#116)
- keep unknown-job rows in excel_only, name agreeing workbooks, report unreadable ones (#116)
- --excel takes folders and repeats, hops keep their job (#116)
- reconcile many workbooks keyed by job (#116)
- merge inventory tables fill and check job tables (#124)
- skip and flag inventory rows that are not LIB.NAME, diff every listed code job, share the WORK/FILE exclusion (#124)
- merge integration tip into #124
- merge inline views resolve to their sources (#126)
- treat a star view as one candidate source among several (#126)
- resolve columns read through a star inline view (#126)
- resolve PROC SQL inline views through to their sources (#126)
- inventory table rows fill no-code jobs and diff parsed tables (#124)
- merge flow inventory loader (#118)
- inventory flow ids ignore row order and every inventory flow is a Flow (#118)
- --flow-inventory fills job flows, reports no-code jobs, flags duplicate stems (#118)
- merge scalar subquery scope and set operations (#120)
- top-level set operations read every branch (#120)
- subquery set operations and full-table-name qualifiers (#120)
- pin macro call across lines keeps its alias source (#120)
- scope scalar subqueries in select items (#120)
- merge one SQL comment rule (#121)
- consecutive macro calls each end a statement (#121)
- a macro call ends a statement only when it is the whole statement (#121)
- starred comments only after a semicolon in fragments, macro-call heuristic builder-only (#121)
- one string-aware, token-based comment rule for SQL scan, DI spans and builder (#121)

## v1.0.0 (2026-12-14)

### Breaking Changes

- release v1.0.0 with lineage viewer v2 (#115)

### Bug Fixes

- the sql scanner skips block comments, not a text pre-pass (#114)
- match join-group parens by token and ignore comments (#114)
- parse a parenthesised join group as its own table list (#114)
- only a parenthesised select is a subquery scope, and a join group keeps its first table (#114)
- published viewer build reads the bus metadata run (#114)
- name the real tables behind a temporary alias in the statements facet (#114)
- scope proc sql aliases per query so a subquery cannot rebind the outer one (#114)

### Features

- docs for v1.0.0: roadmap status, flows source, stable classifier (#115)' (#123) from feature/TJP-12121-viewer-v2 into main
- docs for v1.0.0: roadmap status, flows source, stable classifier (#115)
- run the browser smoke test locally only, not in CI (#122)
- name the filter box foreignObject so codespell passes (#122)
- merge the whole-branch review fixes (#122)
- fix paste tokens and hop Statement choice (#122)
- merge the copy-hop Statement fix for r7-4 (#122)
- show a copy hop's Statement from any step that has one (#122)
- merge slice D, viewer checks, smoke test and docs (#122)
- rewrite viewer design doc for v2 and README viewer section (#122)
- manual acceptance screenshot script and local viewer-data command (#122)
- browser smoke test on the built viewer page, wired into CI (#122)
- built-page checks on the mkdocs site and token ratio guard (#122)
- merge slice C, viewer v2 page (#122)
- viewer review fixes for flags, hop node, keys and job list (#122)
- refit on drawer change in full screen, no remote host in viewer.js (#122)
- viewer v2 page, ELK canvas, drawer and table view (#122)
- viewer v2 design tokens and page styles (#122)
- merge slice B, viewer core v2 (#122)
- viewer core review fixes: kind cap, one token resolver, per-step copy, structured keys (#122)
- merge the viewer v2 tip into slice B (#122)
- viewer v2 core: search, union reach, rows, hops, hash (#122)
- merge slice A2, column types in viewer data (#122)
- carry column SAS type into facets and viewer data (#122)
- merge slice A, flows and ordinals in viewer data (#122)
- merge the viewer v2 tip into slice A (#122)
- vendor elk.bundled.js 0.12.2 and its licence (#122)
- let hooks accept vendored elk.bundled.js for viewer v2
- lock the bus hop with two logic steps for the hop node's +N more rule (#122)
- read column ordinals from input datasets too (#122)
- carry job flow names and column ordinals into facets and viewer data (#122)

## v0.9.0 (2026-12-13)

### Bug Fixes

- every table-writing extractor reports its outputs (#101)
- share one parse_jobs fixture across statement CLI tests (#101)
- rename find_aliases to find_libref_aliases (#101)
- every extractor returns ExtractResult (#101)
- raise log_only_provenance flag for each log-only hop (#101)
- hopStatements carry step and logic; viewer stops splitting the description (#101)
- propagate outputs from RSUBMIT and file readers (#101)
- macro blocks drop the second body pass; their hops carry macro_unresolved and no Statement (#108)
- metadata-only and macro-flag bus tests allow the log-only fixture hop (#108)
- metadata Statements are located by their step id (#107)
- every empty resolves_to leaves a flag; unreached_temp_table added (#106)
- a rebound query alias keeps its outermost table (#105)
- acceptance test for per-job WORK tables (#102)
- scope WORK table ids to their job (#102)

### Features

- add a metadata-only job to the bus fixture (#101)
- OpenLineage and viewer data carry the no-statement reason; log-only bus hop and invariant (#108)
- hops without a Statement carry no_statement_reason (#108)
- PROC SORT, PROC APPEND, file reader and key-generator hops take their whole block as Statement (#108)
- user-written steps link their hops to the .sas region or stored metadata code (#107)
- schemas take location kind metadata and the code_source_mismatch flag; bus key holds user-written regions (#107)
- resolves_to lists the real tables behind a temporary table (#106)
- rename TableAlias to LibrefAlias (#109)
- bus PROC SQL statements and Query aliases keyed; OL aliases name their tables (#105)
- PROC SQL statements carry sub-spans and Query aliases (#105)
- drafts carry statement edges; OL hopStatements, terminal statementId (#104)
- viewer data carries the statements map and statement_id per input (#104)
- sas-openlineage emits a statements job facet and statementId links (#104)
- provenance schema gains statements and the hop link (#104)
- bus key asserts DATA-step Statements and their lines (#104)
- DATA-step hops link to a verbatim Statement in provenance.json (#104)
- add Provenance, Statement, Query alias and Libref alias terms (#92)
- blank comments to same-length spaces keeping newlines (#103)

## v0.8.0 (2026-12-13)

### Breaking Changes

- pizza estate deleted; bus is the one fixture estate (#78)

### Bug Fixes

- pin User Written expression with literals kept verbatim (#70)' (#82) from feature/TJP-13121 into main
- pin User Written expression with literals kept verbatim (#70)
- flag INSERT list shorter than SELECT instead of crashing (#70)
- flag run; inside %do that cuts the DATA step walk (#70)
- drop dead xfail branch in invariant scenarios (#70)
- User Written declarations held to the code on literals, undeclared columns and else-if; sources rebuilt from all hops (#72)
- a macro star comment is masked like a star comment (#79)
- a star comment is masked before quotes, so an apostrophe inside it opens no string (#79)
- DATA step statements split once and typed from one table; unknown statements and unmatched closers flagged (#79)
- SET restores input values, RENAME= names the input column, strings cannot split a statement, helper tracing is linear (#79)
- a name is the step's own only when no statement can see an input value for it; macro code, SELECT and step-local names handled (#79)
- a continuation line starting with * is multiplication, not a statement comment (#79)
- DATA step counters and helpers are never source columns; columns built from them trace to their inputs (#79)
- a Table Loader INSERT listing every map column is a full write, not inferred (#81)
- re-runs repeat until settled, a read before the job's own rebuild gets its columns, and INSERT lists only infer a shape (#81)
- a job that read a persistent table before its writer declared it runs again with the writer's columns, whatever the file order (#81)
- jobs run writers before readers and see persistent tables' known columns (#81)
- merge integration tip (#81)
- one flag per hop and reason; disagreements from separate passes fold into it (#80)
- unit test pins a Sort on a persistent input with known columns (#81)

### Features

- bus coalescec literal trap, drop empty xfail machinery (#74)
- column lineage cluster tests read the bus fixture (#74)
- invariant tests drop flag_ids_unique xfails now parser emits unique flag ids (#76)
- invariant and schema tests build the bus fixture (#76)
- parser estate and metadata cluster tests read the bus fixture (#75)
- acceptance checks each User Written output column's sources against the parser's hops (#72)
- one literal-safe assignment scan holds User Written declarations to their code; calendar declares its expressions (#72)
- hold User Written declarations to their code: text checked directly, declared inputs checked against what the code reads (#72)
- User Written declarations spell each column as its code assigns it (#72)
- Viewer data tests, pages build and docs use the bus estate (#77)
- User Written input macros number from 1 as DI does; code alone carries their lineage (#72)
- journey cut maps every column it reads, the 30-minute gap included (#72)
- proc sort log notes name the sorted data set without its semicolon; self-check guards log data set names (#72)
- rename pizza strings to bus in header and log-resolver tests (#73)
- align the haversine continuation lines in the journey cut (#72)
- bus estate ODS + MART, 24 jobs, every pizza trap has a bus counterpart (#72)
- stop tracking CLAUDE.md; agent files ignored locally (#70)
- keep docs/agents local; stop tracking and publishing it (#70)
- drop the superseded .scratch research notes (#70)
- bus estate RAW + STG beside pizza, acceptance parametrised over both (#71)
- spec the bus fixture estate that replaces pizza (#70)

## v0.7.0 (2026-12-12)

### Bug Fixes

- two declared edges for one hop no longer crash the reconcile' (#69) from feature/TJP-12121-spec-68 into main
- two declared edges for one hop no longer crash the reconcile
- mint no table for an unresolved SET macro; exempt self-lookup keys and drop xfails
- give each hop and column flag its own ref so flag ids stay distinct
- clear invariant markers that findings 13 scenario and 14 flipped
- merge spec 68 integration tip
- file reader resolves a macro output table
- a retained accumulator is not read from the input table
- viewer tolerates paths through datasets that are not graph nodes
- unresolved in-code LET keeps the log value
- events take inputs and outputs from column chains too
- dataset facet carries flag reasons so the viewer keeps severity
- skip and flag metadata tables with no libref
- declared edge twins with its code writer when several write the column
- job inputs and outputs use the minted table id, remote librefs included
- SQL keywords are not source columns
- flag metadata-vs-code disagreement for untyped code edges
- hash lookup tables join the step's tables
- diff counts log-confirmed hops that keep static evidence
- viewer pizza path test follows the longer chain
- edge merge as a pure module; log confirms only its own job's edges
- keep the banner's metadata ID out of step names
- read 4.905 step banners and stop SYSLAST false edges
- name contracts LIBREF.NAME and replace stale ones
- stop flagging SAS and DI runtime macros
- one contract per persistent table
- parser finds the pizza estate's tables and row counts

### Features

- merge last review fixes (finding 5, unresolved SET macro, self-lookup exemption)
- merge review fixes (findings 9, 11-14)
- drop xfail markers for review findings 2, 4, 8 and 10, now fixed
- merge review fixes so far (findings 1-4, 6-8, 10)
- merge provenance invariants and schema enum drift checks
- check provenance invariants in tests and flag violations in sas-parse
- drift-test every JSON schema enum against the model enums
- Gitea tracker script for agents; close ticks the parent checklist
- merge #67 pizza acceptance
- end-to-end pizza acceptance test, file paths unified, generated columns and SASLibrary rows
- merge #55 merge precedence across code, log and metadata
- merge spec-68 tip into #55
- merge #66 viewer column drill-down
- merge #48 File Reader and Sort
- merge spec-68 tip (79b5ce0) into #48
- merge spec-68 tip into #48
- column edges for File Reader and Sort steps
- viewer column side pane, flag badges and evidence edges
- merge precedence, confirmed_by and multi-writer hop keys (#55)
- stop pinning the pizza flag count in the facet test
- merge #49 DATA-step Splitter, Lookup and SCD2
- merge spec-68 tip into datastep columns
- trace DATA-step pass-through columns, per-output routing and SCD2 collapse
- merge #54 column edges from metadata FeatureMaps
- merge spec-68 tip into metadata columns
- metadata column edges with metadata_query evidence
- merge #57 aliases metaids
- table aliases, meta id conflicts, metadata libraries (#57)
- merge #62 xlsx reconcile
- reconcile per target column against the xlsx check (#62)
- merge #60 wraith_job and wraith_dataset facets
- add wraith_job and wraith_dataset facets to OpenLineage events
- merge #59 column lineage facet
- emit columnLineage facet from stitched job lineage
- merge #51 user written
- reconcile user-written mapping macros with DATA-step code
- merge #50 sql join sk
- column lineage for calculated items and surrogate key generator
- ignore the local HANDOFF.md
- merge #53 flows, triggers and job table sets
- merge spec-68 tip into flows and triggers
- merge #47 per-job stitching through WORK
- merge #56 remote-libref ids into per-job stitching
- merge #56 remote-libref table ids and libref scope
- merge spec-68 tip (#52 metadata run) into remote-libref ids
- merge spec-68 tip into remote-libref ids
- remote-libref table identity with scoped libref lookup
- merge spec-68 tip, route odcs edge flags by hop id
- stitch column lineage per job through WORK, with hop ids
- flows, triggers and job table sets from the metadata run
- merge #52 metadata run ingest
- merge spec-68 tip into metadata ingest
- ingest a promoted metadata run folder (#52)
- merge #65 OpenLineage viewer on Pages
- merge #61 ODCS contracts carry lineage flags
- merge #46 column scoring, Extract and Table Loader edges
- adapt column-edge extractors to StepRef and FlagReason after merging #44
- column edges for Extract views and Table Loader appends and upserts, scored per job
- route job, step, flow and edge flags onto contracts
- merge #44 Flag module with typed refs
- merge spec-68 tip into flag refs
- typed flag refs from one module, widened reason set
- add static lineage viewer over pizza OpenLineage JSON
- merge #45 model, schema and DDL in step
- make provenance fields safe to add: drift test, schema validation, rebuilt DB (#45)
- merge #64 viewer design language
- merge spec-68 into viewer design (#64)
- add viewer design tokens and docs page (#64)
- merge #43 pure edge merge module
- merge #58 OpenLineage JobEvents
- emit static OpenLineage JobEvents from provenance (#58)
- ADR 0003 in-code values of step-scoped macro vars beat the log
- true column lineage workbook for the pizza estate
- survey lineage tool UIs for the OpenLineage viewer
- synthetic pizza DI estate and fixture research

## v0.6.2 (2026-12-12)

### Bug Fixes

- keep local-only notes out of the repo' (#42) from fix/TJP-12121-local-notes into main
- keep local-only notes out of the repo

## v0.6.1 (2026-12-12)

### Bug Fixes

- use generic terms in docs and research' (#41) from fix/TJP-12121-generic-terms into main
- use generic terms in docs and research

## v0.6.0 (2026-12-12)

### Bug Fixes

- detect secrets typed into agent commands (#6) [skip ci]

### Features

- spec consistency pass' (#33) from feature/TJP-12121-wayfinder-setup into main
- spec consistency pass
- spec fixes from architecture review rounds
- full lineage spec, OpenLineage ADR, trigger glossary fix
- add Extract run to glossary
- wayfinder setup, glossary and identity ADR
- research bulk DI metadata querying' (#20) from research/bulk-metadata-query into main
- research bulk DI metadata querying
- research DI column mappings in metadata' (#19) from research/di-column-mappings into main
- research DI column mappings in metadata
- research custom transform storage in DI metadata' (#18) from research/custom-transform-metadata into main
- research custom transform storage in DI metadata
- research OpenLineage column lineage model' (#17) from research/openlineage-model into main
- research OpenLineage column lineage model

## v0.5.1 (2026-10-27)

### Bug Fixes

- override black past upstream pin' (#5) from security/TJP-26101-deps into main
- override black past upstream pin
- upgrade locked deps flagged by trivy

## v0.5.0 (2026-10-26)

### Features

- upgrade vulnerable locked dependencies' (#4) from feature/TJP-26101 into main
- upgrade vulnerable locked dependencies

## v0.4.0 (2026-10-22)

### Bug Fixes

- exclude .claude and SAS files from sdist' (#2) from feature/TJP-22101 into main
- exclude .claude and SAS files from sdist
- generic layer names ODS/STG/MART, scrub roadmap, gitignore .claude and SAS [skip ci]

### Features

- generic ODS/STG/MART layer model' (#3) from feature/TJP-22101 into main
- generic ODS/STG/MART layer model

## v0.3.0 (2026-07-02)

### Features

- All your base are belong to us' (#1) from feature/TJP-02071 into main
- All your base are belong to us

## v0.2.0 (2026-06-21)

### Features

- on a pig it looks nice' (#3) from feature/TJP-21061 into main
- on a pig it looks nice
- release v0.1.0 -> v0.2.0 [skip ci]

## v0.0.1 (2026-06-20)

### Features

- Initial scaffold: parser, schema mapper, and web UI skeletons
- Provenance JSON schema and Turso DDL
- Extractor protocol and implementations for DATA step, PROC SQL, RSUBMIT, SCD2, LIBNAME
