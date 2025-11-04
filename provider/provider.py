# where: knowledgebase_update/provider/provider.py
# what: Validates provider credentials for the knowledgebase update tools.
# why: Ensure API URI and secret can access the datasets endpoint before allowing usage.

from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx
from dify_plugin import ToolProvider
from dify_plugin.errors.tool import ToolProviderCredentialValidationError


def _normalize_api_uri(raw_uri: str) -> str:
    trimmed = (raw_uri or "").strip()
    if not trimmed:
        raise ToolProviderCredentialValidationError("api_uri is required")

    parsed = urlparse(trimmed if "://" in trimmed else f"https://{trimmed}")
    if not parsed.scheme or not parsed.netloc or " " in parsed.netloc:
        raise ToolProviderCredentialValidationError("api_uri must include a valid host (e.g. https://api.dify.ai/v1)")

    if parsed.scheme not in {"https", "http"}:
        raise ToolProviderCredentialValidationError("api_uri scheme must be http or https")

    normalized = trimmed if "://" in trimmed else f"https://{trimmed}"
    return normalized.rstrip("/")


def _parse_timeout(raw_timeout: Any) -> float:
    if raw_timeout in (None, ""):
        return 30.0
    try:
        value = float(raw_timeout)
    except (TypeError, ValueError) as exc:  # pragma: no cover - validation path
        raise ToolProviderCredentialValidationError("timeout_seconds must be a number") from exc
    if value <= 0:
        raise ToolProviderCredentialValidationError("timeout_seconds must be greater than 0")
    return value


def _parse_retry_attempts(raw_attempts: Any) -> int:
    if raw_attempts in (None, ""):
        return 0
    try:
        value = int(raw_attempts)
    except (TypeError, ValueError) as exc:  # pragma: no cover - validation path
        raise ToolProviderCredentialValidationError("retry_attempts must be an integer") from exc
    if value < 0:
        raise ToolProviderCredentialValidationError("retry_attempts cannot be negative")
    return value


class KnowledgeProvider(ToolProvider):
    def _validate_credentials(self, credentials: dict[str, Any]) -> None:
        api_secret = (credentials.get("api_secret") or "").strip()
        if not api_secret:
            raise ToolProviderCredentialValidationError("api_secret is required")

        api_uri = _normalize_api_uri(credentials.get("api_uri", ""))
        timeout_value = _parse_timeout(credentials.get("timeout_seconds"))
        _parse_retry_attempts(credentials.get("retry_attempts"))

        headers = {"Authorization": f"Bearer {api_secret}", "Accept": "application/json"}
        timeout = httpx.Timeout(connect=timeout_value, read=timeout_value, write=timeout_value, pool=None)

        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                res = client.get(f"{api_uri}/datasets", headers=headers)
        except httpx.HTTPError as exc:
            raise ToolProviderCredentialValidationError(
                f"Failed to reach API endpoint: {exc!s}"
            ) from exc

        if res.status_code == 200:
            return

        hint = {
            401: "Authentication failed. Verify that the API secret is correct.",
            403: "Access denied. Ensure the API key has dataset permissions.",
            404: "Endpoint not found. Confirm that the api_uri includes the /v1 suffix.",
        }.get(res.status_code)

        detail = res.text.strip() or None
        message_parts = [f"API responded with HTTP {res.status_code}"]
        if hint:
            message_parts.append(hint)
        if detail:
            message_parts.append(detail)

        raise ToolProviderCredentialValidationError(" - ".join(message_parts))
