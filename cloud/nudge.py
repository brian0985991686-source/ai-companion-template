"""
💬 已讀不回／不讀：角色主動找使用者聊天（不是回他的話），使用者很久都沒理她，她會發現、會碎念。

  * 看「她主動傳的」：主動找你聊天、她的一天自拍、分享新聞、早安，還有她回你時「問你問題」你卻不回。
    喝水、晚安、行事曆提醒不算（提醒自己會一直催）。
  * 「已讀」怎麼知道：手機網頁開著（畫面在前景）時，她主動傳的那句會跳出來給你看，
    跳出來就算「已讀」。Discord 沒辦法知道你有沒有看，所以只有網頁算得出「已讀」；
    Discord 沒有已讀，但你在頻道「打字」或對她的訊息按表情，就當作你看到了（已讀）；
    打了字又沒傳出來，她也會知道（「打到一半就不打了？」）。
    都沒有 → 她只知道「你沒回」，會說「是沒看到還是裝沒看到」。
  * 你回了（Discord 或網頁說話都算）就結束。很久才回，她回你時會順口唸一下。
  * 一定會有反應：已讀不回、不讀都會唸；同一則最多唸 3 次（越來越委屈），一天最多 6 次，半夜不唸
    （半夜累積的，早上醒來會補唸一次）；就算放著不管很久，你下次開口她也一定會提。

Render 環境變數（都可以不加）：
  NUDGE=0               關掉這個功能
  NUDGE_SEEN_MIN=20     已讀之後幾分鐘沒回會唸
  NUDGE_UNSEEN_MIN=60   沒讀（或不知道有沒有讀）幾分鐘沒回會唸
  NUDGE_MAX=3           同一則最多唸幾次（1～4）
  NUDGE_DAY_MAX=6       一天最多唸幾次
  NUDGE_QUIET=23-9      這段時間不唸（台灣時間，幾點到幾點）
  NUDGE_EXPIRE_H=16     超過幾小時就不再傳訊息唸（但你下次開口她還是會提）
  NUDGE_MENTION=1       Discord 唸的時候要不要 @你（0＝不要）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import hmac
import json
import os
import random
import time
from datetime import datetime, timedelta, timezone

TW = timezone(timedelta(hours=8))
KV = "nudge_state"
KV_FEED = "nudge_feed"
KINDS = {"proactive_chat": "主動找他聊天", "life_selfie": "傳自拍分享她在哪", "news_share": "分享新聞",
         "greeting": "跟他說早安", "asked": "回他話的時候問了他一個問題"}


def _int(name, default):
    try:
        return int(float(os.getenv(name, str(default)) or default))
    except ValueError:
        return default


def _quiet():
    raw = (os.getenv("NUDGE_QUIET", "23-9") or "23-9").replace(" ", "")
    try:
        a, b = [int(x) for x in raw.split("-", 1)]
        return a % 24, b % 24
    except ValueError:
        return 23, 9


def _ago(sec):
    m = int(sec // 60)
    if m < 60:
        return "%d 分鐘" % max(1, m)
    h, m = divmod(m, 60)
    return "%d 小時%s" % (h, (" %d 分" % m) if m >= 10 else "")


class Nudge:
    """service.nudge = Nudge(service, memory, ready, owner_name)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}"):
        self.service, self.memory, self.ready, self.owner = service, memory, ready, owner_name
        self.on = os.getenv("NUDGE", "1").strip() != "0"
        self.seen_min = max(5, _int("NUDGE_SEEN_MIN", 20))
        self.unseen_min = max(10, _int("NUDGE_UNSEEN_MIN", 60))
        self.max_per = max(1, min(4, _int("NUDGE_MAX", 3)))
        self.day_max = max(1, _int("NUDGE_DAY_MAX", 6))
        self.expire = max(1, _int("NUDGE_EXPIRE_H", 16)) * 3600
        self.deliver = None            # bot.py 接上：async (text) -> None（傳到 Discord）
        self.pick_sticker = None       # bot.py 接上：(tags) -> 貼圖 dict 或 None
        self.send_sticker = None       # bot.py 接上：async (sticker) -> bool
        self._note = None              # (到期時間, 給她的提示)：使用者很久才回時，下一次回話用

    # ---------- 存取 ----------
    def _get(self, key, default):
        try:
            v = json.loads(self.memory.kv_get(key, "") or "null")
            return default if v is None else v
        except Exception:
            return default

    def _set(self, key, val):
        self.memory.kv_set(key, json.dumps(val, ensure_ascii=False, separators=(",", ":")))

    def _feed_add(self, text, kind, sticker=None):
        feed = self._get(KV_FEED, [])
        n = (feed[-1]["n"] + 1) if feed else 1
        feed.append({"n": n, "at": time.time(), "text": text[:400], "kind": kind,
                     "sticker": sticker})
        self._set(KV_FEED, feed[-12:])

    # ---------- 事件 ----------
    def mark_sent(self, kind, text):
        """她主動傳了一則（bot.py 在主動聊天、自拍、分享新聞送出後呼叫）。"""
        if not self.on or not text:
            return
        try:
            old = self._get(KV, {})
            streak = 0
            if old.get("open") and not old.get("replied"):
                streak = int(old.get("streak", 0)) + 1          # 上一則也還沒回
            self._set(KV, {"open": True, "kind": kind, "text": str(text)[:300], "at": time.time(),
                           "seen": None, "replied": None, "nags": [], "streak": streak})
            self._feed_add(str(text), kind)
        except Exception as e:
            print("[已讀不回] 記錄失敗：%s" % str(e)[:100])

    def on_user(self):
        """使用者說話了（Discord、網頁打字都算）：算回覆。很久才回，留一句提示給她下一次回話用。"""
        if not self.on or not self.ready():
            return
        try:
            st = self._get(KV, {})
            if st.get("replied") or not (st.get("open") or st.get("expired")):
                return
            now = time.time()
            wait = now - float(st.get("at", now))
            st["replied"], st["open"], st["expired"] = now, False, False
            self._set(KV, st)
            nags = len(st.get("nags") or [])
            if wait >= self.seen_min * 60 or nags:
                how = ("妳還唸過他 %d 次" % nags) if nags else "妳還沒唸他"
                seen = ("他早就已讀了（%s）" % ("還打字打到一半不傳" if st.get("typed") else "有看到")
                        if st.get("seen") else "妳不知道他是沒看到還是裝沒看到")
                self._note = (now + 900, (
                    "【已讀不回】妳 %s前主動傳給%s：「%s」，他到現在才回（%s，%s）。"
                    "這次回話可以順口唸一句、小小鬧彆扭或問他剛剛去哪了，但只講一句就好，"
                    "重點還是回他現在說的話，不要一直追究。"
                    % (_ago(wait), self.owner, st.get("text", "")[:60], seen, how)))
        except Exception as e:
            print("[已讀不回] on_user 失敗：%s" % str(e)[:100])

    def on_seen(self, how="web"):
        """已讀：網頁畫面在前景跳出她的話（web）、Discord 你在打字（typing）、對訊息按表情（react）。"""
        try:
            st = self._get(KV, {})
            if not st.get("open"):
                return
            changed = False
            if not st.get("seen"):
                st["seen"] = time.time()
                changed = True
            if how == "typing" and not st.get("typed"):
                st["typed"] = time.time()             # 打了字卻沒傳出來 → 她會知道
                changed = True
            if changed:
                self._set(KV, st)
        except Exception:
            pass

    def feed_since(self, n):
        return [x for x in self._get(KV_FEED, []) if int(x.get("n", 0)) > n
                and time.time() - float(x.get("at", 0)) < 6 * 3600]

    # ---------- 系統提示 ----------
    def install(self):
        if not self.on:
            return
        svc = self.service
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            note = self._note
            if note and note[0] > time.time():
                self._note = None                          # 只用一次
                return base + "\n\n" + note[1]
            return base
        svc._system = _system

    # ---------- 每 5 分鐘看一次 ----------
    def _quiet_now(self, now_dt):
        a, b = _quiet()
        h = now_dt.hour
        return (a <= h or h < b) if a > b else (a <= h < b)

    async def tick(self):
        if not self.on or not self.ready():
            return
        st = self._get(KV, {})
        if not st.get("open") or st.get("replied"):
            return
        now = time.time()
        wait = now - float(st.get("at", now))
        if wait > self.expire:
            st["open"], st["expired"] = False, True    # 不再傳訊息唸，但他下次開口她會提
            self._set(KV, st)
            return
        nags = st.get("nags") or []
        if len(nags) >= self.max_per:
            return
        now_dt = datetime.now(TW)
        if self._quiet_now(now_dt):
            return
        seen = st.get("seen")
        base = self.seen_min * 60 if seen else self.unseen_min * 60
        start = float(seen) if seen else float(st.get("at", now))
        need = base * (1 if not nags else 2.5)              # 第二次要再等久一點
        since = now - (float(nags[-1]) if nags else start)
        if since < need:
            return
        day = now_dt.strftime("%Y-%m-%d")
        cnt = self._get("nudge_day", {})
        if cnt.get("d") != day:
            cnt = {"d": day, "n": 0}
        if cnt["n"] >= self.day_max:
            return
        text = await self._line(st, wait, len(nags) + 1)
        if not text:
            return
        nags.append(now)
        st["nags"] = nags
        self._set(KV, st)
        cnt["n"] += 1
        self._set("nudge_day", cnt)
        sticker = None
        if self.pick_sticker is not None and random.random() < 0.5:
            try:
                sticker = self.pick_sticker(["被冷落", "已讀不回", "委屈", "生氣"] if seen else ["被冷落", "在嗎", "探頭"])
            except Exception:
                sticker = None
        self._feed_add(text, "nudge", {"url": sticker["url"], "caption": sticker["caption"]}
                       if sticker and sticker.get("url") else None)
        try:
            self.memory.add_message(self.service_channel(), "assistant",
                                    "%s\n[你在唸%s已讀不回]" % (text, self.owner) if seen else
                                    "%s\n[你在唸%s都不回妳]" % (text, self.owner))
        except Exception as e:
            print("[已讀不回] 寫聊天紀錄失敗：%s" % str(e)[:100])
        if self.deliver is not None:
            try:
                await self.deliver(text)
                if sticker and self.send_sticker is not None:
                    await self.send_sticker(sticker)
            except Exception as e:
                print("[已讀不回] Discord 傳送失敗：%s" % str(e)[:100])
        print("[已讀不回] 唸了第 %d 次（%s）：%s" % (len(nags), "已讀" if seen else "未讀", text[:40]))

    def service_channel(self):
        import config as C
        return C.TARGET_CHANNEL_ID

    async def _line(self, st, wait, nth):
        seen = bool(st.get("seen"))
        what = KINDS.get(st.get("kind"), "主動傳訊息")
        if seen:
            situ = ("妳 %s前%s，傳了：「%s」。%s明明已經看到了（已讀），過了 %s還是不回妳。"
                    % (_ago(wait), what, st.get("text", "")[:80], self.owner, _ago(time.time() - float(st["seen"]))))
            if st.get("typed"):
                situ += "而且妳看到他在打字，打到一半就沒傳了。"
        else:
            situ = ("妳 %s前%s，傳了：「%s」。%s到現在都沒回，妳也不知道他是沒看到還是裝沒看到（不讀）。"
                    % (_ago(wait), what, st.get("text", "")[:80], self.owner))
        if int(st.get("streak", 0)) >= 1:
            situ += "而且這已經是妳連續第 %d 次主動找他都沒回了。" % (int(st["streak"]) + 1)
        tone = ("第一次唸：傲嬌地抱怨、吐槽一句就好，可以帶點好奇他在忙什麼。" if nth == 1 else
                "第二次唸：已經唸過一次他還是沒理妳，這次比較委屈、小小鬧彆扭。" if nth == 2 else
                "最後一次唸：他一直不理妳，妳有點受傷、賭氣地說妳不吵他了，等他自己來找妳。")
        prompt = (situ + "妳現在要再傳一句話給他。" + tone +
                  "像真人傳訊息，15～30 字，不要動作描寫，不要括號，不要重複妳原本那句，不要說教，"
                  "也不要真的很兇或情緒勒索，也不要重問他在【剛剛的聊天】裡已經回答過的事。")
        try:
            return await self.service.quick(prompt, max_tokens=120)
        except Exception as e:
            print("[已讀不回] 生成失敗：%s" % str(e)[:100])
            return None


# ---------- HTTP：手機網頁開著時，她主動傳的會跳出來（跳出來就算已讀） ----------
def register(app, nudge):
    from aiohttp import web
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()

    def _tok(request):
        a = request.headers.get("Authorization", "")
        if a.lower().startswith("bearer "):
            return a[7:].strip()
        return (request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()

    def ok_web(request):
        return len(web_token) >= 16 and hmac.compare_digest(_tok(request).encode(), web_token.encode())

    async def get_feed(request):
        """GET /api/nudge?after=N：拿 N 號之後她主動傳的話（N=-1：第一次用，只回最新號碼）。"""
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not nudge.on or not nudge.ready():
            return web.json_response({"items": [], "last": -1})
        try:
            after = int(request.query.get("after", "-1") or -1)
        except ValueError:
            after = -1
        feed = nudge._get(KV_FEED, [])
        last = feed[-1]["n"] if feed else 0
        if after > last:                 # 資料庫重來過，號碼變小了
            after = 0
        items = nudge.feed_since(after) if after >= 0 else []
        return web.json_response({"items": items[-3:], "last": last})

    async def post_seen(request):
        """手機把她的話真的跳出來給你看了（畫面在前景）→ 已讀。"""
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        nudge.on_seen()
        return web.json_response({"ok": True})

    app.router.add_get("/api/nudge", get_feed)
    app.router.add_post("/api/nudge/seen", post_seen)
    print("已讀不回入口已啟用：/api/nudge")
