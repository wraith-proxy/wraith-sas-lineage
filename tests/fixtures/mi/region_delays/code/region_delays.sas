/* Delay bands per region. To add a region copy a block and change the name. */
proc format;
  value $garage
    'BX', 'CT' = 'Castle Yard'
    'HT'       = 'Harbour'
    other      = 'Unknown';
  value delayband
    low -< 0   = 'Early'
    0 - 5      = 'On time'
    5 <- 15    = 'Late'
    15 <- high = 'Very late'
    .          = 'Not recorded';
run;

/* ---------- NORTH ---------- */
proc sql;
  create table north as
  select put(garage_code, $garage.) as garage,
         put(delay_mins, delayband.) as delay_band,
         count(*) as trips,
         sum(passengers) as passengers
  from ods.trip
  where region = 'NORTH'
  group by 1, 2;
quit;

/* ---------- SOUTH ---------- */
proc sql;
  create table south as
  select put(garage_code, $garage.) as garage,
         put(delay_mins, delayband.) as delay_band,
         count(*) as trips,
         sum(passengers) as passengers
  from ods.trip
  where region = 'SOUTH'
  group by 1, 2;
quit;

/* ---------- EAST: free travel does not count ---------- */
proc sql;
  create table east as
  select put(garage_code, $garage.) as garage,
         put(delay_mins, delayband.) as delay_band,
         count(*) as trips,
         sum(passengers - free_passengers) as passengers
  from ods.trip
  where region = 'EAST'
  group by 1, 2;
quit;

proc sql;
  create table mart.region_delays as
  select 'North' as region, garage, delay_band, trips, passengers from north
  union all
  select 'South' as region, garage, delay_band, trips, passengers from south
  union all
  select 'East' as region, garage, delay_band, trips, passengers from east;
quit;
