# -*- coding: utf-8 -*-
"""
utauMCP: OpenUtau を Claude Desktop から操作するための MCP サーバー。

主な機能:
  - .ustx (OpenUtauプロジェクト) の作成・読み込み・編集・保存 (ファイルベース)
  - OpenUtau内蔵ブリッジ (plugin/UtauMcpBridge) 経由での、開いているプロジェクトの
    リアルタイム編集・保存 (*_live系ツール)
  - 歌詞文字列からのモーラ分割・ノート自動割り当て (ファイル/ライブ両対応)
  - 音源(Singers)フォルダの一覧・oto.ini 参照
  - クラシック .ust との相互変換
  - OpenUtau アプリの起動/終了/起動確認

起動方法: python server.py (stdio transport, claude_desktop_config.json から起動される想定)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional, Union

sys.path.insert(0, str(Path(__file__).parent))

from mcp.server.fastmcp import FastMCP

from utau_mcp import automation, bridge_client, config, lyrics, ust_legacy, ustx, voicebank

mcp = FastMCP(
    name="utauMCP",
    instructions=(
        "OpenUtau (歌声合成ソフト) のプロジェクトファイル(.ustx)を編集したり、"
        "歌詞を自動でノートに割り当てたり、OpenUtauアプリ自体を操作するためのツール群です。"
        "ファイルパスは絶対パスで指定してください。tick は480/拍(四分音符)です。"
    ),
)


# ============================================================================
# 音源 (Singers) 関連
# ============================================================================

@mcp.tool()
def list_singers() -> list[dict]:
    """OpenUtauのSingersフォルダにインストールされている音源(ボイスバンク)を一覧する。
    各音源のid・表示名・作者・パス・oto.iniが存在するサブフォルダ一覧を返す。"""
    return voicebank.list_singers()


@mcp.tool()
def get_singer_oto(singer_id: str, sub_dir: str = "") -> list[dict]:
    """指定した音源のoto.iniを解析して返す。各エントリは wav/alias/offset/consonant/
    cutoff/preutterance/overlap を持つ。sub_dir は複数音程音源のサブフォルダ名(省略可)。"""
    return voicebank.get_oto_entries(singer_id, sub_dir=sub_dir)


@mcp.tool()
def search_oto_alias(singer_id: str, query: str, sub_dir: str = "") -> list[dict]:
    """指定した音源のoto.iniエイリアスを部分一致検索する。"""
    return voicebank.search_alias(singer_id, query, sub_dir=sub_dir)


# ============================================================================
# プロジェクト (.ustx) 基本操作
# ============================================================================

@mcp.tool()
def create_project(path: str, name: str = "New Project", bpm: float = 120.0,
                    singer: str = "", phonemizer: str = ustx.DEFAULT_PHONEMIZER,
                    track_name: str = "Track1") -> dict:
    """新規の.ustxプロジェクトを作成して指定パスに保存する。
    singer には list_singers() で得たidを指定する。戻り値はプロジェクト概要。"""
    p = ustx.UstxProject.create(name=name, bpm=bpm, singer=singer,
                                 phonemizer=phonemizer, track_name=track_name)
    p.save(path)
    return {"path": str(path), "summary": p.summary()}


@mcp.tool()
def get_project_summary(path: str) -> dict:
    """.ustxプロジェクトを読み込み、トラック・ボイスパート・ノート数などの概要を返す。"""
    p = ustx.UstxProject.load(path)
    return p.summary()


@mcp.tool()
def add_track(path: str, singer: str = "", phonemizer: str = ustx.DEFAULT_PHONEMIZER,
              track_name: Optional[str] = None) -> dict:
    """既存の.ustxプロジェクトに新しいトラックを追加して保存する。"""
    p = ustx.UstxProject.load(path)
    idx = p.add_track(singer=singer, phonemizer=phonemizer, track_name=track_name)
    p.save()
    return {"track_index": idx, "summary": p.summary()}


@mcp.tool()
def add_voice_part(path: str, name: str = "New Part", position: int = 0,
                    duration: int = ustx.RESOLUTION * 4, track_no: int = 0) -> dict:
    """既存の.ustxプロジェクトに新しいボイスパート(ノートを入れる箱)を追加して保存する。
    position/durationはtick単位(480=1拍)。"""
    p = ustx.UstxProject.load(path)
    idx = p.add_voice_part(name=name, position=position, duration=duration, track_no=track_no)
    p.save()
    return {"part_index": idx, "summary": p.summary()}


# ============================================================================
# ノート編集
# ============================================================================

@mcp.tool()
def add_notes(path: str, part_index: int, notes: list[dict]) -> dict:
    """指定ボイスパートにノートを追加して保存する。
    notes の各要素は {"position": tick, "duration": tick, "tone": MIDI番号かC4等の音名,
    "lyric": "あ"} の形式。"""
    p = ustx.UstxProject.load(path)
    p.add_notes(part_index, notes)
    p.save()
    return {"summary": p.summary(), "notes": p.list_notes(part_index)}


@mcp.tool()
def list_notes(path: str, part_index: int) -> list[dict]:
    """指定ボイスパートの全ノートを返す。"""
    p = ustx.UstxProject.load(path)
    return p.list_notes(part_index)


@mcp.tool()
def edit_note(path: str, part_index: int, note_index: int,
              position: Optional[int] = None, duration: Optional[int] = None,
              tone: Optional[Union[int, str]] = None, lyric: Optional[str] = None) -> dict:
    """既存ノートの position/duration/tone/lyric を部分的に変更して保存する。
    変更しない項目はNoneのままにする。"""
    p = ustx.UstxProject.load(path)
    changes = {}
    if position is not None:
        changes["position"] = position
    if duration is not None:
        changes["duration"] = duration
    if tone is not None:
        changes["tone"] = tone
    if lyric is not None:
        changes["lyric"] = lyric
    note = p.edit_note(part_index, note_index, **changes)
    p.save()
    return {"note": note}


@mcp.tool()
def delete_notes(path: str, part_index: int, note_indices: list[int]) -> dict:
    """指定インデックスのノートを削除して保存する。"""
    p = ustx.UstxProject.load(path)
    removed = p.delete_notes(part_index, note_indices)
    p.save()
    return {"removed_count": removed, "summary": p.summary()}


@mcp.tool()
def set_vibrato(path: str, part_index: int, note_index: int,
                 length: Optional[int] = None, period: Optional[int] = None,
                 depth: Optional[int] = None) -> dict:
    """ノートのビブラートを設定する。length=0でビブラート無効。
    period=周期(ms), depth=深さ(cent)。"""
    p = ustx.UstxProject.load(path)
    params = {}
    if length is not None:
        params["length"] = length
    if period is not None:
        params["period"] = period
    if depth is not None:
        params["depth"] = depth
    v = p.set_vibrato(part_index, note_index, **params)
    p.save()
    return {"vibrato": v}


# ============================================================================
# 歌詞の自動割り当て
# ============================================================================

@mcp.tool()
def split_lyrics_to_mora(text: str, auto_kanji: bool = True) -> dict:
    """歌詞文字列を1モーラ(拗音・促音・長音を考慮)ごとに分割する。ノートには割り当てない。"""
    return lyrics.lyrics_to_mora(text, auto_kanji=auto_kanji)


@mcp.tool()
def assign_lyrics(path: str, part_index: int, lyrics_text: str,
                   start_position: int, note_duration: int,
                   tone: Union[int, str] = 60, tones: Optional[list[Union[int, str]]] = None,
                   gap: int = 0, auto_kanji: bool = True) -> dict:
    """歌詞文字列をモーラ分割し、等間隔のノートとして自動生成して指定パートに追加・保存する。
    tone(音名かMIDI番号)は全モーラ共通。tonesを与えるとモーラごとに音高を指定できる
    (数がモーラ数と合わなければ末尾を繰り返す)。position/durationはtick単位(480=1拍)。"""
    def resolve_tone(t):
        return ustx.name_to_tone(t) if isinstance(t, str) else t

    resolved_tone = resolve_tone(tone)
    resolved_tones = [resolve_tone(t) for t in tones] if tones else None

    result = lyrics.assign_lyrics_to_notes(
        lyrics_text, start_position=start_position, note_duration=note_duration,
        tone=resolved_tone, tones=resolved_tones, gap=gap, auto_kanji=auto_kanji,
    )
    p = ustx.UstxProject.load(path)
    p.add_notes(part_index, result["notes"])
    p.save()
    result["summary"] = p.summary()
    return result


# ============================================================================
# クラシック .ust 相互変換
# ============================================================================

@mcp.tool()
def import_legacy_ust(ust_path: str, ustx_path: str, singer: str = "",
                       phonemizer: str = ustx.DEFAULT_PHONEMIZER,
                       track_name: str = "Track1", project_name: str = "Imported Project") -> dict:
    """クラシックUTAUの.ustファイルを読み込み、新しい.ustxプロジェクトとして保存する。"""
    ust_data = ust_legacy.read_ust(ust_path)
    notes = ust_legacy.ust_notes_to_ustx_notes(ust_data["notes"])
    p = ustx.UstxProject.create(name=project_name, bpm=ust_data["tempo"],
                                 singer=singer, phonemizer=phonemizer, track_name=track_name)
    duration = max((n["position"] + n["duration"] for n in notes), default=ustx.RESOLUTION * 4)
    part_idx = p.add_voice_part(name="Imported", position=0, duration=duration)
    if notes:
        p.add_notes(part_idx, notes)
    p.save(ustx_path)
    return {"path": str(ustx_path), "summary": p.summary()}


@mcp.tool()
def export_legacy_ust(ustx_path: str, ust_path: str, part_index: int,
                       tempo: Optional[float] = None) -> dict:
    """.ustxプロジェクトの指定ボイスパートをクラシック.ustファイルとして書き出す。"""
    p = ustx.UstxProject.load(ustx_path)
    notes = p.list_notes(part_index)
    bpm = tempo if tempo is not None else (p.data.get("tempos") or [{"bpm": 120.0}])[0].get("bpm", 120.0)
    ust_legacy.write_ust(ust_path, notes, tempo=bpm)
    return {"path": str(ust_path), "note_count": len(notes)}


# ============================================================================
# ユーティリティ (音名/tick変換)
# ============================================================================

@mcp.tool()
def convert_tone(value: Union[int, str]) -> dict:
    """音名(例:'C4')とMIDI音番号を相互変換する。文字列を渡せば番号を、番号を渡せば音名を返す。"""
    if isinstance(value, str):
        tone = ustx.name_to_tone(value)
        return {"input": value, "tone": tone}
    name = ustx.tone_to_name(int(value))
    return {"input": value, "name": name}


@mcp.tool()
def convert_beats_ticks(beats: Optional[float] = None, ticks: Optional[int] = None) -> dict:
    """拍(四分音符=1.0)とtick(480/拍)を相互変換する。どちらか一方を指定する。"""
    if beats is not None:
        return {"beats": beats, "ticks": ustx.beats_to_ticks(beats)}
    if ticks is not None:
        return {"ticks": ticks, "beats": ustx.ticks_to_beats(ticks)}
    raise ValueError("beats か ticks のどちらかを指定してください")


# ============================================================================
# OpenUtau アプリの操作 (プロセス)
# ============================================================================

@mcp.tool()
def launch_openutau(executable_path: Optional[str] = None, project_path: Optional[str] = None) -> dict:
    """OpenUtauアプリを起動する。executable_path省略時は既知のインストール場所から自動検出する。
    project_pathを指定するとそのプロジェクトを開いた状態で起動する。"""
    return automation.launch(executable_path=executable_path, project_path=project_path)


@mcp.tool()
def close_openutau(force: bool = False) -> dict:
    """起動中のOpenUtauを終了する。force=Trueで強制終了。"""
    return automation.close(force=force)


@mcp.tool()
def is_openutau_running() -> dict:
    """OpenUtauが起動中かどうかを確認する。"""
    return {"running": automation.is_running(), "processes": automation.find_running_processes()}


# ============================================================================
# ライブブリッジ (OpenUtau内蔵プラグイン plugin/UtauMcpBridge との通信)
#
# OpenUtauのPiano Roll「External」メニューで「Claude連携ブリッジ: 開始」を
# 実行しているときだけ使える。開いているプロジェクトを直接読み書きでき、
# 保存やOpenUtauの開き直しをせずに画面へ即座に反映される。
# 未起動の場合は BridgeUnavailableError が返るので、その場合はファイルベースの
# ツール (create_project/add_notes/assign_lyrics 等) を使うこと。
# ============================================================================

@mcp.tool()
def is_bridge_available() -> dict:
    """OpenUtau内蔵ブリッジ(ライブ連携)が使える状態かどうかを確認する。
    Falseの場合、OpenUtauのPiano Roll画面で「External」メニューから
    「Claude連携ブリッジ: 開始」を実行するようユーザーに案内すること。"""
    available = bridge_client.is_available()
    return {"available": available}


@mcp.tool()
def get_live_status() -> dict:
    """ブリッジ経由でOpenUtauの状態(開いているプロジェクト概要含む)を取得する。"""
    return bridge_client.get_status()


@mcp.tool()
def get_live_project() -> dict:
    """ブリッジ経由で、現在OpenUtauに開かれているプロジェクトの概要を取得する。"""
    return bridge_client.get_project()


@mcp.tool()
def list_live_notes(part_index: int) -> list:
    """ブリッジ経由で、現在開いているプロジェクトの指定ボイスパートの全ノートを取得する。"""
    return bridge_client.list_notes(part_index)


@mcp.tool()
def add_notes_live(part_index: int, notes: list[dict]) -> dict:
    """ブリッジ経由で、現在OpenUtauに開かれているプロジェクトにノートを追加し、
    画面に即座に反映する(保存・開き直し不要)。notesの形式はadd_notes()と同じ。"""
    return bridge_client.add_notes(part_index, notes)


@mcp.tool()
def edit_note_live(part_index: int, note_index: int,
                    position: Optional[int] = None, duration: Optional[int] = None,
                    tone: Optional[int] = None, lyric: Optional[str] = None) -> dict:
    """ブリッジ経由で、現在開いているノートを編集し画面に即座に反映する。
    tone/toneは音名ではなくMIDI番号のみ対応(必要ならconvert_toneで変換すること)。"""
    changes = {}
    if position is not None:
        changes["position"] = position
    if duration is not None:
        changes["duration"] = duration
    if tone is not None:
        changes["tone"] = tone
    if lyric is not None:
        changes["lyric"] = lyric
    return bridge_client.edit_note(part_index, note_index, changes)


@mcp.tool()
def delete_notes_live(part_index: int, note_indices: list[int]) -> dict:
    """ブリッジ経由で、現在開いているノートを削除し画面に即座に反映する。"""
    return bridge_client.delete_notes(part_index, note_indices)


@mcp.tool()
def assign_lyrics_live(part_index: int, lyrics_text: str, start_position: int,
                        note_duration: int, tone: Union[int, str] = 60,
                        tones: Optional[list[Union[int, str]]] = None,
                        gap: int = 0, auto_kanji: bool = True) -> dict:
    """歌詞をモーラ分割し、ブリッジ経由で現在開いているプロジェクトに直接ノートを
    追加して画面に即座に反映する(assign_lyricsのライブ版)。"""
    def resolve_tone(t):
        return ustx.name_to_tone(t) if isinstance(t, str) else t

    resolved_tone = resolve_tone(tone)
    resolved_tones = [resolve_tone(t) for t in tones] if tones else None
    result = lyrics.assign_lyrics_to_notes(
        lyrics_text, start_position=start_position, note_duration=note_duration,
        tone=resolved_tone, tones=resolved_tones, gap=gap, auto_kanji=auto_kanji,
    )
    bridge_result = bridge_client.add_notes(part_index, result["notes"])
    result["bridge_result"] = bridge_result
    return result


@mcp.tool()
def save_live(path: Optional[str] = None) -> dict:
    """ブリッジ経由で、現在OpenUtauに開かれているプロジェクトを保存する。
    path省略時は現在のファイルパスに上書き保存。"""
    return bridge_client.save(path)


if __name__ == "__main__":
    mcp.run(transport="stdio")
