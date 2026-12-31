/* Sets &start_dt and &end_dt for a run month such as 202611 */
%macro run_dates(yyyymm);
  %global start_dt end_dt;
  %let start_dt = %sysfunc(inputn(&yyyymm.01, yymmdd8.));
  %let end_dt = %sysfunc(intnx(month, &start_dt, 0, e));
%mend run_dates;
