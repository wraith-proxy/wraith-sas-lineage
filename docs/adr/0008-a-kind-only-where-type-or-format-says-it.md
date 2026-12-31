# A kind only where the type or the format says it

SAS stores a date, a time and an amount alike, as a number. Only the format
tells them apart. A contract that calls such a column `NUM` hides what it
means, and one that guesses is worse. So a column has a kind (text, number,
date, datetime or time) beside its data type, and only where a character type
or a known format states it.

- The data type stays what SAS stores. A date is a `NUM` of kind date.
- The formats that give a kind are one short list in
  `parser/column_kinds.py`. A format that is not in it gives none, and so does
  a number with no format.
- The name of a column is never evidence, however plain it looks.
- Two sources that state two kinds give none, and a Flag that names both.

## Considered Options

- One type field with the meaning in it: rejected because what SAS stores
  would be lost, and with it the reason for the kind.
- Number as the default for a `NUM` with no format: rejected because a date
  column whose format was never stated would become a number in the warehouse
  with no warning.
- Kinds from names such as `_DT` or `_DATE`: rejected because a wrong kind
  looks as sure as a right one.

## Consequences

Some columns have no kind, so no `physicalType`, and `modelgen schema` refuses
their contract until a person states the type. That is the wanted outcome: the
question is asked once instead of answered wrongly.
