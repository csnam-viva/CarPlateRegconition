using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace CarPlate.Desktop;

public sealed class ResultEntry
{
    public int Sequence { get; init; }
    public DateTime CapturedAt { get; init; }
    public string Source { get; init; } = "";
    public string? GroundTruth { get; init; }
    public string PlateText { get; init; } = "";
    public string Match => GroundTruth is null ? "—" : IsCorrect ? "O" : "X";
    public bool IsCorrect => GroundTruth is not null && Status != "error" &&
        (GroundTruth.Length == 0 ? Status == "no_plate" : GroundTruth == PlateText);
    public string Status { get; init; } = "error";
    public double? Score { get; init; }
    public int? Candidates { get; init; }
    public double? InputMs { get; init; }
    public double? DetectorMs { get; init; }
    public double? OcrMs { get; init; }
    public double? TotalMs { get; init; }
    public double RoundtripMs { get; init; }
    public string? Error { get; init; }
    public string? ImagePath { get; init; }
    public string? CropPath { get; init; }
    public string JsonPath { get; init; } = "";
    public JsonObject Result { get; init; } = new();
}

public sealed class SessionHistory
{
    public string Folder { get; }
    public List<ResultEntry> Entries { get; } = [];
    public SessionHistory(string folder)
    {
        Folder = Path.GetFullPath(folder);
        Directory.CreateDirectory(Folder);
    }

    public ResultEntry Add(JsonObject packet, string source, double roundtripMs, string? truth = null)
    {
        int sequence = Entries.Count + 1;
        string stem = Path.Combine(Folder, sequence.ToString("D6", CultureInfo.InvariantCulture));
        var result = packet["result"]?.DeepClone().AsObject() ?? new JsonObject
        {
            ["status"] = "error", ["plate_text"] = "", ["error"] = "결과 응답 누락"
        };
        var timing = result["timings_ms"] as JsonObject;
        double? input = Number(timing, "input_total");
        double? recognition = Number(timing, "recognition_total");
        var entry = new ResultEntry
        {
            Sequence = sequence, CapturedAt = DateTime.Now, Source = source, GroundTruth = truth,
            PlateText = result["plate_text"]?.GetValue<string>() ?? "",
            Status = result["status"]?.GetValue<string>() ?? "error",
            Score = Number(result, "score"),
            Candidates = result["diagnostics"]?["detected_candidates"]?.GetValue<int>(),
            InputMs = input,
            DetectorMs = Number(timing, "detector"), OcrMs = Number(timing, "ocr"),
            TotalMs = recognition is null ? null : (input ?? 0) + recognition,
            RoundtripMs = roundtripMs, Error = result["error"]?.GetValue<string>(),
            ImagePath = SaveImage(packet["image"], stem + ".input.jpg"),
            CropPath = SaveImage(packet["crop"], stem + ".crop.jpg"),
            JsonPath = stem + ".json", Result = result
        };
        File.WriteAllText(entry.JsonPath, JsonSerializer.Serialize(new
        {
            sequence, entry.CapturedAt, source, ground_truth = truth,
            roundtrip_ms = roundtripMs, image_path = entry.ImagePath,
            crop_path = entry.CropPath, result
        }, new JsonSerializerOptions { WriteIndented = true }), Encoding.UTF8);
        Entries.Add(entry);
        return entry;
    }

    private static double? Number(JsonObject? node, string key)
    {
        double? value = node?[key]?.GetValue<double>();
        return value is not null && double.IsFinite(value.Value) ? value : null;
    }
    private static string? SaveImage(JsonNode? node, string path)
    {
        if (node is null) return null;
        File.WriteAllBytes(path, Convert.FromBase64String(node.GetValue<string>()));
        return path;
    }

    public static void ExportCsv(string path, IEnumerable<ResultEntry> entries)
    {
        static string Text(object? value) => value switch
        {
            null => "", double d => d.ToString("F3", CultureInfo.InvariantCulture),
            DateTime dt => dt.ToString("O", CultureInfo.InvariantCulture), _ => value.ToString() ?? ""
        };
        static string Escape(object? value) => "\"" + Text(value).Replace("\"", "\"\"") + "\"";
        using var writer = new StreamWriter(path, false, new UTF8Encoding(true));
        writer.WriteLine("sequence,captured_at,source,ground_truth,plate_text,match,status,score,candidates,input_ms,detector_ms,ocr_ms,total_ms,roundtrip_ms,error,image_path,json_path");
        foreach (var e in entries)
            writer.WriteLine(string.Join(",", new object?[] { e.Sequence, e.CapturedAt, e.Source,
                e.GroundTruth, e.PlateText, e.Match, e.Status, e.Score, e.Candidates, e.InputMs,
                e.DetectorMs, e.OcrMs, e.TotalMs, e.RoundtripMs, e.Error, e.ImagePath, e.JsonPath }.Select(Escape)));
    }
}
