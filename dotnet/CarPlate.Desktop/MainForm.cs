using System.ComponentModel;
using System.Diagnostics;
using System.Text.Json.Nodes;
using Microsoft.VisualBasic.FileIO;

namespace CarPlate.Desktop;

internal sealed class MainForm : Form
{
    private readonly PythonBackend backend = new();
    private readonly PictureBox original = View(), detected = View();
    private readonly PictureBox crop = new() { Dock = DockStyle.Fill, SizeMode = PictureBoxSizeMode.Zoom, BackColor = Color.Black };
    private readonly Label number = new() { AutoSize = true, Font = new Font("맑은 고딕", 22), Text = "번호값: —" };
    private readonly TextBox details = new() { Dock = DockStyle.Fill, Multiline = true, ReadOnly = true, WordWrap = false, ScrollBars = ScrollBars.Both };
    private readonly TextBox status = new() { Dock = DockStyle.Bottom, Height = 110, Multiline = true, ReadOnly = true, WordWrap = true, ScrollBars = ScrollBars.Vertical, Text = "프로젝트와 로컬 모델을 선택하세요." };
    private readonly Label modelState = new() { AutoSize = true, Text = "모델: 미준비", Padding = new Padding(3, 8, 3, 0) };
    private readonly ComboBox inputMode = new() { DropDownStyle = ComboBoxStyle.DropDownList, Width = 120 };
    private readonly TextBox folderPath = new() { ReadOnly = true, Width = 290 };
    private readonly NumericUpDown cameraIndex = new() { Minimum = 0, Maximum = 20, Width = 50 };
    private readonly NumericUpDown interval = new() { Minimum = 0, Maximum = 60000, Increment = 100, Value = 300, Width = 70 };
    private readonly CheckBox followLatest = new() { Text = "최신 결과 따라가기", AutoSize = true, Checked = true };
    private readonly DataGridView grid = new()
    {
        Dock = DockStyle.Fill, ReadOnly = true, AutoGenerateColumns = false, AllowUserToAddRows = false,
        AllowUserToDeleteRows = false, MultiSelect = false, SelectionMode = DataGridViewSelectionMode.FullRowSelect,
        RowHeadersVisible = false, BackgroundColor = Color.White,
        AutoSizeColumnsMode = DataGridViewAutoSizeColumnsMode.None,
        ColumnHeadersHeightSizeMode = DataGridViewColumnHeadersHeightSizeMode.AutoSize,
        ScrollBars = ScrollBars.Both, ShowCellToolTips = true,
        AllowUserToResizeColumns = true
    };
    private readonly BindingList<ResultEntry> entries = new();
    private readonly List<Control> setupControls = [];
    private readonly Dictionary<string, string> truths = new(StringComparer.OrdinalIgnoreCase);
    private Button startButton = null!, stopButton = null!;
    private FolderSettings savedFolders = new();
    private string? root;
    private bool modelReady, running, configuring, selecting, closing;
    private CancellationTokenSource? cancellation;
    private SessionHistory? history;
    private readonly Stopwatch runClock = new();

    public MainForm()
    {
        Text = "차량번호판 인식 — C# .NET 실행·성능 비교";
        AutoScaleMode = AutoScaleMode.Dpi;
        Width = 1440; Height = 950; MinimumSize = new Size(1000, 700);
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, RowCount = 2, ColumnCount = 1 };
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        var toolbar = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, WrapContents = true };
        ConfigureButton(toolbar, "프로젝트 폴더", SelectRoot);
        ConfigureButton(toolbar, "로컬 모델 폴더", LoadModel);
        toolbar.Controls.Add(modelState);
        toolbar.Controls.Add(new Label { Text = "입력", AutoSize = true, Padding = new Padding(3, 8, 0, 0) });
        inputMode.Items.AddRange(["JPEG 폴더", "카메라"]); inputMode.SelectedIndex = 0;
        toolbar.Controls.Add(inputMode); setupControls.Add(inputMode);
        toolbar.Controls.Add(folderPath);
        ConfigureButton(toolbar, "사진 폴더…", SelectFolder);
        toolbar.Controls.Add(new Label { Text = "카메라 번호", AutoSize = true, Padding = new Padding(0, 8, 0, 0) });
        toolbar.Controls.Add(cameraIndex); setupControls.Add(cameraIndex);
        toolbar.Controls.Add(new Label { Text = "간격(ms)", AutoSize = true, Padding = new Padding(0, 8, 0, 0) });
        toolbar.Controls.Add(interval); setupControls.Add(interval);
        ConfigureButton(toolbar, "정답 CSV (선택)", LoadTruth);
        ConfigureButton(toolbar, "정답 해제", () => { truths.Clear(); status.Text = "정답 해제: 이후 실행은 정확도를 계산하지 않습니다."; return Task.CompletedTask; });
        var execution = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, WrapContents = true };
        startButton = Button(execution, "시작", async () => await RunAsync());
        stopButton = Button(execution, "정지", () => { Stop(); return Task.CompletedTask; });
        Button(execution, "CSV 저장", ExportCsv);
        Button(execution, "선택 결과 JSON", ExportSelected);
        ConfigureButton(execution, "목록 초기화", () => { ClearHistory(); return Task.CompletedTask; });
        execution.Controls.Add(followLatest);
        var header = new TableLayoutPanel { Dock = DockStyle.Fill, AutoSize = true, ColumnCount = 2, RowCount = 1 };
        header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 70));
        header.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 30));
        header.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        header.Controls.Add(ToolbarGroup("선택 / 설정", toolbar), 0, 0);
        header.Controls.Add(ToolbarGroup("실행 / 결과 저장", execution), 1, 0);
        inputMode.SelectedIndexChanged += (_, _) => UpdateControls();
        var images = ResizableSplit(Orientation.Vertical);
        images.Panel1.Controls.Add(Group("원본 이미지 (640×480)", original));
        var right = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 2 };
        right.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        right.RowStyles.Add(new RowStyle(SizeType.Percent, 75)); right.RowStyles.Add(new RowStyle(SizeType.Percent, 25));
        right.Controls.Add(detected, 0, 0);
        var extra = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 2, RowCount = 1 };
        extra.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        extra.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 40)); extra.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 60));
        extra.Controls.Add(crop, 0, 0); extra.Controls.Add(details, 1, 0);
        right.Controls.Add(extra, 0, 1);
        images.Panel2.Controls.Add(Group("검출 결과 / 번호판 확대", right));
        var results = new TableLayoutPanel { Dock = DockStyle.Fill, RowCount = 2, ColumnCount = 1 };
        results.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        results.RowStyles.Add(new RowStyle(SizeType.AutoSize)); results.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        results.Controls.Add(number, 0, 0); results.Controls.Add(grid, 0, 1);
        var videoResults = ResizableSplit(Orientation.Horizontal);
        videoResults.Panel1.Controls.Add(images);
        videoResults.Panel2.Controls.Add(results);
        layout.Controls.Add(header, 0, 0); layout.Controls.Add(videoResults, 0, 1);
        Shown += (_, _) =>
        {
            SetSplitRatio(videoResults, .62);
            SetSplitRatio(images, .5);
        };
        Controls.Add(layout); Controls.Add(status);
        AddColumn("#", nameof(ResultEntry.Sequence), 45);
        AddColumn("처리 시각", nameof(ResultEntry.CapturedAt), 125, "HH:mm:ss.fff");
        AddColumn("파일 / 프레임", nameof(ResultEntry.Source), 210);
        AddColumn("정답", nameof(ResultEntry.GroundTruth), 110);
        AddColumn("인식 번호", nameof(ResultEntry.PlateText), 120);
        AddColumn("일치", nameof(ResultEntry.Match), 65);
        AddColumn("상태", nameof(ResultEntry.Status), 135);
        AddColumn("인식 점수", nameof(ResultEntry.Score), 100, "F3");
        AddColumn("후보 수", nameof(ResultEntry.Candidates), 85);
        AddColumn("입력 (ms)", nameof(ResultEntry.InputMs), 80, "F1");
        AddColumn("검출 (ms)", nameof(ResultEntry.DetectorMs), 80, "F1");
        AddColumn("OCR (ms)", nameof(ResultEntry.OcrMs), 80, "F1");
        AddColumn("전체 (ms)", nameof(ResultEntry.TotalMs), 80, "F1");
        AddColumn("왕복 (ms)", nameof(ResultEntry.RoundtripMs), 80, "F1");
        AddColumn("오류", nameof(ResultEntry.Error), 240);
        grid.ColumnHeadersDefaultCellStyle.WrapMode = DataGridViewTriState.False;
        grid.ColumnHeadersDefaultCellStyle.Padding = new Padding(5, 7, 5, 7);
        grid.DataSource = entries;
        grid.HandleCreated += (_, _) => EnsureColumnWidths();
        DpiChanged += (_, _) => BeginInvoke((Action)EnsureColumnWidths);
        grid.CellToolTipTextNeeded += (_, e) =>
        {
            if (e.RowIndex < 0 || grid.Rows[e.RowIndex].DataBoundItem is not ResultEntry entry) return;
            e.ToolTipText = grid.Columns[e.ColumnIndex].DataPropertyName switch
            {
                nameof(ResultEntry.Source) => entry.Source,
                nameof(ResultEntry.Error) => entry.Error ?? "",
                nameof(ResultEntry.Status) => entry.Status,
                _ => ""
            };
        };
        grid.CellFormatting += (_, e) =>
        {
            if (e.RowIndex < 0 || grid.Rows[e.RowIndex].DataBoundItem is not ResultEntry entry) return;
            if (grid.Columns[e.ColumnIndex].DataPropertyName == nameof(ResultEntry.Source))
            {
                e.Value = entry.Source.StartsWith("camera:", StringComparison.Ordinal) ? entry.Source : Path.GetFileName(entry.Source);
                e.FormattingApplied = true;
            }
            else if (grid.Columns[e.ColumnIndex].DataPropertyName == nameof(ResultEntry.Status))
            {
                e.Value = StatusText(entry.Status); e.FormattingApplied = true;
            }
            e.CellStyle!.ForeColor = entry.Status == "error" || (entry.GroundTruth is not null && !entry.IsCorrect)
                ? Color.Firebrick : entry.Status == "uncertain" ? Color.DarkGoldenrod : Color.Black;
        };
        grid.SelectionChanged += (_, _) =>
        {
            if (selecting || grid.CurrentRow?.DataBoundItem is not ResultEntry entry) return;
            if (running) followLatest.Checked = false;
            Replay(entry);
        };
        FormClosing += (_, e) =>
        {
            if (running || configuring) { e.Cancel = true; closing = true; Stop(); }
        };
        FormClosed += (_, _) => { backend.Dispose(); original.Image?.Dispose(); detected.Image?.Dispose(); crop.Image?.Dispose(); cancellation?.Dispose(); };
        Shown += async (_, _) => await RestoreFoldersAsync();
        UpdateControls();
    }

    private static SplitContainer ResizableSplit(Orientation orientation)
    {
        // Establish sufficient bounds before setting panel minimums and distance.
        var split = new SplitContainer
        {
            Size = new Size(1200, 600), Orientation = orientation, Dock = DockStyle.Fill,
            SplitterWidth = 8, SplitterIncrement = 1, IsSplitterFixed = false,
            BorderStyle = BorderStyle.FixedSingle, BackColor = SystemColors.ControlDark
        };
        split.Panel1.BackColor = split.Panel2.BackColor = SystemColors.Control;
        split.Panel1MinSize = 100; split.Panel2MinSize = 100;
        SetSplitRatio(split, .5);
        return split;
    }
    private static void SetSplitRatio(SplitContainer split, double ratio)
    {
        int length = split.Orientation == Orientation.Horizontal ? split.ClientSize.Height : split.ClientSize.Width;
        int max = length - split.SplitterWidth - split.Panel2MinSize;
        if (max >= split.Panel1MinSize)
            split.SplitterDistance = Math.Clamp((int)(length * ratio), split.Panel1MinSize, max);
    }
    private static string StatusText(string status) => status switch
    {
        "success" => "형식 통과", "uncertain" => "인식 불확실", "no_plate" => "번호판 미검출",
        "error" => "처리 오류", "model_not_ready" => "모델 미준비", _ => status
    };
    private static GroupBox ToolbarGroup(string title, FlowLayoutPanel content)
    {
        var box = new GroupBox { Text = title, Dock = DockStyle.Fill, AutoSize = true,
            AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(8, 23, 8, 7) };
        content.Margin = new Padding(0);
        box.Controls.Add(content);
        box.SizeChanged += (_, _) => content.MaximumSize = new Size(Math.Max(100, box.ClientSize.Width - box.Padding.Horizontal), 0);
        return box;
    }
    private void EnsureColumnWidths()
    {
        foreach (DataGridViewColumn column in grid.Columns)
        {
            var font = grid.ColumnHeadersDefaultCellStyle.Font ?? grid.Font;
            int minimum = TextRenderer.MeasureText(column.HeaderText, font).Width + grid.ColumnHeadersDefaultCellStyle.Padding.Horizontal + 24;
            if (column.DataPropertyName == nameof(ResultEntry.Status)) minimum = Math.Max(minimum, TextRenderer.MeasureText("번호판 미검출", grid.Font).Width + 24);
            column.MinimumWidth = Math.Max(45, minimum);
            if (column.Width < column.MinimumWidth) column.Width = column.MinimumWidth;
        }
    }
    private static PictureBox View() => new() { Dock = DockStyle.Fill, SizeMode = PictureBoxSizeMode.Zoom, BackColor = Color.Black };
    private static GroupBox Group(string title, Control content)
    { var box = new GroupBox { Text = title, Dock = DockStyle.Fill, Padding = new Padding(5) }; box.Controls.Add(content); return box; }
    private Button Button(FlowLayoutPanel bar, string text, Func<Task> action)
    {
        var button = new Button { Text = text, AutoSize = true, Height = 32 };
        button.Click += async (_, _) => { try { await action(); } catch (Exception ex) { status.Text = "오류: " + ex.Message; } };
        bar.Controls.Add(button); return button;
    }
    private void ConfigureButton(FlowLayoutPanel bar, string text, Func<Task> action)
    {
        var button = Button(bar, text, async () =>
        {
            if (running || configuring) return;
            configuring = true; UpdateControls();
            try { await action(); }
            finally { configuring = false; UpdateControls(); CloseIfRequested(); }
        });
        setupControls.Add(button);
    }
    private void AddColumn(string title, string property, int width, string? format = null)
    {
        grid.Columns.Add(new DataGridViewTextBoxColumn { HeaderText = title, DataPropertyName = property, Width = width,
            SortMode = DataGridViewColumnSortMode.NotSortable,
            DefaultCellStyle = new DataGridViewCellStyle { Format = format ?? "", NullValue = "—", Padding = new Padding(4, 0, 4, 0) } });
    }
    private void UpdateControls()
    {
        bool idle = !running && !configuring;
        foreach (var control in setupControls) control.Enabled = idle;
        startButton.Enabled = idle && modelReady;
        stopButton.Enabled = running && cancellation?.IsCancellationRequested != true;
        cameraIndex.Enabled = idle && inputMode.SelectedIndex == 1;
    }
    private Task<JsonObject> Send(string command, string? path = null, int? index = null)
    { if (root is null) throw new InvalidOperationException("프로젝트 폴더를 선택하세요."); return backend.SendAsync(command, path, index); }

    private static string ExistingFolder(string? path) => Directory.Exists(path) ? path! : "";
    private string SaveFolders()
    {
        try { FolderSettingsStore.Save(FolderSettingsStore.DefaultPath, savedFolders); return ""; }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
        { return " / 폴더 설정 저장 실패: " + ex.Message; }
    }
    private async Task RestoreFoldersAsync()
    {
        configuring = true; UpdateControls();
        var messages = new List<string>();
        try
        {
            savedFolders = FolderSettingsStore.Load(FolderSettingsStore.DefaultPath, out var warning);
            if (warning is not null) messages.Add(warning);
            if (!string.IsNullOrWhiteSpace(savedFolders.PhotoFolder))
            {
                folderPath.Text = savedFolders.PhotoFolder;
                if (!Directory.Exists(savedFolders.PhotoFolder)) messages.Add("사진 폴더가 없어졌습니다. 다시 선택하세요.");
            }
            if (!string.IsNullOrWhiteSpace(savedFolders.ProjectFolder))
            {
                try
                {
                    if (!File.Exists(Path.Combine(savedFolders.ProjectFolder, "pyproject.toml")))
                        throw new DirectoryNotFoundException("프로젝트 폴더 또는 pyproject.toml 없음");
                    backend.Start(savedFolders.ProjectFolder); root = savedFolders.ProjectFolder;
                    messages.Add("프로젝트 폴더 복원 완료");
                }
                catch (Exception ex) { messages.Add("프로젝트 복원 실패: " + ex.Message); }
            }
            if (root is not null && !string.IsNullOrWhiteSpace(savedFolders.ModelFolder))
            {
                modelState.Text = "모델: 이전 선택 로딩 중…";
                try
                {
                    await Send("load_model", savedFolders.ModelFolder);
                    modelReady = true; modelState.Text = "모델: CPU 준비 완료";
                    messages.Add("로컬 모델 자동 로딩 완료 — 입력 확인 후 시작을 누르세요.");
                }
                catch (Exception ex)
                {
                    modelReady = false; modelState.Text = "모델: 복원 실패";
                    messages.Add("모델 복원 실패. 로컬 모델 폴더를 다시 선택하세요: " + ex.Message);
                }
            }
            status.Text = messages.Count > 0 ? string.Join(" / ", messages) : "프로젝트와 로컬 모델 폴더를 선택하세요.";
        }
        finally { configuring = false; UpdateControls(); CloseIfRequested(); }
    }
    private Task SelectRoot()
    {
        using var dialog = new FolderBrowserDialog { Description = "pyproject.toml과 .venv가 있는 프로젝트 폴더", InitialDirectory = ExistingFolder(savedFolders.ProjectFolder) };
        if (dialog.ShowDialog() != DialogResult.OK) return Task.CompletedTask;
        if (!File.Exists(Path.Combine(dialog.SelectedPath, "pyproject.toml"))) throw new InvalidDataException("프로젝트 폴더가 아닙니다.");
        if (!string.Equals(root, dialog.SelectedPath, StringComparison.OrdinalIgnoreCase))
        {
            backend.Start(dialog.SelectedPath); root = dialog.SelectedPath;
            modelReady = false; modelState.Text = "모델: 미준비";
        }
        savedFolders.ProjectFolder = root;
        status.Text = "프로젝트 연결됨. 필요하면 로컬 모델 폴더를 선택하세요." + SaveFolders();
        return Task.CompletedTask;
    }
    private async Task LoadModel()
    {
        if (root is null) throw new InvalidOperationException("프로젝트 폴더를 먼저 선택하세요.");
        using var dialog = new FolderBrowserDialog { Description = "models/pretrained 선택", InitialDirectory = ExistingFolder(savedFolders.ModelFolder) is { Length: > 0 } previous ? previous : ExistingFolder(Path.Combine(root, "models", "pretrained")) };
        if (dialog.ShowDialog() != DialogResult.OK) return;
        modelState.Text = "모델: 로딩 중…";
        try
        {
            var reply = await Send("load_model", dialog.SelectedPath);
            modelReady = true; modelState.Text = "모델: CPU 준비 완료";
            savedFolders.ModelFolder = dialog.SelectedPath;
            status.Text = reply["message"]!.ToString() + SaveFolders();
        }
        catch { modelReady = false; modelState.Text = "모델: 로딩 실패"; throw; }
    }
    private Task SelectFolder()
    {
        using var dialog = new FolderBrowserDialog { Description = "순차 처리할 JPEG 폴더", InitialDirectory = ExistingFolder(savedFolders.PhotoFolder) };
        if (dialog.ShowDialog() == DialogResult.OK)
        {
            folderPath.Text = dialog.SelectedPath; savedFolders.PhotoFolder = dialog.SelectedPath;
            status.Text = "사진 폴더 선택: " + dialog.SelectedPath + SaveFolders();
        }
        return Task.CompletedTask;
    }
    private Task LoadTruth()
    {
        using var dialog = new OpenFileDialog { Filter = "정답 CSV|*.csv", Title = "image,plate_text 헤더의 UTF-8 CSV" };
        if (dialog.ShowDialog() != DialogResult.OK) return Task.CompletedTask;
        var loaded = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
        using var parser = new TextFieldParser(dialog.FileName, System.Text.Encoding.UTF8) { TextFieldType = FieldType.Delimited, HasFieldsEnclosedInQuotes = true };
        parser.SetDelimiters(",");
        var header = parser.ReadFields() ?? throw new InvalidDataException("빈 CSV");
        int imageCol = Array.IndexOf(header, "image"), textCol = Array.IndexOf(header, "plate_text");
        if (imageCol < 0 || textCol < 0) throw new InvalidDataException("필수 헤더: image,plate_text");
        while (!parser.EndOfData)
        {
            var fields = parser.ReadFields()!;
            if (fields.Length <= Math.Max(imageCol, textCol) || string.IsNullOrWhiteSpace(fields[imageCol])) throw new InvalidDataException("CSV 행 형식 오류");
            string path = Path.GetFullPath(Path.Combine(Path.GetDirectoryName(dialog.FileName)!, fields[imageCol]));
            if (!loaded.TryAdd(path, fields[textCol].Trim().Normalize())) throw new InvalidDataException("정답 CSV 중복 이미지: " + path);
        }
        truths.Clear(); foreach (var pair in loaded) truths.Add(pair.Key, pair.Value);
        status.Text = $"정답 {truths.Count}건 로드. CSV 위치 기준 상대 이미지 경로를 사용합니다.";
        return Task.CompletedTask;
    }

    private async Task RunAsync()
    {
        if (running || configuring) return;
        if (!modelReady || root is null) throw new InvalidOperationException("프로젝트와 모델을 준비하세요.");
        bool camera = inputMode.SelectedIndex == 1;
        string[] files = [];
        if (!camera)
        {
            if (!Directory.Exists(folderPath.Text)) throw new DirectoryNotFoundException("JPEG 폴더를 선택하세요.");
            files = Directory.GetFiles(folderPath.Text).Where(p => new[] { ".jpg", ".jpeg" }.Contains(Path.GetExtension(p).ToLowerInvariant())).OrderBy(p => p, StringComparer.OrdinalIgnoreCase).ToArray();
            if (files.Length == 0) throw new InvalidOperationException("폴더에 JPEG 파일이 없습니다.");
        }
        ClearHistory();
        history = new SessionHistory(Path.Combine(root, "outputs", "desktop-sessions", DateTime.Now.ToString("yyyyMMdd-HHmmss") + "-" + Guid.NewGuid().ToString("N")[..6]));
        cancellation?.Dispose(); cancellation = new CancellationTokenSource();
        var token = cancellation.Token;
        runClock.Restart();
        running = true; followLatest.Checked = true; UpdateControls();
        bool cameraOpened = false;
        string end = "완료";
        try
        {
            if (camera) { await Send("camera_open", index: (int)cameraIndex.Value); cameraOpened = true; }
            for (int index = 0; camera || index < files.Length; index++)
            {
                if (token.IsCancellationRequested) { end = "정지"; break; }
                string item = camera ? $"camera:{cameraIndex.Value} frame:{index + 1}" : files[index];
                JsonObject? input = null;
                var clock = Stopwatch.StartNew();
                JsonObject packet;
                try
                {
                    status.Text = $"처리 중: {item}";
                    input = camera ? await Send("camera_frame") : await Send("image", item);
                    if (followLatest.Checked) { ShowInput(input); }
                    packet = await Send("recognize");
                }
                catch (Exception ex)
                {
                    packet = new JsonObject { ["result"] = new JsonObject { ["status"] = "error", ["plate_text"] = "", ["error"] = ex.Message } };
                    if (input?["image"] is JsonNode image) packet["image"] = image.DeepClone();
                    // Camera/transport errors terminate acquisition after preserving the error row.
                    if (camera || ex is TimeoutException || !backend.IsRunning) end = "오류로 정지";
                }
                clock.Stop();
                string? truth = !camera && truths.TryGetValue(Path.GetFullPath(item), out var expected) ? expected : null;
                var entry = history.Add(packet, item, clock.Elapsed.TotalMilliseconds, truth);
                selecting = true;
                try
                {
                    entries.Add(entry);
                    if (followLatest.Checked)
                    {
                        grid.ClearSelection(); grid.CurrentCell = grid.Rows[entries.Count - 1].Cells[0];
                        grid.Rows[entries.Count - 1].Selected = true; Replay(entry);
                    }
                }
                finally { selecting = false; }
                ShowSummary("실행 중");
                if (end == "오류로 정지") break;
                if (token.IsCancellationRequested) { end = "정지"; break; }
                if (camera || index + 1 < files.Length) await Task.Delay((int)interval.Value, token);
            }
        }
        catch (OperationCanceledException) { end = "정지"; }
        catch (Exception ex) { end = "오류: " + ex.Message; }
        finally
        {
            if (cameraOpened) { try { await Send("camera_close"); } catch (Exception ex) { end += " / 카메라 종료 오류: " + ex.Message; } }
            runClock.Stop();
            running = false; UpdateControls(); ShowSummary(end); CloseIfRequested();
        }
    }
    private void Stop()
    {
        cancellation?.Cancel();
        if (running) status.Text = "정지 요청됨 — 진행 중인 항목을 마친 후 정지합니다.";
        UpdateControls();
    }
    private void CloseIfRequested() { if (closing && !running && !configuring) BeginInvoke((Action)Close); }
    private void ClearHistory()
    {
        selecting = true;
        try { entries.Clear(); history = null; number.Text = "번호값: —"; details.Clear(); Replace(original, null); Replace(detected, null); Replace(crop, null); }
        finally { selecting = false; }
        status.Text = "목록 초기화. 이전 실행 폴더의 기록은 보존됩니다.";
    }
    private void ShowSummary(string state)
    {
        var measured = entries.Where(e => e.TotalMs.HasValue).ToArray();
        var labeled = entries.Where(e => e.GroundTruth is not null).ToArray();
        string accuracy = labeled.Length == 0 ? "정확도: 정답 없음" : $"정답 일치 {labeled.Count(e => e.IsCorrect)}/{labeled.Length} ({100.0 * labeled.Count(e => e.IsCorrect) / labeled.Length:F1}%)";
        var times = measured.Select(e => e.TotalMs!.Value).OrderBy(t => t).ToArray();
        double p95 = times.Length == 0 ? 0 : times[Math.Max(0, (int)Math.Ceiling(times.Length * .95) - 1)];
        string speed = times.Length == 0 ? "처리시간 미측정" : $"평균 {times.Average():F1} / 최대 {times.Max():F1} / P95 {p95:F1} ms";
        double rate = runClock.Elapsed.TotalSeconds > 0 ? entries.Count / runClock.Elapsed.TotalSeconds : 0;
        status.Text = $"{state} | 처리 {entries.Count}, 번호출력 {entries.Count(e => e.PlateText.Length > 0)}, 오류 {entries.Count(e => e.Status == "error")} | {accuracy}\r\n{speed} | 처리량 {rate:F2}건/s (간격·저장 포함)\r\n저장: {history?.Folder}";
    }
    private void ShowInput(JsonObject packet)
    {
        if (packet["image"] is JsonNode image) Replace(original, Decode(image.GetValue<string>()));
        Replace(detected, null); Replace(crop, null);
    }
    private void Replay(ResultEntry entry)
    {
        try
        {
            Replace(original, LoadImage(entry.ImagePath));
            Replace(detected, LoadImage(entry.ImagePath));
            Replace(crop, LoadImage(entry.CropPath));
            if (entry.Result["plate_box"] is JsonArray box && detected.Image is not null)
            {
                using var graphics = Graphics.FromImage(detected.Image);
                using var pen = new Pen(Color.Red, 3);
                graphics.DrawRectangle(pen, box[0]!.GetValue<int>(), box[1]!.GetValue<int>(), box[2]!.GetValue<int>(), box[3]!.GetValue<int>());
                detected.Invalidate();
            }
            number.Text = $"번호값: {(entry.PlateText.Length > 0 ? entry.PlateText : "—")}";
            details.Text = $"#{entry.Sequence} {entry.Source}\r\n상태: {StatusText(entry.Status)} ({entry.Status})\r\n정답: {entry.GroundTruth ?? "없음"} / 일치: {entry.Match}\r\n인식 점수: {entry.Score?.ToString("F3") ?? "미측정"} (정확도 아님)\r\n입력: {entry.InputMs:F1} / 검출: {entry.DetectorMs:F1} / OCR: {entry.OcrMs:F1} ms\r\n전체: {entry.TotalMs:F1} / 왕복: {entry.RoundtripMs:F1} ms\r\n{entry.Error}\r\n{entry.JsonPath}";
        }
        catch (Exception ex) { details.Text = "기록 표시 오류: " + ex.Message; }
    }
    private Task ExportCsv()
    {
        if (entries.Count == 0) throw new InvalidOperationException("저장할 결과가 없습니다.");
        using var dialog = new SaveFileDialog { Filter = "CSV|*.csv", FileName = "recognition-results.csv" };
        if (dialog.ShowDialog() == DialogResult.OK) { SessionHistory.ExportCsv(dialog.FileName, entries.ToArray()); status.Text = "CSV 저장: " + dialog.FileName; }
        return Task.CompletedTask;
    }
    private Task ExportSelected()
    {
        if (grid.CurrentRow?.DataBoundItem is not ResultEntry entry) throw new InvalidOperationException("결과 행을 선택하세요.");
        using var dialog = new SaveFileDialog { Filter = "JSON|*.json", FileName = $"result-{entry.Sequence:D6}.json" };
        if (dialog.ShowDialog() == DialogResult.OK) { if (Path.GetFullPath(dialog.FileName) != Path.GetFullPath(entry.JsonPath)) File.Copy(entry.JsonPath, dialog.FileName, true); status.Text = "JSON 저장: " + dialog.FileName; }
        return Task.CompletedTask;
    }
    private static Bitmap? LoadImage(string? path) { if (path is null) return null; using var image = Image.FromFile(path); return new Bitmap(image); }
    private static Bitmap Decode(string data) { using var stream = new MemoryStream(Convert.FromBase64String(data)); using var image = Image.FromStream(stream); return new Bitmap(image); }
    private static void Replace(PictureBox view, Image? image) { var old = view.Image; view.Image = image; old?.Dispose(); }
}
