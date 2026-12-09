"""scripts/sonar_issues.py: the list of a pull request's issues, read through the web API."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts import sonar_issues

PROJECT = "github:1"
TWO_PAGES, PAST_ONE_PAGE, NO_TOKEN_STATUS = 2, 101, 2
_TOKEN, _SEVERITY, _PROPS, _UTF8 = "SONAR_TOKEN", "severity", "sonar-project.properties", "utf-8"


def _issue(path: str, line: int, rule: str, severity: str = "MAJOR") -> dict:
    return {
        "component": f"{PROJECT}:{path}",
        "line": line,
        "rule": f"python:{rule}",
        _SEVERITY: severity,
        "message": f"message {rule}",
    }


def test_the_url_asks_for_the_open_issues_of_the_pull_request_a_page_at_a_time() -> None:
    url = sonar_issues.issues_url("https://sonar.example/", PROJECT, "598", 2)

    assert url == (
        "https://sonar.example/api/issues/search?componentKeys=github%3A1&pullRequest=598"
        "&resolved=false&ps=100&p=2"
    )


def test_an_issue_reads_as_file_line_rule_message() -> None:
    assert sonar_issues.format_issue(_issue("ster/a.py", 7, "S1172"), PROJECT) == (
        "ster/a.py:7  python:S1172  message S1172"
    )


def test_an_issue_without_a_line_or_message_still_prints() -> None:
    assert sonar_issues.format_issue({"component": f"{PROJECT}:a.py"}, PROJECT) == "a.py:?  ?  "


def test_the_most_severe_issues_come_first_and_an_unknown_severity_last() -> None:
    issues = [_issue("a", 1, "x", "MINOR"), _issue("b", 1, "y", "BLOCKER"), {_SEVERITY: "odd"}]

    ranked = sorted(issues, key=sonar_issues.severity_rank)

    assert [i.get(_SEVERITY) for i in ranked] == ["BLOCKER", "MINOR", "odd"]


def test_every_page_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    pages = {
        1: {"issues": [_issue("a", 1, "x")] * 100, "total": 101},
        2: {"issues": [_issue("b", 2, "y")], "total": 101},
    }
    asked: list[str] = []

    def fake_fetch(url: str, token: str) -> dict:
        asked.append(url)
        return pages[int(url.rsplit("p=", 1)[1])]

    monkeypatch.setattr(sonar_issues, "fetch", fake_fetch)

    found = sonar_issues.all_issues("https://s", PROJECT, "1", "t")

    assert len(found) == PAST_ONE_PAGE and len(asked) == TWO_PAGES


def test_the_project_key_is_read_from_the_properties_file(tmp_path: Path) -> None:
    (tmp_path / _PROPS).write_text("a=b\nsonar.projectKey=github:42\n", encoding=_UTF8)

    assert sonar_issues.project_key(tmp_path) == "github:42"


def test_without_a_token_it_says_so_and_asks_nothing(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(_TOKEN, raising=False)

    assert sonar_issues.main(["598"]) == NO_TOKEN_STATUS
    assert _TOKEN in capsys.readouterr().err


def test_issues_are_printed_and_make_the_exit_status_one(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / _PROPS).write_text(f"sonar.projectKey={PROJECT}\n", encoding=_UTF8)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(_TOKEN, "t")
    monkeypatch.setattr(sonar_issues, "all_issues", lambda *_a: [_issue("ster/a.py", 3, "S1192")])

    assert sonar_issues.main(["598"]) == 1
    assert capsys.readouterr().out.splitlines() == [
        "ster/a.py:3  python:S1192  message S1192",
        "1 open issue(s) on pull request 598.",
    ]


def test_no_issues_is_a_clean_exit(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    (tmp_path / _PROPS).write_text(f"sonar.projectKey={PROJECT}\n", encoding=_UTF8)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(_TOKEN, "t")
    monkeypatch.setattr(sonar_issues, "all_issues", lambda *_a: [])

    assert sonar_issues.main(["598"]) == 0
    assert "0 open issue(s)" in capsys.readouterr().out
