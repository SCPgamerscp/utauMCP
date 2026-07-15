# -*- coding: utf-8 -*-
"""
歌詞文字列を UTAU/OpenUtau の「1モーラ = 1音符」慣習に沿って分割し、
ノート列に自動で割り当てるモジュール。

分割ルール:
  - 拗音 (きゃ/しゅ/ちょ/ファ 等、小さい ゃゅょぁぃぅぇぉ) は直前の仮名と結合して1モーラ。
  - 促音 (っ/ッ) は単独の1モーラとして扱う (OpenUtauのフォニマイザが子音の詰まりとして解釈できる)。
  - 長音符 (ー) も単独の1モーラとして扱う。
  - 上記以外の仮名は1文字=1モーラ。
  - 漢字が含まれる場合は pykakasi があればひらがなに変換してから分割する
    (無ければ漢字はそのまま1文字1モーラとして扱い、警告を返す)。
"""
from __future__ import annotations

from typing import Optional

_SMALL_Y = set("ゃゅょャュョ")
_SMALL_VOWELS = set("ぁぃぅぇぉァィゥェォ")
_COMBINABLE_SUFFIX = _SMALL_Y | _SMALL_VOWELS

try:
    import pykakasi  # type: ignore
    _KAKASI = pykakasi.kakasi()
    HAS_KAKASI = True
except Exception:
    _KAKASI = None
    HAS_KAKASI = False


def kanji_to_hiragana(text: str) -> str:
    """漢字混じりの文字列をひらがなに変換する。pykakasi が無い場合はそのまま返す。"""
    if not HAS_KAKASI:
        return text
    result = _KAKASI.convert(text)
    return "".join(item["hira"] for item in result)


def split_mora(text: str) -> list[str]:
    """かな文字列を1モーラ単位のリストに分割する。空白は区切りとして除去される。"""
    text = text.replace(" ", "").replace("　", "")
    mora: list[str] = []
    for ch in text:
        if ch in _COMBINABLE_SUFFIX and mora:
            mora[-1] = mora[-1] + ch
        else:
            mora.append(ch)
    return mora


def lyrics_to_mora(text: str, auto_kanji: bool = True) -> dict:
    """
    歌詞文字列をモーラ分割する。漢字が含まれていれば auto_kanji=True のとき変換を試みる。
    戻り値: {"mora": [...], "converted_from_kanji": bool, "kakasi_available": bool}
    """
    original = text
    used_kanji_conv = False
    if auto_kanji and any(_is_kanji(c) for c in text):
        if HAS_KAKASI:
            text = kanji_to_hiragana(text)
            used_kanji_conv = True
    mora = split_mora(text)
    return {
        "mora": mora,
        "original_text": original,
        "converted_text": text if used_kanji_conv else None,
        "converted_from_kanji": used_kanji_conv,
        "kakasi_available": HAS_KAKASI,
    }


def _is_kanji(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff"


def assign_lyrics_to_notes(
    lyrics: str,
    start_position: int,
    note_duration: int,
    tone: int = 60,
    tones: Optional[list[int]] = None,
    gap: int = 0,
    auto_kanji: bool = True,
) -> dict:
    """
    歌詞文字列をモーラ分割し、等間隔のノート列 (position/duration/tone/lyric) を生成する。

    Args:
        lyrics: 歌詞文字列 (ひらがな/カタカナ/漢字混じり可)
        start_position: 最初のノートの開始位置 (tick)
        note_duration: 1ノートあたりの長さ (tick)
        tone: 全ノート共通の音高 (MIDI番号)。tones指定時は無視。
        tones: モーラごとの音高リスト (省略時は tone を全モーラに適用、
               モーラ数と合わない場合は末尾を繰り返す/切り詰める)
        gap: ノート間の隙間 (tick)。0ならレガート。
        auto_kanji: 漢字が含まれる場合にひらがな変換を試みるか

    Returns:
        {"notes": [...], "mora": [...], "converted_from_kanji": bool, "kakasi_available": bool}
    """
    info = lyrics_to_mora(lyrics, auto_kanji=auto_kanji)
    mora_list = info["mora"]
    if not mora_list:
        return {**info, "notes": []}

    if tones:
        if len(tones) < len(mora_list):
            tones = tones + [tones[-1]] * (len(mora_list) - len(tones))
        tones = tones[: len(mora_list)]
    else:
        tones = [tone] * len(mora_list)

    notes = []
    pos = start_position
    for mora, t in zip(mora_list, tones):
        notes.append({
            "position": pos,
            "duration": note_duration,
            "tone": t,
            "lyric": mora,
        })
        pos += note_duration + gap

    return {**info, "notes": notes}
