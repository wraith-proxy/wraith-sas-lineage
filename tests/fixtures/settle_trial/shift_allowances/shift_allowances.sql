{{ config(materialized='table', tags=['ai_written'], meta={'written_by': 'ai', 'case_file': 'case_files/shift_allowances.md', 'state': 'unproven'}) }}

-- Stub: many-to-many merge: shifts and allowances are each sorted within driver_id, so both repeat a key, and SAS pairs the rows by position
-- From: code/shift_pay.sas, lines 41 to 44
-- Writes: mart.shift_allowances
-- Reads: work.shifts (a working table with no model of its own, made by code/shift_pay.sas, lines 10 to 15), work.allowances (a working table with no model of its own, made by code/shift_pay.sas, lines 36 to 38)
-- Needed by: nothing
--
-- SAS:
-- data mart.shift_allowances;
-- merge shifts allowances;
-- by driver_id;
-- run;

{% if var('allow_unproven', false) %}
with shifts as (
    select
        s.shift_id,
        s.driver_id,
        s.shift_date,
        s.hours,
        d.driver_name,
        d.grade,
        case when d.driver_id is null then 0 else 1 end as known_driver,
        row_number() over (
            partition by s.driver_id
            order by s.shift_date nulls first, s.file_rn
        ) as rn
    from (
        select *, row_number() over () as file_rn
        from {{ ref('stg_ods__shifts') }}
    ) s
    left join {{ ref('drivers') }} d
        on s.driver_id is not distinct from d.driver_id
),

allowances as (
    select
        driver_id,
        allowance_type,
        amount,
        row_number() over (
            partition by driver_id
            order by coalesce(allowance_type, ''), file_rn
        ) as rn
    from (
        select *, row_number() over () as file_rn
        from {{ source('ods', 'allowance') }}
    )
),

slots as (
    select
        k.driver_id,
        g.slot,
        coalesce(sc.n, 0) as shift_n,
        coalesce(ac.n, 0) as allowance_n
    from (
        select driver_id from shifts
        union
        select driver_id from allowances
    ) k
    left join (
        select driver_id, count(*) as n from shifts group by driver_id
    ) sc on sc.driver_id is not distinct from k.driver_id
    left join (
        select driver_id, count(*) as n from allowances group by driver_id
    ) ac on ac.driver_id is not distinct from k.driver_id
    cross join unnest(
        generate_series(1, greatest(coalesce(sc.n, 0), coalesce(ac.n, 0)))
    ) as g(slot)
),

final as (
    select
        s.shift_id,
        k.driver_id,
        s.shift_date,
        s.hours,
        s.driver_name,
        s.grade,
        s.known_driver,
        a.allowance_type,
        a.amount,
        k.slot
    from slots k
    left join shifts s
        on s.driver_id is not distinct from k.driver_id
        and s.rn = least(k.slot, k.shift_n)
    left join allowances a
        on a.driver_id is not distinct from k.driver_id
        and a.rn = least(k.slot, k.allowance_n)
)

select * exclude (slot) from final
order by driver_id nulls first, slot
{% else %}
select error('Unproven: written by AI, not matched to SAS output; see case_files/shift_allowances.md') as unproven
{% endif %}
