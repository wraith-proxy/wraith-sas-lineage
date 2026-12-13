# Name-hashed identity over metadata object IDs

Tables, columns and jobs keep their name-hashed IDs as canonical identity
even when a SAS metadata object ID is available. Code- and log-only records
carry no object ID, so names are the only key every source shares, and
object IDs are scoped to one repository and change when objects are
promoted or re-imported (SAS 9.4 Metadata docs: an ID is
`Reposid.Objectid`, and a promoted copy gets a new one). The object ID is
kept as an attribute: a join hint and evidence. One name with two object
IDs, or one object ID with two names, raises a Flag instead of first-write
winning.

## Considered Options

- Object ID as primary key with names as fallback: rejected because it
  needs a second hash scheme plus a name crosswalk for code-only records,
  which is the name join with extra steps.
- Repository ID + object ID composite: rejected because the object ID
  already embeds the repository ID.

## Consequences

Remote librefs must hash their physical identity (server plus remote
libref after `slibref=` alias resolution), or two servers with the same
libref.name collide and one dataset under two librefs splits.
