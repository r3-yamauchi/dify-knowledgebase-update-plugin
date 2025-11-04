# where: knowledgebase_update/tools/_base.py
# what: Shared helpers for Dify knowledge base ingestion tools.
# why: Reuse credential, metadata, and HTTP logic across text and file variants.

from __future__ import annotations

import atexit
import base64
import binascii
import json
import logging
from typing import Any, Mapping
from urllib.parse import urljoin

import httpx
from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage

from ._context import KnowledgebaseRequestContext, derive_api_origin, filename_from_url
from ._process_rules import load_process_rule, resolve_indexing_technique


logger = logging.getLogger(__name__)

DOC_FORM_OPTIONS = {"text_model", "hierarchical_model", "qa_model"}
DOC_LANGUAGE_OPTIONS = {"English", "Japanese", "Chinese"}

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RETRY_ATTEMPTS = 0


def _coerce_optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value)
        except ValueError as exc:  # pragma: no cover - validation path
            raise ValueError("timeout_seconds must be a number") from exc
    raise ValueError("timeout_seconds must be a number")  # pragma: no cover - defensive branch


def _coerce_optional_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError as exc:  # pragma: no cover - validation path
            raise ValueError("retry_attempts must be an integer") from exc
    raise ValueError("retry_attempts must be an integer")  # pragma: no cover - defensive branch

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_RETRY_ATTEMPTS = 0


class BaseKnowledgebaseTool(Tool):
    _HTTP_TIMEOUT = httpx.Timeout(DEFAULT_TIMEOUT_SECONDS)

    def _client(self) -> httpx.Client:
        self._ensure_runtime_config()
        client = getattr(self, "_http_client", None)
        if client is None:
            timeout = httpx.Timeout(self._http_timeout_seconds)
            client = httpx.Client(timeout=timeout)
            self._http_client = client
            if not getattr(self, "_http_client_registered", False):
                atexit.register(self._close_client)
                self._http_client_registered = True
        return client

    def _close_client(self) -> None:
        client = getattr(self, "_http_client", None)
        if client is not None:
            try:
                if hasattr(client, "close"):
                    client.close()
            except Exception:  # pragma: no cover - defensive logging
                logger.exception("Failed to close HTTP client")
            finally:
                self._http_client = None

    def __del__(self):  # pragma: no cover - best effort cleanup
        self._close_client()

    def _ensure_runtime_config(self, tool_parameters: Mapping[str, Any] | None = None) -> None:
        credentials = getattr(self.runtime, "credentials", {}) or {}

        if not hasattr(self, "_credential_timeout_seconds"):
            base_timeout = _coerce_optional_float(credentials.get("timeout_seconds"))
            if base_timeout is None:
                base_timeout = DEFAULT_TIMEOUT_SECONDS
            if base_timeout <= 0:
                raise ValueError("timeout_seconds must be greater than 0")
            self._credential_timeout_seconds = base_timeout

            base_retries = _coerce_optional_int(credentials.get("retry_attempts"))
            if base_retries is None:
                base_retries = DEFAULT_RETRY_ATTEMPTS
            if base_retries < 0:
                raise ValueError("retry_attempts cannot be negative")
            self._credential_retry_attempts = base_retries

        timeout_override = None
        retry_override = None
        if tool_parameters is not None:
            timeout_override = _coerce_optional_float(tool_parameters.get("timeout_seconds"))
            retry_override = _coerce_optional_int(tool_parameters.get("retry_attempts"))

        timeout = timeout_override if timeout_override is not None else self._credential_timeout_seconds
        retry_attempts = retry_override if retry_override is not None else self._credential_retry_attempts

        if timeout <= 0:
            raise ValueError("timeout_seconds must be greater than 0")
        if retry_attempts < 0:
            raise ValueError("retry_attempts cannot be negative")

        current_timeout = getattr(self, "_http_timeout_seconds", None)
        if current_timeout is not None and current_timeout != timeout:
            if hasattr(self, "_http_client") and self._http_client is not None:
                self._close_client()
        self._http_timeout_seconds = timeout
        self._retry_attempts = retry_attempts

    def _prepare_context(self, tool_parameters: Mapping[str, Any]) -> KnowledgebaseRequestContext:
        self._ensure_runtime_config(tool_parameters)
        api_uri = (self.runtime.credentials.get("api_uri") or "").strip()
        api_secret = (self.runtime.credentials.get("api_secret") or "").strip()
        dataset_id = (tool_parameters.get("dataset_id") or "").strip()

        if not api_uri or not api_secret:
            raise ValueError("api_uri and api_secret are required credentials")
        if not dataset_id:
            raise ValueError("dataset_id is required")

        base_url = api_uri.rstrip("/")
        headers = {
            "Authorization": f"Bearer {api_secret}",
            "Content-Type": "application/json",
        }

        return KnowledgebaseRequestContext(
            base_url=base_url,
            dataset_base_url=f"{base_url}/datasets/{dataset_id}",
            headers=headers,
            dataset_id=dataset_id,
            api_origin=derive_api_origin(base_url),
        )

    @staticmethod
    def _normalize_optional_string(value: Any) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped:
                return stripped
        return None

    def _build_metadata(
        self,
        tool_parameters: Mapping[str, Any],
        *,
        require_name: bool,
    ) -> dict[str, Any]:
        document_name = self._normalize_optional_string(tool_parameters.get("name"))
        if require_name and not document_name:
            raise ValueError("name is required")

        metadata: dict[str, Any] = {
            "indexing_technique": resolve_indexing_technique(tool_parameters.get("indexing_technique")),
        }

        if document_name:
            metadata["name"] = document_name

        doc_form = self._normalize_optional_string(tool_parameters.get("doc_form"))
        if doc_form and doc_form not in DOC_FORM_OPTIONS:
            raise ValueError(f"doc_form must be one of {sorted(DOC_FORM_OPTIONS)}")

        doc_language = self._normalize_optional_string(tool_parameters.get("doc_language"))
        if doc_language and doc_language not in DOC_LANGUAGE_OPTIONS:
            raise ValueError(f"doc_language must be one of {sorted(DOC_LANGUAGE_OPTIONS)}")

        if doc_form == "qa_model" and not doc_language:
            raise ValueError("doc_language is required when doc_form is set to qa_model")
        if doc_form != "qa_model" and doc_language:
            raise ValueError("doc_language can only be provided when doc_form is set to qa_model")

        if doc_form:
            metadata["doc_form"] = doc_form

        if doc_language:
            metadata["doc_language"] = doc_language

        try:
            process_rule = load_process_rule(tool_parameters.get("process_rule"))
            metadata["process_rule"] = process_rule
        except json.JSONDecodeError as error:
            raise ValueError(f"Invalid JSON format for process_rule: {error.msg}") from error
        except Exception as error:
            raise ValueError(f"Invalid process_rule: {error}") from error

        return metadata

    def _determine_operation(
        self,
        dataset_base_url: str,
        headers: dict[str, str],
        document_name: str | None,
        document_id: str | None,
        *,
        create_path: str,
        update_path_template: str,
    ) -> tuple[str, str, str | None]:
        if document_id:
            url = f"{dataset_base_url}{update_path_template.format(document_id=document_id)}"
            return "update", url, document_id

        document_id = None
        if document_name:
            document_id = self._find_document_id_by_name(dataset_base_url, headers, document_name)

        if document_id:
            url = f"{dataset_base_url}{update_path_template.format(document_id=document_id)}"
            return "update", url, document_id

        url = f"{dataset_base_url}{create_path}"
        return "create", url, None

    def _headers_for_multipart(self, headers: dict[str, str]) -> dict[str, str]:
        return {k: v for k, v in headers.items() if k.lower() != "content-type"}

    def _emit_text_message(self, text: str) -> ToolInvokeMessage:
        if not hasattr(self, "create_text_message"):
            raise RuntimeError("Tool does not support text messages")
        return self.create_text_message(text)

    @staticmethod
    def _format_summary(operation: str, document_id: str | None, dataset_id: str) -> str:
        action = "Created" if operation == "create" else "Updated"
        if document_id:
            return f"{action} document (id: {document_id}) in dataset {dataset_id}"
        return f"{action} document in dataset {dataset_id}"

    def _log_operation(self, *, operation: str, dataset_id: str, document_id: str | None) -> None:
        logger.info(
            "Knowledgebase %s succeeded",
            operation,
            extra={
                "dataset_id": dataset_id,
                "document_id": document_id,
                "tool": self.__class__.__name__,
            },
        )

    @staticmethod
    def _resolve_document_id(result: Any, fallback: str | None) -> str | None:
        def _valid(value: Any) -> bool:
            return isinstance(value, str) and bool(value.strip())

        def _search(node: Any) -> str | None:
            if isinstance(node, dict):
                for key in ("document_id", "id"):
                    candidate = node.get(key)
                    if _valid(candidate):
                        return str(candidate).strip()

                document = node.get("document")
                if isinstance(document, dict):
                    candidate = document.get("id")
                    if _valid(candidate):
                        return str(candidate).strip()

                for value in node.values():
                    found = _search(value)
                    if found:
                        return found
            elif isinstance(node, list):
                for item in node:
                    found = _search(item)
                    if found:
                        return found
            return None

        found = _search(result)
        return found or fallback

    def _find_document_id_by_name(self, dataset_base_url: str, headers: dict[str, str], document_name: str) -> str | None:
        normalized_name = document_name.strip()
        if not normalized_name:
            return None

        page = 1
        limit = 50
        while page <= 20:
            params = {"keyword": normalized_name, "limit": limit, "page": page}
            response = self._request(
                "get",
                f"{dataset_base_url}/documents",
                headers=headers,
                params=params,
                retry_on_status=True,
            )
            self._raise_for_status(response, "Failed to query existing documents")

            try:
                payload = response.json()
            except json.JSONDecodeError as error:
                raise RuntimeError(f"Unexpected response while searching documents: {error}") from error

            if not isinstance(payload, dict):
                return None

            documents = payload.get("data")
            if not isinstance(documents, list):
                return None

            for item in documents:
                if isinstance(item, dict) and isinstance(item.get("name"), str):
                    if item["name"].strip().lower() == normalized_name.lower():
                        doc_id = item.get("id")
                        if isinstance(doc_id, str) and doc_id:
                            return doc_id

            if not documents:
                break
            page += 1

        return None

    @staticmethod
    def _raise_for_status(response: httpx.Response, message: str) -> None:
        if 200 <= response.status_code < 300:
            return

        detail: str | None = None
        try:
            parsed = response.json()
            if isinstance(parsed, dict):
                detail = (
                    parsed.get("message")
                    or parsed.get("error")
                    or parsed.get("detail")
                )
        except json.JSONDecodeError:
            parsed = response.text
            if parsed:
                detail = parsed

        hints = {
            400: "Request rejected. Verify payload fields and formats.",
            401: "Authentication failed. Check api_secret and dataset permissions.",
            403: "Access denied. Ensure the API key allows knowledge base operations.",
            404: "Resource not found. Confirm dataset_id or document_id.",
            429: "Rate limited. Retry after a short delay.",
            500: "Server encountered an error. Try again later or contact support.",
        }
        hint = hints.get(response.status_code)

        parts = [f"{message}: HTTP {response.status_code}"]
        if hint:
            parts.append(hint)
        if detail:
            parts.append(detail)

        raise RuntimeError(" - ".join(parts))

    def _extract_file_payload(
        self,
        file_info: Any,
        context: KnowledgebaseRequestContext,
    ) -> tuple[str, str | None, bytes, bool]:
        if file_info is None:
            raise ValueError("file is required")

        serialized = self._serialize_file_info(file_info)
        file_bytes = self._resolve_file_bytes(serialized, context)
        explicit_name = (
            serialized.get("filename")
            or serialized.get("name")
            or filename_from_url(serialized.get("url"))
        )

        if explicit_name:
            file_name = explicit_name
            has_explicit_name = True
        else:
            file_name = "upload.bin"
            has_explicit_name = False

        mime_type = serialized.get("mime_type") or serialized.get("content_type")

        return file_name, mime_type, file_bytes, has_explicit_name

    @staticmethod
    def _serialize_file_info(file_info: Any) -> dict[str, Any]:
        if isinstance(file_info, dict):
            return dict(file_info)

        if hasattr(file_info, "model_dump"):
            return dict(file_info.model_dump())

        if hasattr(file_info, "__dict__"):
            return {k: v for k, v in vars(file_info).items() if not k.startswith("_")}

        raise ValueError("file parameter must be a mapping or Pydantic model")

    def _resolve_file_bytes(
        self,
        file_data: dict[str, Any],
        context: KnowledgebaseRequestContext,
    ) -> bytes:
        content = file_data.get("content") or file_data.get("data")
        if isinstance(content, bytes):
            return content
        if isinstance(content, str) and content:
            try:
                return base64.b64decode(content)
            except (binascii.Error, ValueError):
                return content.encode("utf-8")

        raw_url = file_data.get("url")
        headers = self._headers_for_multipart(context.headers)

        if raw_url:
            download_url = self._build_absolute_url(raw_url, context.api_origin)
            return self._download_file_content(download_url, headers)

        upload_file_id = file_data.get("upload_file_id")
        if upload_file_id:
            download_url = f"{context.api_origin}/files/{upload_file_id}/download"
            return self._download_file_content(download_url, headers)

        raise ValueError("file parameter does not contain content or download url")

    @staticmethod
    def _build_absolute_url(url: str, api_origin: str) -> str:
        if url.startswith("http://") or url.startswith("https://"):
            return url
        return urljoin(f"{api_origin}/", url.lstrip("/"))

    def _download_file_content(self, url: str, headers: dict[str, str]) -> bytes:
        response = self._request("get", url, headers=headers, retry_on_status=True)
        self._raise_for_status(response, "Failed to download file content")
        return response.content

    def _request(
        self,
        method: str,
        url: str,
        *,
        retry_on_status: bool,
        **kwargs: Any,
    ) -> httpx.Response:
        self._ensure_runtime_config()
        attempts = max(1, getattr(self, "_retry_attempts", DEFAULT_RETRY_ATTEMPTS) + 1)
        last_exc: Exception | None = None
        for attempt in range(attempts):
            try:
                response = getattr(self._client(), method)(url, **kwargs)
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt == attempts - 1:
                    raise
                logger.warning(
                    "Retrying %s %s (%s/%s) due to transport error: %s",
                    method.upper(),
                    url,
                    attempt + 1,
                    attempts,
                    exc,
                )
                continue

            if retry_on_status and 500 <= response.status_code < 600 and attempt < attempts - 1:
                logger.warning(
                    "Retrying %s %s (%s/%s) due to HTTP %s",
                    method.upper(),
                    url,
                    attempt + 1,
                    attempts,
                    response.status_code,
                )
                continue

            return response

        if last_exc:
            raise last_exc
        raise RuntimeError("Failed to execute HTTP request")
