/* Fuel used per depot this month, and per 100 km driven */
%include "../shared/include/run_dates.sas";
%let month = 202611;
%run_dates(&month)

proc sql;
  create table fuel as
  select v.depot, sum(f.litres) as litres, sum(f.cost) as cost
  from ods.fuel f
  inner join ods.vehicle v on f.vehicle_id = v.vehicle_id
  where f.fuel_date between &start_dt and &end_dt
  group by v.depot;

  create table driven as
  select v.depot, sum(k.km) as km
  from ods.daily_km k
  inner join ods.vehicle v on k.vehicle_id = v.vehicle_id
  where k.km_date between &start_dt and &end_dt
  group by v.depot;

  create table mart.fuel_by_depot as
  select f.depot, f.litres, f.cost, d.km,
         %per(f.cost, f.litres) as cost_per_litre,
         %per(100 * f.litres, d.km) as litres_per_100km
  from fuel f
  left join driven d on f.depot = d.depot;
quit;
