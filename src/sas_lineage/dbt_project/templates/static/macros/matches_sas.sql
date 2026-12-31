{# Compares a final table with the SAS output in sas_check/expected. Written
   for DuckDB, the only warehouse the user's CSV files can be read from; the
   generated tests turn it off elsewhere.

   Rules. Text ignores trailing blanks, and blank is missing. Whole numbers
   must be equal ("3.0" equals 3, "3.4" does not). Other numbers are compared
   as doubles: they may differ by a relative 1e-9, but by no more than half
   of the last digit SAS wrote, so 1234567890.13 does not match
   "1234567890.12", and "1E12" matches anything within 0.5 of it. A relative
   1e-13, the noise of a double, is always allowed. A date keeps its time,
   so a date column does not match "2026-11-02 10:30:00".

   Rows are paired by sorted position: exact columns first, then decimals
   rounded to 6 places. Two rows that agree everywhere else and differ by
   under 1e-6 in a decimal can pair crosswise and fail a right table, but
   never pass a wrong one. #}
{% test matches_sas(model, sas_name) %}
{%- if execute -%}
    {%- set found = run_query(
        "select file from glob('sas_check/expected/*.csv')"
    ).columns[0].values() | select('string') | list -%}
    {%- set ns = namespace(file=none) -%}
    {%- for file in found -%}
        {%- if file.split('/')[-1] | lower == sas_name | lower ~ '.csv' -%}
            {%- set ns.file = file -%}
        {%- endif -%}
    {%- endfor -%}
    {%- if ns.file is none -%}
        {{ log(
            'matches_sas: ' ~ sas_name
            ~ ' not checked, no sas_check/expected/' ~ sas_name ~ '.csv',
            info=true
        ) }}
        select 1 as not_checked where false
    {%- else -%}
        {%- set ours = adapter.get_columns_in_relation(model) -%}
        {%- set theirs = run_query(
            "select * from read_csv('" ~ ns.file ~ "', all_varchar=true) "
            ~ "limit 0"
        ).column_names -%}
        {%- set ours_names = ours | map(attribute='name') | map('lower')
            | list -%}
        {%- set their_names = theirs | map('lower') | list -%}
        {%- for name in ours_names if name not in their_names -%}
            {{ exceptions.raise_compiler_error(
                'matches_sas: column ' ~ name ~ ' is in ' ~ model
                ~ ' but not in ' ~ ns.file
            ) }}
        {%- endfor -%}
        {%- for name in their_names if name not in ours_names -%}
            {{ exceptions.raise_compiler_error(
                'matches_sas: column ' ~ name ~ ' is in ' ~ ns.file
                ~ ' but not in ' ~ model
            ) }}
        {%- endfor -%}
        {%- set spelled = {} -%}
        {%- for name in theirs -%}
            {%- do spelled.update({name | lower: name}) -%}
        {%- endfor -%}
        {%- set decimals = [] -%}
        {%- set exact = [] -%}
        {%- set ours_select = [] -%}
        {%- set sas_select = [] -%}
        {%- set whole = [
            'TINYINT', 'SMALLINT', 'INTEGER', 'BIGINT', 'HUGEINT',
            'UTINYINT', 'USMALLINT', 'UINTEGER', 'UBIGINT', 'UHUGEINT'
        ] -%}
        {%- set fractional = ('DOUBLE', 'FLOAT', 'REAL', 'DECIMAL') -%}
        {%- set file_text = "read_csv('" ~ ns.file ~ "', all_varchar=true)" -%}
        {# SAS text is read as a type that keeps everything the text says: a
           number is not rounded to the model's type, and a date keeps its
           time, so a difference in either fails instead of vanishing. #}
        {%- for c in ours -%}
            {%- set name = adapter.quote(c.name) -%}
            {%- set raw = adapter.quote(spelled[c.name | lower]) -%}
            {%- set dtype = c.dtype | upper -%}
            {%- if c.is_string() -%}
                {%- do exact.append(name) -%}
                {%- do ours_select.append(
                    "nullif(rtrim(" ~ name ~ "), '') as " ~ name
                ) -%}
                {%- do sas_select.append(
                    "nullif(rtrim(" ~ raw ~ "), '') as " ~ name
                ) -%}
            {%- else -%}
                {%- if dtype.startswith(fractional) -%}
                    {%- set kind = 'DOUBLE' -%}
                {%- elif dtype in whole -%}
                    {%- set kind = 'DECIMAL(38, 18)' -%}
                {%- elif dtype == 'DATE' or dtype.startswith('TIMESTAMP') -%}
                    {%- set kind = 'TIMESTAMP_NS' -%}
                {%- else -%}
                    {%- set kind = c.dtype -%}
                {%- endif -%}
                {%- set bad = run_query(
                    "select " ~ raw ~ " from " ~ file_text
                    ~ " where nullif(trim(" ~ raw ~ "), '') is not null"
                    ~ " and try_cast(trim(" ~ raw ~ ") as " ~ kind ~ ")"
                    ~ " is null limit 1"
                ).columns[0].values() -%}
                {%- for value in bad -%}
                    {{ exceptions.raise_compiler_error(
                        'matches_sas: the value ' ~ value ~ ' in column '
                        ~ c.name ~ ' of ' ~ ns.file ~ ' cannot be read as '
                        ~ kind ~ ', the type of that column in ' ~ model
                    ) }}
                {%- endfor -%}
                {%- do ours_select.append(
                    "cast(" ~ name ~ " as " ~ kind ~ ") as " ~ name
                ) -%}
                {%- do sas_select.append(
                    "cast(nullif(trim(" ~ raw ~ "), '') as " ~ kind ~ ")"
                    ~ " as " ~ name
                ) -%}
                {%- if kind == 'DOUBLE' -%}
                    {%- set digits = adapter.quote(
                        'matches_sas_decimals_written_in_' ~ c.name
                    ) -%}
                    {%- do decimals.append((name, digits)) -%}
                    {# The decimals SAS wrote, 1.5E-7 as 8: the table can
                       only be as exact as that. Named so that no SAS
                       column, at most 32 characters, can clash. #}
                    {%- set text = "upper(trim(" ~ raw ~ "))" -%}
                    {%- do sas_select.append(
                        "greatest(0, length(split_part(split_part(" ~ text
                        ~ ", 'E', 1), '.', 2)) - coalesce(try_cast("
                        ~ "split_part(" ~ text ~ ", 'E', 2) as integer), 0))"
                        ~ " as " ~ digits
                    ) -%}
                {%- else -%}
                    {%- do exact.append(name) -%}
                {%- endif -%}
            {%- endif -%}
        {%- endfor -%}
        {# Exact columns first, then decimals rounded, so float noise cannot
           swap two rows that agree everywhere else. #}
        {%- set sorted_by = [] -%}
        {%- for name in exact -%}
            {%- do sorted_by.append(name ~ ' nulls first') -%}
        {%- endfor -%}
        {%- for name, digits in decimals -%}
            {%- do sorted_by.append('round(' ~ name ~ ', 6) nulls first') -%}
        {%- endfor -%}
        {%- set ordered = sorted_by | join(', ') -%}
with ours as (

    select
        *,
        row_number() over (
            order by
            {{ ordered }}
        ) as matches_sas_row_number_not_a_sas_name
    from (
        select
        {{ ours_select | join(', ') }}
        from {{ model }}
    )

),

sas as (

    select
        *,
        row_number() over (
            order by
            {{ ordered }}
        ) as matches_sas_row_number_not_a_sas_name
    from (
        select
        {{ sas_select | join(', ') }}
        from {{ file_text }}
    )

)

select
    ours.matches_sas_row_number_not_a_sas_name as our_row,
    sas.matches_sas_row_number_not_a_sas_name as sas_row
from ours
full join sas
    on ours.matches_sas_row_number_not_a_sas_name
    = sas.matches_sas_row_number_not_a_sas_name
where
    ours.matches_sas_row_number_not_a_sas_name is null
    or sas.matches_sas_row_number_not_a_sas_name is null
    {% for name in exact -%}
    or ours.{{ name }} is distinct from sas.{{ name }}
    {% endfor -%}
    {% for name, digits in decimals -%}
    or (ours.{{ name }} is null) <> (sas.{{ name }} is null)
    or abs(ours.{{ name }} - sas.{{ name }}) > least(
        1e-9 * greatest(1, abs(sas.{{ name }})),
        greatest(
            0.5 * power(10, -sas.{{ digits }}),
            1e-13 * greatest(1, abs(sas.{{ name }}))
        )
    )
    {% endfor %}
    {%- endif -%}
{%- else -%}
select 1 as not_run where false
{%- endif -%}
{% endtest %}
