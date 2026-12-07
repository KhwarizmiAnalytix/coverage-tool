"""Tests for generate_lcov_coverage(): files outside the source root are
dropped before the exclusion patterns run."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from coverage_tool import gcc_coverage


class TestLcovSourceRootFilter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.build = Path(self.temp_dir.name) / "build"
        self.source = Path(self.temp_dir.name) / "repo"
        self.build.mkdir()
        self.source.mkdir()
        self.commands: list[list[str]] = []

    def tearDown(self):
        self.temp_dir.cleanup()

    def _fake_lcov(self, extract_output: str = "SF:x\nend_of_record\n"):
        def run(cmd, **_kwargs):
            self.commands.append(cmd)
            output = Path(cmd[cmd.index("--output-file") + 1])
            output.write_text(extract_output if "--extract" in cmd
                              else "SF:x\nend_of_record\n")
            return mock.Mock(returncode=0, stdout="", stderr="")
        return run

    def _generate(self, source_root: str, **fake):
        with mock.patch.object(gcc_coverage, "_check_required_tools",
                               return_value=(True, [])), \
                mock.patch.object(gcc_coverage.subprocess, "run",
                                  side_effect=self._fake_lcov(**fake)):
            return gcc_coverage.generate_lcov_coverage(
                self.build, ["m"], output_format="html",
                source_root=source_root,
            )

    def _verbs(self) -> list[str]:
        verbs = ("--capture", "--extract", "--remove")
        return [next(a for a in c if a in verbs) for c in self.commands]

    def test_extracts_source_root_before_removing_exclusions(self):
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"):
            self._generate(str(self.source))
        self.assertEqual(self._verbs(), ["--capture", "--extract", "--remove"])
        extract, remove = self.commands[1], self.commands[2]
        self.assertIn(f"{self.source.resolve()}/*", extract)
        extract_output = extract[extract.index("--output-file") + 1]
        self.assertEqual(remove[2], extract_output)

    def test_build_tree_is_excluded(self):
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"):
            self._generate(str(self.source))
        remove = self.commands[2]
        self.assertIn(f"{self.build.resolve()}/*", remove)

    def test_without_source_root_only_exclusions_apply(self):
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"):
            self._generate("")
        self.assertEqual(self._verbs(), ["--capture", "--remove"])

    def test_nothing_under_source_root_is_an_error(self):
        with mock.patch.object(gcc_coverage, "_generate_html_from_lcov"), \
                self.assertRaisesRegex(RuntimeError, "source root"):
            self._generate(str(self.source), extract_output="")


if __name__ == "__main__":
    unittest.main()
