# SPDX-FileCopyrightText: Copyright (c) 2025-2026 XSigma
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 OR LicenseRef-Commercial

"""Tests for get_coverage() backend dispatch."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from coverage_tool import run_coverage
from coverage_tool.common import detect_compiler
from coverage_tool.html_report import HtmlGenerator


class TestGccReceivesSourceRoot(unittest.TestCase):
    """The GCC backend must get the source root, like Clang and MSVC do.

    Without it the HTML report cannot place files under their directories
    and lists every file flat in index.html.
    """

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        root = Path(self.temp_dir.name)
        self.build = root / "build"
        self.source = root / "src"
        self.build.mkdir()
        self.source.mkdir()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _run(self, compiler: str, backend: str) -> mock.MagicMock:
        with (
            mock.patch.object(run_coverage, backend, return_value=None) as gen,
            mock.patch.object(run_coverage, "discover_modules", return_value=["m"]),
        ):
            rc = run_coverage.get_coverage(
                compiler=compiler,
                build_folder=self.build,
                source_folder=self.source,
            )
        self.assertEqual(rc, 0)
        gen.assert_called_once()
        return gen

    def test_gcc_gets_resolved_source_root(self) -> None:
        gen = self._run("gcc", "gcc_generate_coverage")
        self.assertEqual(
            gen.call_args.kwargs.get("source_root"), str(self.source.resolve())
        )

    def test_clang_gets_same_source_root(self) -> None:
        gen = self._run("clang", "clang_generate_coverage")
        self.assertEqual(Path(gen.call_args.args[2]), self.source.resolve())

    def test_gcc_cli_gets_source_root(self) -> None:
        """The installed CLI applies the same source boundary as the API."""
        with (
            mock.patch.object(
                run_coverage, "get_project_root", return_value=self.source
            ),
            mock.patch.object(run_coverage, "discover_modules", return_value=["m"]),
            mock.patch.object(run_coverage, "gcc_generate_coverage") as generate,
            mock.patch.object(
                sys,
                "argv",
                [
                    "coverage-tool",
                    f"--build={self.build}",
                    "--compiler=gcc",
                    "--filter=.",
                ],
            ),
        ):
            run_coverage.main()
        self.assertEqual(generate.call_args.kwargs["source_root"], str(self.source))


class TestHierarchicalReport(unittest.TestCase):
    """With a source root the report keeps the directory tree."""

    def test_directory_pages_and_nested_file_pages(self) -> None:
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
                covered, uncovered
            )

            self.assertTrue((out / "include" / "core" / "a.h.html").exists())
            self.assertTrue((out / "src" / "b.cpp.html").exists())
            index = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="include/core/a.h.html"', index)
            self.assertNotIn('href="a.h.html"', index)

    def test_without_source_root_report_is_flat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "html"
            a = str(Path(tmp) / "repo" / "include" / "core" / "a.h")
            HtmlGenerator(out, "", preserve_hierarchy=True).generate_report(
                {a: {1}}, {a: set()}
            )
            index = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('href="a.h.html"', index)


class TestCmakeCompilerDetection(unittest.TestCase):
    """Route coverage according to the configured frontend, including Windows."""

    def test_compiler_metadata_and_frontends(self) -> None:
        """CMake compiler descriptors distinguish GNU and MSVC frontends."""
        cases = (
            ("/usr/bin/c++", "AppleClang", "GNU", "clang"),
            ("/usr/bin/c++", "GNU", "GNU", "gcc"),
            ("C:/LLVM/bin/clang-cl.exe", "Clang", "MSVC", "msvc"),
            ("C:/VS/bin/cl.exe", "MSVC", "MSVC", "msvc"),
            ("C:/LLVM/bin/clang++.exe", "Clang", "GNU", "clang"),
        )
        for compiler, identity, frontend, expected in cases:
            with self.subTest(compiler=compiler), tempfile.TemporaryDirectory() as tmp:
                build = Path(tmp)
                (build / "CMakeCache.txt").write_text(
                    f"CMAKE_CXX_COMPILER:FILEPATH={compiler}\n", encoding="utf-8"
                )
                metadata = build / "CMakeFiles/4.1.2/CMakeCXXCompiler.cmake"
                metadata.parent.mkdir(parents=True)
                metadata.write_text(
                    f'set(CMAKE_CXX_COMPILER_ID "{identity}")\n'
                    f'set(CMAKE_CXX_COMPILER_FRONTEND_VARIANT "{frontend}")\n',
                    encoding="utf-8",
                )
                self.assertEqual(detect_compiler(build), expected)

    def test_clang_cl_without_compiler_metadata_uses_msvc(self) -> None:
        """An explicit clang-cl path uses OpenCppCoverage without metadata."""
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            (build / "CMakeCache.txt").write_text(
                "CMAKE_CXX_COMPILER:FILEPATH=C:/LLVM/bin/clang-cl.exe\n"
                "CMAKE_CXX_COMPILER_ID:INTERNAL=Clang\n",
                encoding="utf-8",
            )
            self.assertEqual(detect_compiler(build), "msvc")


if __name__ == "__main__":
    unittest.main()
