/* Kilometres per depot and month */
proc sort data=ods.vehicle_month out=km nodupkey;
  by vehicle_id;
run;

proc transpose data=km out=km_long(rename=(_name_=month_name col1=km));
  by vehicle_id;
  var jan feb mar;
run;

proc sql;
  create table final as
  select l.vehicle_id, l.month_name, l.km, v.depot
  from km_long l
  inner join ods.vehicle v on l.vehicle_id = v.vehicle_id;
quit;

proc means data=final nway noprint;
  class depot month_name;
  var km;
  output out=final_v2(drop=_type_) sum=total_km mean=avg_km n=vehicles_run;
run;

proc rank data=final_v2 out=final_v2_ranked descending;
  var total_km;
  ranks km_rank;
run;

/* use this one, not final or final_v2 */
proc sort data=final_v2_ranked out=mart.final_v2_USE_THIS;
  by depot month_name;
run;

proc print data=mart.final_v2_USE_THIS;
  title 'Kilometres per depot and month';
run;
