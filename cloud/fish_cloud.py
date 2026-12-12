# -*- coding: utf-8 -*-
"""
角色的長期記憶（雲端這半邊）  fish_cloud.py ── 讓桌面、Discord、iPhone 共用同一份「會淡忘的記憶」

記憶本體是 fish_memory.py（派生自 Yuuyuko-uu 的 dsh-fish-memory，授權見 LICENSE-fish-memory.txt）。
這裡把它存進 memory.py 的 SQLite kv 表（鍵名 fish_memory），所以會跟著 backup.py 一起備份到 Discord，
Render 重啟也不會不見。

  * Discord／iPhone：chat_service.answer() 會把想起來的事加進系統提示，並收走回話裡的【记忆|…】。
  * 桌面（雲端模式）：pet_api 的 /pet/chat 做一樣的事。
  * 記憶星圖：桌面的 ⭐ 透過 GET/POST /pet/memory 讀寫這一份（Bearer PET_API_TOKEN）。
  * 還原備份完成前（ready=False）一律不讀不寫，免得空白的記憶把備份蓋掉。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import hmac
import json
import re
import os

from aiohttp import web

import fish_memory as fm

KV_KEY = "fish_memory"


class KVStore:
    def __init__(self, memory):
        self.memory = memory

    def load(self):
        raw = self.memory.kv_get(KV_KEY)
        if not raw:
            return None
        try:
            return json.loads(raw)
        except Exception as e:
            print(f"⚠️ 記憶星圖資料壞了，先用空白的：{e}")
            self.memory.kv_set(KV_KEY + "_broken", raw)
            return None

    def save(self, data):
        self.memory.kv_set(KV_KEY, json.dumps(data, ensure_ascii=False, separators=(",", ":")))


class FishCloud:
    def __init__(self, memory, ready):
        self.memory = memory
        self.ready = ready
        self.fm = None

    def get(self):
        if self.fm is None and self.ready():
            self.fm = fm.FishMemory({}, store=KVStore(self.memory))
            print(f"記憶星圖：載入 {len(self.fm.active())} 條記憶")
        return self.fm

    def prompt(self, text):
        f = self.get()
        if f is None or not (text or "").strip():
            return ""
        try:
            s = f.prompt_text(text)
            f.note_speech(text)
            return s
        except Exception as e:
            print(f"記憶星圖：想起來失敗 {str(e)[:100]}")
            return ""

    def absorb(self, reply, source):
        """收走【记忆|…】並記下，回傳 (乾淨的回話, 記下的句子)。沒準備好也會把標記拿掉。"""
        f = self.get()
        if f is None:
            return fm.MEM_TAG_RE.sub("", reply or "").strip(), []
        try:
            clean, got = f.absorb(reply)
            for g in got:
                for m in reversed(f.data["memories"]):
                    if m["text"] == g:
                        m["source"] = source
                        m["synced"] = True
                        break
            if got:
                f.save()
                print(f"記憶星圖：{source} 記下 {len(got)} 條")
            return clean, got
        except Exception as e:
            print(f"記憶星圖：記不下來 {str(e)[:100]}")
            return fm.MEM_TAG_RE.sub("", reply or "").strip(), []

    @staticmethod
    def strip(text):
        return fm.MEM_TAG_RE.sub("", text or "").strip()


def discord_history(bot, get_channel, channel_id, memory, owner_id=0):
    """回傳一個 async 函式：從 Discord 頻道往回讀舊對話（給「匯入舊對話」用）。"""
    async def fetch(before=0, limit=100):
        import discord
        ch = await get_channel(channel_id)
        if ch is None:
            return {"error": "找不到聊天頻道"}
        out = []
        kw = {"limit": max(1, min(100, int(limit)))}
        if before:
            kw["before"] = discord.Object(id=int(before))
        async for m in ch.history(**kw):
            text = (m.content or "").strip()
            if m.attachments:
                text += " [附件]"
            if not text or re.match(r"^[!！/](?:偷偷|偷餵|偷藥|偷加)", text) or text.startswith("🤫"):
                continue                                # 偷偷餵的指令和回條不匯入記憶
            if m.author.id == bot.user.id:
                who = f"{_PN}"
            elif not owner_id or m.author.id == owner_id:
                who = f"{_PU}"
            else:
                who = m.author.display_name[:12]
            out.append({"id": str(m.id), "who": who, "text": text[:1500], "ts": m.created_at.timestamp()})
        return {"messages": out, "next": out[-1]["id"] if len(out) else ""}
    fetch.memory = memory
    return fetch


def register(app, fish, history=None):
    """GET/POST /pet/memory：給桌面的記憶星圖用。GET /pet/history：給「匯入舊對話」讀 Discord 舊訊息和日記。"""
    token = os.getenv("PET_API_TOKEN", "").strip()
    if len(token) < 16:
        return

    def authorized(request):
        got = request.headers.get("Authorization", "")
        return hmac.compare_digest(got.encode("utf-8"), ("Bearer " + token).encode("utf-8"))

    async def get_map(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        f = fish.get()
        if f is None:
            return web.json_response({"error": "starting"}, status=503)
        return web.json_response(f.star_map())

    async def post_op(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        f = fish.get()
        if f is None:
            return web.json_response({"error": "starting"}, status=503)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        op = str(data.get("op") or "")
        ident = str(data.get("id") or "")
        if op == "add":
            r = f.remember(str(data.get("text") or "")[:200], importance=data.get("importance", 0.5),
                           source=str(data.get("source") or f"{_PU}在星圖上加的")[:20], manual=True)
            if r.get("ok"):
                f.mark_synced([r["id"]])
            return web.json_response(r if r.get("ok") else {"error": r.get("message", "沒記成")})
        if op == "import":
            items = data.get("items") or []
            if not isinstance(items, list) or len(items) > 300:
                return web.json_response({"error": "bad items"}, status=400)
            got = f.import_items(items, source="桌面")
            f.mark_synced([v for v in got.values() if v])
            return web.json_response({"ok": True, "ids": got})
        if op == "forget":
            return web.json_response({"ok": bool(f.forget(ident))})
        if op == "restore":
            return web.json_response({"ok": bool(f.restore(ident))})
        if op == "importance":
            return web.json_response({"ok": bool(f.set_importance(ident, data.get("value", 0.5)))})
        return web.json_response({"error": "bad op"}, status=400)

    async def get_history(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if history is None:
            return web.json_response({"error": "這個版本的 bot.py 沒接上舊對話讀取"}, status=404)
        q = request.query
        try:
            if q.get("diary"):
                rows = history.memory.recent_diaries(limit=1000)
                return web.json_response({"diaries": rows})
            return web.json_response(await history(q.get("before") or 0, q.get("limit") or 100))
        except Exception as e:
            return web.json_response({"error": str(e)[:200]}, status=502)

    app.router.add_get("/pet/history", get_history)
    app.router.add_get("/pet/memory", get_map)
    app.router.add_post("/pet/memory", post_op)
    print("記憶星圖入口已啟用：/pet/memory")
