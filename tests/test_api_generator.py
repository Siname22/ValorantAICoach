"""The checked-in generator must preserve regional report methods."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest


def test_generated_report_methods_keep_optional_region(tmp_path):
    node = shutil.which("node.exe") or shutil.which("node")
    docker = os.getenv("VAC_NODE_DOCKER") == "1"
    if node is None and not docker:
        pytest.skip("Node runtime unavailable")
    root = Path(__file__).resolve().parents[1]
    spec = tmp_path / "openapi.json"
    spec.write_text(
        json.dumps(
            {
                "components": {
                    "schemas": {
                        "Synthetic": {
                            "type": "object",
                            "properties": {
                                "name": {
                                    "anyOf": [{"type": "string"}, {"type": "null"}]
                                }
                            },
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    output = tmp_path / "generated"
    env = os.environ.copy()
    env["VAC_OPENAPI_PATH"] = str(spec)
    env["VAC_API_OUTPUT_DIR"] = str(output)
    script = root / "frontend/web/scripts/generate-api.mjs"
    if docker:
        command = [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network=none",
            "-v",
            f"{script}:/generate-api.mjs:ro",
            "-v",
            f"{tmp_path}:/work",
            "-e",
            "VAC_OPENAPI_PATH=/work/openapi.json",
            "-e",
            "VAC_API_OUTPUT_DIR=/work/generated",
            "node:22-alpine",
            "node",
            "/generate-api.mjs",
        ]
    else:
        command = [node, str(script)]
    result = subprocess.run(
        command,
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
    assert "chat(body: Models.ChatRequest)" in client
    assert "getPlayer(gameName: string, tagLine: string, region?: string)" in client
    assert "getPlayerMatches(gameName: string, tagLine: string," in client
    assert "limit = 5, region?: string)" in client
    models = (output / "api-models.ts").read_text(encoding="utf-8")
    assert "name?: string | null;" in models
    assert "payload?: Record<string, unknown>;" in models
    assert "export type CoachingReportDetailResponse" in models
