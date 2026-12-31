{# The column list of a table the SAS reads whole (`select *`, `set`), with
   the text columns trimmed and NULL when blank. Read at build time. #}
{% macro trim_text_columns(relation) %}
    {%- if execute -%}
        {%- for c in adapter.get_columns_in_relation(relation) -%}
            {%- set name = adapter.quote(c.name) -%}
            {{ "nullif(rtrim(" ~ name ~ "), '') as " ~ name if c.is_string() else name }}
            {{- ', ' if not loop.last -}}
        {%- endfor -%}
    {%- else -%}
        *
    {%- endif -%}
{% endmacro %}
