"""
語音（Edge-TTS）。

- 參數全部可用環境變數調整：TTS_VOICE / TTS_RATE / TTS_PITCH / TTS_VOLUME
- prepare_speech_text()：把 AI 文字轉成適合朗讀的口語稿（Discord 顯示的原文不會被改動）
- list_chinese_voices()：向 Edge-TTS 查詢實際可用的中文聲線，不虛構名稱
"""
import asyncio
import os
import re
import tempfile
import time

from text_utils import ACTION_RE, LOG_RE, MEME_RE, strip_think

DEFAULTS = {"voice": "zh-TW-HsiaoChenNeural", "rate": "+5%", "pitch": "-2Hz", "volume": "+0%"}

# 供 !tts test 比較用的預設組合（沒辦法在這裡試聽，請用測試指令自己聽）
PRESETS = {
    "natural": {"rate": "+0%", "pitch": "+0Hz", "volume": "+0%"},
    "default": {"rate": "+5%", "pitch": "-2Hz", "volume": "+0%"},
    "calm": {"rate": "-5%", "pitch": "-3Hz", "volume": "+0%"},
    "lively": {"rate": "+10%", "pitch": "+2Hz", "volume": "+0%"},
}

_PCT_RE = re.compile(r"^[+-]\d{1,3}%$")
_HZ_RE = re.compile(r"^[+-]\d{1,3}Hz$")
_VOICE_RE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}-[A-Za-z0-9]+Neural$")


def _norm_sign(value, unit_re):
    v = (value or "").strip().replace(" ", "")
    if v and v[0] not in "+-":
        v = "+" + v
    return v if unit_re.match(v) else None


def load_tts_settings(env=None):
    """讀環境變數。格式不對的值會退回預設並印警告，不會讓機器人壞掉。"""
    env = os.environ if env is None else env
    s = dict(DEFAULTS)
    voice = env.get("TTS_VOICE", "").strip()
    if voice:
        if _VOICE_RE.match(voice):
            s["voice"] = voice
        else:
            print(f"⚠️ TTS_VOICE 格式不正確（{voice}），改用預設")
    for key, regex, name in (("rate", _PCT_RE, "TTS_RATE"), ("pitch", _HZ_RE, "TTS_PITCH"),
                             ("volume", _PCT_RE, "TTS_VOLUME")):
        raw = env.get(name, "").strip()
        if raw:
            val = _norm_sign(raw, regex)
            if val:
                s[key] = val
            else:
                print(f"⚠️ {name} 格式不正確（{raw}），改用預設 {DEFAULTS[key]}")
    return s


# ---------------- 語音稿處理 ----------------
_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2190-\u21FF\uFE0F\u200d]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_END_PUNCT = "。！？，、；：…"
_CONJ_RE = re.compile(r"(但是|不過|所以|因為|然後|而且|可是|如果)")
MAX_SPEECH_CHARS = 280


def _soften_long_clauses(s):
    """連續超過 28 字沒有標點的句子，在連接詞前加逗號（只加停頓，不改字）。"""
    parts = re.split(r"([，。！？、；：])", s)
    out = []
    for seg in parts:
        if len(seg) > 28 and not re.search(r"[，。！？、；：]", seg):
            m = next((m for m in _CONJ_RE.finditer(seg) if m.start() >= 10), None)
            if m:
                seg = seg[: m.start()] + "，" + seg[m.start():]
        out.append(seg)
    return "".join(out)


def prepare_speech_text(text):
    """AI 文字 → 口語語音稿。純函式，不會動到原文字串。"""
    s = strip_think(text or "")
    s = MEME_RE.sub("", s)
    s = LOG_RE.sub("", s)
    s = re.sub(r"```.*?```", "", s, flags=re.DOTALL)
    s = re.sub(r"`([^`]*)`", r"\1", s)
    s = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", s)
    s = re.sub(r"https?://\S+", "", s)
    s = ACTION_RE.sub("", s)                 # （動作）與 *動作*
    s = re.sub(r"\([^()]*\)", "", s)         # 半形括號 / 顏文字
    s = re.sub(r"(\*\*|__)(.+?)\1", r"\2", s)
    s = s.replace("*", "")
    s = re.sub(r"(?m)^\s{0,3}(#{1,6}\s*|[-•]\s+|\d+\.\s+)", "", s)
    s = _EMOJI_RE.sub("", s)

    if _CJK_RE.search(s):
        s = s.translate(str.maketrans({",": "，", "!": "！", "?": "？", ";": "；"}))
    s = re.sub(r"(…+|\.{2,}|。{2,})", "，", s)
    s = re.sub(r"[~～]+", "", s)
    s = re.sub(r"([！？])\1+", r"\1", s)     # 只合併重複的同一個符號

    lines = [ln.strip() for ln in s.splitlines() if ln.strip()]
    joined = ""
    for i, ln in enumerate(lines):
        if i < len(lines) - 1 and ln[-1] not in _END_PUNCT:
            ln += "，"
        joined += ln
    s = re.sub(r"[ \t]+", " ", joined).strip()
    s = re.sub(r"，{2,}", "，", s)
    s = re.sub(r"，([。！？])", r"\1", s)
    s = _soften_long_clauses(s)

    if len(s) > MAX_SPEECH_CHARS:
        cut = s[:MAX_SPEECH_CHARS]
        idx = max(cut.rfind(c) for c in "。！？")
        s = cut[: idx + 1] if idx > MAX_SPEECH_CHARS * 0.5 else cut
    if s and s[-1] not in "。！？":
        s += "。"
    return s


# ---------------- 產生語音 ----------------
async def generate_voice(text, settings, filename):
    """產生 mp3。失敗時會清掉殘留的暫存檔再丟出例外。"""
    import edge_tts
    try:
        comm = edge_tts.Communicate(text, settings["voice"], rate=settings["rate"],
                                    pitch=settings["pitch"], volume=settings["volume"])
        await comm.save(filename)
    except Exception:
        if os.path.exists(filename):
            os.remove(filename)
        raise
    return filename


def temp_mp3_path(prefix="voice_"):
    fd, path = tempfile.mkstemp(prefix=prefix, suffix=".mp3")
    os.close(fd)
    return path


# ---------------- 聲線查詢（向 Edge-TTS 取得，不虛構）----------------
_voice_cache = {"at": 0.0, "voices": None}


async def list_chinese_voices(force=False):
    """回傳 [{'name','gender','locale'}]，zh-TW 排前面。快取 1 小時。"""
    if not force and _voice_cache["voices"] is not None and time.time() - _voice_cache["at"] < 3600:
        return _voice_cache["voices"]
    import edge_tts
    raw = await edge_tts.list_voices()
    voices = [{"name": v["ShortName"], "gender": v.get("Gender", ""), "locale": v.get("Locale", "")}
              for v in raw if v.get("Locale", "").startswith("zh-")]
    voices.sort(key=lambda v: (v["locale"] != "zh-TW", v["locale"], v["name"]))
    _voice_cache.update(at=time.time(), voices=voices)
    return voices


# ---------------- 管理員測試指令 ----------------
def parse_tts_args(argstr, base=None):
    """
    解析 `voice=... rate=... pitch=... volume=... preset=... 要唸的文字`。
    回傳 (settings, 文字, 錯誤訊息或 None)。
    """
    s = dict(base or load_tts_settings())
    words = (argstr or "").split()
    rest = []
    for w in words:
        if "=" not in w:
            rest.append(w)
            continue
        k, v = w.split("=", 1)
        k = k.lower()
        if k == "preset":
            if v not in PRESETS:
                return s, "", f"沒有這個預設組合：{v}（可用：{'、'.join(PRESETS)}）"
            s.update(PRESETS[v])
        elif k == "voice":
            if not _VOICE_RE.match(v):
                return s, "", f"聲線名稱格式不正確：{v}"
            s["voice"] = v
        elif k in ("rate", "volume"):
            val = _norm_sign(v, _PCT_RE)
            if not val:
                return s, "", f"{k} 要像 +5% 或 -10% 這樣：{v}"
            s[k] = val
        elif k == "pitch":
            val = _norm_sign(v, _HZ_RE)
            if not val:
                return s, "", f"pitch 要像 -2Hz 或 +3Hz 這樣：{v}"
            s["pitch"] = val
        else:
            return s, "", f"不認識的參數：{k}"
    text = " ".join(rest).strip() or "今天也要記得喝水，我先去吃白飯了。"
    return s, text, None


class Cooldown:
    """測試指令的冷卻，避免一次產生大量音訊。"""
    def __init__(self, seconds=15):
        self.seconds, self.last = seconds, 0.0

    def ready(self):
        now = time.monotonic()
        if now - self.last < self.seconds:
            return False
        self.last = now
        return True