"""
📔 日記本  journal.py

每天晚上把你們那天聊過的事整理成幾個重點，存起來，手機 ☰ →「日記本」可以一天一天往回翻。
  * 每一天有三塊：
      📝 今天聊了什麼：3～6 個重點（AI 一次，大約 300 字的輸出）＋她一句話的感想
      📖 她那天的日記：原本每天寫到 Discord 日記頻道的那篇（不另外花 AI）
      💬 那天的對話：還留著的（資料庫只留 14 天）可以直接點開看
  * 自動整理：每天 23:40 之後整理今天；凌晨還沒整理到的昨天也會補。聊不到 4 句的那天不整理（不花 AI）。
  * 也可以在面板按「現在整理」（例如想先看今天到目前為止的）。
  * 重點整理存在資料庫 kv（跟著原本的備份），聊天紀錄被清掉之後還是翻得到。

Render 環境變數：JOURNAL=0 關掉自動整理（面板還是能看她的日記）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import re
import time
from datetime import datetime, timedelta, timezone

from ks_common import Store, env_on

TW = timezone(timedelta(hours=8))
KV_DAYS = "journal_days"


def _k(day):
    return "journal:" + day


def _clean(t, n=90):
    t = re.sub(r"\[[^\]]*\]|【[^】]*】|<@!?\d+>", "", str(t or "")).replace("\n", " ").strip()
    return t[:n] + ("…" if len(t) > n else "")


class Journal:
    """service.journal = Journal(service, memory, ready, owner_name, router)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}", router=None):
        self.service, self.memory, self.ready, self.owner = service, memory, ready, owner_name
        self.router = router                   # 日記 router（比較私密，預設只走 Gemini/Groq）
        self.on = env_on("JOURNAL")
        self.db = Store(memory)
        self._busy = set()

    def _today(self):
        return datetime.now(TW).strftime("%Y-%m-%d")

    def _rows(self, day):
        try:
            rows = self.memory.conn.execute(
                "SELECT role, content, created_at FROM messages WHERE day=? ORDER BY id ASC LIMIT 400",
                (day,)).fetchall()
            return [dict(r) for r in rows]
        except Exception as e:
            print("[日記本] 讀聊天失敗：%s" % str(e)[:100])
            return []

    def her_diary(self, day):
        try:
            r = self.memory.conn.execute("SELECT content FROM diary WHERE day=?", (day,)).fetchone()
            return r["content"] if r else ""
        except Exception:
            return ""

    def days(self):
        """有東西可以看的日子（新的在前）。"""
        have = set(self.db.get(KV_DAYS, []) or [])
        try:
            for r in self.memory.conn.execute("SELECT day FROM diary ORDER BY day DESC LIMIT 120").fetchall():
                have.add(r["day"])
            for r in self.memory.conn.execute(
                    "SELECT day, COUNT(*) AS n FROM messages GROUP BY day ORDER BY day DESC LIMIT 30").fetchall():
                if r["day"] and r["n"] >= 2:
                    have.add(r["day"])
        except Exception:
            pass
        return sorted((d for d in have if d), reverse=True)

    def get(self, day):
        notes = self.db.get(_k(day), None)
        rows = self._rows(day)
        chat = [{"role": r["role"], "text": _clean(r["content"], 300),
                 "hm": datetime.fromtimestamp(float(r["created_at"] or 0), TW).strftime("%H:%M")}
                for r in rows if _clean(r["content"], 10)]
        return {"day": day, "notes": notes, "diary": self.her_diary(day), "chat": chat[-80:],
                "can_make": len([r for r in rows if r["role"] == "user"]) >= 2}

    async def make(self, day, force=False):
        """整理那一天。回 notes 或 None。"""
        if day in self._busy:
            return None
        old = self.db.get(_k(day), None)
        rows = self._rows(day)
        if old and not force and old.get("n", 0) >= len(rows):
            return old
        user_n = len([r for r in rows if r["role"] == "user"])
        if user_n < 2:
            return None
        self._busy.add(day)
        try:
            lines = []
            for r in rows:
                t = _clean(r["content"], 80)
                if t:
                    lines.append((f"{_PU}：" if r["role"] == "user" else f"{_PN}：") + t)
            log = "\n".join(lines)[-5000:]
            from ai_router import ChatRequest
            system = (f"你是{_PN}（{_PT}），在幫自己和%s整理今天的聊天筆記。只輸出 JSON，不要別的字。" % self.owner)
            prompt = (f"下面是 %s 你和%s的聊天紀錄（{_PU}＝%s）：\n%s\n\n"
                      "整理成 JSON：{\"items\":[\"重點1\",...],\"mood\":\"一個詞\",\"line\":\"一句話\"}\n"
                      "items：3～6 個今天聊到的事（他做了什麼、心情、計畫、約定、你們一起玩了什麼），每個 25 字以內，"
                      "用「他」稱呼%s，具體一點（有時間、名字、數字就寫）；"
                      "mood：他今天整體的心情；line：用妳自己的口氣對今天說一句話（30 字以內）。"
                      % (day, self.owner, self.owner, log, self.owner))
            router = self.router or self.service.router
            res = await router.generate(ChatRequest(system, [{"role": "user", "content": prompt}],
                                                    max_tokens=500, temperature=0.6))
            notes = self.parse(res.text)
            if not notes:
                return None
            notes.update({"n": len(rows), "at": time.time()})
            self.db.set(_k(day), notes)
            days = [d for d in (self.db.get(KV_DAYS, []) or []) if d != day] + [day]
            self.db.set(KV_DAYS, sorted(days)[-400:])
            print("[日記本] 整理好 %s：%d 個重點" % (day, len(notes["items"])))
            return notes
        except Exception as e:
            print("[日記本] 整理失敗：%s" % str(e)[:150])
            return None
        finally:
            self._busy.discard(day)

    @staticmethod
    def parse(text):
        t = str(text or "")
        m = re.search(r"\{.*\}", t, re.S)
        if not m:
            return None
        try:
            j = json.loads(m.group(0))
        except ValueError:
            return None
        items = [_clean(x, 40) for x in (j.get("items") or []) if _clean(x, 40)][:6]
        if not items:
            return None
        return {"items": items, "mood": _clean(j.get("mood"), 8), "line": _clean(j.get("line"), 50)}

    async def tick(self):
        if not self.on or not self.ready():
            return
        now = datetime.now(TW)
        if now.hour == 23 and now.minute >= 40:
            await self.make(self._today())
        elif now.hour < 6:
            y = (now - timedelta(days=1)).strftime("%Y-%m-%d")
            if not self.db.get(_k(y), None):
                await self.make(y)

    def install(self):
        if not self.on:
            return
        from ks_common import start_loop
        start_loop(self.tick, every=900, name="日記本")


def register(app, jr):
    import os
    from aiohttp import web
    from ks_common import web_ok

    def ok(request):
        return len(os.getenv("WEB_ACCESS_TOKEN", "").strip()) >= 16 and web_ok(request)

    def valid(day):
        return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", day or ""))

    async def get_j(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not jr.ready():
            return web.json_response({"error": "她還在醒來"}, status=503)
        day = request.query.get("day") or jr._today()
        if not valid(day):
            return web.json_response({"error": "日期格式不對"}, status=400)
        out = jr.get(day)
        out["days"] = jr.days()[:120]
        out["today"] = jr._today()
        return web.json_response(out)

    async def post_j(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not jr.ready():
            return web.json_response({"error": "她還在醒來"}, status=503)
        try:
            j = await request.json()
        except Exception:
            j = {}
        day = str(j.get("day") or jr._today())
        if not valid(day):
            return web.json_response({"error": "日期格式不對"}, status=400)
        notes = await jr.make(day, force=bool(j.get("force")))
        if not notes:
            return web.json_response({"error": "這天聊得太少，或 AI 現在忙不過來，等一下再試"}, status=400)
        out = jr.get(day)
        out["days"] = jr.days()[:120]
        out["today"] = jr._today()
        return web.json_response(out)

    app.router.add_get("/api/journal", get_j)
    app.router.add_post("/api/journal", post_j)
    print("日記本已啟用：/api/journal")
