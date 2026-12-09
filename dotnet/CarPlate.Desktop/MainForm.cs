using System.Text.Json.Nodes;

namespace CarPlate.Desktop;

internal sealed class MainForm : Form
{
    private readonly PythonBackend backend = new();
    private readonly PictureBox picture = new() { Dock = DockStyle.Fill, SizeMode = PictureBoxSizeMode.Zoom, BackColor = Color.Black };
    private readonly PictureBox crop = new() { Width = 280, Height = 80, SizeMode = PictureBoxSizeMode.Zoom };
    private readonly Label number = new() { AutoSize = true, Font = new Font("맑은 고딕", 20), Text = "번호값: —" };
    private readonly Label status = new() { Dock = DockStyle.Bottom, Height = 50, Text = "프로젝트 폴더를 선택하세요. 모델은 models/pretrained 폴더를 선택합니다." };
    private readonly FlowLayoutPanel buttons = new() { Dock = DockStyle.Top, AutoSize = true, WrapContents = true };
    private readonly System.Windows.Forms.Timer cameraTimer = new() { Interval = 200 };
    private readonly Label source = new() { Dock = DockStyle.Top, Height = 25, Text = "입력 미선택" };
    private readonly CheckBox automatic = new() { Text = "카메라 자동 인식 (약 1초 간격)", AutoSize = true, Checked = true };
    private readonly Label modelState = new() { Text = "모델: 미준비", AutoSize = true };
    private readonly SemaphoreSlim operationGate = new(1, 1);
    private DateTime nextRecognition = DateTime.MinValue;
    private bool modelReady;
    private string? root;
    private string[] files = [];
    private int index;
    private bool busy, camera;
    private JsonObject? lastResult;

    public MainForm()
    {
        Text = "번호판 인식 — C# .NET (로컬 Python CPU 추론)";
        Width = 1100; Height = 850; MinimumSize = new Size(800, 600);
        AddButton("프로젝트 폴더", SelectRoot);
        AddButton("로컬 모델 폴더", LoadModel);
        AddButton("JPEG 폴더", SelectImages);
        AddButton("이전", () => ShowFile(-1));
        AddButton("다음", () => ShowFile(1));
        AddButton("내장 카메라", StartCamera);
        AddButton("카메라 중지", StopCamera);
        AddButton("현재 영상 인식", Recognize);
        AddButton("입력 JPEG 저장", SaveFrame);
        AddButton("결과 JSON 저장", SaveResult);
        buttons.Controls.Add(automatic);
        buttons.Controls.Add(modelState);
        var resultPanel = new FlowLayoutPanel { Dock = DockStyle.Bottom, Height = 100 };
        resultPanel.Controls.Add(number); resultPanel.Controls.Add(crop);
        Controls.Add(picture); Controls.Add(resultPanel); Controls.Add(status); Controls.Add(source); Controls.Add(buttons);
        cameraTimer.Tick += async (_, _) =>
        {
            if (busy || !camera) return;
            await Execute(async () =>
            {
                Display(await Send("camera_frame"));
                if (automatic.Checked && modelReady && DateTime.UtcNow >= nextRecognition)
                {
                    await RecognizeFrame();
                    nextRecognition = DateTime.UtcNow.AddSeconds(1);
                }
            }, false);
        };
        FormClosed += (_, _) => { cameraTimer.Stop(); cameraTimer.Dispose(); backend.Dispose(); picture.Image?.Dispose(); crop.Image?.Dispose(); };
    }

    private void AddButton(string text, Func<Task> action)
    {
        var button = new Button { Text = text, AutoSize = true, Height = 34 };
        button.Click += async (_, _) => await Execute(action);
        buttons.Controls.Add(button);
    }

    private async Task Execute(Func<Task> action, bool showBusy = true)
    {
        // Preview must not disable buttons or discard a user click.
        if (!showBusy && busy) return;
        if (showBusy) { cameraTimer.Stop(); buttons.Enabled = false; status.Text = "처리 중…"; }
        await operationGate.WaitAsync();
        busy = true;
        try { await action(); }
        catch (Exception ex)
        {
            cameraTimer.Stop(); camera = false;
            status.Text = "오류: " + ex.Message;
        }
        finally
        {
            busy = false; operationGate.Release();
            if (!IsDisposed)
            {
                if (showBusy) buttons.Enabled = true;
                if (camera) cameraTimer.Start();
            }
        }
    }

    private Task SelectRoot()
    {
        using var dialog = new FolderBrowserDialog { Description = "pyproject.toml과 .venv가 있는 프로젝트 폴더" };
        if (dialog.ShowDialog() != DialogResult.OK) return Task.CompletedTask;
        if (root is not null) throw new InvalidOperationException("프로젝트 변경은 앱을 다시 시작한 뒤 해주세요.");
        if (!File.Exists(Path.Combine(dialog.SelectedPath, "pyproject.toml"))) throw new InvalidDataException("프로젝트 폴더가 아닙니다.");
        backend.Start(dialog.SelectedPath); root = dialog.SelectedPath;
        status.Text = "프로젝트 연결됨. 로컬 모델 폴더와 입력을 선택하세요.";
        return Task.CompletedTask;
    }

    private Task<JsonObject> Send(string command, string? path = null)
    {
        if (root is null) throw new InvalidOperationException("프로젝트 폴더를 먼저 선택하세요.");
        return backend.SendAsync(command, path);
    }

    private async Task LoadModel()
    {
        using var dialog = new FolderBrowserDialog { Description = "manifest.json과 plate.onnx가 있는 models/pretrained 폴더", InitialDirectory = root ?? "" };
        if (dialog.ShowDialog() == DialogResult.OK)
        {
            await StopCamera();
            var reply = await Send("load_model", dialog.SelectedPath);
            modelReady = true; modelState.Text = "모델: CPU 준비 완료";
            status.Text = reply["message"]!.GetValue<string>();
        }
    }

    private async Task SelectImages()
    {
        using var dialog = new FolderBrowserDialog { Description = "번호판 JPEG 사진 폴더" };
        if (dialog.ShowDialog() != DialogResult.OK) return;
        await StopCamera();
        files = Directory.GetFiles(dialog.SelectedPath).Where(p => new[] { ".jpg", ".jpeg" }.Contains(Path.GetExtension(p).ToLowerInvariant())).OrderBy(p => p, StringComparer.OrdinalIgnoreCase).ToArray();
        index = 0;
        ClearResult();
        if (files.Length == 0) { ReplaceImage(picture, null); status.Text = "JPEG 파일이 없습니다."; return; }
        await ShowFile(0);
    }

    private async Task ShowFile(int direction)
    {
        if (files.Length == 0) throw new InvalidOperationException("JPEG 폴더를 먼저 선택하세요.");
        await StopCamera();
        index = (index + direction + files.Length) % files.Length;
        ClearResult(); ReplaceImage(picture, null);
        Display(await Send("image", files[index]));
        source.Text = $"{index + 1}/{files.Length} {files[index]}";
        status.Text = "현재 영상 인식을 누르세요.";
    }

    private async Task StartCamera()
    {
        await Send("camera_open");
        camera = true; ClearResult(); source.Text = "내장 카메라 (인덱스 0)";
        Display(await Send("camera_frame"));
        nextRecognition = DateTime.MinValue;
        cameraTimer.Start();
        status.Text = modelReady ? "카메라 표시 중. 자동 인식 체크 시 주기적으로 인식합니다." : "카메라 표시만 진행 중 — 로컬 모델 폴더를 먼저 선택하세요.";
    }

    private async Task StopCamera()
    {
        cameraTimer.Stop();
        if (camera) { camera = false; await Send("camera_close"); }
    }

    private async Task Recognize()
    {
        if (!modelReady) throw new InvalidOperationException("로컬 모델 폴더(models/pretrained)를 먼저 선택하세요.");
        await StopCamera();
        await RecognizeFrame();
    }

    private async Task RecognizeFrame()
    {
        ClearResult();
        var reply = await Send("recognize");
        Display(reply);
        lastResult = reply["result"]!.AsObject();
        number.Text = "번호값: " + (lastResult["plate_text"]!.GetValue<string>() is { Length: > 0 } value ? value : "—");
        string state = lastResult["status"]!.GetValue<string>() switch
        {
            "success" => "형식 통과 (실제 번호 확인 필요)",
            "no_plate" => "번호판 미검출 — 번호판을 더 크게·정면으로 보여주세요",
            "uncertain" => "문자 인식 불확실 — 확대·초점·기울기를 확인하세요",
            _ => lastResult["status"]!.ToString()
        };
        status.Text = $"{state} | CPU {lastResult["timings_ms"]?["recognition_total"]} ms | 점수 {lastResult["score"]}";
        if (reply["crop"] is JsonNode cropped) ReplaceImage(crop, Decode(cropped.GetValue<string>()));
        if (lastResult["plate_box"] is JsonArray box && picture.Image is not null)
        {
            var preview = new Bitmap(picture.Image);
            using var graphics = Graphics.FromImage(preview);
            using var pen = new Pen(Color.Red, 3);
            graphics.DrawRectangle(pen, box[0]!.GetValue<int>(), box[1]!.GetValue<int>(), box[2]!.GetValue<int>(), box[3]!.GetValue<int>());
            ReplaceImage(picture, preview);
        }
    }

    private async Task SaveFrame()
    {
        await StopCamera();
        using var dialog = new SaveFileDialog { Filter = "JPEG|*.jpg", FileName = "camera-input.jpg" };
        if (dialog.ShowDialog() != DialogResult.OK) return;
        await Send("save_frame", dialog.FileName);
        status.Text = "인식에 사용한 640×480 입력 저장: " + dialog.FileName;
    }

    private Task SaveResult()
    {
        if (lastResult is null) throw new InvalidOperationException("먼저 인식하세요.");
        using var dialog = new SaveFileDialog { Filter = "JSON|*.json", FileName = "recognition-result.json" };
        if (dialog.ShowDialog() == DialogResult.OK)
        {
            File.WriteAllText(dialog.FileName, lastResult.ToJsonString(new System.Text.Json.JsonSerializerOptions { WriteIndented = true }));
            status.Text = "저장 완료: " + dialog.FileName;
        }
        return Task.CompletedTask;
    }

    private void ClearResult() { lastResult = null; number.Text = "번호값: —"; ReplaceImage(crop, null); }
    private void Display(JsonObject reply) { if (reply["image"] is JsonNode image) ReplaceImage(picture, Decode(image.GetValue<string>())); }
    private static Bitmap Decode(string data) { using var stream = new MemoryStream(Convert.FromBase64String(data)); using var image = Image.FromStream(stream); return new Bitmap(image); }
    private static void ReplaceImage(PictureBox view, Image? image) { var old = view.Image; view.Image = image; old?.Dispose(); }
}
