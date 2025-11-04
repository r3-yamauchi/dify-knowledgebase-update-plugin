# where: knowledgebase_update/tools/_process_rules.py
# what: Process rule parsing and validation utilities for knowledge base ingestion.
# why: Keep BaseKnowledgebaseTool lean while enforcing consistent rule handling.

from __future__ import annotations

import json
from typing import Any

DEFAULT_INDEXING_TECHNIQUE = "high_quality"
DEFAULT_PROCESS_RULE = {"mode": "automatic"}


def resolve_indexing_technique(indexing_technique: Any) -> str:
    if indexing_technique is None:
        return DEFAULT_INDEXING_TECHNIQUE

    if isinstance(indexing_technique, str):
        stripped = indexing_technique.strip()
        if not stripped:
            return DEFAULT_INDEXING_TECHNIQUE
        return stripped

    raise ValueError("indexing_technique must be a string")


def load_process_rule(process_rule_raw: Any) -> dict[str, Any]:
    if process_rule_raw is None:
        process_rule = DEFAULT_PROCESS_RULE.copy()
        _validate_process_rule_structure(process_rule)
        return process_rule

    if not isinstance(process_rule_raw, str):
        raise ValueError("process_rule must be provided as a JSON string")

    process_rule_str = process_rule_raw.strip()
    if not process_rule_str:
        process_rule = DEFAULT_PROCESS_RULE.copy()
        _validate_process_rule_structure(process_rule)
        return process_rule

    process_rule = json.loads(process_rule_str)
    _validate_process_rule_structure(process_rule)
    return process_rule


def _validate_process_rule_structure(process_rule: dict[str, Any]):
    mode = process_rule.get("mode")
    if mode not in ["automatic", "custom", "hierarchical"]:
        raise ValueError(f"Invalid process_rule mode: {mode}")

    if mode in ["custom", "hierarchical"]:
        rules = process_rule.get("rules")
        if not rules:
            raise ValueError("Process rule rules is required for custom or hierarchical mode")

        _validate_pre_processing_rules(rules.get("pre_processing_rules"))
        _validate_segmentation_rules(rules.get("segmentation"), mode, rules.get("parent_mode"))


def _validate_pre_processing_rules(pre_processing_rules: list | None):
    if pre_processing_rules is None:
        raise ValueError("Process rule pre_processing_rules is required")
    for rule in pre_processing_rules:
        if not rule.get("id"):
            raise ValueError("Process rule pre_processing_rules id is required")
        if not isinstance(rule.get("enabled"), bool):
            raise ValueError("Process rule pre_processing_rules enabled is invalid, must be a boolean")


def _validate_segmentation_rules(segmentation: dict | None, mode: str, parent_mode: str | None):
    if segmentation is None:
        raise ValueError("Process rule segmentation is required")

    separator = segmentation.get("separator")
    if separator is None:
        raise ValueError("Process rule segmentation separator is required")
    if not isinstance(separator, str):
        raise ValueError("Process rule segmentation separator is invalid, must be a string")

    if not (mode == "hierarchical" and parent_mode == "full-doc"):
        max_tokens = segmentation.get("max_tokens")
        if max_tokens is None:
            raise ValueError("Process rule segmentation max_tokens is required")
        if not isinstance(max_tokens, int):
            raise ValueError("Process rule segmentation max_tokens is invalid, must be an integer")
