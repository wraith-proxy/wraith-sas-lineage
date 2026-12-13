# Issue tracker: Gitea

Issues live in Gitea Issues for thomaspeoples/wraith-sas-lineage on
git.thomaspeoples.com. No `tea` CLI: use the REST API with curl.

## Operations

Run `uv run python docs/agents/gitea.py -h`: open, show, create (with
`--blocked-by`), comment, close, reopen, block. It handles auth, the
`/api/v1` prefix and the User-Agent the edge needs. `close` also ticks the
ticket's `- [ ] #n` box in every open parent, so a spec's checklist stays
true. Bodies take literal text, `@file` or `-` for stdin.

For anything it lacks, the raw API: base `$GITEA_API_URL/api/v1` (the env
var holds the host only), header `Authorization: token $GITEA_TOKEN`
(never echo it), prefix `/repos/thomaspeoples/wraith-sas-lineage`. Send a
`User-Agent` header from Python or the edge returns 403.

## Wayfinding operations

- **Map**: an issue labelled `wayfinder:map`.
- **Child ticket**: an issue labelled `wayfinder:<type>` whose body's first
  line is `Map: #<map>` (Gitea has no native sub-issues).
- **Find children**: list issues with any `wayfinder:` type label, keep
  those whose body starts `Map: #<map>`.
- **Blocking**: native dependencies. `POST /issues/{blocked}/dependencies`
  `{owner, repo, index: <blocker>}`; read with `GET /issues/{n}/dependencies`.
- **Frontier**: open children with no assignee whose dependencies are all
  closed; lowest number first.
- **Claim**: `PATCH /issues/{n}` `{assignees: ["thomaspeoples"]}` before work.
- **Resolve**: post the answer as a comment, close the issue, then append
  a gist and link to the map body's Decisions so far.
- **Research branches**: every commit on a `research/<name>` branch must
  end its message with `[skip ci]`. CI (`test.yml`) auto-merges any pushed
  branch that passes tests, which would merge the throwaway branch into
  main and cut a release.
