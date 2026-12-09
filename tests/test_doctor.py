import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from orion import doctor, ui
from orion.config import Config
from orion.main import main, parse_args

_CLEAR_ENV = (
    "ORION_PROVIDER",
    "DEEPSEEK_API_KEY",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "OLLAMA_API_KEY",
    "OBSIDIAN_VAULT",
    "WORKSPACE",
    "ORION_HISTORY",
)


@pytest.fixture
def isolated_env(monkeypatch, tmp_path):
    """Isolate filesystem paths and env vars from the developer's machine."""
    for name in _CLEAR_ENV:
        monkeypatch.delenv(name, raising=False)

    project_dir = tmp_path / "project"
    home_dir = tmp_path / "home"
    vault_dir = tmp_path / "vault"
    workspace_dir = tmp_path / "workspace"
    history_dir = tmp_path / "history"

    for d in (project_dir, home_dir, vault_dir, workspace_dir, history_dir):
        d.mkdir(parents=True)

    monkeypatch.setattr(Path, "cwd", lambda: project_dir)
    monkeypatch.setattr(Path, "home", lambda: home_dir)

    return SimpleNamespace(
        project_dir=project_dir,
        home_dir=home_dir,
        vault_dir=vault_dir,
        workspace_dir=workspace_dir,
        history_path=history_dir / "history.json",
    )


def _make_config(env: SimpleNamespace, *, provider: str = "deepseek", api_key: str = "sk-test"):
    return Config(
        api_key=api_key,
        base_url="https://api.deepseek.com",
        model="deepseek-chat",
        obsidian_vault=env.vault_dir,
        workspace=env.workspace_dir,
        history_path=env.history_path,
        max_history=50,
        input_price=0.27,
        output_price=1.10,
        provider=provider,
    )


def _by_name(results: list[tuple[str, bool, str]]) -> dict[str, tuple[bool, str]]:
    return {name: (passed, details) for name, passed, details in results}


def test_all_checks_passing(isolated_env, monkeypatch):
    (isolated_env.project_dir / ".env").write_text("DEEPSEEK_API_KEY=sk-test\n", encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")

    results = doctor.run_checks(_make_config(isolated_env))
    assert len(results) == 6
    assert all(passed for _, passed, _ in results)


def test_python_version_below_3_11(isolated_env, monkeypatch):
    (isolated_env.project_dir / ".env").write_text("DEEPSEEK_API_KEY=sk-test\n", encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    monkeypatch.setattr(sys, "version_info", SimpleNamespace(major=3, minor=10, micro=12))

    checks = _by_name(doctor.run_checks(_make_config(isolated_env)))
    passed, details = checks["Python version"]
    assert passed is False
    assert "3.10.12" in details
    assert "3.11+" in details


def test_missing_project_and_global_env(isolated_env, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")

    checks = _by_name(doctor.run_checks(_make_config(isolated_env)))
    passed, details = checks["Environment"]
    assert passed is False
    assert ".env.example" in details


def test_global_env_available_when_project_env_missing(isolated_env, monkeypatch):
    global_dir = isolated_env.home_dir / ".orion"
    global_dir.mkdir(parents=True)
    (global_dir / ".env").write_text("DEEPSEEK_API_KEY=sk-test\n", encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")

    checks = _by_name(doctor.run_checks(_make_config(isolated_env)))
    passed, details = checks["Environment"]
    assert passed is True
    assert "Global" in details


def test_missing_active_provider_api_key(isolated_env):
    (isolated_env.project_dir / ".env").write_text("ORION_PROVIDER=openai\n", encoding="utf-8")

    checks = _by_name(doctor.run_checks(_make_config(isolated_env, provider="openai", api_key="")))
    passed, details = checks["Provider API key"]
    assert passed is False
    assert "OPENAI_API_KEY" in details


def test_correct_api_key_configuration(isolated_env, monkeypatch):
    (isolated_env.project_dir / ".env").write_text("OPENAI_API_KEY=sk-test\n", encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

    checks = _by_name(
        doctor.run_checks(_make_config(isolated_env, provider="openai", api_key="sk-test"))
    )
    passed, details = checks["Provider API key"]
    assert passed is True
    assert "OPENAI_API_KEY" in details


def test_ollama_without_api_key(isolated_env):
    (isolated_env.project_dir / ".env").write_text("ORION_PROVIDER=ollama\n", encoding="utf-8")

    checks = _by_name(
        doctor.run_checks(_make_config(isolated_env, provider="ollama", api_key="ollama"))
    )
    passed, details = checks["Provider API key"]
    assert passed is True
    assert "ollama" in details.lower()


def test_nonexistent_obsidian_vault(isolated_env):
    cfg = _make_config(isolated_env)
    cfg.obsidian_vault = isolated_env.vault_dir / "missing"

    checks = _by_name(doctor.run_checks(cfg))
    passed, details = checks["Obsidian vault"]
    assert passed is False
    assert str(cfg.obsidian_vault) in details
    assert not cfg.obsidian_vault.exists()


def test_obsidian_vault_points_to_file(isolated_env):
    vault_file = isolated_env.vault_dir / "note.md"
    vault_file.write_text("hello", encoding="utf-8")
    cfg = _make_config(isolated_env)
    cfg.obsidian_vault = vault_file

    checks = _by_name(doctor.run_checks(cfg))
    passed, details = checks["Obsidian vault"]
    assert passed is False
    assert str(vault_file) in details


def test_nonexistent_workspace(isolated_env):
    cfg = _make_config(isolated_env)
    cfg.workspace = isolated_env.workspace_dir / "missing"

    checks = _by_name(doctor.run_checks(cfg))
    passed, details = checks["Workspace"]
    assert passed is False
    assert str(cfg.workspace) in details


def test_workspace_points_to_file(isolated_env):
    ws_file = isolated_env.workspace_dir / "file.txt"
    ws_file.write_text("hello", encoding="utf-8")
    cfg = _make_config(isolated_env)
    cfg.workspace = ws_file

    checks = _by_name(doctor.run_checks(cfg))
    passed, details = checks["Workspace"]
    assert passed is False
    assert str(ws_file) in details


def test_writable_history_location(isolated_env):
    cfg = _make_config(isolated_env)

    checks = _by_name(doctor.run_checks(cfg))
    passed, _ = checks["History"]
    assert passed is True


def test_nonexistent_history_parent_directory(isolated_env):
    cfg = _make_config(isolated_env)
    cfg.history_path = isolated_env.history_path.parent / "missing" / "history.json"

    checks = _by_name(doctor.run_checks(cfg))
    passed, details = checks["History"]
    assert passed is False
    assert str(cfg.history_path.parent) in details


def test_non_writable_history_location(isolated_env, monkeypatch):
    cfg = _make_config(isolated_env)
    parent = cfg.history_path.parent

    orig_access = os.access

    def fake_access(path, mode):
        if Path(path) == parent and (mode & os.W_OK):
            return False
        return orig_access(path, mode)

    monkeypatch.setattr(os, "access", fake_access)

    checks = _by_name(doctor.run_checks(cfg))
    passed, details = checks["History"]
    assert passed is False
    assert "not writable" in details


def test_non_writable_existing_history_file(isolated_env, monkeypatch):
    cfg = _make_config(isolated_env)
    cfg.history_path.write_text("[]", encoding="utf-8")

    orig_access = os.access

    def fake_access(path, mode):
        if Path(path) == cfg.history_path and (mode & os.W_OK):
            return False
        return orig_access(path, mode)

    monkeypatch.setattr(os, "access", fake_access)

    checks = _by_name(doctor.run_checks(cfg))
    passed, details = checks["History"]
    assert passed is False
    assert "not writable" in details


def test_cli_parse_args_doctor():
    args = parse_args(["doctor"])
    assert args.command == "doctor"


def test_cli_doctor_exit_zero_when_all_pass(isolated_env, monkeypatch):
    (isolated_env.project_dir / ".env").write_text("DEEPSEEK_API_KEY=sk-test\n", encoding="utf-8")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    monkeypatch.setenv("OBSIDIAN_VAULT", str(isolated_env.vault_dir))
    monkeypatch.setenv("WORKSPACE", str(isolated_env.workspace_dir))
    monkeypatch.setenv("ORION_HISTORY", str(isolated_env.history_path))

    with ui.console.capture() as cap:
        main(["doctor"])

    out = cap.get()
    assert "ORION Environment Doctor" in out
    assert "✅" in out
    assert "All checks passed." in out


def test_cli_doctor_exit_nonzero_when_checks_fail(isolated_env, monkeypatch):
    monkeypatch.setenv("OBSIDIAN_VAULT", str(isolated_env.vault_dir / "missing"))

    with ui.console.capture() as cap:
        with pytest.raises(SystemExit) as exc:
            main(["doctor"])

    assert exc.value.code == 1
    out = cap.get()
    assert "ORION Environment Doctor" in out
    assert "⚠️" in out
    assert "failed" in out
