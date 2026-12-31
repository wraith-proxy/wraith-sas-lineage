/* Ad hoc loads from tables named by macro variables. Written by hand. */

%let SRC = ODS.STOP;
proc sql noprint;
   select SRC_TABLE into :SRC trimmed
   from MART.LOAD_CONTROL;
quit;

data MART.PICKED_STOPS;
   set &SRC (keep = ATCO_CODE);
run;

%let OPS = ODS.STOP;
proc sql noprint;
   select "ODS.OPERATOR" into :OPS trimmed
   from MART.LOAD_CONTROL (obs = 1);
quit;

data MART.PICKED_OPERATORS;
   set &OPS (keep = NOC_CODE);
run;

%let TBL2 = TRIP;
%let pick = 2;
%let a = tr;
proc sql;
   create table MART.PICKED_TRIPS as
   select &a..TRIP_ID
   from ODS.&&TBL&pick as &a;
quit;

%let AREA_COL = LOCALITY_NAME;
%bus_env(prod)
data MART.STOP_AREAS;
   set ODS.STOP (keep = ATCO_CODE LOCALITY_NAME);
   HOME_AREA = &AREA_COL;
run;
