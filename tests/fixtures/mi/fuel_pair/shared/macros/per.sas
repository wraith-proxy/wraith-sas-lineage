/* One amount per unit of another. Missing when there is nothing to divide by. */
%macro per(amount, units);
  case when &units > 0 then &amount / &units else . end
%mend per;
