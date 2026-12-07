"""Tests for get_coverage() backend dispatch."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from coverage_tool import run_coverage
from coverage_tool.html_report import HtmlGenerator


class TestGccReceivesSourceRoot(unittest.TestCase):
    """The GCC backend must get the source root, like Clang and MSVC do.

    Without it the HTML report cannot place files under their directories
    and lists every file flat in index.html.
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.build = root / "build"
        self.source = root / "src"
        self.build.mkdir()
        self.source.mkdir()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run(self, compiler: str, backend: str) -> mock.MagicMock:
        with mock.patch.object(run_coverage, backend, return_value=None) as gen, \
                mock.patch.object(run_coverage, "discover_modules", return_value=["m"]):
            rc = run_coverage.get_coverage(
                compiler=compiler,
                build_folder=self.build,
                source_folder=self.source,
            )
        self.assertEqual(rc, 0)
        gen.assert_called_once()
        return gen

    def test_gcc_gets_resolved_source_root(self):
        gen = self._run("gcc", "gcc_generate_coverage")
        self.assertEqual(gen.call_args.kwargs.get("source_root"),
                         str(self.source.resolve()))

    def test_clang_gets_same_source_root(self):
        gen = self._run("clang", "clang_generate_coverage")
        self.assertEqual(Path(gen.call_args.args[2]), self.source.resolve())


class TestHierarchicalReport(unittest.TestCase):
    """With a source root the report keeps the directory tree."""

    def test_directory_pages_and_nested_file_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            out = Path(tmp) / "html"
            a = str(root / "include" / "core" / "a.h")
            b = str(root / "src" / "b.cpp")
            for path in (a, b):  # file pages are only written for real files
                Path(path).parent.mkdir(parents=True, exist_ok=True)
                Path(path).write_text("x\ny\nz\n", encoding="utf-8")
            covered = {a: {1, 2}, b: {1}}
            uncovered = {a: {3}, b: set()}

            HtmlGenerator(out, str(root), preserve_hierarchy=True).generate_report(
                covered, uncovered)

            self.assertTrue((out / "include" / "core" / "a.h.html").exists())
            self.assertTrue((out / "src" / "b.cpp.html").exists())
            index = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="include/core/a.h.html"', index)
            self.assertNotIn('href="a.h.html"', index)

    def test_without_source_root_report_is_flat(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "html"
            a = str(Path(tmp) / "repo" / "include" / "core" / "a.h")
            HtmlGenerator(out, "", preserve_hierarchy=True).generate_report(
                {a: {1}}, {a: set()})
            index = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="a.h.html"', index)


if __name__ == "__main__":
    unittest.main()
