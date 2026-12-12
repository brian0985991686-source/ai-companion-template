"""
桌寵入口：讓桌面上的 Live2D 桌寵和 Discord 上的角色共用「同一份」記憶。

桌寵把你打的字 POST 到 /pet/chat，這裡用跟 Discord 完全相同的人設、長期記憶、
自身行為記憶、聊天歷史（同一個頻道）回覆，並把這一來一回寫進同一個資料庫。
所以在 Discord 問「剛剛桌寵聊了什麼」她答得出來，日記也會包含桌寵的對話。

安全：
- 必須設定環境變數 PET_API_TOKEN（至少 16 字元）才會啟用；沒設就完全不開這個入口。
- 請求要帶 Authorization: Bearer <token>，用固定時間比對，錯的一律 401。
- 每分鐘最多 PET_RATE_PER_MIN 次（預設 20），保護免費額度；單則訊息最多 600 字。
- 機器人啟動、還原備份完成之前一律回 503，避免新訊息讓「資料庫是空的」判斷失效而跳過還原。
- AI 全部失敗時什麼都不寫，桌寵那邊可以安全重試或改用本機。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import hmac
import os
import re
import time
from collections import deque

from aiohttp import web

import config as C
from ai_router import AllProvidersFailed, ChatRequest
from chat_service import shared_turns as build_turns   # 跟網頁、Discord 共用最近聊天紀錄
from text_utils import clean_reply, cut_at_sentence

MAX_TEXT = 600
MAX_EXTRA = 4000
BLOCK_RE = re.compile(r"【[^】]*】|\[\[[^\]]*\]\]")
TOUCH_PART = {
    "头": "頭", "额头": "額頭", "左脸": "臉頰", "右脸": "臉頰", "胸": "胸口", "腰": "腰",
    "裙摆": "裙擺", "腿": "腿", "脚": "腳", "左手": "左手", "右手": "右手", "尾巴": "尾巴",
    "胯": "大腿根附近（很敏感、不該亂碰的地方）", "长裙": "長裙",
}
DESKTOP_NOTE = (
    f"【這則訊息的來源】{_PU}這次是從他電腦桌面上的小視窗（你的桌寵形象）傳訊息給你，不是 Discord。"
    "你們仍然是同一場對話，照常接續之前的話題即可。"
)


def register(app, get_ctx):
    """get_ctx() 回傳 {"service":…, "memory":…, "ready": bool}；每次請求才呼叫，所以可以晚點才準備好。"""
    token = os.getenv("PET_API_TOKEN", "").strip()
    if len(token) < 16:
        print("桌寵入口未啟用（沒有設定 PET_API_TOKEN，或少於 16 字元）。")
        return
    limit = int(os.getenv("PET_RATE_PER_MIN", "20") or 20)
    hits = deque()
    lock = asyncio.Lock()

    def authorized(request):
        got = request.headers.get("Authorization", "")
        want = "Bearer " + token
        return hmac.compare_digest(got.encode("utf-8"), want.encode("utf-8"))

    async def chat(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        ctx = get_ctx()
        if not ctx.get("ready") or ctx.get("service") is None:
            return web.json_response({"error": "starting"}, status=503)

        now = time.monotonic()
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= limit:
            return web.json_response({"error": "rate limited"}, status=429)

        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        text = str(data.get("text") or "").strip()
        extra = str(data.get("extra_system") or "").strip()[:MAX_EXTRA]
        if not text or len(text) > MAX_TEXT:
            return web.json_response({"error": "text must be 1-%d chars" % MAX_TEXT}, status=400)
        hits.append(now)

        service, memory = ctx["service"], ctx["memory"]
        fish = getattr(service, "fish", None)
        channel_id = C.TARGET_CHANNEL_ID
        async with lock:                      # 同一時間只處理一則，記憶順序才不會亂
            system = service._system()
            system += "\n\n" + DESKTOP_NOTE + ("\n\n" + extra if extra else "")
            if fish is not None:
                recall = fish.prompt(text)                      # 記憶星圖：三邊共用同一份
                if recall:
                    system += "\n\n" + recall
            turns = build_turns(memory, channel_id, text)
            try:
                res = await service.router.generate(
                    ChatRequest(system, turns, max_tokens=1000, temperature=0.9))
            except AllProvidersFailed as e:
                print("桌寵請求：所有 AI 服務商都失敗：%s" % str(e)[:120])
                return web.json_response({"error": "all providers failed"}, status=502)

            raw, remembered = (fish.absorb(res.text, "桌面") if fish is not None else (res.text, []))
            # 桌面要靠【情绪|…】這些區塊做表情動作，所以這裡只拿掉推理標籤和梗圖標記，不用 clean_reply（它會把區塊也拿掉）
            reply = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL | re.IGNORECASE)
            reply = re.sub(r"\[MEME:[^\]]*\]|\[(?:你剛傳了|系統紀錄)[^\]]*\]", "", reply, flags=re.IGNORECASE).strip()
            if not BLOCK_RE.sub("", reply).strip():
                reply, _meme = clean_reply(raw)
            reply = cut_at_sentence(reply, 600)
            # 記憶裡只存她「說出口的話」，不存桌寵專用的動作區塊，免得 Discord 那邊學著亂輸出
            spoken = re.sub(r"\s+", " ", BLOCK_RE.sub("", reply)).strip() or "……"
            memory.commit_exchange(channel_id, C.OWNER_ID or None, text, spoken, pending_id=None)

        return web.json_response({"reply": reply, "provider": res.provider, "model": res.model,
                                  "remembered": remembered})

    async def ping(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        return web.json_response({"ok": True, "ready": bool(get_ctx().get("ready"))})

    touch_last = {"t": 0.0}

    async def touch(request):
        """桌面上摸她：她回一句具體的話，並把「（在電腦上碰了一下妳的左手）」＋回話記進共用聊天紀錄。"""
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        ctx = get_ctx()
        if not ctx.get("ready") or ctx.get("service") is None:
            return web.json_response({"error": "starting"}, status=503)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        part = TOUCH_PART.get(str(data.get("part") or ""), "")
        if not part:
            return web.json_response({"error": "unknown part"}, status=400)
        pet = data.get("kind") == "pet"
        now = time.monotonic()
        if now - touch_last["t"] < 5:
            return web.json_response({"line": None, "throttled": True})
        touch_last["t"] = now
        service, memory = ctx["service"], ctx["memory"]
        prompt = (
            f"（這不是{C.OWNER_NAME}打的字）{C.OWNER_NAME}剛剛在電腦畫面上{'來回摸了摸' if pet else '輕輕點了一下'}妳的{part}。"
            "用妳自己的個性回一句話：要具體、跟被碰的地方和當下的感覺有關"
            "（例如手會說到他的手溫、手指；頭會說到頭髮、被摸頭的心情），可以接著你們最近聊的事，"
            "不要空泛的『好癢』『別碰』就結束。25 個字以內，只寫說出口的話，不要括號、不要動作描寫、不要表情符號。"
        )
        try:
            line = await service.quick(prompt, max_tokens=80)
        except Exception as e:
            print("桌寵觸碰：生成失敗 %s" % str(e)[:120])
            line = None
        line = (line or "").strip().strip("「」\"").split("\n")[0][:60]
        if not line:
            return web.json_response({"line": None})
        said = f"（在電腦上{'摸了摸' if pet else '碰了一下'}妳的{part.split('（')[0]}）"
        memory.add_message(C.TARGET_CHANNEL_ID, "user", said, user_id=C.OWNER_ID or None)
        memory.add_message(C.TARGET_CHANNEL_ID, "assistant", line)
        return web.json_response({"line": line, "said": said})

    app.router.add_get("/pet/ping", ping)
    app.router.add_post("/pet/chat", chat)
    app.router.add_post("/pet/touch", touch)
    print("桌寵入口已啟用：POST /pet/chat（每分鐘上限 %d 次）" % limit)
