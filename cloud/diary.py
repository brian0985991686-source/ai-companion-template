"""日記：寫日記、防重複、從資料庫建立記憶曲線（不用每次翻所有 Discord 日記）。"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import hashlib
import re

from ai_router import ChatRequest, AllProvidersFailed
from context import build_system_prompt
from text_utils import clean_reply

HEADER_RE = re.compile(rf"^📖 \*\*【(\d{{4}}-\d{{2}}-\d{{2}}) {_PT}的日記】\*\*\n?(.*)$", re.DOTALL)
FIRST_DAY = "這是你的第一天，還沒有過去的記憶。"


def format_diary(day, text):
    return f"📖 **【{day} {_PT}的日記】**\n{text}"


async def import_diaries_from_discord(memory, channel, bot_user_id, limit=40):
    """
    把 Discord 日記頻道裡資料庫還沒有的日記補進資料庫。
    資料庫遺失時，這也是防止「同一天重複寫日記」的最後一道防線。
    """
    n = 0
    try:
        async for msg in channel.history(limit=limit):
            if msg.author.id != bot_user_id:
                continue
            m = HEADER_RE.match(msg.content)
            if m and not memory.has_diary(m.group(1)):
                memory.save_diary(m.group(1), m.group(2).strip(), msg.id)
                n += 1
    except Exception as e:
        print(f"讀取日記頻道失敗：{str(e)[:120]}")
    return n


async def load_memory_context(memory, router):
    rows = memory.recent_diaries(40)
    total = len(rows)
    if total == 0:
        return FIRST_DAY

    short_term = rows[-3:]
    mid_term = rows[-15:-3] if total > 3 else []
    long_term = rows[:-15] if total > 15 else []

    text = "【你的記憶庫】\n"
    if long_term:
        text += "■ 深層遙遠記憶：\n" + "".join(
            f"- {r['day']}：好像發生過一些事。\n" for r in long_term)

    if mid_term:
        mid_text = "\n".join(format_diary(r["day"], r["content"]) for r in mid_term)
        digest = hashlib.sha1(mid_text.encode("utf-8")).hexdigest()
        summary = memory.kv_get("mid_summary") if memory.kv_get("mid_summary_hash") == digest else None
        if summary is None:  # 內容沒變就沿用快取，不重複呼叫 AI
            try:
                res = await router.generate(ChatRequest(
                    "你是摘要助手。", [{"role": "user", "content": f"請將以下日記濃縮成兩三句記憶：\n{mid_text}"}],
                    max_tokens=200, temperature=0.7))
                summary = res.text.strip()
                memory.kv_set("mid_summary", summary)
                memory.kv_set("mid_summary_hash", digest)
            except AllProvidersFailed as e:
                print(f"中期記憶濃縮失敗：{str(e)[:100]}")
        if summary:
            text += f"\n■ 中期記憶：\n{summary}\n"

    text += "\n■ 短期記憶：\n" + "\n---\n".join(
        format_diary(r["day"], r["content"]) for r in short_term)
    return text


async def write_daily_diary(memory, router, service, channel):
    """回傳 (狀態, 日記全文)。狀態：written / exists / skipped / failed。同一天只會寫一次。"""
    day = memory.today()
    if memory.has_diary(day):
        return "exists", None
    if memory.kv_get(f"diary_skip:{day}"):
        return "skipped", None

    msgs = memory.messages_for_day(day, limit=40)
    if not msgs:
        memory.kv_set(f"diary_skip:{day}", "1")
        return "skipped", None

    log = "\n".join((f"{_PU}: " if m["role"] == "user" else f"{_PT}: ") + m["content"] for m in msgs)
    prompt = (f"這是今天的對話紀錄（包含你自己主動發的提醒）：\n{log}\n\n"
              "請用第一人稱寫一篇『今日日記』，大約 100~200 字，不要動作描寫。")
    system = build_system_prompt(service.persona, service.memory_context, service.owner_name)
    try:
        res = await router.generate(ChatRequest(
            system, [{"role": "user", "content": prompt}], max_tokens=400, temperature=0.9))
    except AllProvidersFailed as e:
        print(f"日記生成失敗：{str(e)[:120]}")
        return "failed", None

    text, _ = clean_reply(res.text)
    if not text:
        return "failed", None
    diary_text = format_diary(day, text)
    try:
        sent = await channel.send(diary_text)
    except Exception as e:
        print(f"日記發送失敗：{str(e)[:120]}")
        return "failed", None

    memory.save_diary(day, text, sent.id)
    memory.record_event("diary", channel.id, sent.id, text, status="sent", log_message=False)
    return "written", diary_text