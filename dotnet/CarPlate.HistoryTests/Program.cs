using System.Globalization;
using System.Text.Json.Nodes;
using CarPlate.Desktop;

string folder = Path.Combine(Path.GetTempPath(), "carplate-history-" + Guid.NewGuid());
try
{
    var history = new SessionHistory(folder);
    var packet = JsonNode.Parse("""
    {"image":"AQID", "crop":"BAUG", "result":{"status":"success", "plate_text":"55구1601", "score":0.8,
    "plate_box":[1,2,30,10], "timings_ms":{"input_total":2.5,"recognition_total":10.5,"detector":4,"ocr":6},
    "diagnostics":{"detected_candidates":2}}}
    """)!.AsObject();
    var first = history.Add(packet, "사진,\"원본\".jpg", 20, "55구1601");
    Check(first.IsCorrect && first.Match == "O", "truth match");
    Check(first.TotalMs == 13 && first.RoundtripMs == 20 && first.Candidates == 2, "timing semantics");
    Check(File.ReadAllBytes(first.ImagePath!).SequenceEqual(new byte[] { 1, 2, 3 }), "input snapshot");
    packet["result"]!["plate_text"] = "changed";
    Check(first.Result["plate_text"]!.GetValue<string>() == "55구1601", "history immutable snapshot");
    var replay = JsonNode.Parse(File.ReadAllText(first.JsonPath))!;
    Check(replay["result"]!["plate_text"]!.GetValue<string>() == "55구1601", "JSON replay");
    var failed = history.Add(new JsonObject { ["result"] = new JsonObject { ["status"] = "error", ["plate_text"] = "" } }, "broken.jpg", 5, "");
    Check(!failed.IsCorrect && failed.TotalMs is null && failed.Score is null, "missing measurements and error aren't matches");
    var unlabelled = history.Add(new JsonObject { ["result"] = new JsonObject { ["status"] = "no_plate", ["plate_text"] = "" } }, "frame", 1);
    Check(unlabelled.Match == "—", "no truth means no accuracy");
    string csv = Path.Combine(folder, "results.csv");
    CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("de-DE");
    SessionHistory.ExportCsv(csv, history.Entries);
    string text = File.ReadAllText(csv);
    Check(text.Contains("\"13.000\"") && text.Contains("\"사진,\"\"원본\"\".jpg\""), "CSV culture and escaping");
    Check(history.Entries.Count == 3, "ordered records");
    string settingsPath = Path.Combine(folder, "settings", "folders.json");
    var defaults = FolderSettingsStore.Load(settingsPath, out var initialWarning);
    Check(initialWarning is null && defaults.ProjectFolder is null, "first run defaults");
    var chosen = new FolderSettings { ProjectFolder = "D:\\프로젝트", ModelFolder = "D:\\프로젝트\\models", PhotoFolder = "E:\\차량 사진" };
    FolderSettingsStore.Save(settingsPath, chosen);
    var restored = FolderSettingsStore.Load(settingsPath, out var loadWarning);
    Check(loadWarning is null && restored.ProjectFolder == chosen.ProjectFolder && restored.ModelFolder == chosen.ModelFolder && restored.PhotoFolder == chosen.PhotoFolder, "Unicode folder persistence");
    chosen.PhotoFolder = "E:\\변경된 사진";
    FolderSettingsStore.Save(settingsPath, chosen);
    Check(FolderSettingsStore.Load(settingsPath, out _).PhotoFolder == chosen.PhotoFolder, "replacement save");
    File.WriteAllText(settingsPath, "{broken-json");
    Check(FolderSettingsStore.Load(settingsPath, out var invalidWarning).ProjectFolder is null && invalidWarning is not null, "corrupt settings recovery");
    Console.WriteLine("History/settings tests passed: 13 assertions");
}
finally { Directory.Delete(folder, true); }
static void Check(bool value, string message) { if (!value) throw new Exception(message); }
