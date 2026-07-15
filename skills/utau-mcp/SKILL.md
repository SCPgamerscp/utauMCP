---
name: utau-mcp
description: |
  OpenUtau（歌声合成ソフト）をMCPで操作するスキル。
  UST/USTX編集・歌詞の自動割り当て・音源管理・OpenUtauとのリアルタイム連携に使う。
  以下の場面で必ず使うこと：
  - 「OpenUtauでプロジェクトを作って」「歌詞を音符に割り当てて」
  - 「UST(USTX)を編集して」「ノートを追加/削除して」「ボーカルを打ち込んで」
  - 「音源(ボイスバンク)を調べて」「oto.iniを見て」
  - 「OpenUtauを起動して」「今開いているプロジェクトに反映して」
  - UTAU・OpenUtau・歌声合成・ボーカル打ち込みに関する操作全般
---

# utauMCP スキル

OpenUtauのプロジェクトファイル(.ustx)を直接読み書きするファイルベースの操作と、
OpenUtau内蔵プラグイン(`plugin/UtauMcpBridge`)経由で現在開いているプロジェクトを
リアルタイムに操作するライブブリッジの、2系統のツールがある。

---

## 最初に確認すること: ライブブリッジは使えるか

```python
is_bridge_available()
```

- `{"available": true}` → OpenUtauで音源のフォニマイザーに
  「[MCP] Claude連携ブリッジ (発音処理はしません)」が選択済み。
  `*_live` 系ツールが使える(編集が即座に画面へ反映され、保存や開き直しが不要)。
- `{"available": false}` → ファイルベースのツール(`create_project`/`add_notes`/
  `assign_lyrics`等)を使う。OpenUtauが起動中なら、編集後にファイルを開き直す
  よう案内する。ユーザーに次のように案内してもよい:
  「OpenUtauでトラックの『シンガーを選択』の下にあるフォニマイザー名をクリックし、
  リストの『さらに表示 ...』を開いて『[MCP] Claude連携ブリッジ』を選んでください」

---

## 前提知識

- **tick**: OpenUtauの時間単位。1拍(四分音符) = 480 tick 固定。
  `convert_beats_ticks(beats=1)` で変換できる。
- **tone**: MIDI音番号。C4=60, A4=69。ファイルベース系ツールは音名文字列
  ("C4"等)も受け付けるが、`*_live` 系ツールはMIDI番号(int)のみ。
  必要なら `convert_tone("C4")` で変換する。
- **ライブブリッジの仕組み**: OpenUtauには汎用プラグイン拡張点が無いため、
  あえて「フォニマイザー」として登録している。選択すると裏でHTTPサーバーが
  起動し、`DocManager.Inst`(開いているプロジェクトの実体)に直接アクセスする。
  このフォニマイザーは発音処理をしないダミーなので、実際に歌わせたい
  トラックでは使わないこと。

---

## 標準ワークフロー: 歌詞からボーカルを打ち込む

### Step 1: 音源を確認する

```python
list_singers()
# → [{"id": "marirenzoku", "name": "ゆっくり魔理沙連続音", ...}, ...]
```

### Step 2a: ライブブリッジが使える場合

```python
get_live_project()
# → 現在開いているプロジェクトのトラック/ボイスパート一覧 (part_indexを確認)
# ボイスパートが無ければ、OpenUtau側でタイムラインをダブルクリックして
# 作成してもらう必要がある(ライブブリッジにパート新規作成機能は無い)。

assign_lyrics_live(
    part_index=0,
    lyrics_text="こんにちは",
    start_position=0,
    note_duration=240,
    tone=69,  # A4
)
# → 即座にOpenUtauの画面に反映される。保存したい場合は save_live() を呼ぶ
```

### Step 2b: ライブブリッジが使えない場合 (ファイルベース)

```python
create_project(path="C:/.../song.ustx", name="曲名", bpm=128, singer="marirenzoku")
add_voice_part(path="C:/.../song.ustx", name="Vocal", position=0, duration=1920)

assign_lyrics(
    path="C:/.../song.ustx", part_index=0,
    lyrics_text="こんにちは", start_position=0, note_duration=240, tone="A4",
)
```

一つの歌詞を複数の音高にまたがせたい場合は `tones=["C4","D4","E4",...]`
(ライブ版は`tones=[60,62,64,...]`)をモーラ数に合わせて渡す。

### Step 3: 個別調整・保存

```python
# ライブ:
edit_note_live(part_index=0, note_index=3, tone=67)
delete_notes_live(part_index=0, note_indices=[5,6])
save_live()

# ファイルベース:
edit_note(path=..., part_index=0, note_index=3, tone="G4")
delete_notes(path=..., part_index=0, note_indices=[5,6])
```

---

## 音源(oto.ini)を調べる

```python
get_singer_oto("marirenzoku")
search_oto_alias("marirenzoku", "きゃ")
```

複数音程の音源(サブフォルダごとにoto.iniがある)場合は `sub_dir` を指定する。

---

## クラシックUST(.ust)との相互変換

```python
import_legacy_ust(ust_path="C:/.../old.ust", ustx_path="C:/.../new.ustx", singer="marirenzoku")
export_legacy_ust(ustx_path="C:/.../song.ustx", ust_path="C:/.../out.ust", part_index=0)
```

---

## OpenUtauプロセスの起動/終了

```python
is_openutau_running()
launch_openutau(project_path="C:/.../song.ustx")
close_openutau()
```

**注意**: `launch_openutau` で開いても、以前そのプロジェクトでライブブリッジ用
フォニマイザーを選択したことが無ければ、ブリッジは自動起動しない。
一度選択されたプロジェクトは、次回開いたときも自動的に再起動する。

---

## よくある問題と対処

| 問題 | 原因 | 対処 |
|---|---|---|
| `is_bridge_available()`がfalse | フォニマイザー未選択 | 「さらに表示」から「[MCP] Claude連携ブリッジ」を選んでもらう |
| 保存した.ustxをOpenUtauが開いてもノートが古いまま | ファイルベース編集はOpenUtau起動中は自動反映されない | ライブブリッジを使うか、OpenUtau側でプロジェクトを開き直す |
| 音源idが分からない | Singersフォルダの実フォルダ名とcharacter.txtのnameが違う | `list_singers()`のidを使う(nameは表示用) |
| 歌詞のモーラ分割が漢字でおかしい | pykakasi未導入 | `pip install pykakasi`。無い場合は事前にひらがなで渡す |
| ライブブリッジ選択後もレンダリングが無音 | このフォニマイザーは発音処理をしないダミー | 歌わせる用途では通常のフォニマイザーに選び直す |

---

## 参考: .ustxの内部構造 (デバッグ時)

`.ustx`はYAML。トップレベルに `tracks`(トラック=singer/phonemizer指定) と
`voice_parts`(ノートの入れ物、`notes`配列を持つ)がある。各ノートは
`position`/`duration`(tick)、`tone`(MIDI番号)、`lyric`を持つ。
詳細はリポジトリの`utau_mcp/ustx.py`、ライブブリッジ側は
`plugin/UtauMcpBridge/BridgeServer.cs`を参照。
