# EDM 曲風分類器

[English](README.en.md)

上傳一段音檔，取得依信心分數排序的 EDM 曲風清單（Trance、House、Techno、
Dubstep、Drum & Bass）。分類採 **zero-shot（零樣本）** 方式，使用預先訓練好的
[CLAP](https://huggingface.co/laion/larger_clap_general) 模型 —— 不需訓練、不需
資料集、不需標註。

.NET 端以 **Clean Architecture** 打造，執行於 **.NET 10（LTS、C# 14）**；模型推論
獨立在一個 Python FastAPI 服務中，兩者用 Docker Compose 串起來。

> 說明：規格書首選的 `larger_clap_music` checkpoint 在 transformers 4.42 下文字塔
> 有問題（所有 prompt 會塌縮成同一個向量 → 分數全部均等），因此改用規格書許可的
> 備援 `larger_clap_general`，可正確分辨曲風。詳見 `inference/classifier.py`。

---

## 快速執行

```bash
docker compose up
```

接著開啟 <http://localhost:8080>。

- 第一次啟動會下載 CLAP checkpoint（數百 MB）。web 服務會等待 inference 的
  healthcheck，所以模型載入完成前頁面不會回應。
- checkpoint 會快取在具名 volume，之後啟動就很快。
- 只有 `web` 對外開放；它透過 compose 網路以 `http://inference:8000` 連到
  `inference`。

---

## 功能

- 上傳 `.mp3` / `.wav` 音檔。
- 上傳後可用內建播放器**試聽**。
- 一鍵分類，結果以水平進度條呈現，最高分曲風高亮並標示百分比。
- 淺色／深色主題切換，以及中英文多語系切換。

---

## 架構

```
使用者 → Blazor Server（Web）                          Python FastAPI（CLAP）
            │                                                     ▲
            │  ClassifyAudioHandler                               │ HTTP multipart
            ▼                                                     │
        Application  ──►  Domain        Infrastructure ───────────┘
        （IInferenceService 埠）        （InferenceService：typed HttpClient）

依賴方向只能向內：
  Web ──► Infrastructure ──► Application ──► Domain
  Web ─────────────────────► Application            （僅在組合根 Program.cs）
```

| 專案 | 職責 |
|---|---|
| `EdmClassifier.Domain` | `GenrePrediction`、`ClassificationResult`。無任何相依。 |
| `EdmClassifier.Application` | `IInferenceService` 埠、`ClassifyAudioHandler` 使用案例、上傳驗證。僅相依 Domain。 |
| `EdmClassifier.Infrastructure` | `InferenceService` —— 連到 Python 服務的 typed `HttpClient`，實作該埠。 |
| `EdmClassifier.Web` | Blazor Server 上傳頁 + 組合根（DI 組裝）。 |
| `inference/` | FastAPI + CLAP，提供 `/classify` 與 `/health`。 |

---

## 技術棧

| 層 / 服務 | 技術 |
|---|---|
| Domain | .NET 10 class library，無外部相依 |
| Application | .NET 10 class library |
| Infrastructure | .NET 10 class library，`IHttpClientFactory` typed client |
| Web | Blazor Server、.NET 10、C# 14 |
| inference | Python 3.11、FastAPI、Uvicorn、transformers、torch（CPU）、librosa、soundfile |

- **CPU 版 torch** 足矣；短音檔的 CLAP 推論夠快，不使用 CUDA 映像。
- 使用案例採**單純的 handler 類別**，不引入 MediatR。

---

## 專案結構

```
edm-genre-classifier/
├── docker-compose.yml
├── README.md / README.en.md
├── EdmClassifier.slnx
├── src/
│   ├── EdmClassifier.Domain/          # 實體、值物件 —— 無相依
│   ├── EdmClassifier.Application/     # 使用案例、DTO、IInferenceService 埠、驗證
│   ├── EdmClassifier.Infrastructure/  # InferenceService（HttpClient）、DI 註冊
│   └── EdmClassifier.Web/             # Blazor Server：頁面、元件、組合根
├── tests/
│   ├── EdmClassifier.Domain.Tests/
│   └── EdmClassifier.Application.Tests/   # 以假的 IInferenceService 測 handler
└── inference/                         # Python FastAPI + CLAP
    ├── Dockerfile
    ├── requirements.txt
    ├── app.py
    ├── classifier.py
    └── genres.yaml
```

---

## 推論服務說明

分類的核心；其餘都是圍繞它的接線。

- **模型**：`laion/larger_clap_general`（音樂領域 CLAP），透過 HuggingFace
  `transformers`。在 FastAPI lifespan 中**啟動時載入一次**，不會每次請求都載。
- **zero-shot 作法**：CLAP 把音訊與文字嵌入到同一向量空間。分類 = 音訊嵌入與各
  曲風文字 prompt 嵌入的餘弦相似度，再對整組曲風做 softmax。
- **prompt 很關鍵**：CLAP 對自然語言 prompt（而非單一曲風字）較有反應。每個曲風的
  prompt 存在 `genres.yaml`，這是主要的**調校介面**。曲風集刻意保持小（4–6 個）；
  細分子曲風（如 uplifting vs psy trance）在 zero-shot 下無法穩定分辨，故不加入。
- **音訊前處理**：以 `librosa` 讀成 48 kHz 單聲道。一整首曲子有前奏、鋪陳、drop，
  單一片段無法代表；因此取 **三個約 10 秒的視窗（25%、50%、75%）**，分別嵌入後
  **平均音訊嵌入**再與 prompt 比較。超過 15 分鐘或非音訊檔會被拒絕。

### 運作原理：CLAP 怎麼「零樣本」分類

CLAP（Contrastive Language-Audio Pretraining）**不是**訓練來認曲風的分類器，也**不是** LLM
—— 它不生成、不「理解」語意。它做的只有一件事：**把音訊和文字各自壓成一個向量
（embedding），放進同一個空間，然後量兩者的距離。** 所以 `genres.yaml` 裡那幾句英文
不是註解，而是模型實際拿去比對的「候選答案」本身。

```mermaid
flowchart TD
    A["你的音檔"] --> A1["三個 10s 視窗<br/>(25% / 50% / 75%)"]
    A1 --> AE["音訊塔 encoder"]
    AE --> AV["●音訊向量<br/>(三個視窗平均)"]

    G["genres.yaml 的曲風描述<br/>'a trance track ...'<br/>'a house music track ...'<br/>'a techno track ...' ..."] --> TE["文字塔 encoder<br/>(啟動時算好一次，之後不變)"]
    TE --> TV["●House ●Trance ●Techno ...<br/>每句一個向量"]

    AV --> S{{"同一個共用向量空間<br/>量餘弦相似度：音訊離哪句最近？"}}
    TV --> S
    S --> SM["softmax → 百分比"]
    SM --> R["House&nbsp;&nbsp;0.285 → 73.96%　✅ 最近=最高分<br/>Trance&nbsp;&nbsp;0.252 → 20.96%<br/>..."]

    style R fill:#1f6f43,color:#fff,text-align:left
    style S fill:#2b4a6f,color:#fff
```

**它是怎麼學會把配對的音訊和文字擺在一起的？** 靠「對比學習」（名字裡的 **C**）。訓練時
餵幾十萬組「音訊＋對應描述」，逼模型把**正確配對**的兩個向量在空間裡拉近、**錯誤配對**
的推遠。訓練夠多後就形成一個音訊與文字共用的空間，於是就算給它**沒見過**的音樂和
**沒配過**的句子，也能靠距離現場比對 —— 這就是 **zero-shot（零樣本）**。

**跟 LLM 的關係**：同源（都用 Transformer 當骨架、都靠 embedding），但用途不同 ——
LLM 拿文字向量**預測下一個字**（會生成）；CLAP 拿向量**比音訊↔文字的距離**（只比對）。
CLAP 更像處理「圖片↔文字」的 CLIP，只是把圖片換成聲音。

### API

```
POST /classify   (multipart/form-data，欄位：file)
200 OK
{
  "top": "Trance",
  "predictions": [
    { "label": "Trance", "score": 0.61 },
    { "label": "House",  "score": 0.22 }
  ]
}
```

- `predictions` 依分數由高到低排序，分數總和約為 1.0。
- 錯誤輸入 → `400 { "error": "..." }`。

```
GET /health   → 模型載入完成後回 200（供 compose healthcheck 使用）
```

---

## 測試

```bash
dotnet test
```

- `Domain.Tests`：驗證 `ClassificationResult` 的「由高到低排序」不變量。
- `Application.Tests`：以假的 `IInferenceService` 測 `ClassifyAudioHandler`，
  涵蓋驗證與流程，完全不牽涉 HTTP。

---

## 為什麼這樣設計

- **模型被隔離在單一埠之後。** 音訊 ML 生態在 Python，故模型自成一個服務，透過
  `IInferenceService` 存取。Application 與 Domain 只相依這個抽象，不知道 HTTP 或
  Python 的存在；要換傳輸方式或換模型，只動 Infrastructure。
- **依賴規則由專案參考強制。** Domain 不參考任何東西；Application 參考 Domain；
  Infrastructure 參考 Application；Web 兩者都參考，但只在組合根（`Program.cs`）組裝
  具體型別。若 `HttpClient` 或 JSON 屬性出現在 Application／Domain，就是外洩的徵兆
  —— 目前沒有。
- **使用案例可在沒有 HTTP 的情況下單元測試。** `ClassifyAudioHandler` 用假的埠測，
  驗證與編排的邏輯不需網路即可驗證。
- **為何用 zero-shot CLAP。** 不需訓練即可把曲風大致分對；它不是訓練過的分類器，
  定位就是「粗分」。

---

## 已知限制與注意事項

- **分數是相對的。** 對固定曲風集做 softmax，會把任何音檔硬塞進某個桶。若要接住
  非 EDM 音檔，可在 `genres.yaml` 加一個「非 EDM」的 prompt。
- **準確度期待。** zero-shot 把粗略曲風分對，但不是訓練過的分類器；prompt 用字會
  明顯影響結果，`genres.yaml` 就是調校的地方。
- **首次下載較慢。** checkpoint 有數百 MB；冷啟後的第一次請求較慢，具名 volume 快取
  與 `/health` gate 會處理這件事。
- **內建播放器**以 base64 data URL 透過 SignalR 傳送，預覽上限 25 MB（超過仍可分類，
  只是不內嵌試聽）。純本機 demo 足夠；若要大檔試聽，改用 JS object URL。
- **貼連結分類**（YouTube 等）：推論服務用 `yt-dlp` 下載音訊、經 ffmpeg 轉成 mp3 再
  分類。超過 15 分鐘的影片在下載前就會被擋掉。

> **免責聲明。** 貼連結功能僅供個人研究與教育用途。從第三方平台下載內容可能違反該平台
> 的服務條款，下載的內容也仍受其著作權保護 —— 請勿再散布。使用者需自行遵守所指向平台
> 的條款。以上非法律意見。

---

## 授權

[MIT](LICENSE) © dks50217。

僅涵蓋本 repo 的原始碼。CLAP 模型權重（`laion/larger_clap_general`）是執行時才下載，
依 HuggingFace 上的條款授權，不在本 repo 授權範圍內。
