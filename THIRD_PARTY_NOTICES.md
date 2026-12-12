# THIRD_PARTY_NOTICES：用了誰的東西、能不能再散布、要怎麼標示

> 整理日期：2026-12-07。這是依各官方條款整理的摘要，**不是法律意見**。條款會改，以每列附的官方連結最新版為準。
> 標 ⚠️ 的是我們看完條款仍不確定、或屬於灰色地帶的地方，請自己判斷，或直接問權利人。

圖例：✅ 已附在倉庫裡　⬇️ 不附，使用者要自己下載／申請　🔑 要自己申請帳號或金鑰

---

## A. 派生程式碼

這些是把別人的作品改寫進本專案。再散布（例如你 fork 後公開）時，下面的要求要**一起照做**。

### A1. Yuuyuko-uu 的 DSH 插件（「Yuuyuko-uu 插件许可 1.2」）✅

| 原作品 | 本專案對應檔案 | 改了哪些 |
|---|---|---|
| [dsh-fish-memory](https://github.com/Yuuyuko-uu/dsh-fish-memory)（鱼的记忆） | `cloud/fish_memory.py`、`desktop/fish_memory.py`、`cloud/fish_cloud.py`、`*/memory_map.html`、`desktop/import_memory.py` | 從 DSH 插件（JavaScript）改寫成 Python 單檔；人稱改成可設定的角色名／使用者名；設定改讀環境變數或 settings.txt；資料改存在 SQLite 並備份到 Discord，讓桌面、Discord、手機共用；星圖改成獨立網頁；舊對話匯入改用本專案的 LLM 路由。演算法（鮮活度半衰、證據門檻、稀有度、配額）照原版。 |
| [dsh-feiyu-mood](https://github.com/Yuuyuko-uu/dsh-feiyu-mood)（鱼的心情） | `cloud/feiyu_mood.py`、`desktop/feiyu_mood.py`、`cloud/body_cloud.py`（心情部分） | 改寫成 Python；判斷提示詞轉繁體、人設換成可設定的角色；在背景跑、不擋聊天；可設成每幾輪判一次；面板改成網頁／聊天視窗的 💗。心情模型（基線 70、八種情緒、半衰）照原版。 |
| [dsh-speak-up](https://github.com/Yuuyuko-uu/dsh-speak-up)（主动搭话） | `desktop/extras.py`（擲骰主動搭話） | 改寫成 Python；擲中後用本專案的 LLM 讓角色用自己的口氣開口，失敗退回固定台詞。 |
| [dsh-fish-buddy](https://github.com/Yuuyuko-uu/dsh-fish-buddy)（鱼搭子）的陪看 | `desktop/watch_along.py` | 只取點子與斷句規則，程式重寫成 Python；OCR 改用 pip 套件 rapidocr_onnxruntime；**不含**原版的角色圖、字型、彈幕、遊戲模式（原 README 註明那些素材不單獨授權）。 |

- 授權全文：[`LICENSES/Yuuyuko-uu-plugin-license-1.2.txt`](LICENSES/Yuuyuko-uu-plugin-license-1.2.txt)（`cloud/`、`desktop/` 裡也各放一份 `LICENSE-fish-memory.txt`，內容相同、不得修改）。
- 許可第 5 條：再散布要 (a) 完整保留許可檔 (b) README 第一屏寫明派生自哪個倉庫、原作者 Yuuyuko-uu (c) 說明改了哪些 → 本檔與 README 已照做。
- 許可第 6 條：**公開的衍生作品必須繼續用這份許可或更嚴格的許可**。所以上表的檔案不是 MIT。
- 許可第 7、8 條：不能說成自己原創、不能刪署名。
- ⚠️ 不確定：第 6 條的「衍生作品」是只指上表的檔案，還是整個倉庫？本專案的做法是「上表檔案依 Yuuyuko-uu 許可、其他自寫程式 MIT」。如果你要商用或改成別的授權，建議先照許可第 11 條直接問作者。
- ⚠️ 原作 README 寫「插件许可 1.0」、LICENSE 檔寫 1.2，本專案以 LICENSE 檔（1.2）為準。

### A2. dsh-fatfish-endocrine（shiliman，MIT）✅

- 原作品：<https://github.com/shiliman/dsh-fatfish-endocrine>
- 本專案：`cloud/endocrine.py`、`desktop/endocrine.py`、`endocrine_data.json`（激素晝夜節律、28 天週期、小病、藥、食物、場景；資料轉成繁體，另加了食物與心情藥）。
- 要做的：保留 MIT 版權聲明 → [`LICENSES/MIT-dsh-fatfish-endocrine.txt`](LICENSES/MIT-dsh-fatfish-endocrine.txt)。
- **激素文獻**：原作把疾病與激素的關聯按 A/B/C/D 分級，A/B 級附 PubMed PMID（共 41 篇），文獻表在原倉庫的 `disease-hormone-map.json`。本專案**沒有**複製那份文獻表，只用到整理後的數值；要查出處請看原倉庫。
- 原作也聲明：數值是「行為刻度，不是醫學指標；不用於診斷或用藥建議」。本專案同樣適用。

### A3. 大肥鱼 Live2D 桌宠（FULASKA，MIT）✅

- 原作品：<https://github.com/FULASKA/-live2d->
- 本專案：`cloud/webapp/stage/`，取自官方原始碼包 `live2d-stage-src-v1.1.0.zip`，**有修改**：`stage/mouth.js` 修正「外部餵音量時每一格被歸零、嘴巴不跟語音動」的問題（MIT 允許修改，修改處有中文註解）。手機網頁的 Live2D 舞台（熱區、待機動作、口型、表情配方）都是它。
- 要做的：保留 MIT 聲明 → [`LICENSES/MIT-FULASKA-live2d-stage.txt`](LICENSES/MIT-FULASKA-live2d-stage.txt)。
- 桌面版的 `Demo.exe`（Live2D 桌寵本體）**不附**，請到原作者的 Releases 下載 ⬇️。它的發布包本身不含模型、說明裡也寫「模型不可分發，請自備」。
- ⚠️ 原作者發布的原生版（v1.1.2Beta）包內附了一首 B 站音樂 `audio/friends-wine.mp3`，原說明寫「版權歸原作者，僅供個人使用」。本專案不附，也請不要放進你的公開倉庫。

### A4. 其他參考

- `desktop/setup_qwen.py` 裡三個模型檔的檔名、大小、SHA256 取自 [dsh-qwen-paint](https://github.com/yanfei0725/dsh-qwen-paint)（原作者 @奇迹与你、優化版 @yanfei0725）。這些是事實資料（檔案指紋），不是程式碼。⚠️ 原檔註解寫它是 MIT；但該倉庫自 0.33.0 起改為 BSL 1.1，0.32.1 以前才是 MIT。本專案沒有使用它的程式碼，只做標示致謝。
- `desktop/stage_ui.py` 台詞逐字浮現的 CSS 做法「借自 live-character 的做法」——只參考技巧（用 `visibility:hidden` 佔位），沒有複製程式碼。

---

## B. 隨倉庫附上的第三方套件 ✅

| 套件 | 位置 | 授權 | 備註 |
|---|---|---|---|
| [pixi.js](https://github.com/pixijs/pixijs) | `cloud/webapp/vendor8/pixi.js/` | MIT | [`LICENSES/MIT-pixijs.txt`](LICENSES/MIT-pixijs.txt) |
| [untitled-pixi-live2d-engine](https://github.com/Untitled-Story/untitled-pixi-live2d-engine) | `cloud/webapp/vendor8/untitled-pixi-live2d-engine/` | MIT | [`LICENSES/MIT-untitled-pixi-live2d-engine.txt`](LICENSES/MIT-untitled-pixi-live2d-engine.txt)。⚠️ 打包檔內含 Live2D **Cubism Framework**（Live2D Open Software License，見 C1），不是 Cubism Core |
| [pinyin-pro](https://github.com/zh-lx/pinyin-pro) 3.29.5 | `cloud/webapp/vendor8/pinyin-pro.mjs` | MIT | [`LICENSES/MIT-pinyin-pro.txt`](LICENSES/MIT-pinyin-pro.txt)。中文口型用 |

## C. 不附、要自己下載的東西 ⬇️

### C1. Live2D Cubism Core（Live2D Inc. 專有授權）

- 為什麼不附：Cubism Core 依 [Live2D Proprietary Software License Agreement](https://www.live2d.com/eula/live2d-proprietary-software-license-agreement_en.html)。§5 只允許「作為你作品的一部分」散布 Redistributable Code，§5.3.2 禁止把它套上開源授權，§6.2 禁止單獨散布。放進 MIT 的公開倉庫正好踩線。
- 怎麼拿：部署時 `cloud/setup_assets.py` 從 Live2D 官方網址下載到 Render 的機器上，只有你設了 `LIVE2D_ACCEPT_LICENSE=1`（代表你自己讀過並同意條款）才會下載。手動：<https://www.live2d.com/en/sdk/download/web/>。
- 誰要付費／簽約：[SDK Release License](https://www.live2d.com/en/sdk/license/) 寫「個人和小規模事業（年營收未滿 1000 萬日圓）免簽約免付費」；中大型企業發布作品要簽 Publication License。
- ⚠️ **「擴充性應用程式（Expandable Application）」**：Live2D 把「能讓使用者自己加入不限數量模型」的軟體（例如 avatar、直播軟體）歸為擴充性應用，**連個人也要事先申請審核**，而且原則上「完全免費」的不予核准（[說明頁](https://www.live2d.com/en/sdk/license/expandable/)）。本模板讓每個人在**自己的**伺服器上放**一個**自己的模型給自己用，我們判斷比較接近個人使用，但官方沒有針對這種情況的明文。如果你要把它做成「讓很多人上傳任意模型」的服務，請先問 Live2D。
- Live2D Cubism Framework（Web）依 [Live2D Open Software License](https://www.live2d.com/eula/live2d-open-software-license-agreement_en.html)。

### C2. Live2D 模型（換皮用）

- 本模板**不附任何模型**。舞台程式是照 **DeepSeek-chan（大肥魚）** 這個免費模型調的，原作者規定如下（摘自模型包內的〈利用規約〉）：
  - 原畫・PSD 拆分：**Kamiya Ryoko（神宫凉子）**；Live2D 建模：**霓虹猫_NeonNeko**；配布元：Kamiya Ryoko 免費配布。
  - 可以：個人直播、影片、二次創作、一般平台收益化。
  - **禁止**：轉售、**再上傳到雲端硬碟／素材站等讓第三者直接下載（禁止無斷再配布）**、冒充作者、說成自己原創、違法用途。
  - 公開使用該模型的內容時要標示上面的作者與配布元。品牌廣告、企業宣傳、放進付費商品要先問作者。
  - 推薦給別人時，請給作者公開的原始配布頁。（作者聯絡：VGen <https://vgen.co/KAMIYA>、X @kamiya_ryoko；B 站來源影片 [BV1KmxY66EZ3](https://www.bilibili.com/video/BV1KmxY66EZ3)）
- 所以：模型**不能放公開 GitHub 倉庫**。本模板的做法是 (1) 放在私人倉庫，或 (2) 用 `MODEL_ZIP_URL` 讓 Render 部署時從你的私人連結下載；並且網頁把 `/models/` 放在密碼後面，不讓別人從你的網址抓走模型。
- ⚠️ 「放在自己的伺服器、只有自己用密碼看得到」我們判斷屬於個人使用而非再散布，但規約沒有直接寫到這種情況。
- 換成其他模型：照那個模型自己的條款。

### C3. 角色設計與名稱

- 範例角色「小汐」是本模板原創的範例。`persona/look.txt` 只描述你自己角色的外觀；**請不要直接描述別人有版權的角色設計**來生成圖片（例如逐項照抄某個模型的服裝、配色、特徵），那可能構成對原設計的重製。
- 「大肥魚／DeepSeek-chan」是社群對 DeepSeek 吉祥物的稱呼，DeepSeek 是 DeepSeek 公司的商標。本專案與 DeepSeek、Live2D Inc.、各模型作者都沒有關係，也沒有獲得背書。

### C4. 素材：背景圖、貼圖、音樂

- 背景圖（`bg-day.webp` 等）、貼圖（`memes/`）**不附**：原作者自己的這些圖來源無法逐一確認授權。網頁沒有背景圖時會改用 CSS 漸層。
- 請只放你**有權使用**的圖（自己畫的、拍的、條款允許的 AI 生成圖、CC0 等）。網路梗圖幾乎都有著作權，公開倉庫不要放。
- 小遊戲的畫面全部是程式畫的（canvas／emoji），沒有使用外部圖檔或音效。⚠️ 部分遊戲玩法參考了常見遊戲類型（例如雙人冰火合作闖關、落下方塊消行、配色出牌）。遊戲**玩法**一般不受著作權保護，但名稱、角色、美術可能是商標或著作物，所以本模板用了通用名稱（例如「方塊消除」而不是商標名）。你加新遊戲時也請避免使用別人的遊戲名稱、角色和美術。

---

## D. Python 套件（`pip install`，不附在倉庫）

| 套件 | 授權 | 用途 |
|---|---|---|
| [discord.py](https://github.com/Rapptz/discord.py) | MIT | Discord bot |
| [aiohttp](https://github.com/aio-libs/aiohttp) | Apache-2.0（部分 MIT） | 網頁伺服器、HTTP |
| [google-genai](https://github.com/googleapis/python-genai) | Apache-2.0 | Gemini API |
| [python-dotenv](https://github.com/theskumar/python-dotenv) | BSD-3-Clause | 讀 .env |
| [edge-tts](https://github.com/rany2/edge-tts) | LGPL-3.0（部分 MIT） | 語音合成。⚠️ 見 E5 |
| [Pillow](https://github.com/python-pillow/Pillow) | MIT-CMU | 圖片、梗圖壓字 |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | MIT | 課表 Excel、記帳月報 |
| [rapidocr_onnxruntime](https://github.com/RapidAI/RapidOCR)（桌面版陪看，選用） | Apache-2.0 | 讀字幕 OCR（PP-OCR 模型同為 Apache-2.0） |

授權資訊取自 PyPI 2026-12 的套件資料。edge-tts 是 LGPL：本專案只透過 `pip` 動態使用、沒有修改或打包它的原始碼，符合 LGPL 的一般用法。

---

## E. 外部服務（🔑 要自己申請；每個人用自己的帳號，條款由你自己同意）

| 服務 | 用在哪 | 重點條款 | 官方連結 |
|---|---|---|---|
| **Discord** | bot 本體 | 開發者政策：不能拿訊息內容訓練 AI（政策 21）、不能爬 Discord 資料（20）、API 資料只能用在你說明的功能（15）、主動私訊要使用者明確同意（5）、使用者至少 13 歲或當地更高年齡（9）。本模板只回 `OWNER_ID` 一個人，訊息只送去生成回覆。 | [Developer Policy](https://support-dev.discord.com/hc/en-us/articles/8563934450327)、[Developer Terms](https://support-dev.discord.com/hc/en-us/articles/8562894815383)、[Discord ToS](https://discord.com/terms) |
| **Render** | 主機 | 免費 web service 15 分鐘沒流量會休眠；每月 750 小時免費時數；**本機硬碟不保存**（重新部署／休眠會清空，本模板靠備份到 Discord 頻道還原）；流量異常大可能被暫停。⚠️ 文件沒寫禁止「自己 ping 自己保持清醒」（`KEEP_AWAKE`），但也沒寫允許；一個服務 24 小時開著大約剛好用完 750 小時。 | [Free 方案說明](https://render.com/docs/free)、[Render ToS](https://render.com/terms) |
| **Google Gemini API** | 聊天、日記、看圖 | **必須年滿 18 歲**；不得用在「以未滿 18 歲為對象或可能被未成年人使用」的 app。免費額度的輸入輸出**可能被人工審閱、用來改進 Google 產品**，官方建議不要送敏感個資。歐洲經濟區／瑞士／英國的使用者只能用付費方案。 | [Gemini API Additional Terms](https://ai.google.dev/gemini-api/terms) |
| Groq | 聊天備援、語音轉文字 | ⚠️ 第三方摘要顯示使用者須滿 18 歲，未能直接核實官方原文，請自行確認。 | [Terms of Use](https://groq.com/terms-of-use)、[Services Agreement](https://console.groq.com/docs/legal/services-agreement) |
| OpenRouter | 聊天備援（只用 `:free` 模型） | ⚠️ 第三方摘要顯示：13 歲以上、未滿 18 須家長同意；免費模型的供應商可能記錄或拿提示訓練。 | [Terms](https://openrouter.ai/terms)、[Logging 說明](https://openrouter.ai/docs/guides/privacy/logging) |
| Mistral | 聊天備援 | 免費 Experiment 方案的輸入輸出可能被用來訓練（可在設定關閉，請看官方說明）。本模板預設**不把日記送 Mistral**。 | [是否用資料訓練](https://help.mistral.ai/en/articles/347617-do-you-use-my-user-data-to-train-your-artificial-intelligence-models) |
| NVIDIA build | 聊天備援 | 試用用途的 API，請看官方條款。 | <https://build.nvidia.com> |
| Cloudflare Workers AI／ModelScope | 雲端畫圖（選用） | 各自的使用條款與模型授權（例如 FLUX、Qwen 系列模型各有授權）。生成的圖片能不能商用要看模型授權。 | [Cloudflare](https://www.cloudflare.com/terms/)、[ModelScope](https://modelscope.cn) |
| **Edge-TTS**（E5） | 語音 | ⚠️ edge-tts 是非官方套件，呼叫的是 Microsoft Edge「大聲朗讀」背後的服務，**微軟沒有為第三方開放這個介面**。個人使用很常見，但不屬於任何官方 API 授權。想要正規做法可以改用 [Azure AI Speech](https://azure.microsoft.com/products/ai-services/text-to-speech)（有免費額度）。 | <https://github.com/rany2/edge-tts> |
| OpenStreetMap Nominatim | 位置反查成「某某區」 | 每秒最多 1 次、要有能辨識你的 User-Agent（設 `GEO_USER_AGENT`）、結果要快取、要標示「© OpenStreetMap contributors」（ODbL）。本模板已快取並在位置面板標示。 | [Nominatim Usage Policy](https://operations.osmfoundation.org/policies/nominatim/)、[版權](https://www.openstreetmap.org/copyright) |
| Open-Meteo | 天氣 | 免費 API **只限非商業用途**；每天少於 10,000 次；資料 CC BY 4.0，要標示來源（已在位置面板標示）。 | [Terms](https://open-meteo.com/en/terms) |
| Bark／ntfy／Pushover | 手機推播（擇一，選用） | Bark（iOS，開源，公用伺服器 api.day.app）；ntfy（開源，公用伺服器 ntfy.sh，主題名要取難猜的）；Pushover（付費 App）。 | [Bark](https://github.com/Finb/Bark)、[ntfy](https://ntfy.sh)、[Pushover](https://pushover.net/terms) |
| YouTube／Spotify oEmbed、YouTube 嵌入 | 一起聽歌 | 只用官方 oEmbed 取標題、用官方嵌入播放器。 | [YouTube ToS](https://www.youtube.com/t/terms) |
| **新聞 RSS**（E7） | 每日新聞（**預設關閉** `NEWS=0`） | 預設只讀新聞網站自己放在 RSS 裡的摘要／全文（`NEWS_FULLTEXT=0`）。⚠️ `NEWS_FULLTEXT=1` 會另外抓網頁全文、解 Google 新聞轉址，屬灰色地帶；新聞內容有著作權，只給角色讀、不要轉貼全文。 | 各新聞網站條款 |
| **YouTube Data API**（E8） | 撈影片（**預設關閉** `VIDEO_SEARCH=0`） | 改用官方 YouTube Data API v3（`YOUTUBE_API_KEY`），不再用 yt-dlp 自動搜尋。官方配額頁（2026-12）：search.list 每次 1 單位、每天另有 100 次上限。 | [YouTube API Services Terms](https://developers.google.com/youtube/terms/api-services-terms-of-service)、[配額](https://developers.google.com/youtube/v3/determine_quota_cost) |
| **Reddit Data API**（E9） | 網路梗圖（**預設關閉** `REDDIT_MEMES=0`） | 改用 Reddit 官方 OAuth API（`REDDIT_CLIENT_ID`／`SECRET`），新 app 須依 Responsible Builder Policy 送審；只傳圖片連結並附原貼文；不得拿 Reddit 內容訓練 AI。圖片著作權屬原作者。 | [Reddit apps](https://www.reddit.com/prefs/apps) |
| Noto Sans TC（字型，梗圖壓字時線上下載） | 梗圖文字 | SIL Open Font License 1.1。 | <https://fonts.google.com/noto/specimen/Noto+Sans+TC> |
| ComfyUI＋Qwen-Image（桌面版本機畫圖，選用） | 本機畫圖 | ComfyUI 是 GPL-3.0（另外安裝，不附）；⚠️ **Qwen-Image 2.1 改用「Qwen Research License」，限研究／非商業**，下載前請讀條款。 | [Qwen-Image-2.1](https://github.com/QwenLM/Qwen-Image-2.1)、[ComfyUI](https://github.com/comfyanonymous/ComfyUI) |
| GPT-SoVITS（桌面版本機語音，選用） | 自訂聲線 | MIT。⚠️ **未經本人同意不要複製真人的聲音**。 | <https://github.com/RVC-Boss/GPT-SoVITS> |

### B 站：改成合規的「觀影日記」

- 原版「B 站日記」用你的登入 cookie 自動搜尋、讀字幕、發動態。嗶哩嗶哩[用戶使用協議](https://www.bilibili.com/protocal/international.html) 第 4.3.15 條禁止「未經事先書面許可，以機器人程式、爬蟲等任何自動程序、腳本、軟體」取得服務、內容或數據，第 1.3 條只承認官方管道——**就算只看不發也一樣**。
- 模板的 `cloud/bili.py` 改成**分享模式**：程式完全不連 B 站、不用 cookie；你自己用官方 App 看，用 `!B站看 BV號 心得` 分享給她，她只根據你說的內容回話，晚上寫成觀影日記只給你看，附官方影片連結。
- 桌面版 `VIDEO_SITE=bilibili` 只會幫你打開 B 站搜尋頁，不自動抓資料。

---

## F. 致謝

謝謝 Yuuyuko-uu、shiliman、FULASKA、Kamiya Ryoko（神宫凉子）、霓虹猫_NeonNeko、PixiJS 團隊、Untitled-Story、zh-lx、Live2D Inc.、DeepSeek Harness 社群，以及所有開源套件的作者。這個專案是站在你們的作品上做出來的。
