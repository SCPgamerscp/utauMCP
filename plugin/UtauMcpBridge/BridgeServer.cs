// -*- coding: utf-8 -*-
// utauMCP の OpenUtau内蔵ブリッジ。
// OpenUtauプロセス内で動くHTTPサーバー。DocManager.Inst に直接アクセスし、
// 開いているプロジェクトをリアルタイムで読み書きする。
//
// localhost限定 (127.0.0.1) でバインドし、外部からは接続できない。
// 認証トークンは付けていない (ユーザー了承済み)。
//
// 起動/終了は BridgePhonemizer.cs (音源のフォニマイザー選択ドロップダウンから
// 「Claude連携ブリッジ」を選ぶとトグルされる) がトリガーする。
using System;
using System.Collections.Generic;
using System.Linq;
using System.Net;
using System.Text;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using OpenUtau.Core;
using OpenUtau.Core.Ustx;

namespace UtauMcpBridge {
    public static class BridgeServer {
        public const int Port = 51127;

        private static HttpListener? _listener;
        private static Thread? _thread;
        private static readonly object _lock = new object();

        public static bool IsRunning {
            get { lock (_lock) { return _listener != null && _listener.IsListening; } }
        }

        public static string Start(DocManager docManager) {
            lock (_lock) {
                if (_listener != null && _listener.IsListening) {
                    return $"既に起動しています (http://127.0.0.1:{Port}/)";
                }
                try {
                    var listener = new HttpListener();
                    listener.Prefixes.Add($"http://127.0.0.1:{Port}/");
                    listener.Start();
                    _listener = listener;
                    _thread = new Thread(() => Loop(listener, docManager)) { IsBackground = true };
                    _thread.Start();
                    return $"Claude連携ブリッジを起動しました (http://127.0.0.1:{Port}/)";
                } catch (Exception e) {
                    return $"起動に失敗しました: {e.Message}";
                }
            }
        }

        public static string Stop() {
            lock (_lock) {
                if (_listener == null) {
                    return "起動していません";
                }
                try {
                    _listener.Stop();
                    _listener.Close();
                } catch {
                    // ignore
                }
                _listener = null;
                return "Claude連携ブリッジを終了しました";
            }
        }

        private static void Loop(HttpListener listener, DocManager docManager) {
            while (listener.IsListening) {
                HttpListenerContext ctx;
                try {
                    ctx = listener.GetContext();
                } catch {
                    break; // listener stopped
                }
                ThreadPool.QueueUserWorkItem(_ => HandleRequest(ctx, docManager));
            }
        }

        private static void HandleRequest(HttpListenerContext ctx, DocManager docManager) {
            try {
                string path = ctx.Request.Url?.AbsolutePath ?? "/";
                string method = ctx.Request.HttpMethod;
                string body = "";
                if (ctx.Request.HasEntityBody) {
                    using var reader = new System.IO.StreamReader(ctx.Request.InputStream, Encoding.UTF8);
                    body = reader.ReadToEnd();
                }
                JsonNode result;
                try {
                    result = Route(path, method, body, docManager) ?? new JsonObject();
                    WriteJson(ctx.Response, 200, result);
                } catch (Exception e) {
                    Serilog.Log.Error(e, $"[utauMCP] Route error: {method} {path}");
                    WriteJson(ctx.Response, 500, new JsonObject { ["error"] = e.ToString() });
                }
            } catch {
                // レスポンス書き込み自体が失敗した場合は何もできない
            }
        }

        private static void WriteJson(HttpListenerResponse response, int status, JsonNode node) {
            response.StatusCode = status;
            response.ContentType = "application/json; charset=utf-8";
            byte[] buffer = Encoding.UTF8.GetBytes(node.ToJsonString());
            response.ContentLength64 = buffer.Length;
            response.OutputStream.Write(buffer, 0, buffer.Length);
            response.OutputStream.Close();
        }

        // DocManagerの操作はUIスレッドで行う必要があるため、PostOnUIThread経由で実行し
        // 完了を待って結果を返す (HTTPハンドラ側からは同期呼び出しに見える)。
        private static T RunOnUIThread<T>(DocManager docManager, Func<T> func) {
            var tcs = new TaskCompletionSource<T>();
            docManager.PostOnUIThread(() => {
                try {
                    tcs.SetResult(func());
                } catch (Exception e) {
                    tcs.SetException(e);
                }
            });
            return tcs.Task.GetAwaiter().GetResult();
        }

        private static List<UVoicePart> VoiceParts(UProject project) =>
            project.parts.OfType<UVoicePart>().ToList();

        private static JsonObject NoteToJson(UNote n) => new JsonObject {
            ["position"] = n.position,
            ["duration"] = n.duration,
            ["tone"] = n.tone,
            ["lyric"] = n.lyric,
        };

        private static JsonObject ProjectSummary(UProject project) {
            var tracks = new JsonArray();
            for (int i = 0; i < project.tracks.Count; i++) {
                var t = project.tracks[i];
                tracks.Add(new JsonObject {
                    ["index"] = i,
                    ["track_name"] = t.TrackName,
                    ["singer"] = t.singer,
                });
            }
            var parts = new JsonArray();
            var vps = VoiceParts(project);
            for (int i = 0; i < vps.Count; i++) {
                var p = vps[i];
                parts.Add(new JsonObject {
                    ["index"] = i,
                    ["name"] = p.name,
                    ["position"] = p.position,
                    ["duration"] = p.Duration,
                    ["note_count"] = p.notes.Count,
                });
            }
            return new JsonObject {
                ["name"] = project.name,
                ["file_path"] = project.FilePath,
                ["tracks"] = tracks,
                ["voice_parts"] = parts,
            };
        }

        private static int AsInt(JsonNode? node, int fallback = 0) =>
            node == null ? fallback : (int)node.AsValue().GetValue<double>();

        private static string AsStr(JsonNode? node, string fallback = "") =>
            node == null ? fallback : (node.AsValue().GetValue<string>() ?? fallback);

        private static JsonNode? Route(string path, string method, string body, DocManager docManager) {
            var project = docManager.Project;

            if (path == "/status" && method == "GET") {
                return new JsonObject {
                    ["running"] = true,
                    ["port"] = Port,
                    ["project"] = ProjectSummary(project),
                };
            }

            if (path == "/project" && method == "GET") {
                return ProjectSummary(project);
            }

            var notesMatch = Regex.Match(path, @"^/voice_parts/(\d+)/notes$");
            if (notesMatch.Success) {
                int partIndex = int.Parse(notesMatch.Groups[1].Value);

                if (method == "GET") {
                    return RunOnUIThread(docManager, () => {
                        var part = VoiceParts(project)[partIndex];
                        var arr = new JsonArray();
                        foreach (var n in part.notes) arr.Add(NoteToJson(n));
                        return (JsonNode)arr;
                    });
                }

                if (method == "POST") {
                    var payload = JsonNode.Parse(body)!.AsObject();
                    var notesArr = payload["notes"]!.AsArray();
                    return RunOnUIThread(docManager, () => {
                        var part = VoiceParts(project)[partIndex];
                        var newNotes = new List<UNote>();
                        foreach (var nJson in notesArr) {
                            var obj = nJson!.AsObject();
                            var note = project.CreateNote(
                                AsInt(obj["tone"]), AsInt(obj["position"]), AsInt(obj["duration"]));
                            note.lyric = AsStr(obj["lyric"], "a");
                            newNotes.Add(note);
                        }
                        docManager.StartUndoGroup();
                        try { docManager.ExecuteCmd(new AddNoteCommand(part, newNotes)); } finally { docManager.EndUndoGroup(); }
                        return (JsonNode)ProjectSummary(project);
                    });
                }

                if (method == "DELETE") {
                    var payload = string.IsNullOrEmpty(body) ? new JsonObject() : JsonNode.Parse(body)!.AsObject();
                    var indices = (payload["note_indices"]?.AsArray() ?? new JsonArray())
                        .Select(x => AsInt(x)).ToHashSet();
                    return RunOnUIThread(docManager, () => {
                        var part = VoiceParts(project)[partIndex];
                        var list = part.notes.ToList();
                        var toRemove = indices.Where(i => i >= 0 && i < list.Count).Select(i => list[i]).ToList();
                        docManager.StartUndoGroup();
                        try { docManager.ExecuteCmd(new RemoveNoteCommand(part, toRemove)); } finally { docManager.EndUndoGroup(); }
                        return (JsonNode)ProjectSummary(project);
                    });
                }
            }

            var editMatch = Regex.Match(path, @"^/voice_parts/(\d+)/notes/(\d+)$");
            if (editMatch.Success && method == "PUT") {
                int partIndex = int.Parse(editMatch.Groups[1].Value);
                int noteIndex = int.Parse(editMatch.Groups[2].Value);
                var payload = JsonNode.Parse(body)!.AsObject();
                return RunOnUIThread(docManager, () => {
                    var part = VoiceParts(project)[partIndex];
                    var list = part.notes.ToList();
                    var old = list[noteIndex];
                    var updated = project.CreateNote(
                        payload.ContainsKey("tone") ? AsInt(payload["tone"]) : old.tone,
                        payload.ContainsKey("position") ? AsInt(payload["position"]) : old.position,
                        payload.ContainsKey("duration") ? AsInt(payload["duration"]) : old.duration);
                    updated.lyric = payload.ContainsKey("lyric") ? AsStr(payload["lyric"], old.lyric) : old.lyric;
                    docManager.StartUndoGroup();
                    try { docManager.ExecuteCmd(new RemoveNoteCommand(part, old)); docManager.ExecuteCmd(new AddNoteCommand(part, updated)); } finally { docManager.EndUndoGroup(); }
                    return (JsonNode)ProjectSummary(project);
                });
            }

            if (path == "/save" && method == "POST") {
                string? savePath = null;
                if (!string.IsNullOrEmpty(body)) {
                    var payload = JsonNode.Parse(body)?.AsObject();
                    if (payload != null && payload.ContainsKey("path")) {
                        savePath = payload["path"]?.GetValue<string>();
                    }
                }
                return RunOnUIThread(docManager, () => {
                    docManager.ExecuteCmd(new SaveProjectNotification(savePath ?? ""));
                    return (JsonNode)new JsonObject { ["saved"] = true, ["path"] = savePath ?? project.FilePath };
                });
            }

            return new JsonObject { ["error"] = $"unknown route: {method} {path}" };
        }
    }
}
