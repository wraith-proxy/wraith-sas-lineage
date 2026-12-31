/* Complaints pack. CHANGE THE MONTH EVERY TIME!!! */
%let mth = 202611;

%let start = %sysfunc(inputn(&mth.01, yymmdd8.));
%let end   = %sysfunc(intnx(month, &start, 0, e));

proc sql noprint;
  create table complaints as
  select complaint_id, region, channel, days_to_close
  from ods.complaint
  where received_date between &start and &end;

  /* used to mark the slow regions */
  select mean(days_to_close) into :network_avg
  from complaints;
quit;

proc means data=complaints nway noprint;
  class region;
  var days_to_close;
  output out=close_times(drop=_type_ _freq_)
    n=closed mean=avg_days max=worst_days;
run;

proc freq data=complaints noprint;
  tables region / out=volumes(rename=(count=complaints));
run;

proc sql;
  create table mart.complaint_summary as
  select &mth as run_month,
         v.region,
         v.complaints,
         v.percent as pct_of_complaints,
         c.closed,
         c.avg_days,
         c.worst_days,
         case when c.avg_days > &network_avg then 'SLOW' else 'OK' end as rating
  from volumes v
  left join close_times c on v.region = c.region
  order by v.region;
quit;
