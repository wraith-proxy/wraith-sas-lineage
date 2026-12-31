/* Pay per shift, and the allowances claimed */
proc sort data=ods.shift out=shifts;
  by driver_id shift_date;
run;

proc sort data=ods.driver out=drivers;
  by driver_id;
run;

data shifts;
  merge shifts(in=a) drivers(in=b keep=driver_id driver_name grade);
  by driver_id;
  if a;
  known_driver = b;
run;

/* look the rate up by grade */
data mart.shift_pay;
  length hourly_rate 8;
  if _n_ = 1 then do;
    declare hash rates(dataset: 'ods.pay_rate');
    rates.defineKey('grade');
    rates.defineData('hourly_rate');
    rates.defineDone();
  end;
  set shifts;
  call missing(hourly_rate);
  rc = rates.find();
  pay = hours * hourly_rate;
  if hours < 4 then short_shift = 1;
  else short_shift = 0;
  keep shift_id driver_id driver_name shift_date hours grade known_driver
       hourly_rate pay short_shift;
run;

proc sort data=ods.allowance out=allowances;
  by driver_id allowance_type;
run;

/* several shifts and several allowances per driver */
data mart.shift_allowances;
  merge shifts allowances;
  by driver_id;
run;
