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


def _markdown_table(headers: tuple[str, ...], rows: list[tuple[str, str]]) -> str:
    """Render a padded Markdown table so generated docs pass Prettier checks."""
    widths = [max(len(cell) for cell in column) for column in zip(headers, *rows, strict=True)]

    def format_row(cells: tuple[str, ...]) -> str:
        cells_with_widths = zip(cells, widths, strict=True)
        return "| " + " | ".join(cell.ljust(width) for cell, width in cells_with_widths) + " |"

    separator = "| " + " | ".join("-" * width for width in widths) + " |"
    return "\n".join([format_row(headers), separator, *(format_row(row) for row in rows)])


def render_engineering_guide(template: str, definition: TemplateDefinition) -> str:
    """Populate the shared guide without deriving lifecycle or workflow state."""
    command_rows = [
        (f"`{name}`", f"`{definition.commands[name]}`") for name in sorted(definition.commands)
    ]
    command_table = _markdown_table(("Capability", "Command"), command_rows)
    verification_steps = "\n".join(
        f"- `{definition.commands[name]}`: {guidance}"
        for name, guidance in _VERIFICATION_GUIDANCE.items()
    )
    replacements = {
        "[[BIUCING_TEMPLATE_NAME]]": definition.name,
        "[[BIUCING_COMMAND_TABLE]]": command_table,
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
