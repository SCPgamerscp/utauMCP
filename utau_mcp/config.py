# -*- coding: utf-8 -*-
"""
OpenUtau のデータフォルダ・実行ファイルの場所を OS ごとに推定するモジュール。

OpenUtau は Windows / macOS / Linux で動く (Avalonia UI)。
データフォルダ (Singers, Plugins, Resamplers, Wavtools, notepresets.json, prefs.json)
の場所は OS ごとに異なる。
"""
from __future__ import annotations

import os
import platform
import shutil
from pathlib import Path
from typing import Optional


def get_os_name() -> str:
    system = platform.system()
    if system == "Windows":
        return "windows"
    if system == "Darwin":
        return "macos"
    return "linux"


def _candidate_data_dirs() -> list[Path]:
    """OpenUtau のデータフォルダになりうる候補パスを返す(存在チェックはしない)。"""
    home = Path.home()
    os_name = get_os_name()
    candidates: list[Path] = []

    if os_name == "windows":
        docs = home / "Documents"
        onedrive_docs = home / "OneDrive" / "ドキュメント"
        onedrive_docs_en = home / "OneDrive" / "Documents"
        candidates += [onedrive_docs / "OpenUtau", onedrive_docs_en / "OpenUtau", docs / "OpenUtau"]
    elif os_name == "macos":
        candidates.append(home / "Documents" / "OpenUtau")
        candidates.append(home / "Library" / "Application Support" / "OpenUtau")
    else:
        candidates.append(home / ".local" / "share" / "OpenUtau")
        candidates.append(home / "Documents" / "OpenUtau")

    env_override = os.environ.get("OPENUTAU_DATA_DIR")
    if env_override:
        candidates.insert(0, Path(env_override))

    return candidates


def find_data_dir() -> Optional[Path]:
    """既存の OpenUtau データフォルダを探す。見つからなければ None。"""
    for c in _candidate_data_dirs():
        if c.exists() and c.is_dir():
            return c
    return None


def get_data_dir(create: bool = False) -> Path:
    """
    OpenUtau データフォルダを返す。
    見つからない場合、create=True なら最有力候補を作成して返す。
    """
    found = find_data_dir()
    if found is not None:
        return found
    best_guess = _candidate_data_dirs()[0]
    if create:
        best_guess.mkdir(parents=True, exist_ok=True)
    return best_guess


def get_singers_dir(create: bool = False) -> Path:
    d = get_data_dir(create=create) / "Singers"
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def get_plugins_dir(create: bool = False) -> Path:
    d = get_data_dir(create=create) / "Plugins"
    if create:
        d.mkdir(parents=True, exist_ok=True)
    return d


def get_resamplers_dir() -> Path:
    return get_data_dir() / "Resamplers"


def get_wavtools_dir() -> Path:
    return get_data_dir() / "Wavtools"


def get_prefs_path() -> Path:
    return get_data_dir() / "prefs.json"


def find_openutau_executable() -> Optional[str]:
    """
    インストール済みの OpenUtau 実行ファイルを推定して返す。
    見つからなければ None (呼び出し側でユーザーにパス指定してもらう)。
    """
    os_name = get_os_name()
    home = Path.home()

    if os_name == "windows":
        candidates = [
            home / "Downloads" / "OpenUtau-win-x64.exe",
            home / "OneDrive" / "デスクトップ" / "OpenUtau.lnk",
            home / "Desktop" / "OpenUtau.lnk",
            Path("C:/Program Files/OpenUtau/OpenUtau.exe"),
        ]
        for c in candidates:
            if c.exists():
                return str(c)
        which = shutil.which("OpenUtau")
        if which:
            return which
    elif os_name == "macos":
        candidates = [Path("/Applications/OpenUtau.app")]
        for c in candidates:
            if c.exists():
                return str(c)
    else:
        which = shutil.which("OpenUtau") or shutil.which("openutau")
        if which:
            return which

    return None
