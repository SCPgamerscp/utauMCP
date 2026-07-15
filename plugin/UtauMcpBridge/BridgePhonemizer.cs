// -*- coding: utf-8 -*-
// OpenUtau 0.1.565 には(masterブランチと違い)任意コードを実行できる汎用プラグイン
// 拡張点が無く、「Phonemizer」としてPluginsフォルダのdllを読み込む仕組みだけが
// 実際に使える(SearchAllPlugins()参照)。
//
// そのため、あえて「フォニマイザー」として登録し、音源のフォニマイザー選択
// ドロップダウンからこれを選ぶことで手動ON/OFFする方式にしている。
// 実際の発音処理(Process)はダミーで、レンダリング用途ではない。
using OpenUtau.Api;
using OpenUtau.Core;
using OpenUtau.Core.Ustx;

namespace UtauMcpBridge {
    [Phonemizer("Claude連携ブリッジ (発音処理はしません)", "MCP", "utauMCP")]
    public class BridgePhonemizer : Phonemizer {
        public BridgePhonemizer() {
            // トグルではなく常に「起動」を試みる(冪等)。内部で複数回コンストラクタが
            // 呼ばれてもトグルで OFF に戻らないようにする。
            string result = BridgeServer.Start(DocManager.Inst);
            Serilog.Log.Information($"[utauMCP] BridgePhonemizer constructed: {result}");
        }

        public override void SetSinger(USinger singer) {
            // 何もしない (このフォニマイザーは実際の発音処理をしない)
        }

        public override Result Process(Note[] notes, Note? prev, Note? next,
                                        Note? prevNeighbour, Note? nextNeighbour, Note[] prevs) {
            // ダミー実装: 歌詞をそのまま1音素として返す (実レンダリング用途ではない)
            return new Result {
                phonemes = new Phoneme[0],
            };
        }
    }
}
