/* Which operator runs which line, today */
proc sql;
   create table work.line_nocs as
   select NOC_CODE, LINE_NUMBER
   from ODS.LINE
   where CURRENT_IND = 'Y';
quit;
