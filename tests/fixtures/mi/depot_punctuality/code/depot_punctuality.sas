/* Punctuality by depot, for the depot managers' pack.
   Keeps using the same table so WORK does not fill up. */
proc sql;

  create table trips as
  select trip_id, route_id, delay_mins, distance_km, status
  from ods.trip;

  /* only trips that ran */
  create table trips as
  select * from trips
  where status = 'RUN';

  /* which depot runs the route */
  create table trips as
  select t.*, r.depot_code, r.route_type
  from trips t
  inner join ods.route r on t.route_id = r.route_id;

  /* school buses are reported elsewhere */
  create table trips as
  select * from trips
  where route_type ne 'SCHOOL';

  create table trips as
  select t.trip_id, t.route_id, t.delay_mins, t.distance_km, d.depot_name
  from trips t
  left join ods.depot d on t.depot_code = d.depot_code;

  create table trips as
  select trip_id, route_id, delay_mins, distance_km, depot_name,
         case when delay_mins > 5 then 1 else 0 end as late
  from trips;

  /* one row per route */
  create table trips as
  select depot_name, route_id,
         count(*) as trips,
         sum(late) as late_trips,
         sum(delay_mins) as delay_mins,
         sum(distance_km) as distance_km
  from trips
  group by depot_name, route_id;

  /* one trip is not enough to judge a route */
  create table trips as
  select * from trips
  where trips >= 2;

  /* one row per depot */
  create table trips as
  select depot_name,
         count(*) as routes,
         sum(trips) as trips,
         sum(late_trips) as late_trips,
         sum(delay_mins) as delay_mins,
         sum(distance_km) as distance_km
  from trips
  group by depot_name;

  create table trips as
  select depot_name, routes, trips, late_trips,
         late_trips / trips as late_rate,
         delay_mins / trips as avg_delay_mins,
         distance_km
  from trips;

  create table mart.depot_punctuality as
  select * from trips
  order by depot_name;

quit;
