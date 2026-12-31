/* Brand names by line and the stops journeys end at. Written by hand. */

%include 'includes/line_nocs.inc';

data MART.LINE_BRANDS (keep = NOC_CODE LINE_NUMBER OPERATOR_NAME);
   length OPERATOR_NAME $ 80;
   if _n_ = 1 then do;
      declare hash h(dataset: 'ODS.OPERATOR');
      h.defineKey('NOC_CODE');
      h.defineData('OPERATOR_NAME');
      h.defineDone();
      call missing(OPERATOR_NAME);
   end;
   set work.line_nocs
       ODS.LINE (keep = NOC_CODE LINE_NUMBER);
   rc = h.find();
run;

data _null_;
   if 0 then set ODS.OPERATOR (keep = NOC_CODE OPERATOR_NAME);
   declare hash b(dataset: 'ODS.OPERATOR', ordered: 'a');
   b.defineKey('NOC_CODE');
   b.defineData('NOC_CODE', 'OPERATOR_NAME');
   b.defineDone();
   b.output(dataset: 'MART.BRAND_LIST');
   stop;
run;

proc sql;
   create table MART.STOPS_SEEN as
   select ATCO_CODE as SEEN_ATCO from ODS.STOP
   intersect
   select DESTINATION_REF from ODS.JOURNEY;
quit;

proc sql;
   create table MART.STOPS_UNSEEN as
   select ATCO_CODE as UNSEEN_ATCO from ODS.STOP
   except
   select DESTINATION_REF from ODS.JOURNEY;
quit;
