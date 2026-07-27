namespace EdmClassifier.Web;

/// <summary>
/// Tiny in-memory i18n. A full IStringLocalizer + .resx setup is overkill for a
/// dozen UI strings — this is a dictionary and a change event. Scoped per circuit.
/// </summary>
public sealed class Localization
{
    public string Lang { get; private set; } = "en";
    public event Action? OnChange;

    public void SetLang(string lang)
    {
        if (lang == Lang) return;
        Lang = lang;
        OnChange?.Invoke();
    }

    public string this[string key] =>
        Strings.TryGetValue(key, out var t) && t.TryGetValue(Lang, out var s) ? s : key;

    // key -> { lang -> text }
    private static readonly Dictionary<string, Dictionary<string, string>> Strings = new()
    {
        ["brand"]       = new() { ["en"] = "EDM Classifier",            ["zh"] = "EDM 曲風分類器" },
        ["title"]       = new() { ["en"] = "EDM Subgenre Classifier",   ["zh"] = "EDM 曲風分類器" },
        ["subtitle"]    = new()
        {
            ["en"] = "Upload a track and get a ranked guess at its subgenre. Zero-shot with a pre-trained CLAP model — coarse genres, not a trained classifier.",
            ["zh"] = "上傳一段音檔，取得依信心分數排序的曲風猜測。使用預訓練的 CLAP 模型做 zero-shot 分類 —— 粗略曲風，並非訓練過的分類器。",
        },
        ["choose"]      = new() { ["en"] = "Choose an .mp3 or .wav file", ["zh"] = "選擇 .mp3 或 .wav 檔案" },
        ["tooLarge"]    = new()
        {
            ["en"] = "(file too large to preview inline — classification still works)",
            ["zh"] = "（檔案太大無法內嵌試聽 —— 仍可分類）",
        },
        ["classify"]    = new() { ["en"] = "Classify track", ["zh"] = "開始分類" },
        ["classifying"] = new() { ["en"] = "Classifying…",   ["zh"] = "分類中…" },
        ["analysing"]   = new()
        {
            ["en"] = "Analysing audio — a few seconds on a cold start.",
            ["zh"] = "分析音訊中 —— 冷啟動時約需數秒。",
        },
        ["results"]     = new() { ["en"] = "Results", ["zh"] = "分類結果" },
        ["top"]         = new() { ["en"] = "Top:",    ["zh"] = "最高：" },
        ["or"]          = new() { ["en"] = "or",      ["zh"] = "或" },
        ["urlLabel"]    = new() { ["en"] = "Paste a YouTube (or other) link", ["zh"] = "貼上 YouTube（或其他）連結" },
        ["classifyUrl"] = new() { ["en"] = "Classify from link", ["zh"] = "從連結分類" },
        ["fetching"]    = new()
        {
            ["en"] = "Downloading and analysing — this can take a bit for a link.",
            ["zh"] = "下載並分析中 —— 連結可能需要一點時間。",
        },
    };
}
