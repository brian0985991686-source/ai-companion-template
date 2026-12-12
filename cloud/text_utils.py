"""回覆文字清理：拿掉 [MEME:] 標記、紀錄標記、舞台動作、推理標籤。"""
import re

MEME_RE = re.compile(r"\[MEME:\s*([^\]]*)\]", re.IGNORECASE)
LOG_RE = re.compile(r"\[(?:你剛傳了|系統紀錄)[^\]]*\]")
# 全形括號動作，或單個星號包起來的動作；**粗體** 不算動作，要保留
ACTION_RE = re.compile(r"（[^（）]*）|(?<!\*)\*(?!\*)[^*\n]+\*(?!\*)")
THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
# Live2D 舞台意圖指令：【動詞|參數】或 [[動詞|參數]]
INTENT_RE = re.compile(r"【([^】]*)】|\[\[([^\]]*)\]\]")


def strip_think(text):
    """部分模型（gpt-oss、qwen 等）會輸出 <think>…</think>，一律拿掉。"""
    return THINK_RE.sub("", text or "").strip()


def extract_reply_parts(text):
    """回傳 (乾淨文字, meme 標記內容, 舞台意圖指令清單)。"""
    text = strip_think(text)
    meme_key = None
    m = MEME_RE.search(text)
    if m:
        meme_key = m.group(1).strip()
    actions = [m.group(0) for m in INTENT_RE.finditer(text) if (m.group(1) or m.group(2) or "").strip()]
    text = MEME_RE.sub("", text)
    text = INTENT_RE.sub("", text)
    text = LOG_RE.sub("", text)
    text = ACTION_RE.sub("", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip(), meme_key, actions


def clean_reply(text):
    """回傳 (乾淨文字, meme 標記內容)。"""
    clean_text, meme_key, _ = extract_reply_parts(text)
    return clean_text, meme_key


def cut_at_sentence(text, limit):
    """超過長度時，在最後一個完整句子處截斷。"""
    if len(text) <= limit:
        return text
    cut = text[:limit]
    idx = max(cut.rfind(c) for c in "。！？!?\n")
    if idx >= limit * 0.5:
        return cut[: idx + 1].strip()
    return cut.rstrip() + "…"