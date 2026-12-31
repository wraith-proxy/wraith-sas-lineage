/* Distance and fuel per vehicle, from the odometer readings */
proc sort data=ods.reading out=readings;
  by vehicle_id reading_date;
run;

data mart.vehicle_usage;
  set readings;
  by vehicle_id;
  retain first_km;
  if first.vehicle_id then do;
    first_km = odometer_km;
    total_litres = 0;
    readings = 0;
  end;
  total_litres + litres;
  readings + 1;
  if last.vehicle_id;
  km = odometer_km - first_km;
  if total_litres > 0 then km_per_litre = km / total_litres;
  keep vehicle_id readings reading_date km total_litres km_per_litre;
run;

/* every reading, with the running total and the distance since the last one */
data mart.reading_detail;
  set readings;
  by vehicle_id;
  previous_km = lag(odometer_km);
  if first.vehicle_id then do;
    previous_km = .;
    running_litres = 0;
  end;
  running_litres + litres;
  km_since_last = odometer_km - previous_km;
  is_latest = last.vehicle_id;
  drop depot;
run;
