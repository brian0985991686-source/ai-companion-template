"""
🔔 手機推播：鎖定畫面跳通知、鬧鐘真的會「響」。

Discord 私訊只是一般通知（靜音模式、專注模式下不會響）。這裡另外推一份到 iPhone 的推播 App：

  * Bark（推薦，App Store 免費）：鬧鐘用「重要提醒 critical」── 靜音、勿擾模式也會大聲響，
    而且每次會連續響 30 秒（call=1）；她每 2 分鐘再叫一次，直到你按 ✅／點通知／跟她講話。
  * ntfy（免費）／Pushover（一次買斷）也可以，但 iPhone 上沒辦法穿過靜音模式。

Render 環境變數（設一個就好）：
  BARK_KEY=xxxxxxxx         Bark App 首頁那串網址 https://api.day.app/ 後面那段（也可以整串網址貼上）
  NTFY_TOPIC=wei-xxxx       ntfy 的主題名稱（取長一點，別人猜不到）；NTFY_SERVER 預設 https://ntfy.sh
  PUSHOVER_TOKEN / PUSHOVER_USER

細調（不加就用預設）：
  PUSH_CHAT=1       她主動傳的話（早安晚安、找你聊天、自拍、碎念）也推到鎖定畫面；0＝只推提醒和鬧鐘
  PUSH_HEALTH=0     喝水／運動這種健康小提醒要不要推（預設不推，Discord 有就好）
  BARK_SOUND=alarm  鬧鐘聲音（Bark 內建聲音的名字）
  BARK_VOLUME=8     重要提醒的音量 0～10
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import hashlib
import hmac
import os
import time

import aiohttp

_TIMEOUT = aiohttp.ClientTimeout(total=10)


def _env(k, d=""):
    v = os.getenv(k, "").strip()
    return v if v else d


def _on(k, d="1"):
    return _env(k, d).lower() not in ("0", "false", "off", "no")


def _bark_parts():
    """BARK_KEY 可以填 key，也可以把 Bark 首頁那整串網址貼上（後面的「推送內容／body」會自動去掉）。
    回傳 (伺服器, key)。以前整串貼上時，網址後面那段會蓋掉內容 → 通知只顯示「body」，這裡修好了。"""
    k = _env("BARK_KEY")
    if not k:
        return "", ""
    if k.startswith("http"):
        from urllib.parse import urlsplit
        u = urlsplit(k)
        segs = [x for x in u.path.split("/") if x]
        if not segs or segs[0] == "push":
            return "", ""
        return "%s://%s" % (u.scheme, u.netloc), segs[0]
    return "https://api.day.app", k.strip("/").split("/")[0]


def _bark_base():
    server, key = _bark_parts()
    return "%s/%s" % (server, key) if key else ""


class Push:
    """service.push = Push(name)；await push.send(title, body, kind)
    kind：alarm（鬧鐘，最大聲）／remind（提醒，專注模式也跳）／chat（她傳的話）／health（喝水運動）"""

    def __init__(self, name=f"{_PN}"):
        self.name = name
        self.wake_url = None           # bot.py 接上：callable(item_ids) -> 點通知就關鬧鐘的網址
        self.open_url = None           # 點一般通知打開的網址（網頁版）
        self.last = None               # (時間, 管道, 結果)
        self._session = None

    # ---------- 狀態 ----------
    def channels(self):
        out = []
        if _bark_base():
            out.append("Bark")
        if _env("NTFY_TOPIC"):
            out.append("ntfy")
        if _env("PUSHOVER_TOKEN") and _env("PUSHOVER_USER"):
            out.append("Pushover")
        return out

    @property
    def on(self):
        return bool(self.channels())

    def wants(self, kind):
        if not self.on:
            return False
        if kind == "chat":
            return _on("PUSH_CHAT", "1")
        if kind == "health":
            return _on("PUSH_HEALTH", "0")
        return True

    def status_text(self):
        ch = self.channels()
        lines = ["🔔 手機推播：%s" % ("、".join(ch) if ch else "還沒設定（Render 加 BARK_KEY 就好）")]
        if ch:
            lines.append("・她傳的話：%s；喝水運動：%s" % ("會推" if _on("PUSH_CHAT", "1") else "不推",
                                                  "會推" if _on("PUSH_HEALTH", "0") else "不推"))
        if self.last:
            t, who, res = self.last
            lines.append("・上一次：%s %s %s" % (time.strftime("%m/%d %H:%M", time.localtime(t)), who, res))
        return "\n".join(lines)

    # ---------- 傳送 ----------
    async def _http(self):
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=_TIMEOUT)
        return self._session

    async def send(self, title, body, kind="chat", url=None):
        """各管道同時推；回傳成功的管道清單。失敗不會丟例外（推播不該拖垮提醒本身）。"""
        if not self.wants(kind):
            return []
        url = url or (self.open_url() if callable(self.open_url) else self.open_url)
        body = (body or "").strip()[:900] or title
        jobs, names = [], []
        if _bark_base():
            jobs.append(self._bark(title, body, kind, url)); names.append("Bark")
        if _env("NTFY_TOPIC"):
            jobs.append(self._ntfy(title, body, kind, url)); names.append("ntfy")
        if _env("PUSHOVER_TOKEN") and _env("PUSHOVER_USER"):
            jobs.append(self._pushover(title, body, kind, url)); names.append("Pushover")
        res = await asyncio.gather(*jobs, return_exceptions=True)
        ok = [n for n, r in zip(names, res) if r is True]
        bad = ["%s：%s" % (n, str(r)[:80]) for n, r in zip(names, res) if r is not True]
        if bad:
            print("[推播] 失敗：%s" % "；".join(bad))
        self.last = (time.time(), "、".join(names), "成功" if not bad else "失敗：" + "；".join(bad))
        return ok

    async def _bark(self, title, body, kind, url):
        data = {"title": title, "body": body, "group": self.name, "isArchive": "1"}
        if kind == "alarm":
            data.update(level="critical", volume=int(_env("BARK_VOLUME", "8")), call="1",
                        sound=_env("BARK_SOUND", "alarm"))
        elif kind == "remind":
            data.update(level="timeSensitive", sound=_env("BARK_REMIND_SOUND", "bell"))
        elif kind == "health":
            data.update(level="passive")
        else:
            data.update(level="active")
        if _env("BARK_ICON"):
            data["icon"] = _env("BARK_ICON")
        if url:
            data["url"] = url
        server, data["device_key"] = _bark_parts()
        s = await self._http()
        async with s.post(server + "/push", json=data) as r:     # V2：key 放在內容裡，網址後面不會蓋掉內容
            if r.status != 200:
                return "HTTP %s %s" % (r.status, (await r.text())[:80])
        return True

    async def _ntfy(self, title, body, kind, url):
        server = _env("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
        data = {"topic": _env("NTFY_TOPIC"), "title": title, "message": body,
                "priority": {"alarm": 5, "remind": 4, "health": 2}.get(kind, 3),
                "tags": [{"alarm": "alarm_clock", "remind": "calendar"}.get(kind, "whale")]}
        if url:
            data["click"] = url
        headers = {"Authorization": "Bearer " + _env("NTFY_TOKEN")} if _env("NTFY_TOKEN") else {}
        s = await self._http()
        async with s.post(server, json=data, headers=headers) as r:
            if r.status != 200:
                return "HTTP %s" % r.status
        return True

    async def _pushover(self, title, body, kind, url):
        data = {"token": _env("PUSHOVER_TOKEN"), "user": _env("PUSHOVER_USER"), "title": title, "message": body}
        if kind == "alarm":
            data.update(priority="2", retry="60", expire="900", sound=_env("PUSHOVER_SOUND", "persistent"))
        elif kind == "remind":
            data["priority"] = "1"
        elif kind == "health":
            data["priority"] = "-1"
        if url:
            data["url"] = url
        s = await self._http()
        async with s.post("https://api.pushover.net/1/messages.json", data=data) as r:
            if r.status != 200:
                return "HTTP %s" % r.status
        return True


# ---------------- 點通知就關鬧鐘 ----------------
def wake_token(secret):
    return hmac.new(str(secret).encode(), b"wake-alarm", hashlib.sha256).hexdigest()[:20]


WAKE_HTML = """<!doctype html><html lang="zh-Hant"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title><body style="background:#14213d;color:#fff;font:20px -apple-system,sans-serif;text-align:center;padding-top:30vh">
<div style="font-size:60px">%s</div><p>%s</p><p><a style="color:#ffd6ea" href="%s">打開她的網頁</a></p></body></html>"""


def register(app, push, reminders, secret_fn, base_fn):
    """GET /api/push/wake?k=…：點鬧鐘通知 → 關掉正在響的鬧鐘（跟你跟她講話一樣）。"""
    from aiohttp import web

    async def wake(request):
        if not hmac.compare_digest(str(request.query.get("k", "")).encode(), wake_token(secret_fn()).encode()):
            return web.Response(status=401, text="鑰匙不對")
        hit = None
        try:
            hit = reminders.on_user_active()
        except Exception as e:
            print("[推播] 關鬧鐘失敗：%s" % str(e)[:100])
        msg = ("好，%s的鬧鐘關掉了。醒了就快起來！" % hit) if hit else "現在沒有在響的鬧鐘喔。"
        cb = getattr(push, "on_wake", None)
        if hit and cb:
            try:
                await cb(hit)
            except Exception:
                pass
        return web.Response(text=WAKE_HTML % ("鬧鐘", "⏰" if hit else "🐋", msg, base_fn() + "/"),
                            content_type="text/html", headers={"Cache-Control": "no-store"})

    app.router.add_get("/api/push/wake", wake)
