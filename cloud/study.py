"""
📚 讀書／工作陪伴模式（番茄鐘）：手機網頁 ☰ →「陪我讀書」。

  * 專心的時候她安靜陪你（不講話、不叫 AI、Live2D 停止繪圖省電），只有休息時才聊天。
  * 休息開始、休息結束、要你起來動一動、整段結束：請她用自己的語氣講一句（每段讀書有一筆 AI 額度，用完換內建台詞）。
  * 連續坐太久（預設 50 分鐘，手機上可以改）：休息時她會叫你站起來動一動，還不動她會再唸。
  * 手機鎖螢幕／切走時網頁計時會被暫停，所以雲端也記著時間：時間到你沒回來，她會從 Discord 叫你（跟行程通知同一個管道）。
  * 讀完會記下來：聊天紀錄多一行「（陪使用者讀書：數學，4 個番茄鐘、共 100 分鐘）」，
    系統提示多一段【今天陪使用者讀書】；你正在專心時找她聊天，她會叫你回去讀書、回話很短。

Render 環境變數（可以不加）：
  STUDY=0                     關掉
  STUDY_TOKEN_BUDGET=15000    每一段讀書（按開始到按結束）她講話用的 token 上限
  STUDY_DISCORD=0             時間到不要從 Discord 叫你
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import json
import os
import time
from datetime import datetime, timedelta, timezone

KV_LOG = "study_log"
KV_NOW = "study_now"
TW = timezone(timedelta(hours=8))

FALLBACK = {
    "start": ["好，開始。我在旁邊，不准偷滑手機。", "專心，我不吵你。", "讀完再陪你玩。"],
    "break": ["時間到，休息一下。", "好啦，可以休息了，過來。", "辛苦了，喝口水。"],
    "stand": ["坐太久了，站起來動一動。", "起來，伸個懶腰，現在。", "不准再坐著，去走一走。"],
    "back": ["休息結束，回去讀。", "好了，繼續。我陪你。", "再一輪，撐住。"],
    "end": ["今天讀得不錯嘛。", "辛苦了，過來給我抱一下。", "好，下課。剩下的時間是我的。"],
    "remind_break": ["番茄鐘到了，休息一下，起來喝水。", "時間到了，先休息，等一下再讀。"],
    "remind_back": ["休息時間到了，回來讀書。", "休息夠了吧，回來。"],
}


def _int(name, default):
    try:
        return int(float(os.getenv(name, str(default)) or default))
    except ValueError:
        return default


def _today():
    return datetime.now(TW).strftime("%Y-%m-%d")


def _clip(s, n):
    return str(s or "").strip()[:n]


class Study:
    def __init__(self, service, memory, games, channel_id, owner=f"{_PU}"):
        self.service, self.memory, self.games = service, memory, games
        self.channel_id, self.owner = channel_id, owner
        self.on = os.getenv("STUDY", "1").strip() != "0"
        self.budget = max(3000, _int("STUDY_TOKEN_BUDGET", 15000))
        self.discord = os.getenv("STUDY_DISCORD", "1").strip() != "0"
        self._used = {}
        self._timer = None

    def _get(self, key, default):
        try:
            v = json.loads(self.memory.kv_get(key, "") or "null")
            return default if v is None else v
        except Exception:
            return default

    def _set(self, key, val):
        self.memory.kv_set(key, json.dumps(val, ensure_ascii=False, separators=(",", ":")))

    # ---------- 她講話 ----------
    async def say(self, kind, session, detail=""):
        """kind：start／break／stand／back／end。回 (line, actions, left)。"""
        import random
        used = self._used.setdefault(session, 0) if session else self.budget
        left = self.budget - used
        fb = random.choice(FALLBACK.get(kind, FALLBACK["break"]))
        if left < (1500 if kind == "end" else 3500) or not self.games.ai_on or not self.games._ai_ok("say"):
            return fb, [], left
        what = {
            "start": "他要開始專心讀書／工作了（番茄鐘），妳要安靜陪他，開始前跟他說一句（叮嚀、打氣、不准偷懶）",
            "break": "一段專心時間結束了，現在是休息時間，妳終於可以跟他講話了（關心他、撒嬌、叫他喝水、問讀得怎樣）",
            "stand": "他已經連續坐很久了，妳要他現在站起來動一動、伸展、走一走（霸道一點）",
            "back": "休息結束，要他回去繼續專心（可以捨不得，但還是叫他回去）",
            "end": "他今天這段讀書／工作結束了，誇他、或撒嬌要他陪妳",
        }.get(kind, "休息時間")
        prompt = (f"（系統：妳正在手機上陪{self.owner}讀書／工作（番茄鐘陪伴模式）。{what}。"
                  f"{('情況：' + _clip(detail, 200)) if detail else ''}\n"
                  "用妳平常跟他說話的語氣講一句（30 字以內，不要報時間數字、不要 emoji）。只回那一句。）")
        self.games._last_cost = 0
        try:
            raw = await self.games._gen(prompt, max_tokens=120, history=False)
        except Exception as e:
            print("[陪讀] 講話失敗：%s" % str(e)[:120])
            return fb, [], left
        finally:
            if session:
                self._used[session] = self._used.get(session, 0) + (self.games._last_cost or 2000)
        try:
            from text_utils import extract_reply_parts
            text, _, actions = extract_reply_parts(raw)
        except Exception:
            text, actions = (raw or "").strip(), []
        text = text.replace("\n", " ").strip().strip("「」\"")
        if not text or text.startswith("{"):
            return fb, [], self.budget - self._used.get(session, 0)
        return text[:80], actions[:2], self.budget - self._used.get(session, 0)

    # ---------- 狀態 ----------
    def now_state(self):
        st = self._get(KV_NOW, {})
        if st and time.time() - float(st.get("seen", 0)) > 6 * 3600:      # 6 小時沒動靜：當作結束了
            return {}
        return st

    def update(self, j):
        """手機回報現在在哪一段：phase＝focus／break／ready（休息完等你按下一輪）；end_at＝這一段幾點結束（秒）。"""
        st = self.now_state() or {}
        sess = _clip(j.get("session"), 40)
        if st.get("session") != sess:
            st = {"session": sess, "task": _clip(j.get("task"), 30), "start": time.time(), "pomos": 0, "focus_min": 0}
        st.update({"phase": j.get("phase") if j.get("phase") in ("focus", "break", "ready") else "focus",
                   "end_at": float(j.get("end_at") or 0), "next_brk": int(j.get("brk") or 5),
                   "task": _clip(j.get("task"), 30) or st.get("task", ""), "seen": time.time(), "alerted": 0})
        self._set(KV_NOW, st)
        self._arm(st)
        return st

    def add_pomo(self, session, minutes, task=""):
        st = self.now_state()
        if st and st.get("session") == session:
            st["pomos"] = st.get("pomos", 0) + 1
            st["focus_min"] = st.get("focus_min", 0) + int(minutes)
            self._set(KV_NOW, st)
        log = self._get(KV_LOG, [])
        day = _today()
        if not log or log[-1].get("day") != day:
            log.append({"day": day, "pomos": 0, "min": 0, "tasks": []})
        d = log[-1]
        d["pomos"] += 1
        d["min"] += int(minutes)
        if task and task not in d["tasks"]:
            d["tasks"] = (d["tasks"] + [task])[-5:]
        self._set(KV_LOG, log[-30:])

    def finish(self, session, detail=""):
        st = self.now_state()
        self._set(KV_NOW, {})
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if not st or st.get("session") != session:
            return None
        n, m = st.get("pomos", 0), st.get("focus_min", 0)
        if n or m >= 5:
            task = st.get("task") or "讀書"
            note = f"（陪{self.owner}讀書：{task}，{n} 個番茄鐘、共 {m} 分鐘{('，' + _clip(detail, 40)) if detail else ''}）"
            try:
                self.memory.add_message(self.channel_id, "assistant", note)
            except Exception:
                pass
            if m >= 180:
                fish = getattr(self.service, "fish", None)
                if fish is not None:
                    try:
                        fish.remember(f"{self.owner}有一天跟我一起讀了 {m} 分鐘的{task}，很認真", importance=0.5)
                    except Exception:
                        pass
        self._used.pop(session, None)
        return {"pomos": n, "min": m}

    # ---------- 手機鎖螢幕時從 Discord 叫他 ----------
    def _arm(self, st):
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if not self.discord or st.get("phase") not in ("focus", "break") or not st.get("end_at"):
            return
        try:
            self._timer = asyncio.get_running_loop().create_task(self._alert_later(dict(st)))
        except RuntimeError:
            self._timer = None

    async def _alert_later(self, st):
        import random
        wait = float(st["end_at"]) - time.time() + 45          # 給手機 45 秒自己處理
        if wait > 0:
            await asyncio.sleep(wait)
        cur = self.now_state()
        # 手機有回報新的一段，就不用叫了
        if not cur or cur.get("session") != st.get("session") or float(cur.get("end_at", 0)) != float(st["end_at"]) \
                or cur.get("phase") != st.get("phase") or cur.get("alerted"):
            return
        text = random.choice(FALLBACK["remind_break" if st["phase"] == "focus" else "remind_back"])
        deliver = getattr(getattr(self.service, "schedule", None), "deliver", None) or \
            getattr(getattr(self.service, "nudge", None), "deliver", None)
        if deliver is None:
            return
        try:
            await deliver(text)
            cur["alerted"] = 1
            self._set(KV_NOW, cur)
            print("[陪讀] 手機沒回來，從 Discord 叫他：%s" % text)
        except Exception as e:
            print("[陪讀] Discord 叫人失敗：%s" % str(e)[:100])

    # ---------- 系統提示 ----------
    def prompt_text(self):
        if not self.on:
            return ""
        out = []
        st = self.now_state()
        if st.get("phase") == "focus" and float(st.get("end_at", 0)) > time.time():
            out.append(f"【{self.owner}現在正在專心讀書／工作（番茄鐘，在讀：{st.get('task') or '沒說'}）】"
                       f"他現在跑來找妳講話，妳要回得很短，叫他回去專心，休息時間再陪他聊。")
        elif st.get("phase") == "break":
            out.append(f"【{self.owner}正在讀書的休息時間】可以陪他聊，但提醒他等一下要回去讀。")
        log = self._get(KV_LOG, [])
        if log and log[-1].get("day") == _today() and log[-1].get("pomos"):
            d = log[-1]
            out.append(f"【今天陪{self.owner}讀書】{d['pomos']} 個番茄鐘、共 {d['min']} 分鐘"
                       + (f"（{'、'.join(d.get('tasks', []))}）" if d.get("tasks") else "") + "。可以誇他或叫他休息。")
        return "\n".join(out)

    def snapshot(self):
        log = self._get(KV_LOG, [])
        today = log[-1] if log and log[-1].get("day") == _today() else {"pomos": 0, "min": 0, "tasks": []}
        week = [x for x in log if x.get("day", "") >= (datetime.now(TW) - timedelta(days=6)).strftime("%Y-%m-%d")]
        return {"on": self.on, "budget": self.budget, "today": today,
                "week": {"pomos": sum(x.get("pomos", 0) for x in week), "min": sum(x.get("min", 0) for x in week)},
                "now": self.now_state()}


def register(app, games, study):
    from aiohttp import web
    import hmac
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()

    def ok_web(request):
        a = request.headers.get("Authorization", "")
        t = a[7:].strip() if a.lower().startswith("bearer ") else (
            request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()
        return len(web_token) >= 16 and hmac.compare_digest(t.encode(), web_token.encode())

    async def get_info(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not study.on:
            return web.json_response({"on": False})
        return web.json_response(study.snapshot())

    async def post_event(request):
        """{session, kind: start/break/stand/back/end/phase, phase, end_at, task, focus, brk, minutes, detail}"""
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not study.on or not games.ready():
            return web.json_response({"error": "陪讀模式沒開或她還在醒來"}, status=503)
        try:
            j = await request.json()
        except Exception:
            j = {}
        sess = _clip(j.get("session"), 40)
        kind = str(j.get("kind", ""))
        if not sess:
            return web.json_response({"error": "少了 session"}, status=400)
        out = {}
        if kind in ("break", "stand") and j.get("minutes"):
            study.add_pomo(sess, max(1, min(180, int(j.get("minutes") or 0))), _clip(j.get("task"), 30))
        if kind != "end" and j.get("phase"):
            study.update(j)
        if kind in ("start", "break", "stand", "back", "end") and not j.get("quiet"):
            line, actions, left = await study.say(kind, sess, _clip(j.get("detail"), 200))
            out.update({"line": line, "actions": actions, "left": left})
        if kind == "end":
            out["summary"] = study.finish(sess, _clip(j.get("detail"), 60))
        try:
            nudge = getattr(games.service, "nudge", None)
            if nudge is not None:
                nudge.on_user()
        except Exception:
            pass
        return web.json_response(out)

    app.router.add_get("/api/study", get_info)
    app.router.add_post("/api/study", post_event)
    print("陪讀模式已啟用：/api/study")
