# where: knowledgebase_update/tools/upload_tool.py
# what: Tool implementation for uploading files into the knowledge base.
# why: Expose file ingestion as a standalone Tool subclass for plugin loading.

from __future__ import annotations

import json
import os
from collections.abc import Generator
from typing import Any

from dify_plugin.entities.tool import ToolInvokeMessage

from . import _base


class UploadTool(_base.BaseKnowledgebaseTool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        context = self._prepare_context(tool_parameters)
        document_id = self._normalize_optional_string(tool_parameters.get("document_id"))
        metadata = self._build_metadata(tool_parameters, require_name=False)
        provided_name = self._normalize_optional_string(tool_parameters.get("name"))
        if provided_name:
            metadata["name"] = provided_name

        file_name, mime_type, file_bytes, inferred_name = self._extract_file_payload(
            tool_parameters.get("file"), context
        )

        if "name" not in metadata:
            if inferred_name:
                metadata["name"] = file_name
            else:
                raise ValueError("name is required when file metadata does not include a name or filename")

        operation, url, document_id = self._determine_operation(
            context.dataset_base_url,
            context.headers,
            metadata.get("name"),
            document_id,
            create_path="/document/create-by-file",
            update_path_template="/documents/{document_id}/update-by-file",
        )

        upload_filename = file_name
        if provided_name:
            trimmed = provided_name.strip()
            if "." in trimmed.strip(".") and not trimmed.endswith("."):
                upload_filename = trimmed
            else:
                base_name = trimmed
                _, ext = os.path.splitext(file_name)
                if ext and not base_name.lower().endswith(ext.lower()):
                    upload_filename = f"{base_name}{ext}"
                else:
                    upload_filename = base_name

        files = {
            "data": (None, json.dumps(metadata, ensure_ascii=False), "text/plain"),
            "file": (upload_filename, file_bytes, mime_type or "application/octet-stream"),
        }

        response = self._request(
            "post",
            url,
            headers=self._headers_for_multipart(context.headers),
            files=files,
            retry_on_status=True,
        )
        self._raise_for_status(response, f"Failed to {operation} document")

        result = response.json()
        resolved_document_id = self._resolve_document_id(result, document_id)
        if isinstance(result, dict):
            result.setdefault("operation", operation)
            document_payload: dict[str, Any] = result.setdefault("document", {})  # type: ignore[assignment]
            if resolved_document_id:
                document_payload.setdefault("id", resolved_document_id)
                result.setdefault("document_id", resolved_document_id)
            document_name = metadata.get("name")
            if document_name:
                document_payload.setdefault("name", document_name)

        self._log_operation(
            operation=operation,
            dataset_id=context.dataset_id,
            document_id=resolved_document_id,
        )

        summary = self._format_summary(
            operation=operation,
            document_id=resolved_document_id,
            dataset_id=context.dataset_id,
        )
        yield self._emit_text_message(summary)
        yield self.create_json_message(result)
