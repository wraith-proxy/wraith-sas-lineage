{# The SAS functions that DuckDB and BigQuery spell differently. Each takes
   SQL text and gives SQL text. Where dbt has a macro for it, this one calls
   that. Bodies sit under `execute` so that SQLFluff, which has no `dbt` or
   `target`, still renders the model; it then sees the first argument. #}

{% macro sas_dateadd(unit, n, date) %}
    {%- if execute -%}
        {{ dbt.dateadd(unit, n, date) }}
    {%- else -%}
        {{ date }}
    {%- endif -%}
{% endmacro %}

{% macro sas_date_trunc(unit, date) %}
    {%- if execute -%}
        {{ dbt.date_trunc(unit, date) }}
    {%- else -%}
        {{ date }}
    {%- endif -%}
{% endmacro %}

{% macro sas_datediff(unit, first, second) %}
    {%- if execute -%}
        {{ dbt.datediff(first, second, unit) }}
    {%- else -%}
        {{ first }}
    {%- endif -%}
{% endmacro %}

{% macro sas_last_day(date, unit) %}
    {%- if execute -%}
        {{ dbt.last_day(date, unit) }}
    {%- else -%}
        {{ date }}
    {%- endif -%}
{% endmacro %}

{# The seconds since 1960 are not kept: a date is a date. A datetime is the
   warehouse's own timestamp. #}
{% macro sas_now() %}
    {%- if execute -%}
        {{ dbt.current_timestamp() }}
    {%- else -%}
        current_timestamp
    {%- endif -%}
{% endmacro %}

{# SAS counts Sunday as 1. #}
{% macro sas_weekday(date) %}
    {%- if execute and target.type == 'bigquery' -%}
        extract(dayofweek from {{ date }})
    {%- elif execute -%}
        (extract(dayofweek from {{ date }}) + 1)
    {%- else -%}
        {{ date }}
    {%- endif -%}
{% endmacro %}

{# SAS's week(d, 'u'): the week of the year, Sunday first, the days before
   the first Sunday in week 0. BigQuery's week is the same; DuckDB's %U is. #}
{% macro sas_week(date) %}
    {%- if execute and target.type == 'bigquery' -%}
        extract(week from {{ date }})
    {%- elif execute -%}
        cast(strftime({{ date }}, '%U') as integer)
    {%- else -%}
        {{ date }}
    {%- endif -%}
{% endmacro %}

{# A date that does not exist is missing. #}
{% macro sas_mdy(month, day, year) %}
    {%- if execute and target.type == 'bigquery' -%}
        safe.date({{ year }}, {{ month }}, {{ day }})
    {%- elif execute -%}
        try(make_date({{ year }}, {{ month }}, {{ day }}))
    {%- else -%}
        {{ year }}
    {%- endif -%}
{% endmacro %}

{# Text that does not fit the format is missing. #}
{% macro sas_parse_date(text, format) %}
    {%- if execute and target.type == 'bigquery' -%}
        safe.parse_date({{ format }}, {{ text }})
    {%- elif execute -%}
        cast(try_strptime({{ text }}, {{ format }}) as date)
    {%- else -%}
        {{ text }}
    {%- endif -%}
{% endmacro %}

{% macro sas_format_date(date, format) %}
    {%- if execute and target.type == 'bigquery' -%}
        format_date({{ format }}, {{ date }})
    {%- elif execute -%}
        strftime({{ date }}, {{ format }})
    {%- else -%}
        {{ date }}
    {%- endif -%}
{% endmacro %}

{# SAS's ROUND takes a value that is a half in decimal for a half, though the
   double is a hair under it (1.005 / 0.01 is 100.49999999999999). The value
   in units is pushed away from zero by an allowance that grows with its
   size, 1e-15 of it, and never more than 0.01, before it is rounded to the
   nearest whole number, halves away from zero on both warehouses. A unit
   below 1 whose inverse is whole multiplies by that inverse and divides
   by it after, which stores the cleanest double. #}
{% macro sas_round(x, unit='1') %}
    {%- set u = unit | float -%}
    {%- if u == 1 -%}
        {%- set y = '(' ~ x ~ ')' -%}
        {%- set back = '' -%}
    {%- elif u < 1 and (1 / u) == (1 / u) | int -%}
        {%- set inverse = ((1 / u) | int) ~ '.0' -%}
        {%- set y = '(' ~ x ~ ') * ' ~ inverse -%}
        {%- set back = ' / ' ~ inverse -%}
    {%- else -%}
        {%- set y = '(' ~ x ~ ') / ' ~ unit -%}
        {%- set back = ' * ' ~ unit -%}
    {%- endif -%}
    {%- set y = '(' ~ y ~ ')' -%}
    round({{ y }} + sign({{ y }}) * least(abs({{ y }}) * 1e-15, 0.01)){{ back }}
{%- endmacro %}

{# Text that is not a number is missing. #}
{% macro sas_to_number(text) %}
    {%- if execute -%}
        {{ dbt.safe_cast(text, dbt.type_float()) }}
    {%- else -%}
        {{ text }}
    {%- endif -%}
{% endmacro %}

{# The n-th word, from the right where n is negative; `words` is a regular
   expression for one word. A word that is not there is NULL. #}
{% macro sas_scan(text, n, words) %}
    {%- if execute and target.type == 'bigquery' -%}
        {%- set found = 'regexp_extract_all(' ~ text ~ ', ' ~ words ~ ')' -%}
        {%- if n | int > 0 -%}
            {{ found }}[safe_offset({{ (n | int) - 1 }})]
        {%- else -%}
            {{ found }}[safe_offset(array_length({{ found }}) - {{ -(n | int) }})]
        {%- endif -%}
    {%- elif execute -%}
        list_extract(regexp_extract_all({{ text }}, {{ words }}), {{ n }})
    {%- else -%}
        {{ text }}
    {%- endif -%}
{% endmacro %}

{# Types, written with dbt's own. #}
{% macro sas_float() %}
    {%- if execute -%}{{ dbt.type_float() }}{%- else -%}double{%- endif -%}
{% endmacro %}

{% macro sas_string() %}
    {%- if execute -%}{{ dbt.type_string() }}{%- else -%}text{%- endif -%}
{% endmacro %}

{% macro sas_int() %}
    {%- if execute -%}{{ dbt.type_int() }}{%- else -%}integer{%- endif -%}
{% endmacro %}

{% macro sas_timestamp() %}
    {%- if execute -%}
        {{ dbt.type_timestamp() }}
    {%- else -%}
        timestamp
    {%- endif -%}
{% endmacro %}

{# What sqlglot prints the same for both warehouses though only one has it, or
   prints with another keyword. Each is written after a `*` or between two
   queries. Without `execute` (SQLFluff) they give DuckDB's form, which
   SQLFluff reads.

   `* exclude (a)` on DuckDB is `* except (a)` on BigQuery, "SELECT * EXCEPT"
   in "Query syntax", https://docs.cloud.google.com/bigquery/docs/reference/
   standard-sql/query-syntax #}
{% macro sas_exclude(columns) %}
    {%- if execute and target.type == 'bigquery' -%}
        except ({{ columns }})
    {%- else -%}
        exclude ({{ columns }})
    {%- endif -%}
{% endmacro %}

{# `* rename (a as b)` is DuckDB's; BigQuery has no rename, so the column is
   left out of the star and added again, which puts it after the other
   columns. `pairs` is a list of [old, new] names; `qualifier` is the table
   of a `t.*`. #}
{% macro sas_rename(pairs, qualifier='') %}
    {%- if execute and target.type == 'bigquery' -%}
        {%- set prefix = qualifier ~ '.' if qualifier else '' -%}
        except ({{ pairs | map(attribute=0) | join(', ') }}),
        {%- for pair in pairs %} {{ prefix }}{{ pair[0] }} as {{ pair[1] }}
            {{- ',' if not loop.last }}
        {%- endfor -%}
    {%- else -%}
        rename (
        {%- for pair in pairs -%}
            {{ pair[0] }} as {{ pair[1] }}{{ ', ' if not loop.last }}
        {%- endfor -%}
        )
    {%- endif -%}
{% endmacro %}

{# `union all by name` stacks columns by name on both. BigQuery wants the
   columns to be the same in both queries unless a mode comes first, and
   `full outer` gives DuckDB's: every column of both, NULL where one lacks
   it ("Set operators", "BY NAME or CORRESPONDING", same page as above). #}
{% macro sas_by_name_side() -%}
    {%- if execute and target.type == 'bigquery' -%}full outer{%- endif -%}
{%- endmacro %}
