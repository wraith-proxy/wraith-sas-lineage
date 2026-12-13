"""Gitea issue tracker for agents: `uv run python docs/agents/gitea.py -h`.

Needs GITEA_API_URL (host only) and GITEA_TOKEN in the environment.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request

REPO = "thomaspeoples/wraith-sas-lineage"


def api(method, path, body=None):
    host = os.environ["GITEA_API_URL"].rstrip("/")
    req = urllib.request.Request(
        f"{host}/api/v1/repos/{REPO}{path}",
        None if body is None else json.dumps(body).encode(),
        method=method,
        headers={
            "Authorization": f"token {os.environ['GITEA_TOKEN']}",
            "Content-Type": "application/json",
            # The edge in front of Gitea 403s urllib's default User-Agent.
            "User-Agent": "curl/8",
        },
    )
    with urllib.request.urlopen(req) as resp:
        data = resp.read()
    return json.loads(data) if data else None


def tick(body, n):
    return re.sub(rf"- \[ \] #{n}\b", f"- [x] #{n}", body)


def open_issues():
    page = 1
    while batch := api(
        "GET", f"/issues?state=open&type=issues&limit=50&page={page}"
    ):
        yield from batch
        page += 1


def close(n, text):
    api("POST", f"/issues/{n}/comments", {"body": text})
    api("PATCH", f"/issues/{n}", {"state": "closed"})
    for parent in open_issues():
        ticked = tick(parent["body"], n)
        if ticked != parent["body"]:
            api("PATCH", f"/issues/{parent['number']}", {"body": ticked})
            print(f"ticked #{n} in #{parent['number']}")
    print(f"closed #{n}")


def text_arg(value):
    """`@path` reads the file, `-` reads stdin, anything else is literal."""
    if value == "-":
        return sys.stdin.read()
    if value.startswith("@"):
        with open(value[1:]) as f:
            return f.read()
    return value


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("open", help="list open issues")
    s = sub.add_parser("show", help="print one issue")
    s.add_argument("n", type=int)
    s = sub.add_parser("create", help="create an issue, print its number")
    s.add_argument("title")
    s.add_argument("body", type=text_arg, help="text, @file or -")
    s.add_argument("--blocked-by", type=int, nargs="*", default=[])
    s = sub.add_parser("comment", help="comment on an issue")
    s.add_argument("n", type=int)
    s.add_argument("body", type=text_arg, help="text, @file or -")
    s = sub.add_parser(
        "close", help="comment, close, tick its box in open parents"
    )
    s.add_argument("n", type=int)
    s.add_argument("body", type=text_arg, help="text, @file or -")
    s = sub.add_parser("reopen", help="comment and reopen an issue")
    s.add_argument("n", type=int)
    s.add_argument("body", type=text_arg, help="text, @file or -")
    s = sub.add_parser("block", help="mark N as blocked by BLOCKER")
    s.add_argument("n", type=int)
    s.add_argument("blocker", type=int)
    a = p.parse_args(argv)

    owner, repo = REPO.split("/")
    try:
        if a.cmd == "open":
            for i in sorted(open_issues(), key=lambda i: i["number"]):
                print(f"#{i['number']} {i['title']}")
        elif a.cmd == "show":
            i = api("GET", f"/issues/{a.n}")
            print(f"#{i['number']} [{i['state']}] {i['title']}\n\n{i['body']}")
        elif a.cmd == "create":
            i = api("POST", "/issues", {"title": a.title, "body": a.body})
            for b in a.blocked_by:
                api(
                    "POST",
                    f"/issues/{i['number']}/dependencies",
                    {"owner": owner, "repo": repo, "index": b},
                )
            print(i["number"])
        elif a.cmd == "comment":
            api("POST", f"/issues/{a.n}/comments", {"body": a.body})
        elif a.cmd == "close":
            close(a.n, a.body)
        elif a.cmd == "reopen":
            api("POST", f"/issues/{a.n}/comments", {"body": a.body})
            api("PATCH", f"/issues/{a.n}", {"state": "open"})
        elif a.cmd == "block":
            api(
                "POST",
                f"/issues/{a.n}/dependencies",
                {"owner": owner, "repo": repo, "index": a.blocker},
            )
    except urllib.error.HTTPError as e:
        sys.exit(f"{a.cmd} failed: HTTP {e.code} {e.read().decode()[:300]}")


if __name__ == "__main__":
    main()
