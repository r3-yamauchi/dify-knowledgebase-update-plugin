# where: knowledgebase_update/tools/_context.py
# what: Typed container and helpers for knowledge base request context.
# why: Share context utilities across text and file ingestion tools.

from __future__ import annotations

import os
from typing import NamedTuple
from urllib.parse import urlparse


class KnowledgebaseRequestContext(NamedTuple):
    base_url: str
    dataset_base_url: str
    headers: dict[str, str]
    dataset_id: str
    api_origin: str


def derive_api_origin(base_url: str) -> str:
    stripped = base_url.rstrip("/")
    if stripped.endswith("/v1"):
        return stripped[:-3]
    return stripped


def filename_from_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    candidate = os.path.basename(parsed.path)
    return candidate or None
