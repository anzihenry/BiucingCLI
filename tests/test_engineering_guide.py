"""Generated engineering guides share one metadata-driven resource."""

import tempfile
import unittest
from pathlib import Path

from biucingcli.catalog import load_template, load_templates, templates_root
from biucingcli.engineering_guide import render_engineering_guide
from biucingcli.errors import InvalidTemplateError
from biucingcli.generation import build_generation_plan, execute_generation_plan
from biucingcli.models import CreateRequest


class EngineeringGuideTests(unittest.TestCase):
    def test_every_template_generates_the_shared_metadata_driven_guide(self):
        required_values = {
            "web-service": {"module_name": "example.com/demo"},
            "micro-service": {
                "module_name": "example.com/demo",
                "proto_package": "demo.v1",
            },
            "worker": {"module_name": "example.com/demo"},
            "apple": {"bundle_identifier": "com.example.demo"},
            "android": {"package_name": "com.example.demo"},
            "harmonyos": {"bundle_name": "com.example.demo"},
        }
        guides = []
        for definition in load_templates():
            with self.subTest(template=definition.name), tempfile.TemporaryDirectory() as tmp:
                request = CreateRequest(
                    definition.name, "demo", Path(tmp), required_values.get(definition.name, {})
                )
                plan = build_generation_plan(request, definition=definition)
                entries = [
                    entry for entry in plan.resources.entries if entry.output_path == "AGENTS.md"
                ]
                self.assertEqual(len(entries), 1)
                self.assertEqual(entries[0].layer, "shared")
                execute_generation_plan(plan)
                generated = (plan.target_dir / "AGENTS.md").read_text(encoding="utf-8")
                expected = render_engineering_guide(
                    entries[0].source.read_text(encoding="utf-8"), definition
                )
                self.assertEqual(generated, expected)
                self.assertIn(f"`{definition.name}` template metadata", generated)
                for command in definition.commands.values():
                    self.assertIn(f"`{command}`", generated)
                self.assertIn(definition.worktree.support_level, generated)
                for command in (*definition.worktree.diagnostics, *definition.worktree.cleanup):
                    self.assertIn(f"`{command}`", generated)
                self.assertIn("`README.md`", generated)
                self.assertIn("docs/guides/verification-matrix.md", generated)
                self.assertIn("biucing info <template> --json", generated)
                for heading in ("## SDLC", "## Approvals", "## Agent workflow"):
                    self.assertNotIn(heading, generated)
                guides.append(generated)
        self.assertEqual(len(set(guides)), len(guides))

    def test_command_table_is_aligned_for_markdown_formatters(self):
        definition = load_template("frontend")
        template = (templates_root() / "_shared/AGENTS.md").read_text(encoding="utf-8")
        lines = render_engineering_guide(template, definition).splitlines()
        start = lines.index("## Available commands") + 2
        end = lines.index("", start)
        table = lines[start:end]
        self.assertTrue(all(len(line) == len(table[0]) for line in table))
        self.assertEqual(table[1], "| ----------- | ---------------- |")

    def test_no_template_family_owns_a_divergent_guide_copy(self):
        root = templates_root()
        self.assertTrue((root / "_shared/AGENTS.md").is_file())
        self.assertEqual(list(root.glob("*/template/AGENTS.md")), [])
        self.assertEqual(list(root.glob("*/variants/*/template/AGENTS.md")), [])

    def test_unknown_shared_insertions_fail_as_template_errors(self):
        definition = load_template("frontend")
        with self.assertRaisesRegex(InvalidTemplateError, "unsupported insertion"):
            render_engineering_guide("[[BIUCING_UNKNOWN]]", definition)


if __name__ == "__main__":
    unittest.main()
