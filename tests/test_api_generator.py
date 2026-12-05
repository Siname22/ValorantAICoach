"""The checked-in generator must preserve regional report methods."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


def test_generated_report_methods_keep_optional_region(tmp_path):
    node = shutil.which("node.exe") or shutil.which("node")
    if node is None:
        pytest.skip("Node runtime unavailable")
    root = Path(__file__).resolve().parents[1]
    spec = tmp_path / "openapi.json"
    spec.write_text(json.dumps({"components": {"schemas": {}}}), encoding="utf-8")
    output = tmp_path / "generated"
    env = os.environ.copy()
    env["VAC_OPENAPI_PATH"] = str(spec)
    env["VAC_API_OUTPUT_DIR"] = str(output)
    result = subprocess.run(
        [node, str(root / "frontend/web/scripts/generate-api.mjs")],
        check=False,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    client = (output / "api-client.service.ts").read_text(encoding="utf-8")
    for method in (
        "getCoachingReports",
        "generateCoachingReport",
        "getPlayerProgression",
        "syncPlayer",
    ):
        start = client.index(f"  {method}(")
        end = client.index("\n  }", start)
        body = client[start:end]
        assert "region?: string" in body
        assert "params.set('region', region)" in body
        assert "{ params }" in body
    assert "getCoachingReport(gameName: string, tagLine: string," in client
    assert "reportId: string, region: string)" in client
