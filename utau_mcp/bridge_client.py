# -*- coding: utf-8 -*-
"""
OpenUtau内蔵ブリッジ (plugin/UtauMcpBridge, BridgeServer.cs) と通信するHTTPクライアント。

ブリッジはOpenUtauのPiano Roll画面「External」メニューから
「Claude連携ブリッジ: 開始」を選ぶと起動する (手動ON/OFF)。
localhost限定・認証なしで待ち受ける。

ブリッジが起動していれば、開いているプロジェクトを直接・即時に読み書きできる
(保存や開き直し不要)。起動していなければ HTTP接続エラーになるので、
呼び出し側はその場合ファイルベースの操作 (ustx.py 経由) にフォールバックすること。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Optional

DEFAULT_PORT = 51127
DEFAULT_BASE_URL = f"http://127.0.0.1:{DEFAULT_PORT}"
TIMEOUT_SECONDS = 5.0


class BridgeUnavailableError(RuntimeError):
    """ブリッジに接続できない場合(OpenUtau未起動、またはブリッジ未ON)。"""


def _request(method: str, path: str, payload: Optional[dict] = None,
             base_url: str = DEFAULT_BASE_URL) -> dict:
    url = f"{base_url}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                  headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.URLError as e:
        raise BridgeUnavailableError(
            f"OpenUtau内蔵ブリッジに接続できません ({url})。OpenUtauが起動しているか、"
            f"Piano Rollの External メニューで「Claude連携ブリッジ: 開始」を実行したか確認してください。"
            f" (詳細: {e})"
        ) from e
    except (json.JSONDecodeError, TimeoutError) as e:
        raise BridgeUnavailableError(f"ブリッジからの応答が不正です: {e}") from e


def is_available(base_url: str = DEFAULT_BASE_URL) -> bool:
    try:
        _request("GET", "/status", base_url=base_url)
        return True
    except BridgeUnavailableError:
        return False


def get_status(base_url: str = DEFAULT_BASE_URL) -> dict:
    return _request("GET", "/status", base_url=base_url)


def get_project(base_url: str = DEFAULT_BASE_URL) -> dict:
    """現在OpenUtauで開いているプロジェクトの概要(トラック・ボイスパート一覧)を取得する。"""
    return _request("GET", "/project", base_url=base_url)


def list_notes(part_index: int, base_url: str = DEFAULT_BASE_URL) -> list:
    return _request("GET", f"/voice_parts/{part_index}/notes", base_url=base_url)


def add_notes(part_index: int, notes: list[dict], base_url: str = DEFAULT_BASE_URL) -> dict:
    """ノートを追加し、即座にOpenUtauの画面に反映する。"""
    return _request("POST", f"/voice_parts/{part_index}/notes", {"notes": notes}, base_url=base_url)


def edit_note(part_index: int, note_index: int, changes: dict,
              base_url: str = DEFAULT_BASE_URL) -> dict:
    return _request("PUT", f"/voice_parts/{part_index}/notes/{note_index}", changes, base_url=base_url)


def delete_notes(part_index: int, note_indices: list[int],
                  base_url: str = DEFAULT_BASE_URL) -> dict:
    return _request("DELETE", f"/voice_parts/{part_index}/notes",
                     {"note_indices": note_indices}, base_url=base_url)


def save(path: Optional[str] = None, base_url: str = DEFAULT_BASE_URL) -> dict:
    """現在開いているプロジェクトを保存する。path省略時は現在のファイルパスに上書き保存。"""
    payload = {"path": path} if path else {}
    return _request("POST", "/save", payload, base_url=base_url)
