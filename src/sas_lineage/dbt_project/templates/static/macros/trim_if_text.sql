{# SAS pads text with trailing blanks, and a blank text is missing, which is
   NULL here. Selects a column, trimmed and NULL when blank, only if the
   warehouse says it is text: for columns the SAS never proves either way. #}
{% macro trim_if_text(relation, column, quoted=false) %}
    {%- set name = quote_name(column) if quoted else column -%}
    {%- if execute -%}
        {%- set ns = namespace(text=false) -%}
        {%- for c in adapter.get_columns_in_relation(relation) -%}
            {%- if c.name | lower == column | lower and c.is_string() -%}
                {%- set ns.text = true -%}
            {%- endif -%}
        {%- endfor -%}
        {{ "nullif(rtrim(" ~ name ~ "), '') as " ~ name if ns.text else name }}
    {%- else -%}
        {{ name }}
    {%- endif -%}
{% endmacro %}
