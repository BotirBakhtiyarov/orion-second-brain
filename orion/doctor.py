"""Environment diagnostics for ``orion doctor``."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from orion import providers
from orion.config import Config

MIN_PYTHON = (3, 11)


def _check_python_version() -> tuple[str, bool, str]:
    ver = sys.version_info
    version_str = f"Python {ver.major}.{ver.minor}.{ver.micro}"
    if (ver.major, ver.minor) >= MIN_PYTHON:
        return ("Python version", True, version_str)
    req = f"{MIN_PYTHON[0]}.{MIN_PYTHON[1]}+"
    return ("Python version", False, f"{version_str} (requires Python {req})")


def _check_environment_file() -> tuple[str, bool, str]:
    project_env = Path.cwd() / ".env"
    if project_env.is_file():
        return ("Environment", True, f"Configuration found ({project_env})")

    global_env = Path.home() / ".orion" / ".env"
    if global_env.is_file():
        return ("Environment", True, f"Global configuration found ({global_env})")

    return (
        "Environment",
        False,
        "No .env or ~/.orion/.env found — copy .env.example to .env (or run `orion config --init`)",
    )


def _check_provider_api_key(config: Config | None) -> tuple[str, bool, str]:
    provider_name = (
        config.provider if config is not None else os.getenv("ORION_PROVIDER", "deepseek")
    )
    try:
        prov = providers.get_provider(provider_name)
    except ValueError as err:
        return ("Provider API key", False, str(err))

    key = providers.resolve_api_key(prov)
    if prov.local:
        return ("Provider API key", True, f"{prov.name} (local, no API key required)")
    if key:
        return ("Provider API key", True, f"{prov.key_env} is set ({prov.name})")
    return (
        "Provider API key",
        False,
        f"{prov.key_env} is missing — set {prov.key_env} in .env for {prov.name}",
    )


def _check_directory(label: str, path: Path, env_var: str) -> tuple[str, bool, str]:
    try:
        if path.is_dir():
            return (label, True, f"Directory exists ({path})")
        if path.exists():
            return (label, False, f"Path is not a directory: {path} — update {env_var} in .env")
    except OSError as err:
        return (label, False, f"Cannot access {path}: {err}")

    return (
        label,
        False,
        f"Directory does not exist: {path} — create it or update {env_var} in .env",
    )


def _check_obsidian_vault(config: Config | None) -> tuple[str, bool, str]:
    if config is not None:
        vault = config.obsidian_vault
    else:
        vault_raw = os.getenv("OBSIDIAN_VAULT", "").strip()
        if not vault_raw:
            return (
                "Obsidian vault",
                False,
                "OBSIDIAN_VAULT is not set — set OBSIDIAN_VAULT in .env to your vault directory",
            )
        vault = Path(vault_raw).expanduser().resolve()

    return _check_directory("Obsidian vault", vault, "OBSIDIAN_VAULT")


def _check_workspace(config: Config | None) -> tuple[str, bool, str]:
    if config is not None:
        workspace = config.workspace
    else:
        workspace_raw = os.getenv("WORKSPACE") or str(Path.cwd())
        workspace = Path(workspace_raw).expanduser().resolve()

    return _check_directory("Workspace", workspace, "WORKSPACE")


def _check_history_location(config: Config | None) -> tuple[str, bool, str]:
    if config is not None:
        history_path = config.history_path
    else:
        history_raw = os.getenv("ORION_HISTORY") or str(Path.home() / ".orion" / "history.json")
        history_path = Path(history_raw).expanduser().resolve()

    parent = history_path.parent
    try:
        if not parent.exists():
            return (
                "History",
                False,
                f"Parent directory does not exist: {parent} — create it or update ORION_HISTORY in .env",
            )
        if not parent.is_dir():
            return (
                "History",
                False,
                f"Parent path is not a directory: {parent} — update ORION_HISTORY in .env",
            )
        if not os.access(parent, os.W_OK):
            return (
                "History",
                False,
                f"Parent directory is not writable: {parent} — check directory permissions",
            )
        if history_path.exists():
            if history_path.is_dir():
                return (
                    "History",
                    False,
                    f"History path is a directory, expected a file: {history_path} — update ORION_HISTORY in .env",
                )
            if not os.access(history_path, os.W_OK):
                return (
                    "History",
                    False,
                    f"History file is not writable: {history_path} — check file permissions",
                )
    except OSError as err:
        return ("History", False, f"Cannot access history location {history_path}: {err}")

    return ("History", True, f"Parent directory is writable ({parent})")


def run_checks(config: Config | None = None) -> list[tuple[str, bool, str]]:
    """Run all ORION environment diagnostic checks without side effects."""
    return [
        _check_python_version(),
        _check_environment_file(),
        _check_provider_api_key(config),
        _check_obsidian_vault(config),
        _check_workspace(config),
        _check_history_location(config),
    ]
