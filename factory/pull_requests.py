from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

PROVIDER_GITHUB = "github"
DEFAULT_PROVIDER_STATUS = "open"
GITHUB_PULL_PATH = re.compile(r"^/([^/]+/[^/]+)/pull/(\d+)/?$")

SessionPullRequestVendor = dict[str, Any]


def pull_request_catalog_id(provider: str, repository: str, number: int) -> str:
    return f"{provider}:{repository}#{number}"


def parse_github_pull_request_url(url: str) -> tuple[str, int] | None:
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower().removeprefix("www.")
    if host != "github.com":
        return None
    match = GITHUB_PULL_PATH.match(parsed.path or "")
    if match is None:
        return None
    repository = match.group(1)
    number = int(match.group(2))
    return repository, number


def collect_vendor_pull_requests(
    vendor_row: dict[str, Any],
) -> list[SessionPullRequestVendor]:
    items: list[SessionPullRequestVendor] = []
    nested = vendor_row.get("pull_requests")
    if isinstance(nested, list):
        for entry in nested:
            if isinstance(entry, dict):
                items.append(entry)
    urls = vendor_row.get("pull_request_urls")
    if isinstance(urls, list):
        for url in urls:
            if isinstance(url, str) and url:
                items.append({"url": url})
    artifacts = vendor_row.get("artifacts")
    if isinstance(artifacts, dict):
        pr_url = artifacts.get("pr_url")
        if isinstance(pr_url, str) and pr_url:
            items.append({"url": pr_url})
    return items


def vendor_pull_request_to_catalog_raw(
    vendor: SessionPullRequestVendor,
) -> dict[str, Any] | None:
    result: dict[str, Any] | None = None
    url = vendor.get("url")
    if isinstance(url, str) and url:
        provider = vendor.get("provider")
        if not isinstance(provider, str) or not provider:
            provider = PROVIDER_GITHUB

        repository = vendor.get("repository") or vendor.get("repo")
        number_value = vendor.get("number")
        parsed = parse_github_pull_request_url(url)
        if parsed is not None:
            if not isinstance(repository, str) or not repository:
                repository = parsed[0]
            if not isinstance(number_value, int):
                number_value = parsed[1]
            provider = PROVIDER_GITHUB

        number: int | None = None
        if isinstance(number_value, int):
            number = number_value
        elif number_value is not None:
            try:
                number = int(str(number_value))
            except (TypeError, ValueError):
                number = None

        if isinstance(repository, str) and repository and number is not None:
            status = vendor.get("provider_status") or vendor.get("status")
            if not isinstance(status, str) or not status:
                status = DEFAULT_PROVIDER_STATUS

            title = vendor.get("title")
            if not isinstance(title, str) or not title:
                title = f"PR #{number}"

            source_branch = vendor.get("source_branch") or vendor.get("branch")
            if not isinstance(source_branch, str):
                source_branch = None
            target_branch = vendor.get("target_branch")
            if not isinstance(target_branch, str):
                target_branch = None
            created_at = vendor.get("created_at") or vendor.get("created")
            if not isinstance(created_at, str):
                created_at = None

            catalog_id = pull_request_catalog_id(provider, repository, number)
            result = {
                "catalog_id": catalog_id,
                "title": title,
                "provider": provider,
                "repository": repository,
                "number": number,
                "url": url,
                "provider_status": status,
                "source_branch": source_branch,
                "target_branch": target_branch,
                "created_at": created_at,
            }
    return result


def sync_session_pull_requests(
    store: dict[str, dict[str, Any]],
    session_pull_request_urls: list[str],
    vendor_row: dict[str, Any],
) -> list[dict[str, Any]]:
    synced: list[dict[str, Any]] = []
    seen_urls: set[str] = set(session_pull_request_urls)
    for vendor_pr in collect_vendor_pull_requests(vendor_row):
        raw = vendor_pull_request_to_catalog_raw(vendor_pr)
        if raw is None:
            continue
        store[raw["catalog_id"]] = raw
        synced.append(raw)
        url = raw["url"]
        if url not in seen_urls:
            session_pull_request_urls.append(url)
            seen_urls.add(url)
    return synced
