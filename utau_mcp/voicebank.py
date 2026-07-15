# -*- coding: utf-8 -*-
"""
OpenUtau の Singers フォルダ (音源/ボイスバンク) をスキャンし、character.txt や
oto.ini を読み取るモジュール。

エンコーディングの扱いは本家 OpenUtau (Classic/VoicebankLoader.cs) に準拠:
  既定は Shift_JIS。ファイル冒頭10行以内に "#Charset:xxx" 宣言があればそれを優先。
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

from . import config

DEFAULT_ENCODING = "shift_jis"
OTO_FIELDS = ["alias", "offset", "consonant", "cutoff", "preutterance", "overlap"]


def _detect_declared_encoding(path: Path) -> Optional[str]:
    try:
        with open(path, "r", encoding=DEFAULT_ENCODING, errors="ignore") as f:
            for _ in range(10):
                line = f.readline()
                if not line:
                    break
                line = line.strip()
                if line.startswith("#Charset:"):
                    enc = line.replace("#Charset:", "").strip()
                    return enc
    except OSError:
        return None
    return None


def _read_text_file(path: Path, encoding_hint: Optional[str] = None) -> str:
    encoding = encoding_hint or _detect_declared_encoding(path) or DEFAULT_ENCODING
    for enc in [encoding, "utf-8", "shift_jis", "cp932"]:
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, LookupError):
            continue
    # 最終手段: エラーを無視して読む
    with open(path, "r", encoding=DEFAULT_ENCODING, errors="replace") as f:
        return f.read()


def _parse_character_txt(text: str) -> dict:
    info: dict = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or "=" not in line:
            continue
        key, _, value = line.partition("=")
        info[key.strip().lower()] = value.strip()
    return info


def list_singers() -> list[dict]:
    """Singers フォルダ直下のディレクトリを音源候補として一覧する。"""
    singers_dir = config.get_singers_dir()
    result = []
    if not singers_dir.exists():
        return result
    for entry in sorted(singers_dir.iterdir()):
        if not entry.is_dir():
            continue
        char_txt = entry / "character.txt"
        info = {}
        if char_txt.exists():
            info = _parse_character_txt(_read_text_file(char_txt))
        oto_paths = list(entry.rglob("oto.ini"))
        result.append({
            "id": entry.name,
            "name": info.get("name", entry.name),
            "author": info.get("author"),
            "path": str(entry),
            "oto_subdirs": [str(p.parent.relative_to(entry)) if p.parent != entry else "" for p in oto_paths],
        })
    return result


def find_singer_dir(singer_id: str) -> Path:
    singers_dir = config.get_singers_dir()
    candidate = singers_dir / singer_id
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"音源フォルダが見つかりません: {candidate}")


def _parse_oto_line(line: str) -> Optional[dict]:
    line = line.strip()
    if not line or "=" not in line:
        return None
    wav, _, rest = line.partition("=")
    parts = rest.split(",")
    parts += [""] * (len(OTO_FIELDS) - len(parts))
    entry = {"wav": wav.strip()}
    for i, field in enumerate(OTO_FIELDS):
        raw = parts[i].strip() if i < len(parts) else ""
        if field == "alias":
            entry[field] = raw if raw else Path(wav).stem
        else:
            try:
                entry[field] = float(raw) if raw != "" else 0.0
            except ValueError:
                entry[field] = 0.0
    return entry


def get_oto_entries(singer_id: str, sub_dir: str = "") -> list[dict]:
    """指定した音源 (と任意でサブフォルダ) の oto.ini を解析して返す。"""
    singer_dir = find_singer_dir(singer_id)
    oto_path = singer_dir / sub_dir / "oto.ini" if sub_dir else singer_dir / "oto.ini"
    if not oto_path.exists():
        raise FileNotFoundError(f"oto.ini が見つかりません: {oto_path}")
    text = _read_text_file(oto_path)
    entries = []
    for line in text.splitlines():
        if line.strip().startswith("#Charset"):
            continue
        parsed = _parse_oto_line(line)
        if parsed:
            entries.append(parsed)
    return entries


def search_alias(singer_id: str, query: str, sub_dir: str = "") -> list[dict]:
    """oto.ini のエイリアスを部分一致で検索する。"""
    entries = get_oto_entries(singer_id, sub_dir=sub_dir)
    q = query.lower()
    return [e for e in entries if q in str(e.get("alias", "")).lower()]
