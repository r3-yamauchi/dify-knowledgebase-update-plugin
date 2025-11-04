# where: knowledgebase_update/tools/update_tool.py
# what: Tool implementation for updating knowledge base documents with raw text.
# why: Provide a dedicated module exporting a single Tool subclass for loader compatibility.

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from dify_plugin.entities.tool import ToolInvokeMessage

from . import _base


class UpdateTool(_base.BaseKnowledgebaseTool):
    def _invoke(self, tool_parameters: dict[str, Any]) -> Generator[ToolInvokeMessage]:
        context = self._prepare_context(tool_parameters)
        document_id = self._normalize_optional_string(tool_parameters.get("document_id"))
        metadata = self._build_metadata(tool_parameters, require_name=document_id is None)

        text_content = tool_parameters.get("text")
        if not isinstance(text_content, str) or not text_content.strip():
            raise ValueError("text is required")
        metadata["text"] = text_content

        operation, url, document_id = self._determine_operation(
            context.dataset_base_url,
            context.headers,
            metadata.get("name"),
            document_id,
            create_path="/document/create-by-text",
            update_path_template="/documents/{document_id}/update-by-text",
        )

        response = self._request(
            "post",
            url,
            headers=context.headers,
            json=metadata,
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
