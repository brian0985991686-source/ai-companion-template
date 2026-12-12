"""集中管理所有設定。金鑰只從環境變數讀取。"""
import os
from datetime import timezone, timedelta

from dotenv import load_dotenv

load_dotenv()

TW = timezone(timedelta(hours=8))


def env_int(name, default):
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def env_bool(name, default):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


# ---------- Discord ----------
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID = env_int("OWNER_ID", 0)
# 使用者的稱呼：預設讀 persona/character.json 的 user_name（環境變數 OWNER_NAME 可蓋過）
try:
    import persona as _persona
    OWNER_NAME = _persona.USER
except Exception:
    OWNER_NAME = os.getenv("OWNER_NAME", "你")

# 頻道 ID：在 Discord 開「開發者模式」→ 對頻道按右鍵 →「複製頻道 ID」，填到 Render 環境變數
TARGET_CHANNEL_ID = env_int("TARGET_CHANNEL_ID", 0)    # 她平常聊天的頻道（必填）
DIARY_CHANNEL_ID = env_int("DIARY_CHANNEL_ID", 0) or TARGET_CHANNEL_ID   # 她寫日記的頻道（可和聊天同一個）
# 備份檔要傳到哪個頻道。沒設定就傳到日記頻道（建議另外開一個私人頻道）
BACKUP_CHANNEL_ID = env_int("BACKUP_CHANNEL_ID", 0) or DIARY_CHANNEL_ID

# ---------- AI 服務商金鑰（至少要有一家）----------
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_API_KEY_DIARY = os.getenv("GEMINI_API_KEY_DIARY") or GEMINI_API_KEY
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY")
NVIDIA_API_KEY = os.getenv("NVIDIA_API_KEY")

# ---------- 免費模型白名單（零付費保護）----------
# Gemini / Groq / Mistral / NVIDIA：只允許下列名稱。要加新模型必須明確用 EXTRA_FREE_MODELS 自己加。
FREE_MODELS = {
    "gemini": {
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
    },
    "groq": {
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
    },
    "mistral": {
        "mistral-small-latest",
    },
    "nvidia": {
        "nvidia/llama-3.3-nemotron-super-49b-v1",
        "nvidia/nvidia-nemotron-nano-9b-v2",
    },
}
# OpenRouter 不用白名單：id 必須以 ":free" 結尾，或剛好是 "openrouter/free"，
# 而且會再用 OpenRouter 的模型清單確認價格真的是 0。這條規則無法用環境變數繞過。
EXTRA_FREE_MODELS = frozenset(env_list("EXTRA_FREE_MODELS", ""))

# 每家的模型順序（可用環境變數覆蓋，逗號分隔）
GEMINI_CHAT_MODELS = env_list(
    "MODEL_LIST",
    "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash,gemini-3.8-flash",
)
GEMINI_DIARY_MODELS = env_list(
    "DIARY_MODEL_LIST",
    "gemini-4-hydrogen,gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash",
)
GROQ_MODELS = env_list("GROQ_MODELS", "openai/gpt-oss-120b,llama-3.3-70b-versatile")
OPENROUTER_MODELS = env_list("OPENROUTER_MODELS", "openrouter/free")
MISTRAL_MODELS = env_list("MISTRAL_MODELS", "mistral-small-latest")
NVIDIA_MODELS = env_list("NVIDIA_MODELS", "nvidia/llama-3.3-nemotron-super-49b-v1")

# ---------- 調度順序（前一個失敗才換下一個）----------
# 一般聊天：五家都可用；日記最私密，預設只走 Gemini 和 Groq
# （Mistral 免費方案需同意用請求訓練模型，所以預設不送日記）
CHAT_PROVIDER_ORDER = env_list("CHAT_PROVIDER_ORDER", "gemini,groq,openrouter,mistral,nvidia")
DIARY_PROVIDER_ORDER = env_list("DIARY_PROVIDER_ORDER", "gemini,groq")

# ---------- 備援行為（禁止無限重試）----------
MODEL_COOLDOWN_SEC = 120   # 失敗的模型休息 2 分鐘
REQUEST_TIMEOUT = 30       # 單次請求最多等 30 秒
MAX_ROUNDS = 2             # 全部失敗時，等幾秒後最多再跑一輪
ROUND_PAUSE_SEC = 3
TOTAL_BUDGET = 90          # 單次回覆最多花 90 秒
AUTH_BLOCK_SEC = 3600      # 金鑰錯誤的服務商停用 1 小時

# ---------- 記憶 ----------
DB_PATH = os.getenv("DB_PATH", "data/whale.db")
HISTORY_LIMIT = 20
EVENT_LOOKBACK_HOURS = env_int("EVENT_LOOKBACK_HOURS", 12)
EVENT_MAX = env_int("EVENT_MAX", 5)
PENDING_MAX_ATTEMPTS = 10
PENDING_MAX_AGE_HOURS = 24
BACKUP_INTERVAL_MIN = env_int("BACKUP_INTERVAL_MIN", 15)
BACKUP_KEEP = 3
RETENTION_DAYS = 14

# ---------- 表情包 ----------
MEME_ENABLED = env_bool("MEME_ENABLED", True)
MEME_COOLDOWN_MESSAGES = env_int("MEME_COOLDOWN_MESSAGES", 4)

# ---------- Discord 訊息 ----------
MAX_REPLY_CHARS = 1800   # Discord 單則上限 2000，留一點空間