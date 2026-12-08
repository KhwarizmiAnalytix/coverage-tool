# SPDX-FileCopyrightText: Copyright (c) 2025-2026 XSigma
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 OR LicenseRef-Commercial

"""Output-format handling of the OpenCppCoverage report conversion."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from coverage_tool import msvc_coverage


class TestUnknownOutputFormat(unittest.TestCase):
    """An unrecognised format must behave like html-and-json."""

    def test_unknown_format_saves_the_real_summary(self) -> None:
        summary: dict[str, list[object]] = {"files": []}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (
                mock.patch.object(
                    msvc_coverage, "_generate_json_summary", return_value=summary
                ),
                mock.patch.object(msvc_coverage, "_save_json_report") as save,
                mock.patch.object(msvc_coverage, "_verify_html_report") as verify,
            ):
                result = msvc_coverage._generate_json_from_html(
                    root, root, output_format="bogus"
                )
        self.assertEqual(result, summary)
        save.assert_called_once_with(summary, root)
        verify.assert_called_once_with(root)


if __name__ == "__main__":
    unittest.main()
