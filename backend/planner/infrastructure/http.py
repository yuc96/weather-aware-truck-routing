"""HTTP helper with a timeout and one retry on transient failures.

Adapters decide what a 4xx body means. Transport errors and 429/5xx are retried
once, then raised as UpstreamError with a provider slug the API can show safely.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import httpx

from planner.application.errors import UpstreamError

_RETRY_STATUSES = {429, 500, 502, 503, 504}


@dataclass(frozen=True)
class HttpResult:
    status: int
    data: object | None
    text: str


class HttpClient:
    def __init__(self, *, timeout: float, retries: int, user_agent: str) -> None:
        self._retries = retries
        self._client = httpx.Client(
            timeout=httpx.Timeout(timeout),
            headers={"User-Agent": user_agent, "Accept": "application/json"},
            follow_redirects=True,
        )

    def close(self) -> None:
        self._client.close()

    def get_json(
        self,
        url: str,
        *,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        provider: str,
    ) -> HttpResult:
        return self._request("GET", url, provider=provider, params=params, headers=headers)

    def post_json(
        self,
        url: str,
        *,
        body: object,
        headers: dict[str, str] | None = None,
        provider: str,
    ) -> HttpResult:
        return self._request("POST", url, provider=provider, json=body, headers=headers)

    def _request(self, method: str, url: str, *, provider: str, **kwargs: object) -> HttpResult:
        attempts = self._retries + 1
        last_error: Exception | None = None
        for attempt in range(attempts):
            try:
                response = self._client.request(method, url, **kwargs)  # type: ignore[arg-type]
            except httpx.HTTPError as exc:
                last_error = exc
                if attempt + 1 == attempts:
                    break
                time.sleep(0.35 * (attempt + 1))
                continue
            if response.status_code in _RETRY_STATUSES and attempt + 1 < attempts:
                time.sleep(0.35 * (attempt + 1))
                last_error = UpstreamError(
                    f"Upstream returned HTTP {response.status_code}.",
                    provider=provider,
                )
                continue
            data: object | None
            try:
                data = response.json()
            except ValueError:
                data = None
            return HttpResult(status=response.status_code, data=data, text=response.text[:500])
        raise UpstreamError(
            "The request to an upstream service failed.",
            provider=provider,
        ) from last_error
