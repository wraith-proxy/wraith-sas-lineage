/* Fuel used per vehicle this month */
%include "../shared/include/run_dates.sas";
%let month = 202611;
%run_dates(&month)

proc sql;
  create table mart.fuel_by_vehicle as
  select f.vehicle_id,
         sum(f.litres) as litres,
         sum(f.cost) as cost,
         %per(sum(f.cost), sum(f.litres)) as cost_per_litre
  from ods.fuel f
  where f.fuel_date between &start_dt and &end_dt
  group by f.vehicle_id;
quit;
