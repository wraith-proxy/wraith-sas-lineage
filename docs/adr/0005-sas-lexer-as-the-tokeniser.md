# `sas-lexer` as the tokeniser

The translator reads SAS from tokens made by
[`sas-lexer`](https://github.com/mishamsk/sas-lexer), version 1.0.0 or later,
by Mike Perlov. It is a plain dependency in `pyproject.toml`, installed from
PyPI. `translator/tokens.py` is the only module that imports it. The
hidden channel is kept, because text such as `%str(...)` sits there.

The package describes itself as an "Ultra fast correct context-aware
'parsing' SAS code lexer". Splitting SAS into statements, past quotes,
comments and macro text, is what the translator needs first, and it is what
a pattern does badly. The lexer's repository also holds a large set of SAS
snippets in its tests. This repository uses them to check that both commands
finish on code written by others (`tests/fixtures/borrowed/sas-lexer`).

## Licence

The package metadata says `AGPL-3.0-or-later`. Its `LICENSE` is the GNU
Affero General Public License, version 3, of 19 November 2007. Two passages
of that text, quoted as they stand in the package:

> The GNU Affero General Public License is a free, copyleft license for
> software and other kinds of works, specifically designed to ensure
> cooperation with the community in the case of network server software.

> Notwithstanding any other provision of this License, if you modify the
> Program, your modified version must prominently offer all users
> interacting with it remotely through a computer network (if your version
> supports such interaction) an opportunity to receive the Corresponding
> Source of your version by providing access to the Corresponding Source
> from a network server at no charge, through some standard or customary
> means of facilitating copying of software.

(The first is the Preamble. The second is the first paragraph of section 13.)

This repository's own code is under the MIT licence, as `LICENSE` and
`pyproject.toml` already say. The choice was to take `sas-lexer` as a plain
dependency and to credit it, with its licence, in the README. This record
does not say what the AGPL means for anyone who copies, modifies or
redistributes the two together. The licence text above is what applies, and
the README tells readers to read it.

How it is handled in the repository:

- The lexer's code is not copied into this repository. It is installed as a
  dependency.
- The lexer's own test cases are kept under `tests/fixtures/borrowed/sas-lexer`
  with the AGPL `LICENSE`, the source repository, tag and commit, and the
  date taken (`SOURCE.md`). They are test data, never in the wheel or the
  sdist (the wheel holds `src/` only, and the sdist excludes
  `tests/fixtures/borrowed`).
- The README names the lexer, its author and its licence.

## Considered Options

- Write a tokeniser of our own, or keep to patterns: rejected because the
  DI parser's own patterns show the cost. One of them repeated a group inside
  a repeated group and hung on an unclosed bracket, and a `run;` inside
  `datalines4` text ended the block. Both were fixed by hand. A lexer built
  for the whole language and tested on it is less to maintain than a second
  one of ours.

## Consequences

Anyone who installs `wraith-sas-lineage` installs an AGPL-3.0-or-later
package with it. Anyone who redistributes this tool together with the lexer
has to read the lexer's licence. In the DI parser, `statement_walk.py`,
`builder.py`, `gap_finder.py`, `step_writes.py`, `user_reader.py`,
`report_tables.py` and `extractors/file_reader.py` use
`translator/statements.py`, and so the lexer,
where they split statements, and the translator reads hand-written code.
Cutting a program into steps (`blocks.py`) and the DATA step, PROC SQL and
other procedure extractors still work with patterns. Moving them onto the
lexer is not done.

If the licence ever becomes a problem, the lexer is behind one module,
`translator/tokens.py`, which makes `Tok` values. Replacing it means a new
module that gives the same tokens.
