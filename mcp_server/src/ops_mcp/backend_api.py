"""How the MCP tools talk to the backend. Read-only: there is only a GET."""

from __future__ import annotations

from typing import Any, Protocol

import httpx


class BackendError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class BackendAPI(Protocol):
    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any: ...


class HttpBackend:
    def __init__(self, base_url: str, timeout: float = 10) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, timeout=timeout)

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        try:
            r = await self._client.get(path, params=clean)
        except httpx.HTTPError as exc:
            raise BackendError(503, f"backend unreachable: {exc}") from exc
        if r.status_code >= 400:
            try:
                message = r.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                message = r.text
            raise BackendError(r.status_code, message)
        return r.json()

    async def aclose(self) -> None:
        await self._client.aclose()
