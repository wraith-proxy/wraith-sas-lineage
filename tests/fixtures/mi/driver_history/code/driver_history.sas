/* Driver dimension: one row per version of a driver's home depot and
   grade. A change closes the current version and adds a new one. */
libname ods '/data/ods';
libname mi '/data/mi';

%let run_on = '15mar2026'd;

proc sql noprint;
    select coalesce(max(driver_sk), 0) into :max_sk from mi.dim_driver;
quit;

proc sql;
    update mi.dim_driver
    set valid_to = &run_on - 1, current_flag = 'N'
    where current_flag = 'Y' and driver_id in (
        select s.driver_id
        from ods.driver as s
        inner join mi.dim_driver as t on s.driver_id = t.driver_id
        where t.current_flag = 'Y'
          and (s.home_depot ne t.home_depot or s.grade ne t.grade)
    );
quit;

proc sql;
    create table work.added as
    select s.driver_id, s.driver_name, s.home_depot, s.grade
    from ods.driver as s
    where s.driver_id not in (
        select driver_id from mi.dim_driver where current_flag = 'Y'
    )
    order by s.driver_id;
quit;

data work.versions;
    set work.added;
    retain next_sk &max_sk;
    next_sk + 1;
    driver_sk = next_sk;
    valid_from = &run_on;
    valid_to = '31dec2099'd;
    current_flag = 'Y';
    drop next_sk;
run;

proc append base=mi.dim_driver data=work.versions;
run;
