"""List the SonarQube issues of a pull request, every one, ready to paste or to act on.

The dashboard is behind a login, so the issues are read through SonarQube's web API with a personal token
(My Account > Security > a *user* token; read access is enough). The token comes from the environment and is
never written anywhere:

    SONAR_TOKEN=... python3 scripts/sonar_issues.py 598
    ! SONAR_TOKEN=... python3 scripts/sonar_issues.py 598      # inside a Claude Code session: the list lands in it

Prints ``file:line  rule  message`` for each open issue on the PR's new code, most-severe first, and exits 1
when there are any. The host and the project key default to this repository's (``sonar-project.properties``).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

DEFAULT_HOST = "https://sonarqube.adeo.cloud"
_SEVERITY_ORDER = ("BLOCKER", "CRITICAL", "MAJOR", "MINOR", "INFO")
_PAGE = 100
_TIMEOUT = 30


def project_key(root: Path) -> str:
    """The ``sonar.projectKey`` of the repository at *root*."""
    for line in (root / "sonar-project.properties").read_text(encoding="utf-8").splitlines():
        if line.startswith("sonar.projectKey="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("no sonar.projectKey in sonar-project.properties")


def issues_url(host: str, project: str, pull_request: str, page: int) -> str:
    query = urllib.parse.urlencode(
        {
            "componentKeys": project,
            "pullRequest": pull_request,
            "resolved": "false",
            "ps": _PAGE,
            "p": page,
        }
    )
    return f"{host.rstrip('/')}/api/issues/search?{query}"


def fetch(url: str, token: str) -> dict:
    """One page of the web API's answer; the token is the user of a basic-auth header with no password."""
    auth = base64.b64encode(f"{token}:".encode()).decode()
    request = urllib.request.Request(url, headers={"Authorization": f"Basic {auth}"})
    with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:  # noqa: S310  # the host is ours
        return json.load(response)


def format_issue(issue: dict, project: str) -> str:
    """``file:line  rule  message`` for one issue."""
    path = issue.get("component", "").removeprefix(f"{project}:")
    return f"{path}:{issue.get('line', '?')}  {issue.get('rule', '?')}  {issue.get('message', '')}"


def severity_rank(issue: dict) -> int:
    severity = issue.get("severity", "INFO")
    return _SEVERITY_ORDER.index(severity) if severity in _SEVERITY_ORDER else len(_SEVERITY_ORDER)


def all_issues(host: str, project: str, pull_request: str, token: str) -> list[dict]:
    """Every open issue of the pull request, across pages."""
    found: list[dict] = []
    page = 1
    while True:
        data = fetch(issues_url(host, project, pull_request, page), token)
        found.extend(data.get("issues", []))
        if page * _PAGE >= data.get("total", 0):
            return found
        page += 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("pull_request", help="the pull request number")
    parser.add_argument("--host", default=os.environ.get("SONAR_URL", DEFAULT_HOST))
    args = parser.parse_args(argv)
    token = os.environ.get("SONAR_TOKEN")
    if not token:
        print("Set SONAR_TOKEN to a SonarQube user token (My Account > Security).", file=sys.stderr)
        return 2
    project = project_key(Path.cwd())
    issues = sorted(all_issues(args.host, project, args.pull_request, token), key=severity_rank)
    for issue in issues:
        print(format_issue(issue, project))
    print(f"{len(issues)} open issue(s) on pull request {args.pull_request}.")
    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
