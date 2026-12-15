from __future__ import annotations

from factory.catalog import SessionRecord, catalog
from factory.examples.polling_live_status import merge_session_status
from factory.pull_requests import (
    collect_vendor_pull_requests,
    parse_github_pull_request_url,
    pull_request_catalog_id,
    vendor_pull_request_to_catalog_raw,
)


def test_parse_github_pull_request_url() -> None:
    parsed = parse_github_pull_request_url("https://github.com/example/repo/pull/42")
    assert parsed == ("example/repo", 42)
    assert parse_github_pull_request_url("https://example.com/nope") is None


def test_vendor_pull_request_to_catalog_raw_maps_blueprint_fields() -> None:
    raw = vendor_pull_request_to_catalog_raw(
        {
            "url": "https://github.com/acme/widgets/pull/3",
            "title": "Fix widgets",
            "status": "open",
            "source_branch": "fix",
            "target_branch": "main",
            "created_at": "2024-01-02T00:00:00Z",
        }
    )
    assert raw is not None
    assert raw["catalog_id"] == pull_request_catalog_id("github", "acme/widgets", 3)
    assert raw["provider"] == "github"
    assert raw["repository"] == "acme/widgets"
    assert raw["number"] == 3
    assert raw["url"] == "https://github.com/acme/widgets/pull/3"
    assert raw["provider_status"] == "open"
    assert raw["source_branch"] == "fix"
    assert raw["target_branch"] == "main"
    assert raw["created_at"] == "2024-01-02T00:00:00Z"
    assert raw["title"] == "Fix widgets"


def test_collect_vendor_pull_requests_from_session_row() -> None:
    rows = collect_vendor_pull_requests(
        {
            "pull_requests": [{"url": "https://github.com/a/b/pull/1"}],
            "pull_request_urls": ["https://github.com/a/c/pull/2"],
            "artifacts": {"pr_url": "https://github.com/a/d/pull/3"},
        }
    )
    assert len(rows) == 3


def test_merge_session_status_upserts_pull_requests_and_session_urls() -> None:
    catalog.reset()
    session = SessionRecord(
        id="sess_1",
        title="Run",
        url="http://localhost/sessions/sess_1",
        agent_id="example-worker",
        model="mock",
        prompt="p",
    )
    catalog.upsert_session(session)
    merge_session_status(
        session,
        {
            "pull_requests": [
                {
                    "url": "https://github.com/example/repo/pull/9",
                    "title": "Example PR",
                    "status": "open",
                    "source_branch": "feature",
                }
            ]
        },
    )
    assert session.pull_request_urls == ["https://github.com/example/repo/pull/9"]
    assert catalog.list_pull_requests()[0]["catalog_id"] == "github:example/repo#9"
