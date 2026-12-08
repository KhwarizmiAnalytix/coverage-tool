# SPDX-FileCopyrightText: Copyright (c) 2025-2026 XSigma
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0 OR LicenseRef-Commercial

"""Exercise real GCC/lcov compatibility in the dedicated CI toolchain matrix."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from coverage_tool.gcc_coverage import generate_lcov_coverage


@pytest.mark.skipif(
    not os.environ.get("COVERAGE_TEST_CXX"),
    reason="Run in the GCC integration job with an explicit compiler/gcov pair",
)
def test_real_capture_with_unmatched_optional_exclusions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A standalone build with no fetched dependencies still produces coverage."""
    compiler = os.environ["COVERAGE_TEST_CXX"]
    gcov = os.environ["COVERAGE_TEST_GCOV"]
    for tool in (compiler, gcov, "lcov", "genhtml"):
        assert shutil.which(tool), f"Missing integration tool: {tool}"
    source = tmp_path / "repo"
    build = source / "build"
    tools = tmp_path / "tools"
    build.mkdir(parents=True)
    tools.mkdir()
    gcov_path = shutil.which(gcov)
    assert gcov_path is not None
    (tools / "gcov").symlink_to(Path(gcov_path))
    monkeypatch.setenv("PATH", str(tools) + os.pathsep + os.environ["PATH"])
    code = source / "library.cpp"
    code.write_text(
        "int classify(int x) {\n"
        "    if (x > 0) return 1;\n"
        "    return -1;\n"
        "}\n"
        "int main() { return classify(1) == 1 ? 0 : 1; }\n",
        encoding="utf-8",
    )
    executable = build / "test-library"
    subprocess.run(
        [compiler, "--coverage", "-O0", "-g", str(code), "-o", str(executable)],
        cwd=build,
        check=True,
    )
    subprocess.run([str(executable)], cwd=build, check=True)
    summary = generate_lcov_coverage(
        build, ["library"], output_format="html-and-json", source_root=str(source)
    )
    assert summary is not None
    assert summary["summary"]["line_coverage"]["total"] > 0
    assert 0 < summary["summary"]["line_coverage"]["percent"] < 100
    filtered = (build / "coverage_filtered.info").read_text(encoding="utf-8")
    assert f"SF:{code}" in filtered
    assert (build / "coverage_report" / "html" / "index.html").is_file()
