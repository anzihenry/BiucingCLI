"""Render the shared engineering guide from template metadata only."""

from __future__ import annotations

import re

from biucingcli.errors import InvalidTemplateError
from biucingcli.models import TemplateDefinition


_UNRESOLVED_INSERTION = re.compile(r"\[\[BIUCING_[A-Z0-9_]+\]\]")
_VERIFICATION_GUIDANCE = {
    "doctor": "Check local tools and project configuration before investigating failures.",
    "lint": "Run static analysis and resolve reported engineering issues.",
    "test": "Run the template's automated tests.",
    "verify": "Run the complete local verification gate, including its build checks.",
}


def render_engineering_guide(template: str, definition: TemplateDefinition) -> str:
    """Populate the shared guide without deriving lifecycle or workflow state."""
    command_rows = "\n".join(
        f"| `{name}` | `{definition.commands[name]}` |" for name in sorted(definition.commands)
    )
    verification_steps = "\n".join(
        f"- `{definition.commands[name]}`: {guidance}"
        for name, guidance in _VERIFICATION_GUIDANCE.items()
    )
    replacements = {
        "[[BIUCING_TEMPLATE_NAME]]": definition.name,
        "[[BIUCING_COMMAND_ROWS]]": command_rows,
        "[[BIUCING_VERIFICATION_STEPS]]": verification_steps,
        "[[BIUCING_WORKTREE_SUPPORT]]": definition.worktree.support_level,
        "[[BIUCING_WORKTREE_DIMENSIONS]]": ", ".join(
            f"`{dimension}`" for dimension in definition.worktree.isolation_dimensions
        ),
        "[[BIUCING_WORKTREE_DIAGNOSTICS]]": "\n".join(
            f"  - `{command}`" for command in definition.worktree.diagnostics
        ),
        "[[BIUCING_WORKTREE_CLEANUP]]": "\n".join(
            f"  - `{command}`" for command in definition.worktree.cleanup
        ),
    }
    rendered = template
    for token, value in replacements.items():
        rendered = rendered.replace(token, value)
    unresolved = _UNRESOLVED_INSERTION.search(rendered)
    if unresolved is not None:
        raise InvalidTemplateError(
            f"shared engineering guide contains an unsupported insertion: {unresolved.group()}"
        )
    return rendered
