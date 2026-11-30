import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("entrypoint", ["app.main", "app.worker", "app.cli"])
def test_entrypoints_load_backend_dotenv_from_another_directory(tmp_path, entrypoint):
    backend = tmp_path / "backend"
    shutil.copytree(
        Path(__file__).resolve().parents[1] / "app",
        backend / "app",
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    storage = tmp_path / "storage"
    (backend / ".env").write_text(
        "APITEST_LLM_BASE_URL=http://127.0.0.1:9999/v1\n"
        "APITEST_LLM_MODEL=dotenv-model\n"
        "APITEST_LLM_API_KEY='test-key-${NOT_EXPANDED}'\n"
        f"APITEST_DATA_DIR='{storage.as_posix()}'\n",
        encoding="utf-8-sig",
    )
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / ".env").write_text("APITEST_UNTRUSTED_CWD=yes\n")
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("APITEST_") and key != "PYTHON_DOTENV_DISABLED"
    }
    environment["PYTHONPATH"] = str(backend)
    script = f"""
import importlib, os
importlib.import_module({entrypoint!r})
from app.adapters.llm import LLMConfig
from app.config import DATA_DIR
config = LLMConfig.from_env()
assert config.model == 'dotenv-model'
assert config.base_url == 'http://127.0.0.1:9999/v1'
assert os.environ['APITEST_LLM_API_KEY'] == 'test-key-${{NOT_EXPANDED}}'
assert DATA_DIR == __import__('pathlib').Path({str(storage)!r})
assert 'APITEST_UNTRUSTED_CWD' not in os.environ
"""

    def run_script():
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=elsewhere,
            env=environment,
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert result.returncode == 0, result.stderr

    run_script()
    environment["APITEST_LLM_MODEL"] = "operator-model"
    script = script.replace("config.model == 'dotenv-model'", "config.model == 'operator-model'")
    run_script()
