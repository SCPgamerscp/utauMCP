# -*- coding: utf-8 -*-
"""
クラシック UTAU の .ust ファイル (INI風、ブロック形式) を読み書きするモジュール。
OpenUtau は .ustx が本来の形式だが、.ust は今でも他の UTAU 系ツールとの
相互運用や、外部エディタプラグイン形式として使われる。

フォーマット (本家 OpenUtau Classic/Ust.cs 準拠):
  [#SETTING]
  Tempo=120.00
  ...
  [#0000]
  Length=480
  Lyric=あ
  NoteNum=60
  ...
  [#TRACKEND]

既定エンコーディングは Shift_JIS。ファイル冒頭に "Charset=xxxx" があれば
そちらを優先する。tick 解像度は 480/拍 で .ustx と共通。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Union

BLOCK_HEADER_RE = re.compile(r"^\[#(\w+)\]$")
DEFAULT_ENCODING = "shift_jis"


def detect_encoding(path: Path) -> str:
    with open(path, "r", encoding=DEFAULT_ENCODING, errors="ignore") as f:
        for _ in range(20):
            line = f.readline()
            if not line:
                break
            line = line.strip()
            if line.startswith("Charset="):
                enc = line.replace("Charset=", "").strip()
                return enc
    return DEFAULT_ENCODING


def read_ust(path: Union[str, Path]) -> dict:
    """.ust を読み込み、{'tempo':.., 'notes':[{position,duration,tone,lyric,...}]} を返す。
    position は累積 tick (先頭ノートは0)。"""
    path = Path(path)
    encoding = detect_encoding(path)
    try:
        text = path.read_text(encoding=encoding)
    except (UnicodeDecodeError, LookupError):
        text = path.read_text(encoding="utf-8", errors="replace")

    blocks: dict[str, dict] = {}
    order: list[str] = []
    current = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = BLOCK_HEADER_RE.match(line)
        if m:
            current = m.group(1)
            blocks[current] = {}
            order.append(current)
            continue
        if current is not None and "=" in line:
            key, _, value = line.partition("=")
            blocks[current][key.strip()] = value.strip()

    settings = blocks.get("SETTING", {})
    tempo = float(settings.get("Tempo", "120"))

    notes = []
    pos = 0
    for name in order:
        if not name.isdigit():
            continue
        b = blocks[name]
        length = int(b.get("Length", "480"))
        lyric = b.get("Lyric", "R")
        note_num_raw = b.get("NoteNum", "60")
        is_rest = lyric.upper() == "R" or note_num_raw.upper() == "R"
        tone = 60 if is_rest else int(note_num_raw)
        note = {
            "position": pos,
            "duration": length,
            "tone": tone,
            "lyric": lyric,
            "is_rest": is_rest,
        }
        if "PreUtterance" in b:
            note["pre_utterance"] = b["PreUtterance"]
        if "Velocity" in b:
            note["velocity"] = b["Velocity"]
        if "Intensity" in b:
            note["intensity"] = b["Intensity"]
        if "Flags" in b:
            note["flags"] = b["Flags"]
        notes.append(note)
        pos += length

    return {"tempo": tempo, "notes": notes, "encoding": encoding}


def write_ust(path: Union[str, Path], notes: list[dict], tempo: float = 120.0,
              encoding: str = DEFAULT_ENCODING) -> None:
    """notes: [{duration, tone or lyric='R' for rest, lyric, ...}] (position は無視し、
    順番どおりに詰めて書き出す。classic UST は連続した番号ブロックのみで表現するため)。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["[#VERSION]", "UST Version1.2", "[#SETTING]", f"Tempo={tempo:.2f}",
             "Tracks=1", "ProjectName=", "VoiceDir=", "OutFile=", "CacheDir=", "Mode2=True"]
    for i, n in enumerate(notes):
        lines.append(f"[#{i:04d}]")
        lines.append(f"Length={int(n['duration'])}")
        lyric = n.get("lyric", "R")
        lines.append(f"Lyric={lyric}")
        if n.get("is_rest") or lyric.upper() == "R":
            lines.append("NoteNum=R")
        else:
            lines.append(f"NoteNum={int(n['tone'])}")
        if "pre_utterance" in n:
            lines.append(f"PreUtterance={n['pre_utterance']}")
        if "velocity" in n:
            lines.append(f"Velocity={n['velocity']}")
        if "intensity" in n:
            lines.append(f"Intensity={n['intensity']}")
        if "flags" in n:
            lines.append(f"Flags={n['flags']}")
    lines.append("[#TRACKEND]")

    with open(path, "w", encoding=encoding, newline="\r\n") as f:
        f.write("\n".join(lines))


def ust_notes_to_ustx_notes(notes: list[dict]) -> list[dict]:
    """read_ust() が返した notes を .ustx 用の position/duration/tone/lyric 形式に変換する
    (休符 is_rest=True のノートは除外される)。"""
    result = []
    for n in notes:
        if n.get("is_rest"):
            continue
        result.append({
            "position": n["position"],
            "duration": n["duration"],
            "tone": n["tone"],
            "lyric": n["lyric"],
        })
    return result
