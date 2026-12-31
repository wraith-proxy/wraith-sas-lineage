# Invented programs

Each folder is one invented bus company program, with 10 to 20 input rows.
`code/` holds the SAS, `sas_check/input` its source tables and
`sas_check/expected` the table SAS would write for each target.

Every table in `sas_check/expected` was worked out by hand from the SAS
rules, by two workers who saw neither each other's answer nor our code. The
two answers agreed.

Never change an expected table to suit our output. If the table our code
builds and the expected one disagree, find out why from the SAS rules: either
our code is wrong, or the SAS rule has to be settled again and the expected
table worked out afresh by two workers who again see no answer and no code.
