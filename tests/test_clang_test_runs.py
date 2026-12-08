# SPDX-FileCopyrightText: Copyright (c) 2025-2026 XSigma
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 OR LicenseRef-Commercial

"""Tests for prepare_llvm_coverage(): which test binaries run, and which
objects llvm-cov is given."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any, Callable
from unittest import mock

from coverage_tool import clang_coverage


def _ctest_entry(
    exe: Path, labels: list[str], cwd: Path | None = None
) -> dict[str, Any]:
    return {
        "command": [str(exe), "--gtest_filter=Some.Case"],
        "cwd": str(cwd) if cwd else None,
        "labels": labels,
    }


class TestPrepareLlvmCoverage(unittest.TestCase):
    """Which binaries and profiles prepare_llvm_coverage collects for a module."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.build = Path(self.temp_dir.name)
        (self.build / "bin").mkdir()
        self.binaries = self.build / "binaries.list"
        self.profraws = self.build / "profraw.list"
        self.binaries.write_text("")
        self.profraws.write_text("")
        self.ran: list[str] = []

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _exe(self, name: str) -> Path:
        exe = self.build / "bin" / name
        exe.write_text("")
        return exe

    def _fake_run(self, writes_profile: bool = True) -> Callable[..., mock.Mock]:
        def run(
            cmd: list[str], env: dict[str, str] | None = None, **_kwargs: object
        ) -> mock.Mock:
            self.ran.append(cmd[0])
            if writes_profile:
                assert env is not None
                Path(env["LLVM_PROFILE_FILE"]).write_text("profile")
            return mock.Mock(returncode=0, stdout="", stderr="")

        return run

    def _prepare(
        self,
        ctest_tests: dict[str, dict[str, Any]],
        library: str | None = None,
        writes_profile: bool = True,
    ) -> bool:
        with (
            mock.patch.object(clang_coverage, "find_library", return_value=library),
            mock.patch.object(
                subprocess,
                "run",
                side_effect=self._fake_run(writes_profile),
            ),
        ):
            return clang_coverage.prepare_llvm_coverage(
                self.build, "Mod", str(self.binaries), str(self.profraws), ctest_tests
            )

    def _objects(self) -> list[str]:
        return self.binaries.read_text().split()

    def test_static_build_uses_test_executable_without_library(self) -> None:
        exe = self._exe("ModCxxTests")
        ok = self._prepare({"t": _ctest_entry(exe, ["Mod"])}, library=None)
        self.assertTrue(ok)
        self.assertEqual(self._objects(), [f"-object={exe}"])
        self.assertEqual(len(self.profraws.read_text().split()), 1)

    def test_every_labelled_binary_runs_once(self) -> None:
        first = self._exe("TestAlpha")
        second = self._exe("TestBeta")
        other = self._exe("OtherTests")
        tests = {
            "Alpha.One": _ctest_entry(first, ["Mod"]),
            "Alpha.Two": _ctest_entry(first, ["Mod"]),
            "Beta.One": _ctest_entry(second, ["Mod"]),
            "Other.One": _ctest_entry(other, ["Other"]),
        }
        self.assertTrue(self._prepare(tests))
        self.assertEqual(self.ran, [str(first), str(second)])
        self.assertEqual(self._objects(), [f"-object={first}", f"-object={second}"])
        profiles = self.profraws.read_text().split()
        self.assertEqual(
            [Path(p).name for p in profiles], ["TestAlpha.profraw", "TestBeta.profraw"]
        )

    def test_shared_library_is_listed_before_executables(self) -> None:
        exe = self._exe("ModCxxTests")
        lib = str(self.build / "lib" / "libMod.dylib")
        self.assertTrue(self._prepare({"t": _ctest_entry(exe, ["Mod"])}, library=lib))
        self.assertEqual(self._objects(), [f"-object={lib}", f"-object={exe}"])

    def test_unlabelled_test_matched_by_name_keeps_configured_profile_name(
        self,
    ) -> None:
        exe = self._exe("ModCxxTests")
        self.assertTrue(self._prepare({"ModCxxTests": _ctest_entry(exe, [])}))
        self.assertEqual(
            Path(self.profraws.read_text().strip()).name, "ModCxxTests.profraw"
        )

    def test_binary_without_instrumentation_is_reported_as_failure(self) -> None:
        exe = self._exe("ModCxxTests")
        ok = self._prepare({"t": _ctest_entry(exe, ["Mod"])}, writes_profile=False)
        self.assertFalse(ok)
        self.assertEqual(self._objects(), [])
        self.assertEqual(self.profraws.read_text(), "")

    def test_missing_executable_is_skipped(self) -> None:
        missing = self.build / "bin" / "ModCxxTests"
        self.assertFalse(self._prepare({"t": _ctest_entry(missing, ["Mod"])}))
        self.assertEqual(self.ran, [])


class TestBuildTreeIsIgnored(unittest.TestCase):
    """Fetched dependencies under the build tree (_deps/googletest) are
    instrumented in a static build; they must not reach the report."""

    def test_regex_matches_only_files_under_the_build_dir(self) -> None:
        import re

        regexes = clang_coverage._build_dir_regexes(Path("/work/build"))

        def ignored(path: str) -> bool:
            return any(re.search(r, path) for r in regexes)

        self.assertTrue(ignored("/work/build/_deps/googletest-src/gtest.cc"))
        self.assertFalse(ignored("/work/build2/x.cc"))
        self.assertFalse(ignored("/other/work/build/x.cc"))
        self.assertFalse(ignored("/work/src/x.cc"))

    def test_export_receives_build_dir_and_configured_regexes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            with (
                mock.patch.object(
                    clang_coverage, "discover_tests_via_ctest", return_value={}
                ),
                mock.patch.object(
                    clang_coverage, "prepare_llvm_coverage", side_effect=self._prepare
                ),
                mock.patch.object(subprocess, "run"),
                mock.patch.object(
                    clang_coverage, "_resolve_llvm_tool", return_value="llvm-profdata"
                ),
                mock.patch.object(
                    clang_coverage, "_generate_json_export", return_value=None
                ) as export,
            ):
                clang_coverage.generate_llvm_coverage(
                    build, ["Mod"], build, llvm_ignore_regex=["cfg"]
                )
        ignore = export.call_args.args[4]
        self.assertEqual(ignore[0], "cfg")
        self.assertIn(clang_coverage._build_dir_regexes(build)[0], ignore)

    @staticmethod
    def _prepare(
        build_dir: Path,
        module: str,
        binaries: str,
        profraws: str,
        ctest_tests: dict[str, dict[str, Any]],
    ) -> bool:
        Path(binaries).write_text("-object=exe\n")
        Path(profraws).write_text("p.profraw\n")
        return True


if __name__ == "__main__":
    unittest.main()
