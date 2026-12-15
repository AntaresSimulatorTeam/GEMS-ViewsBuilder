# Compatibility

!!! warning "Work in progress"
    This page is being written.

## YAML string values

For system, library, taxonomy, catalog, and view configuration files, scalar
values in fields declared as strings are read as text. For example, an unquoted
`no` is read as `"no"` and `001` as `"001"`; generated files need not quote
these values. Boolean and numeric fields retain their usual YAML interpretation,
as do fields that accept both numbers and strings. Explicit null values remain
null and must be allowed by the field's schema.
