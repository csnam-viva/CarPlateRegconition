using System.Text.Json;

namespace CarPlate.Desktop;

public sealed class FolderSettings
{
    public string? ProjectFolder { get; set; }
    public string? ModelFolder { get; set; }
    public string? PhotoFolder { get; set; }
}

public static class FolderSettingsStore
{
    public static string DefaultPath => Path.Combine(
        Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
        "CarPlateRecognition", "folders.json");

    public static FolderSettings Load(string path, out string? warning)
    {
        warning = null;
        try
        {
            if (!File.Exists(path)) return new();
            return JsonSerializer.Deserialize<FolderSettings>(File.ReadAllText(path))
                ?? throw new JsonException("설정이 비어 있습니다.");
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or JsonException)
        {
            warning = "이전 폴더 설정을 읽지 못했습니다. 다시 선택하세요: " + ex.Message;
            return new();
        }
    }

    public static void Save(string path, FolderSettings settings)
    {
        path = Path.GetFullPath(path);
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
        try
        {
            File.WriteAllText(temporary, JsonSerializer.Serialize(settings, new JsonSerializerOptions { WriteIndented = true }));
            File.Move(temporary, path, overwrite: true);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
    }
}
