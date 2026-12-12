# -*- coding: utf-8 -*-
"""
角色的心情 💗 和身體 🧪（雲端版）  body_cloud.py ── 讓手機、桌面、Discord 看到同一份

  * 心情：feiyu_mood.py（派生自 Yuuyuko-uu 的 dsh-feiyu-mood，授權見 LICENSE-fish-memory.txt）
  * 身體：endocrine.py（改寫自 shiliman 的 dsh-fatfish-endocrine，MIT）＋ endocrine_data.json
  * 狀態存在 memory.py 的 SQLite kv 表（mood_state／endocrine_state），會跟著原本的備份一起存到 Discord。
  * 每次對話寫進資料庫（commit_exchange，Discord／iPhone／桌面雲端模式都會經過）之後，
    在背景多問一次很短的 LLM「心情往哪走」；MOOD_EVERY=2 或 3 可以省額度，MOOD=0 整個關掉。
  * 系統提示會多兩段：此刻心情、身體狀態給的語氣提示（不給數字）。ENDOCRINE_PROMPT=0 可以只看不影響語氣。
  * 還原備份完成前（ready=False）一律不讀不寫。

入口：
  手機  GET /api/mood、GET /api/body、POST /api/body（WEB_ACCESS_TOKEN／記住這台裝置）  ← web_app.py
  桌面  GET /pet/mood、GET /pet/body、POST /pet/body（Bearer PET_API_TOKEN）              ← 這裡的 register()
  POST body 的格式：{"op":"drug","name":"大白飯"} / {"op":"secret","name":"開心藥丸"}（🤫 偷偷，她不會知道） / {"op":"scene","name":"熬夜"} / {"op":"sick","name":"偏頭痛"}
                    {"op":"cure","name":"全部"} / {"op":"cycle","day":14}
"""
import asyncio
import hmac
import json
import os
import time

from aiohttp import web

# 晝夜節律要用台灣時間算（Render 主機是 UTC）；有自己設 TZ 就照你的
os.environ.setdefault("TZ", "Asia/Taipei")
try:
    time.tzset()
except AttributeError:
    pass

import endocrine as en
import feiyu_mood as fmood

MOOD_KEY = "mood_state"
BODY_KEY = "endocrine_state"


def _env_cfg():
    keys = ("MOOD", "MOOD_EVERY", "MOOD_BASE", "ENDOCRINE", "ENDOCRINE_PROMPT", "ENDOCRINE_SICK")
    return {k: os.getenv(k) for k in keys if os.getenv(k) is not None}


def _on(v, d="1"):
    return str(v if v is not None else d).strip().lower() not in ("0", "false", "off", "no")


class _Brain:
    """feiyu_mood 在背景執行緒裡呼叫 ask()；這裡把它轉回機器人的事件迴圈，用同一組免費 LLM。"""

    def __init__(self, service, loop):
        self.service = service
        self.loop = loop

    def ready(self):
        return self.loop is not None and self.loop.is_running()

    def ask(self, system, turns):
        from ai_router import ChatRequest
        req = ChatRequest(system, turns, max_tokens=220, temperature=0.3)
        fut = asyncio.run_coroutine_threadsafe(self.service.router.generate(req), self.loop)
        res = fut.result(timeout=90)
        return getattr(res, "provider", ""), res.text


class CloudMood(fmood.Mood):
    def __init__(self, cfg, brain, memory):
        self._kv = memory
        super().__init__(cfg, brain=brain, path="/tmp/_unused_mood.json")

    def _load(self):
        s = self._blank()
        raw = self._kv.kv_get(MOOD_KEY)
        if raw:
            try:
                got = json.loads(raw)
                if isinstance(got, dict):
                    s.update(got)
                    s["dims"] = {k: float(s.get("dims", {}).get(k, 0)) for k, _ in fmood.DIMS}
            except Exception as e:
                print("[心情] 雲端資料讀不了（%s），重新開始" % e)
        return s

    def save(self):
        with self.lock:
            self.s["timeline"] = self.s["timeline"][-200:]
            self._kv.kv_set(MOOD_KEY, json.dumps(self.s, ensure_ascii=False, separators=(",", ":")))


class CloudBody(en.Endocrine):
    def __init__(self, cfg, memory):
        self._kv = memory
        super().__init__(cfg)

    def _load(self):
        raw = self._kv.kv_get(BODY_KEY) if hasattr(self, "_kv") else None
        if not raw:
            return
        try:
            s = json.loads(raw)
        except Exception:
            return
        for k in ("pulse", "dose", "dadj", "cadj"):
            for hid, v in (s.get(k) or {}).items():
                if hid in getattr(self, k):
                    getattr(self, k)[hid] = float(v)
        for slug, v in (s.get("dz") or {}).items():
            if slug in self.dz and isinstance(v, dict):
                self.dz[slug].update({k: v[k] for k in ("severity", "active", "curing", "relief_until") if k in v})
        self.cycle_len = int(en.clamp(int(s.get("cycle_len") or 28), 21, 45))
        self.cycle_start = float(s.get("cycle_start") or self.cycle_start)
        self.last = float(s.get("last") or self.last)
        self.stayup_night = str(s.get("stayup_night") or "")

    def _save(self, force=False):
        if not force and time.time() - self.last_saved < 30:
            return
        self.last_saved = time.time()
        s = dict(pulse=self.pulse, dose=self.dose, dadj=self.dadj, cadj=self.cadj, dz=self.dz, cycle_len=self.cycle_len,
                 cycle_start=self.cycle_start, last=self.last, stayup_night=self.stayup_night)
        try:
            self._kv.kv_set(BODY_KEY, json.dumps(s, ensure_ascii=False, separators=(",", ":")))
        except Exception as e:
            print("[內分泌存檔失敗] %s" % e)


class BodyCloud:
    """service.body = BodyCloud(...)；還原備份完成後第一次用到才真的建立。"""

    def __init__(self, service, memory, ready):
        self.service = service
        self.memory = memory
        self.ready = ready
        self.cfg = _env_cfg()
        self.mood_on = _on(self.cfg.get("MOOD"))
        self.body_on = _on(self.cfg.get("ENDOCRINE"))
        self._mood = None
        self._body = None
        self.loop = None

    # ---------- 建立 ----------
    def mood(self):
        if self._mood is None and self.mood_on and self.ready():
            self._mood = CloudMood(self.cfg, _Brain(self.service, self.loop), self.memory)
            print("心情（雲端）：%s" % self._mood.snapshot()["label"])
        return self._mood

    def body(self):
        if self._body is None and self.body_on and self.ready():
            self._body = CloudBody(self.cfg, self.memory)
            print("身體（雲端）：週期第 %d 天" % self._body.cycle_day())
        return self._body

    # ---------- 接線 ----------
    def install(self):
        """包住 service._system（加兩段提示）和 memory.commit_exchange（每輪判一次心情）。"""
        try:
            self.loop = asyncio.get_running_loop()
        except RuntimeError:
            self.loop = None
        svc, mem = self.service, self.memory
        orig_system = svc._system

        def _system(*a, **k):
            base = orig_system(*a, **k)
            extra = self.prompt_text()
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system

        orig_commit = mem.commit_exchange

        def commit_exchange(channel_id, user_id, user_text, bot_text, *a, **k):
            out = orig_commit(channel_id, user_id, user_text, bot_text, *a, **k)
            try:
                self.after_turn(user_text or "", bot_text or "")
            except Exception as e:
                print("[心情] 背景判斷沒排上：%s" % str(e)[:100])
            return out
        mem.commit_exchange = commit_exchange

    def prompt_text(self):
        parts = []
        try:
            m = self.mood()
            if m is not None:
                parts.append(m.prompt_text())
        except Exception as e:
            print("[心情] 提示失敗：%s" % str(e)[:100])
        try:
            b = self.body()
            if b is not None:
                t = b.prompt_text()
                if t:
                    parts.append(t)
        except Exception as e:
            print("[身體] 提示失敗：%s" % str(e)[:100])
        return "\n".join(p for p in parts if p)

    def after_turn(self, user_text, reply_text):
        b = self.body()
        if b is not None:
            b.on_chat()
        m = self.mood()
        if m is not None and user_text.strip() and reply_text.strip():
            m.after_turn(user_text, reply_text)

    # ---------- 給面板 ----------
    def mood_snapshot(self):
        m = self.mood()
        return m.snapshot() if m is not None else None

    def body_snapshot(self):
        b = self.body()
        if b is None:
            return None
        snap = b.snapshot()
        snap["drugs"] = b.menu()
        snap["scenes"] = [{"id": k, "name": v.get("label", k)} for k, v in b.scenes.items()]
        snap["diseases"] = [{"slug": d["slug"], "name": d["name"]} for d in b.diseases]
        return snap

    def body_op(self, data):
        """手機／桌面面板的按鈕。回傳 (ok, 一句說明, 正常餵食時交給她的那句「我拿了…給妳」)。
        op=secret（🤫 偷偷餵）：只改激素，不寫進對話、不寫進記憶、不判心情；她的提示詞裡只會看到激素高低。"""
        b = self.body()
        if b is None:
            return False, "身體系統還沒醒來，等 10～30 秒再試"
        op = str(data.get("op") or "")
        name = str(data.get("name") or "").strip()[:20]
        try:
            if op == "secret":                   # 🤫 偷偷加：已經拿掉了（2026-12）
                return False, "偷偷加的功能已經拿掉了，要給她吃就正常餵她", ""
            if op in ("drug", "secret"):
                secret = op == "secret"
                did = b.drug_of(name)
                r = b.take_drug(did, secret=secret) if did else None
                if not r:
                    return False, "沒有這個東西：%s" % name, ""
                if secret:
                    return True, "🤫 已經偷偷加了「%s」，她不會知道" % r["name"], ""
                return (True, "給她吃了%s" % r["name"] + ("，%s好一點了" % r["relieved"] if r.get("relieved") else ""),
                        en.feed_text(r))
            if op == "scene":
                sid = next((k for k, v in b.scenes.items() if name in (k, v.get("label"))), name)
                r = b.scene(sid)
                return (True, "場景：%s" % r, "") if r else (False, "沒有這個場景：%s" % name, "")
            if op == "sick":
                r = b.get_sick(name)
                return (True, "她得了%s" % r, "") if r else (False, "沒有這種病：%s" % name, "")
            if op == "cure":
                r = b.cure(name or "全部")
                return (True, "開始好轉：%s" % "、".join(r), "") if r else (True, "她現在沒生病", "")
            if op == "cycle":
                r = b.set_cycle_day(int(data.get("day") or name or 1))
                return True, "週期跳到第 %s 天" % r, ""
            return False, "看不懂的操作", ""
        except Exception as e:
            return False, "沒成功：%s" % str(e)[:80], ""


def register(app, bc):
    """桌面雲端模式用：GET /pet/mood、GET /pet/body、POST /pet/body（Bearer PET_API_TOKEN）。"""
    token = os.getenv("PET_API_TOKEN", "").strip()
    if len(token) < 16:
        return

    def authorized(request):
        got = request.headers.get("Authorization", "")
        return hmac.compare_digest(got.encode("utf-8"), ("Bearer " + token).encode("utf-8"))

    async def get_mood(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        snap = bc.mood_snapshot()
        return web.json_response(snap if snap is not None else {"error": "starting"}, status=200 if snap else 503)

    async def get_body(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        snap = bc.body_snapshot()
        return web.json_response(snap if snap is not None else {"error": "starting"}, status=200 if snap else 503)

    async def post_body(request):
        if not authorized(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        ok, msg, feed = bc.body_op(data)
        return web.json_response({"ok": ok, "message": msg, "feed": feed})

    app.router.add_get("/pet/mood", get_mood)
    app.router.add_get("/pet/body", get_body)
    app.router.add_post("/pet/body", post_body)
    print("心情／身體入口已啟用：/pet/mood、/pet/body")
