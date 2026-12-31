/* Daily counts and a running total, for one question. Written by hand. */

data work.daily;
   set MART.LINE_PUNCTUALITY_DAILY
       (keep = CALENDAR_DT DAY_TYPE LINE_NUMBER JOURNEY_COUNT
               VEHICLE_COUNT);
run;

data MART.DAY_COUNTS (drop = DAY_TYPE JOURNEY_COUNT VEHICLE_COUNT i);
   set work.daily;
   length STAT_CODE $ 12;
   array m{2} JOURNEY_COUNT VEHICLE_COUNT;
   array s{2} STAT1-STAT2;
   do i = 1 to 2;
      s{i} = m{i};
   end;
   STAT_TOTAL = sum(of m{*});
   STAT_SPAN = sum(of STAT1-STAT2);
   STAT_CODE = LINE_NUMBER;
   substr(STAT_CODE, 9, 4) = DAY_TYPE;
run;

data MART.DAY_RUNNING;
   modify MART.DAY_RUNNING
          work.daily (keep = LINE_NUMBER JOURNEY_COUNT);
   by LINE_NUMBER;
   STAT_RUN = sum(STAT_RUN, JOURNEY_COUNT);
   if _iorc_ = 0 then replace;
run;
