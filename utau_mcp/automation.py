# -*- coding: utf-8 -*-
"""
OpenUtauプロセスの起動/終了/検出を行うモジュール。

以前はスクリーンショット・クリック・キー入力によるGUI自動操作もここに
実装していたが、OpenUtau内で動く utau_mcp_bridge (BridgeServer, plugin/UtauMcpBridge)
がノート編集・保存をリアルタイムに行えるようになったため、
ピクセル座標ベースの操作は不要になり削除した。
起動中かどうかの判定や、起動・終了はまだファイル操作だけでは代替できないため残している。
"""
from __future__ import annotations

import subprocess
import time
from typing import Optional

from . import config

try:
    import psutil  # type: ignore
    HAS_PSUTIL = True
except Exception:
    HAS_PSUTIL = False


PROCESS_NAMES = ["OpenUtau", "OpenUtau.exe", "openutau"]


def find_running_processes() -> list[dict]:
    if not HAS_PSUTIL:
        return []
    result = []
    for proc in psutil.process_iter(["pid", "name", "exe", "create_time"]):
        try:
            name = proc.info.get("name") or ""
            if any(n.lower() in name.lower() for n in PROCESS_NAMES):
                result.append(proc.info)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return result


def is_running() -> bool:
    return len(find_running_processes()) > 0


def launch(executable_path: Optional[str] = None, project_path: Optional[str] = None) -> dict:
    """OpenUtau を起動する。executable_path 省略時は自動検出を試みる。
    project_path を指定すると、そのファイルを開いた状態で起動する
    (OpenUtau はコマンドライン引数のファイルパスを開く挙動を持つ)。"""
    if is_running():
        return {"status": "already_running", "processes": find_running_processes()}

    exe = executable_path or config.find_openutau_executable()
    if not exe:
        raise FileNotFoundError(
            "OpenUtau の実行ファイルが見つかりませんでした。executable_path を指定してください。"
        )

    args = [exe]
    if project_path:
        args.append(str(project_path))

    creationflags = 0
    if config.get_os_name() == "windows":
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]

    proc = subprocess.Popen(args, creationflags=creationflags,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    return {"status": "launched", "pid": proc.pid, "executable": exe}


def close(force: bool = False) -> dict:
    if not HAS_PSUTIL:
        raise RuntimeError("psutil がインストールされていません。'pip install psutil' を実行してください。")
    closed = []
    for info in find_running_processes():
        try:
            p = psutil.Process(info["pid"])
            if force:
                p.kill()
            else:
                p.terminate()
            closed.append(info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return {"status": "closed" if closed else "not_running", "closed_pids": closed}
