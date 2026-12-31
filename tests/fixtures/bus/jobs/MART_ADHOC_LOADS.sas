/* Trips with their journeys, to see what was loaded when. Written by hand. */

data MART.TRIP_LOADS;
   merge ODS.TRIP (keep = TRIP_ID LOAD_DTTM)
         ODS.JOURNEY (keep = TRIP_ID JOURNEY_ID LOAD_DTTM);
   by TRIP_ID;
run;
