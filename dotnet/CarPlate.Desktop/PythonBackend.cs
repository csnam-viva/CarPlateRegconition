using System.Diagnostics;
using System.Text;
using System.Text.Json.Nodes;

namespace CarPlate.Desktop;

internal sealed class PythonBackend : IDisposable
{
    private Process? process;
    private Task<string>? errors;
    private readonly SemaphoreSlim gate = new(1, 1);

    public bool IsRunning => process is { HasExited: false };

    public void Start(string root)
    {
        string python = Path.Combine(root, ".venv", "Scripts", "python.exe");
        if (!File.Exists(python)) throw new FileNotFoundException("프로젝트 .venv를 먼저 설치하세요", python);
        Dispose();
        var info = new ProcessStartInfo(python)
        {
            WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardInputEncoding = new UTF8Encoding(false), StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8
        };
        info.ArgumentList.Add("-u"); info.ArgumentList.Add("-m"); info.ArgumentList.Add("carplate.dotnet_bridge");
        info.Environment["PYTHONIOENCODING"] = "utf-8";
        process = Process.Start(info) ?? throw new InvalidOperationException("Python 시작 실패");
        errors = process.StandardError.ReadToEndAsync();
    }

    public async Task<JsonObject> SendAsync(string command, string? path = null, int? index = null)
    {
        await gate.WaitAsync();
        try
        {
            if (process is null || process.HasExited) throw new InvalidOperationException("백엔드가 종료됐습니다. 앱을 다시 시작하세요.");
            var request = new JsonObject { ["command"] = command };
            if (path is not null) request["path"] = path;
            if (index is not null) request["index"] = index.Value;
            await process.StandardInput.WriteLineAsync(request.ToJsonString());
            await process.StandardInput.FlushAsync();
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(120));
            string? line;
            try { line = await process.StandardOutput.ReadLineAsync(timeout.Token); }
            catch (OperationCanceledException)
            {
                process.Kill(entireProcessTree: true);
                throw new TimeoutException("120초 응답 시간 초과. 앱을 다시 시작하세요.");
            }
            if (line is null)
            {
                string detail = errors is not null ? await errors : "";
                throw new InvalidOperationException("백엔드 종료: " + detail);
            }
            var response = JsonNode.Parse(line)?.AsObject() ?? throw new InvalidDataException("JSON 응답 오류");
            if (response["ok"]?.GetValue<bool>() != true)
                throw new InvalidOperationException(response["error"]?.GetValue<string>() ?? "처리 오류");
            return response;
        }
        finally { gate.Release(); }
    }

    public void Dispose()
    {
        if (process is null) return;
        if (!process.HasExited) process.Kill(entireProcessTree: true);
        process.Dispose();
        process = null;
        errors = null;
    }
}
