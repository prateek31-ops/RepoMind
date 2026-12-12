"""Check repository documentation without application dependencies."""

import os
import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = (
    "AGENTS.md",
    "README.md",
    "PLAN.md",
    "PROGRESS.md",
    "docs/PROJECT_SPEC.md",
    "docs/ARCHITECTURE.md",
    "docs/DATABASE_DESIGN.md",
    "docs/API_CONTRACTS.md",
    "docs/TESTING.md",
    "docs/SECURITY.md",
    "docs/DEPLOYMENT.md",
    "docs/decisions/README.md",
)
DOCUMENTS = sorted((*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")))


class DocumentationTests(unittest.TestCase):
    def test_required_documents(self) -> None:
        for name in REQUIRED:
            with self.subTest(name=name):
                self.assertIn(ROOT / name, DOCUMENTS)
                self.assertTrue((ROOT / name).read_text("utf-8").strip())
        self.assertTrue(list((ROOT / "docs/decisions").glob("[0-9]*.md")))

    def test_layout(self) -> None:
        for directory in (
            "backend/src/repomind",
            "backend/migrations",
            "backend/tests",
            "web/src",
            "web/e2e",
            "infra",
            "evals/datasets",
            "evals/runners",
        ):
            with self.subTest(directory=directory):
                self.assertTrue((ROOT / directory).is_dir())

    def test_local_document_links(self) -> None:
        paths = {path.relative_to(ROOT).as_posix() for path in DOCUMENTS}
        for document in DOCUMENTS:
            for link in re.findall(r"\]\(([^)\s]+)\)", document.read_text("utf-8")):
                target = urlsplit(link)
                if target.scheme or not target.path:
                    continue
                with self.subTest(document=document.name, link=link):
                    relative = document.parent.relative_to(ROOT) / unquote(target.path)
                    normalized = Path(os.path.normpath(relative))
                    destination = ROOT / normalized
                    self.assertTrue(destination.resolve().is_relative_to(ROOT))
                    self.assertTrue(destination.is_file())
                    if normalized.suffix == ".md":
                        self.assertIn(normalized.as_posix(), paths)

    def test_markdown_hygiene(self) -> None:
        for document in DOCUMENTS:
            with self.subTest(document=document.name):
                content = document.read_text("utf-8")
                self.assertTrue(content.startswith("# "))
                self.assertTrue(content.endswith("\n"))
                self.assertNotRegex(content, r"(?m)[ \t]+$")
                self.assertEqual(len(re.findall(r"(?m)^```", content)) % 2, 0)

    def test_phase_gates(self) -> None:
        plan = (ROOT / "PLAN.md").read_text("utf-8")
        phases = re.findall(r"(?m)^## Phase (\d+) ", plan)
        self.assertEqual([int(number) for number in phases], list(range(11)))
        for section in plan.split("\n## Phase ")[1:]:
            self.assertIn("\n- ", section)
