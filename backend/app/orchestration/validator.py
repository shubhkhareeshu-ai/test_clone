"""Workflow DAG definition validation (cycles, dependencies, step schema)."""

from collections import deque
from typing import Any

from app.core.exceptions import AppError

VALID_STEP_TYPES = {"agent", "human_approval"}
VALID_QUEUE_CLASSES = {"general", "intelligence", "media", "analytics"}


def validate_workflow_definition(definition: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate workflow JSON DAG and return normalized step list."""
    steps = definition.get("steps")
    if not isinstance(steps, list) or not steps:
        raise AppError("INVALID_WORKFLOW_DAG", "Workflow definition must contain a non-empty 'steps' list.")

    seen_keys: set[str] = set()
    normalized: list[dict[str, Any]] = []
    deps_map: dict[str, list[str]] = {}

    for idx, raw in enumerate(steps):
        if not isinstance(raw, dict):
            raise AppError("INVALID_WORKFLOW_DAG", f"Step at index {idx} must be an object.")
        key = str(raw.get("key", "")).strip()
        if not key:
            raise AppError("INVALID_WORKFLOW_DAG", f"Step at index {idx} is missing 'key'.")
        if key in seen_keys:
            raise AppError("INVALID_WORKFLOW_DAG", f"Duplicate step key '{key}'.")
        seen_keys.add(key)

        step_type = str(raw.get("type", "agent"))
        if step_type not in VALID_STEP_TYPES:
            raise AppError("INVALID_WORKFLOW_DAG", f"Unsupported step type '{step_type}' on '{key}'.")

        agent_id = raw.get("agent")
        if step_type == "agent" and not agent_id:
            raise AppError("INVALID_WORKFLOW_DAG", f"Agent step '{key}' must specify 'agent'.")

        queue_class = str(raw.get("queue_class", "general"))
        if queue_class not in VALID_QUEUE_CLASSES:
            raise AppError("INVALID_WORKFLOW_DAG", f"Unsupported queue_class '{queue_class}' on '{key}'.")

        depends_on = raw.get("depends_on", [])
        if not isinstance(depends_on, list) or not all(isinstance(d, str) for d in depends_on):
            raise AppError("INVALID_WORKFLOW_DAG", f"'depends_on' on '{key}' must be a list of strings.")

        max_attempts = int(raw.get("max_attempts", 3))
        if max_attempts < 1 or max_attempts > 10:
            raise AppError("INVALID_WORKFLOW_DAG", f"'max_attempts' on '{key}' must be between 1 and 10.")

        deps_map[key] = list(depends_on)
        normalized.append(
            {
                "key": key,
                "type": step_type,
                "agent": agent_id,
                "queue_class": queue_class,
                "depends_on": list(depends_on),
                "condition": raw.get("condition"),
                "max_attempts": max_attempts,
            }
        )

    # Verify all referenced dependencies exist.
    for key, deps in deps_map.items():
        for dep in deps:
            if dep not in seen_keys:
                raise AppError(
                    "INVALID_WORKFLOW_DAG",
                    f"Step '{key}' depends on unknown step '{dep}'.",
                )
            if dep == key:
                raise AppError("INVALID_WORKFLOW_DAG", f"Step '{key}' cannot depend on itself.")

    # Detect cycles via Kahn's topological sort.
    in_degree: dict[str, int] = {k: len(deps) for k, deps in deps_map.items()}
    reverse_edges: dict[str, list[str]] = {k: [] for k in seen_keys}
    for key, deps in deps_map.items():
        for dep in deps:
            reverse_edges[dep].append(key)

    queue = deque([k for k, deg in in_degree.items() if deg == 0])
    visited = 0
    while queue:
        node = queue.popleft()
        visited += 1
        for child in reverse_edges[node]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                queue.append(child)

    if visited != len(seen_keys):
        raise AppError("INVALID_WORKFLOW_DAG", "Workflow definition contains a dependency cycle.")

    return normalized
