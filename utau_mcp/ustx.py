# -*- coding: utf-8 -*-
"""
OpenUtau の .ustx プロジェクトファイルを直接読み書きするモジュール。

.ustx は YAML (UTF-8, snake_case キー) 形式。
このモジュールの構造は OpenUtau 本家ソース (stakira/OpenUtau, Core/Ustx/*.cs,
Core/Format/USTx.cs) と、実際に生成されたプロジェクトファイルの内容を突き合わせて
検証済み。OpenUtau 側の YAML デシリアライザは IgnoreUnmatchedProperties かつ
未指定フィールドはコンストラクタ既定値になるため、ここで作るファイルは
最小限のキーだけで十分読み込める。

注意: 実行中の OpenUtau が同じプロジェクトを開いている場合、ここでファイルを
直接書き換えても OpenUtau 側は自動で再読込しない。保存済みプロジェクトを
外部から編集 → OpenUtau 側で「開き直す」操作が必要になる。
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Optional, Union

import yaml

USTX_VERSION = "0.9"
RESOLUTION = 480  # 1拍(四分音符)あたりのtick数。OpenUtau固定値。

DEFAULT_PHONEMIZER = "OpenUtau.Plugin.Builtin.JapaneseCVVCPhonemizer"
DEFAULT_RENDERER = "WORLDLINE-R"
DEFAULT_TRACK_COLOR = "Blue"

DEFAULT_VIBRATO = {
    "length": 0, "period": 175, "depth": 25,
    "in": 10, "out": 10, "shift": 0, "drift": 0, "vol_link": 0,
}

NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


# --------------------------------------------------------------------------
# 音名 <-> MIDI tone 番号 (OpenUtau は C4 = 60 の標準 MIDI 番号を使用)
# --------------------------------------------------------------------------

def name_to_tone(name: str) -> int:
    """'C4' や 'A#3' のような音名を MIDI tone 番号に変換する。"""
    name = name.strip()
    if len(name) < 2:
        raise ValueError(f"不正な音名です: {name}")
    if name[1] in ("#", "b"):
        pitch_part = name[:2]
        octave_part = name[2:]
    else:
        pitch_part = name[:1]
        octave_part = name[1:]
    octave = int(octave_part)

    if pitch_part.endswith("b"):
        base = pitch_part[0].upper()
        idx = NOTE_NAMES.index(base) - 1
    else:
        pitch_part = pitch_part[0].upper() + pitch_part[1:]
        if pitch_part not in NOTE_NAMES:
            raise ValueError(f"不正な音名です: {name}")
        idx = NOTE_NAMES.index(pitch_part)
    return (octave + 1) * 12 + (idx % 12)


def tone_to_name(tone: int) -> str:
    octave = tone // 12 - 1
    return f"{NOTE_NAMES[tone % 12]}{octave}"


def beats_to_ticks(beats: float) -> int:
    """拍(四分音符=1.0)を tick に変換する。"""
    return round(beats * RESOLUTION)


def ticks_to_beats(ticks: int) -> float:
    return ticks / RESOLUTION


# --------------------------------------------------------------------------
# 要素テンプレート
# --------------------------------------------------------------------------

def make_note(position: int, duration: int, tone: int, lyric: str,
              vibrato: Optional[dict] = None) -> dict:
    return {
        "position": position,
        "duration": duration,
        "tone": tone,
        "lyric": lyric,
        # OpenUtau の CreateNote と同じ初期ピッチ2点 (空だと Validate で例外になる)
        "pitch": {"data": [{"x": -40, "y": 0, "shape": "io"},
                           {"x": 40, "y": 0, "shape": "io"}],
                  "snap_first": True},
        "vibrato": dict(vibrato) if vibrato else dict(DEFAULT_VIBRATO),
        "tuning": 0,
        "phoneme_expressions": [],
        "phoneme_overrides": [],
    }


def make_track(singer: str = "", phonemizer: str = DEFAULT_PHONEMIZER,
               track_name: str = "Track1", renderer: str = DEFAULT_RENDERER,
               track_color: str = DEFAULT_TRACK_COLOR) -> dict:
    return {
        "singer": singer,
        "phonemizer": phonemizer,
        "renderer_settings": {"renderer": renderer},
        "track_name": track_name,
        "track_color": track_color,
        "mute": False,
        "solo": False,
        "volume": 0,
        "pan": 0,
        "track_expressions": [],
        "voice_color_names": [""],
    }


def make_voice_part(name: str, position: int, duration: int,
                     notes: Optional[list] = None, track_no: int = 0) -> dict:
    return {
        "duration": duration,
        "name": name,
        "comment": "",
        "track_no": track_no,
        "position": position,
        "notes": notes if notes is not None else [],
        "curves": [],
    }


def new_project(name: str = "New Project", bpm: float = 120.0,
                 singer: str = "", phonemizer: str = DEFAULT_PHONEMIZER,
                 track_name: str = "Track1") -> dict:
    return {
        "name": name,
        "comment": "",
        "output_dir": "Vocal",
        "cache_dir": "UCache",
        "ustx_version": USTX_VERSION,
        "key": 0,
        "time_signatures": [{"bar_position": 0, "beat_per_bar": 4, "beat_unit": 4}],
        "tempos": [{"position": 0, "bpm": bpm}],
        "tracks": [make_track(singer=singer, phonemizer=phonemizer, track_name=track_name)],
        "voice_parts": [],
    }


# --------------------------------------------------------------------------
# 読み書き
# --------------------------------------------------------------------------

def load(path: Union[str, Path]) -> dict:
    path = Path(path)
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if data is None:
        raise ValueError(f".ustx の内容が空か不正です: {path}")
    return data


def save(path: Union[str, Path], project: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    project = copy.deepcopy(project)
    project.setdefault("ustx_version", USTX_VERSION)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        yaml.dump(project, f, allow_unicode=True, sort_keys=False,
                   default_flow_style=False, width=4096)


# --------------------------------------------------------------------------
# 操作ヘルパー (プロジェクトの dict を直接編集する)
# --------------------------------------------------------------------------

class UstxProject:
    """.ustx プロジェクトの薄いラッパー。中身は素の dict (project) として保持し、
    そのまま save() に渡せば OpenUtau が読めるファイルになる。"""

    def __init__(self, data: dict, path: Optional[Path] = None):
        self.data = data
        self.path = Path(path) if path else None

    @classmethod
    def load(cls, path: Union[str, Path]) -> "UstxProject":
        p = Path(path)
        return cls(load(p), path=p)

    @classmethod
    def create(cls, **kwargs) -> "UstxProject":
        return cls(new_project(**kwargs))

    def save(self, path: Optional[Union[str, Path]] = None) -> Path:
        target = Path(path) if path else self.path
        if target is None:
            raise ValueError("保存先パスが指定されていません")
        save(target, self.data)
        self.path = target
        return target

    # --- トラック ---
    def add_track(self, singer: str = "", phonemizer: str = DEFAULT_PHONEMIZER,
                  track_name: Optional[str] = None) -> int:
        tracks = self.data.setdefault("tracks", [])
        if track_name is None:
            track_name = f"Track{len(tracks) + 1}"
        tracks.append(make_track(singer=singer, phonemizer=phonemizer, track_name=track_name))
        return len(tracks) - 1

    def list_tracks(self) -> list:
        return self.data.get("tracks", [])

    # --- ボイスパート ---
    def add_voice_part(self, name: str = "New Part", position: int = 0,
                        duration: int = RESOLUTION * 4, track_no: int = 0) -> int:
        parts = self.data.setdefault("voice_parts", [])
        parts.append(make_voice_part(name, position, duration, track_no=track_no))
        return len(parts) - 1

    def list_voice_parts(self) -> list:
        return self.data.get("voice_parts", [])

    def _get_part(self, part_index: int) -> dict:
        parts = self.data.get("voice_parts", [])
        if part_index < 0 or part_index >= len(parts):
            raise IndexError(f"voice_parts[{part_index}] は存在しません (全 {len(parts)} 件)")
        return parts[part_index]

    # --- ノート ---
    def add_notes(self, part_index: int, notes: list[dict]) -> None:
        """notes は position/duration/tone/lyric を持つ dict のリスト。
        欠けているキーは make_note() 相当の既定値で補う。"""
        part = self._get_part(part_index)
        existing = part.setdefault("notes", [])
        for n in notes:
            note = make_note(
                position=n["position"],
                duration=n["duration"],
                tone=n["tone"] if isinstance(n["tone"], int) else name_to_tone(n["tone"]),
                lyric=n["lyric"],
                vibrato=n.get("vibrato"),
            )
            existing.append(note)
        existing.sort(key=lambda x: x["position"])
        # part の長さが足りなければ自動で延長
        end_tick = max((n["position"] + n["duration"] for n in existing), default=0)
        if end_tick > part.get("duration", 0):
            part["duration"] = end_tick + RESOLUTION

    def list_notes(self, part_index: int) -> list:
        return self._get_part(part_index).get("notes", [])

    def edit_note(self, part_index: int, note_index: int, **changes) -> dict:
        notes = self.list_notes(part_index)
        if note_index < 0 or note_index >= len(notes):
            raise IndexError(f"notes[{note_index}] は存在しません (全 {len(notes)} 件)")
        note = notes[note_index]
        for key in ("position", "duration", "lyric"):
            if key in changes:
                note[key] = changes[key]
        if "tone" in changes:
            t = changes["tone"]
            note["tone"] = t if isinstance(t, int) else name_to_tone(t)
        notes.sort(key=lambda x: x["position"])
        return note

    def delete_notes(self, part_index: int, note_indices: list[int]) -> int:
        notes = self.list_notes(part_index)
        to_delete = set(note_indices)
        remaining = [n for i, n in enumerate(notes) if i not in to_delete]
        removed = len(notes) - len(remaining)
        part = self._get_part(part_index)
        part["notes"] = remaining
        return removed

    def set_vibrato(self, part_index: int, note_index: int, **vibrato_params) -> dict:
        notes = self.list_notes(part_index)
        note = notes[note_index]
        v = note.setdefault("vibrato", dict(DEFAULT_VIBRATO))
        v.update(vibrato_params)
        return v

    def summary(self) -> dict:
        tracks = self.list_tracks()
        parts = self.list_voice_parts()
        return {
            "name": self.data.get("name"),
            "bpm": (self.data.get("tempos") or [{}])[0].get("bpm"),
            "tracks": [
                {"index": i, "track_name": t.get("track_name"), "singer": t.get("singer"),
                 "phonemizer": t.get("phonemizer")}
                for i, t in enumerate(tracks)
            ],
            "voice_parts": [
                {"index": i, "name": p.get("name"), "track_no": p.get("track_no"),
                 "position": p.get("position"), "duration": p.get("duration"),
                 "note_count": len(p.get("notes", []))}
                for i, p in enumerate(parts)
            ],
        }
