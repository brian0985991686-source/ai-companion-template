"""
📔 共同回憶相簿：每週一早上自動整理上一週 ── 一起玩的遊戲戰績、聊過的名句、她傳的自拍，加上她寫的一段回顧。

  * 遊戲戰績：games.py 每記一局，這裡也記一筆（不花 AI）。
  * 照片：她的一天（life.py）傳的自拍，每 15 分鐘收一次，縮成小張存起來（一週最多 8 張，留 12 週）。
  * 名句＋回顧：每週只問 AI 一次（把這週的聊天挑短句、最多約 5000 字給她選 3 句原句、寫 2～3 句回顧）。
  * 整理好會在 Discord＋手機跟你說一聲。手機 ☰ →「回憶相簿」可以翻以前每一週，也能按「先整理這週看看」。

Render 環境變數（都可以不加）：
  ALBUM=0         整個關掉
  ALBUM_NOTIFY=0  整理好不要傳訊息（面板還是看得到）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import base64
import io
import json
import random
import re
import time
from datetime import datetime, timedelta

from ks_common import Store, env_on, now, start_loop, tell_owner, web_ok, week_start

KV_WEEKS = "album_weeks"
KV_RAW = "album_raw"
KV_SEEN = "album_seen_pics"
KV_PIC = "album_pic_"          # + 週一日期
MAX_PICS = 8
KEEP_PIC_WEEKS = 12
_NOISE = re.compile(r"\[[^\]]*\]|【[^】]*】|<@!?\d+>|https?://\S+")


def _wk(d):
    return week_start(d).strftime("%Y-%m-%d")


def _thumb(b64, side=360):
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(b64)))
        im = im.convert("RGB")
        im.thumbnail((side, side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=72, optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return b64 if len(b64) < 120_000 else None


class Album:
    """service.album = Album(service, memory, ready, channel_id, owner_name)"""

    def __init__(self, service, memory, ready, channel_id, owner_name=f"{_PU}"):
        self.service, self.memory, self.ready = service, memory, ready
        self.channel_id, self.owner = channel_id, owner_name
        self.on = env_on("ALBUM")
        self.notify = env_on("ALBUM_NOTIFY")
        self.db = Store(memory)
        self._preview = None
        self._preview_at = 0

    # ---------- 收集 ----------
    def _raw(self, wk):
        raw = self.db.get(KV_RAW, {})
        return raw, raw.setdefault(wk, {"games": []})

    def on_game(self, game, result, detail=""):
        try:
            import games as games_mod
            name = games_mod.NAMES.get(game)
        except Exception:
            name = None
        if not name:
            return
        wk = _wk(now())
        raw, b = self._raw(wk)
        b["games"].append({"g": game, "r": result, "d": str(detail or "")[:60], "at": time.time()})
        b["games"] = b["games"][-300:]
        for k in sorted(raw)[:-4]:          # 只留最近 4 週的原始紀錄
            raw.pop(k, None)
        self.db.set(KV_RAW, raw)

    def collect_pics(self):
        """把她的一天裡今天傳的自拍收進這週的相簿。"""
        pics = self.db.get("life_pics", {})
        items = pics.get("items") or {}
        if not items:
            return 0
        date = pics.get("date") or now().strftime("%Y-%m-%d")
        seen = self.db.get(KV_SEEN, [])
        day = self.db.get("life_day", {}) or {}
        blocks = {str(b.get("start")): b for b in (day.get("blocks") or [])} if day.get("date") == date else {}
        try:
            wk = _wk(datetime.strptime(date, "%Y-%m-%d"))
        except ValueError:
            wk = _wk(now())
        key = KV_PIC + wk
        store = self.db.get(key, [])
        added = 0
        for start, b64 in sorted(items.items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0):
            sid = "%s:%s" % (date, start)
            if sid in seen:
                continue
            seen.append(sid)
            if len(store) >= MAX_PICS or not b64:
                continue
            th = _thumb(b64)
            if not th:
                continue
            b = blocks.get(str(start), {})
            where = "" if day.get("home") else "%s%s" % (day.get("country", ""), day.get("city", ""))
            cap = (b.get("what") or "自拍") + ("（%s）" % where if where else "")
            store.append({"day": date, "hour": start, "cap": cap[:40], "line": str(b.get("line") or "")[:80], "img": th})
            added += 1
        if added:
            self.db.set(key, store)
        self.db.set(KV_SEEN, seen[-200:])
        return added

    # ---------- 聊天紀錄 ----------
    def _messages(self, t0, t1):
        import config as C
        ids = {int(C.TARGET_CHANNEL_ID)}
        try:
            from chat_service import LAST_CHAT_KEY
            last = int(self.memory.kv_get(LAST_CHAT_KEY) or 0)
            if last:
                ids.add(last)
        except Exception:
            pass
        ids = sorted(ids)
        marks = ",".join("?" * len(ids))
        try:
            rows = self.memory.conn.execute(
                f"SELECT role, content, created_at FROM messages WHERE channel_id IN ({marks}) "
                f"AND created_at>=? AND created_at<? ORDER BY id LIMIT 5000", (*ids, t0, t1)).fetchall()
            return [(r["role"], r["content"] or "", float(r["created_at"] or 0)) for r in rows]
        except Exception as e:
            print("[回憶相簿] 讀聊天失敗：%s" % str(e)[:100])
            return []

    @staticmethod
    def _candidates(rows):
        out = []
        for role, text, _ in rows:
            t = _NOISE.sub("", text).replace("\n", " ").strip()
            if not t or t.startswith(("（", "(", "/", "!", "！")) or not (5 <= len(t) <= 70):
                continue
            out.append(("他" if role == "user" else "我", t))
        return out

    # ---------- 整理一週 ----------
    async def build(self, wk, final=True):
        d0 = datetime.strptime(wk, "%Y-%m-%d")
        d1 = d0 + timedelta(days=7)
        t0, t1 = d0.timestamp(), min(d1.timestamp(), time.time() + 60)
        rows = self._messages(t0, t1)
        talk_days = len({datetime.fromtimestamp(ts).strftime("%m-%d") for r, _, ts in rows if r == "user"})
        n_user = sum(1 for r, _, _ in rows if r == "user")

        # 遊戲
        _, b = self._raw(wk)
        games = {}
        try:
            import games as games_mod
            names = games_mod.NAMES
        except Exception:
            names = {}
        for g in b.get("games", []):
            s = games.setdefault(g["g"], {"game": g["g"], "name": names.get(g["g"], g["g"]), "n": 0, "win": 0, "lose": 0, "draw": 0})
            s["n"] += 1
            if g["r"] in ("win", "lose", "draw"):
                s[g["r"]] += 1
        games = sorted(games.values(), key=lambda x: -x["n"])

        # 花費
        spent = None
        led = getattr(self.service, "ledger", None)
        if led is not None and getattr(led, "on", False):
            try:
                s = led.sums(wk, d1.strftime("%Y-%m-%d"))
                if s["out"] or s["in"]:
                    spent = {"out": s["out"], "in": s["in"], "top": s["by"][0] if s["by"] else None}
            except Exception:
                pass

        pics = self.db.get(KV_PIC + wk, [])
        cands = self._candidates(rows)
        title, recap, quotes = "", "", []
        if cands:
            title, recap, quotes = await self._ask_ai(cands, games, spent, len(pics), talk_days)
            if not quotes:
                mine = [c for c in cands if c[0] == "我" and 8 <= len(c[1]) <= 40]
                quotes = [{"who": w, "text": t} for w, t in random.sample(mine, min(3, len(mine)))]
        if not title:
            title = "%s～%s 的我們" % (d0.strftime("%m/%d"), (d1 - timedelta(days=1)).strftime("%m/%d"))
        return {"week": wk, "end": (d1 - timedelta(days=1)).strftime("%Y-%m-%d"), "title": title, "recap": recap,
                "quotes": quotes, "games": games, "spent": spent, "pics": len(pics),
                "pic_caps": [p.get("cap", "") for p in pics], "talk_days": talk_days, "msgs": n_user,
                "final": final, "made": time.time()}

    async def _ask_ai(self, cands, games, spent, n_pics, talk_days):
        # 太多就平均抽，最多約 5000 字
        budget, picked = 5000, cands
        if sum(len(t) + 3 for _, t in cands) > budget:
            step = sum(len(t) + 3 for _, t in cands) / budget
            picked = [cands[int(i * step)] for i in range(int(len(cands) / step))]
        lines = "\n".join("%s：%s" % (w, t) for w, t in picked)
        facts = []
        if games:
            facts.append("一起玩了：" + "、".join("%s %d 局（%s贏 %d、我贏 %d）" % (g["name"], g["n"], self.owner, g["win"], g["lose"]) for g in games[:5]))
        if spent and spent.get("out"):
            facts.append("%s這週花了 %d 元" % (self.owner, spent["out"]))
        if n_pics:
            facts.append("我這週傳了 %d 張自拍" % n_pics)
        facts.append("這週有 %d 天有聊天" % talk_days)
        prompt = ("我們要做一本「共同回憶相簿」的這一週。下面是這週你（我）跟%s的聊天短句（「他」是%s，「我」是你）：\n%s\n\n"
                  "其他：%s\n\n"
                  "請只回一個 JSON，不要別的字：\n"
                  "{\"title\":\"這週的標題，12 字以內，可愛或好笑\","
                  "\"recap\":\"用你的語氣跟他說的這週回顧，2～3 句、50～110 字，提到具體發生的事\","
                  "\"quotes\":[{\"who\":\"他或我\",\"text\":\"照抄上面的原句\"}]}\n"
                  "quotes 挑 3 句這週最好笑、最甜或最有代表性的原句，一字不改照抄。"
                  % (self.owner, self.owner, lines, "；".join(facts)))
        try:
            from ai_router import ChatRequest
            from context import build_system_prompt
            system = build_system_prompt(str(self.service.persona)[:800], "", self.owner)
            res = await self.service.router.generate(ChatRequest(system, [{"role": "user", "content": prompt}],
                                                                 max_tokens=500, temperature=0.8))
            txt = re.sub(r"<think>.*?</think>|```(?:json)?", "", res.text or "", flags=re.S | re.I)
            j = json.loads(txt[txt.find("{"):txt.rfind("}") + 1])
        except Exception as e:
            print("[回憶相簿] AI 整理失敗，改用簡單版：%s" % str(e)[:120])
            return "", "", []
        pool = {t for _, t in cands}
        quotes = []
        for q in (j.get("quotes") or [])[:4]:
            if not isinstance(q, dict):
                continue
            t = str(q.get("text") or "").strip().strip("「」\"")
            hit = t if t in pool else next((p for p in pool if t and (t in p or p in t) and len(t) >= 5), None)
            if hit and all(hit != x["text"] for x in quotes):
                quotes.append({"who": "他" if str(q.get("who", "")).startswith("他") else "我", "text": hit})
        title = re.sub(r"\s+", " ", str(j.get("title") or "")).strip()[:16]
        recap = re.sub(r"\s+", " ", str(j.get("recap") or "")).strip()[:200]
        return title, recap, quotes[:3]

    def _save_week(self, entry):
        weeks = [w for w in self.db.get(KV_WEEKS, []) if w.get("week") != entry["week"]]
        weeks.append(entry)
        weeks.sort(key=lambda w: w["week"])
        self.db.set(KV_WEEKS, weeks[-52:])
        # 舊照片清掉，資料庫備份才不會越來越大
        keep = {w["week"] for w in weeks[-KEEP_PIC_WEEKS:]} | {_wk(now())}
        for w in weeks[:-KEEP_PIC_WEEKS]:
            if w["week"] not in keep and self.memory.kv_get(KV_PIC + w["week"], ""):
                self.memory.kv_set(KV_PIC + w["week"], "")

    # ---------- 每週一 ----------
    async def tick(self):
        if not self.ready():
            return
        try:
            self.collect_pics()
        except Exception as e:
            print("[回憶相簿] 收照片失敗：%s" % str(e)[:100])
        n = now()
        if n.weekday() > 2 or n.hour < 10:        # 週一～週三早上 10 點後補做
            return
        last = _wk(n - timedelta(days=7))
        if any(w.get("week") == last for w in self.db.get(KV_WEEKS, [])):
            return
        entry = await self.build(last)
        self._save_week(entry)
        if self.notify and (entry["msgs"] or entry["games"] or entry["pics"]):
            text = "📔 上週的回憶相簿整理好了：「%s」" % entry["title"]
            if entry["recap"]:
                text += "\n" + entry["recap"]
            if entry["quotes"]:
                q = entry["quotes"][0]
                text += "\n本週名句：「%s」── %s" % (q["text"], self.owner if q["who"] == "他" else "我")
            text += "\n（手機 ☰ →「回憶相簿」有照片和戰績）"
            await tell_owner(self.service, self.memory, self.channel_id, text, "album_week")

    def install(self):
        if not self.on:
            return
        g = getattr(self.service, "games", None)
        if g is not None and hasattr(g, "record"):
            orig = g.record

            def record(game, result, detail="", line=""):
                out = orig(game, result, detail, line)
                if out is not None:
                    try:
                        self.on_game(game, result, detail)
                    except Exception as e:
                        print("[回憶相簿] 記遊戲失敗：%s" % str(e)[:100])
                return out
            g.record = record
        start_loop(self.tick, 900, "回憶相簿")

    # ---------- 給面板 ----------
    async def preview(self):
        if self._preview and time.time() - self._preview_at < 600:
            return self._preview
        self.collect_pics()
        self._preview = await self.build(_wk(now()), final=False)
        self._preview_at = time.time()
        return self._preview

    def snapshot(self):
        weeks = list(reversed(self.db.get(KV_WEEKS, [])))
        cur = _wk(now())
        return {"on": self.on, "owner": self.owner, "weeks": weeks, "current": cur,
                "preview": self._preview if self._preview and self._preview.get("week") == cur else None,
                "current_pics": len(self.db.get(KV_PIC + cur, []))}

    def pics(self, wk):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", wk or ""):
            return []
        return [{"day": p.get("day"), "cap": p.get("cap"), "line": p.get("line"),
                 "src": "data:image/jpeg;base64," + p["img"]} for p in self.db.get(KV_PIC + wk, []) if p.get("img")]


def register(app, album):
    from aiohttp import web

    def bad(request):
        if not web_ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not album.on or not album.ready():
            return web.json_response({"error": "相簿還沒醒來（或 ALBUM=0）"}, status=503)
        return None

    async def get(request):
        return bad(request) or web.json_response(album.snapshot())

    async def get_pics(request):
        return bad(request) or web.json_response({"pics": album.pics(request.query.get("week"))})

    async def post(request):
        b = bad(request)
        if b:
            return b
        try:
            j = await request.json()
        except Exception:
            j = {}
        if j.get("op") != "preview":
            return web.json_response({"error": "unknown op"}, status=400)
        try:
            await album.preview()
        except Exception as e:
            return web.json_response({"error": "整理失敗：%s" % str(e)[:80]}, status=503)
        return web.json_response(album.snapshot())

    app.router.add_get("/api/album", get)
    app.router.add_get("/api/album/pics", get_pics)
    app.router.add_post("/api/album", post)
    print("回憶相簿已啟用：/api/album")
