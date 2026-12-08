# SPDX-FileCopyrightText: Copyright (c) 2025-2026 XSigma
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 OR LicenseRef-Commercial

"""Tests for generate_lcov_coverage(): files outside the source root are
dropped before the exclusion patterns run."""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path
from typing import Any, Callable, Optional
from unittest import mock

from coverage_tool import gcc_coverage


class TestLcovSourceRootFilter(unittest.TestCase):
    """LCOV capture is limited to the source root and tolerates empty filters."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.build = Path(self.temp_dir.name) / "build"
        self.source = Path(self.temp_dir.name) / "repo"
        self.build.mkdir()
        self.source.mkdir()
        self.commands: list[list[str]] = []

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _fake_lcov(
        self, extract_output: Optional[str] = None
    ) -> Callable[..., mock.Mock]:
        capture_output = (
            f"SF:{self.source}/include/library.h\nend_of_record\n"
            f"SF:{self.build}/_deps/dependency.h\nend_of_record\n"
            f"SF:{self.source}/Testing/test.cpp\nend_of_record\n"
        )
        if extract_output is None:
            extract_output = capture_output

        def run(cmd: list[str], **_kwargs: object) -> mock.Mock:
            self.commands.append(cmd)
            output = Path(cmd[cmd.index("--output-file") + 1])
            output.write_text(extract_output if "--extract" in cmd else capture_output)
            return mock.Mock(returncode=0, stdout="", stderr="")

        return run

    def _generate(self, source_root: str, **fake: str) -> Optional[dict[str, Any]]:
        with (
            mock.patch.object(
                gcc_coverage, "_check_required_tools", return_value=(True, [])
            ),
            mock.patch.object(subprocess, "run", side_effect=self._fake_lcov(**fake)),
        ):
            return gcc_coverage.generate_lcov_coverage(
                self.build,
                ["m"],
                output_format="html",
                source_root=source_root,
            )

    def _verbs(self) -> list[str]:
        verbs = ("--capture", "--extract", "--remove")
        return [next(a for a in c if a in verbs) for c in self.commands]

    def test_extracts_source_root_before_removing_exclusions(self) -> None:
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"):
            self._generate(str(self.source))
        self.assertEqual(self._verbs(), ["--capture", "--extract", "--remove"])
        extract, remove = self.commands[1], self.commands[2]
        self.assertIn(f"{self.source.resolve()}/*", extract)
        extract_output = extract[extract.index("--output-file") + 1]
        self.assertEqual(remove[2], extract_output)

    def test_build_tree_is_excluded(self) -> None:
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"):
            self._generate(str(self.source))
        remove = self.commands[2]
        self.assertIn(f"{self.build}/*", remove)

    def test_without_source_root_only_exclusions_apply(self) -> None:
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"):
            self._generate("")
        self.assertEqual(self._verbs(), ["--capture", "--remove"])

    def test_nothing_under_source_root_is_an_error(self) -> None:
        with (
            mock.patch.object(gcc_coverage, "_generate_html_from_lcov"),
            self.assertRaisesRegex(RuntimeError, "source root"),
        ):
            self._generate(str(self.source), extract_output="")

    def test_unmatched_exclusions_are_not_sent_to_lcov(self) -> None:
        """Unmatched optional directories do not require suppressing errors."""
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"):
            self._generate(str(self.source))
        remove = self.commands[2]
        self.assertNotIn("/usr/*", remove)
        self.assertIn("*Testing*", remove)
        self.assertNotIn("unused", remove[remove.index("--ignore-errors") + 1])

    def test_no_matching_exclusions_keeps_captured_data(self) -> None:
        """A capture containing only library sources is retained unchanged."""
        content = f"SF:{self.source}/include/library.h\nend_of_record\n"
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"):
            self._generate(str(self.source), extract_output=content)
        self.assertEqual(self._verbs(), ["--capture", "--extract"])
        self.assertEqual((self.build / "coverage_filtered.info").read_text(), content)

    def test_lcov_failures_still_propagate(self) -> None:
        """Handling optional patterns never hides capture or filtering errors."""
        for action in ("--capture", "--extract", "--remove"):
            fake = self._fake_lcov()

            def fail_command(command: list[str], **kwargs: object) -> mock.Mock:
                if action in command:
                    return mock.Mock(returncode=1, stderr="corrupt coverage data")
                return fake(command, **kwargs)

            with (
                self.subTest(action=action),
                mock.patch.object(
                    gcc_coverage, "_check_required_tools", return_value=(True, [])
                ),
                mock.patch.object(subprocess, "run", side_effect=fail_command),
                self.assertRaisesRegex(RuntimeError, "corrupt coverage data"),
            ):
                gcc_coverage.generate_lcov_coverage(
                    self.build, ["m"], source_root=str(self.source)
                )


if __name__ == "__main__":
    unittest.main()
