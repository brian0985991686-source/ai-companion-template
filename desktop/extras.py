# -*- coding: utf-8 -*-
"""
外掛總管  extras.py ── 把「記憶星圖、心情、陪看、擲骰主動搭話」接進聊天視窗（stage_ui.py）

擲骰主動搭話派生自「主动搭话」dsh-speak-up（https://github.com/Yuuyuko-uu/dsh-speak-up，
原作者 Yuuyuko-uu，「Yuuyuko-uu 插件许可 1.2」，全文見 LICENSE-fish-memory.txt）。
改了哪些：改寫成 Python；擲中之後用桌面版的免費 LLM 讓她用自己的口氣開口（帶記憶和心情），
失敗就退回固定台詞；沿用原本的「9～22 點、最多連續 2 次」。

settings.txt：
    PROACTIVE=1              0＝關掉主動搭話
    PROACTIVE_MINUTES=45     至少多久沒理她，才開始擲骰子
    PROACTIVE_ROLL_MINUTES=15 之後每幾分鐘擲一次
    PROACTIVE_CHANCE=0.35    每次擲中的機率（擲骰本身不花 token）
    PROACTIVE_LLM=1          擲中時讓 LLM 想一句（0＝只用固定台詞）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import random
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs

import stage_chat as sc

try:
    import fish_memory as fmem
except Exception as _e:
    print("[記憶沒載入] %s" % _e)
    fmem = None
try:
    import feiyu_mood as fmood
except Exception as _e:
    print("[心情沒載入] %s" % _e)
    fmood = None
try:
    import endocrine as en
except Exception:
    en = None
try:
    import touch_bridge as tb
except Exception as _e:
    print("[摸她回話沒載入] %s" % _e)
    tb = None
try:
    import watch_along as wa
except Exception as _e:
    print("[陪看沒載入] %s" % _e)
    wa = None

HERE = Path(__file__).resolve().parent
TW = timezone(timedelta(hours=8))
EMO_VALUE = {"开心": 0.6, "得意": 0.4, "害羞": 0.5, "撒娇": 0.4, "委屈": -0.5, "生气": -0.5, "慌乱": -0.4,
             "嫌弃": -0.2, "困倦": -0.1}


def _on(cfg, k, d="1"):
    return str(cfg.get(k, d) or d).strip().lower() not in ("0", "false", "off", "no")


def _num(cfg, k, d, lo, hi):
    try:
        v = float(str(cfg.get(k, d)).strip())
    except Exception:
        v = d
    return max(lo, min(hi, v))


class Extras:
    def __init__(self, app, cfg):
        self.app = app
        self.cfg = cfg
        self.mem = None
        self.mood = None
        self.watch = None
        if fmem and _on(cfg, "MEMORY"):
            try:
                self.mem = fmem.FishMemory(cfg)
            except Exception as e:
                print("[記憶沒載入] %s" % e)
        if fmood and _on(cfg, "MOOD"):
            try:
                self.mood = fmood.Mood(cfg, app.brain)
            except Exception as e:
                print("[心情沒載入] %s" % e)
        if wa:
            self.watch = wa.Watch(cfg, on_talk=self._watch_talk)
        self.speak_on = _on(cfg, "PROACTIVE")
        self.speak_after = _num(cfg, "PROACTIVE_MINUTES", 45, 10, 600)
        self.speak_every = _num(cfg, "PROACTIVE_ROLL_MINUTES", 15, 3, 120)
        self.speak_chance = _num(cfg, "PROACTIVE_CHANCE", 0.35, 0, 1)
        self.speak_llm = _on(cfg, "PROACTIVE_LLM")
        self.last_roll = 0.0
        self.map_page = (HERE / "memory_map.html")
        if self.mem is not None:
            threading.Thread(target=self._sync_loop, daemon=True).start()
        self.touch = None
        if tb is not None:
            try:
                self.touch = tb.TouchBridge(self, cfg)
                self.touch.start()
            except Exception as e:
                print("[摸她回話沒載入] %s" % e)

    # ---------- 雲端共用記憶 ----------
    def remote_ok(self):
        """settings.txt 有填 REMOTE_URL／REMOTE_TOKEN：記憶、心情、身體都以 Render 那一份為準（三邊共用）。"""
        r = self.app.remote
        return r.enabled() and not r.problem()

    def cloud(self):
        return self.mem is not None and self.remote_ok()

    def _remote(self, body=None, timeout=25, path="/pet/memory"):
        r = self.app.remote
        return sc.http_json(r.url + path, body, r._h(), timeout=timeout)

    def _cloud_body_cmd(self, text):
        """雲端模式：/身體 /吃 /場景 /生病 /治好 /週期 改成操作 Render 上那一份身體。連不上回 None（改用本機的）。"""
        if en is None or self.app.endo is None or not self.remote_ok():
            return None
        try:
            kind, arg = self.app.endo.parse(text)
        except Exception:
            kind, arg = None, None
        if not kind:
            return None
        app = self.app
        try:
            if kind == "status":
                snap = self._remote(path="/pet/body")
                if snap.get("error"):
                    raise RuntimeError(snap["error"])
                snap["menu"] = snap.get("drugs") or []
                return app._reply("【情绪|傲娇】要看我的身體狀況？給你看就是了。", body=snap)
            if kind == "secret":                     # 🤫 偷偷餵：她不回話、不進紀錄
                return app.secret_give(arg, remote=self._remote)
            if kind == "drug":                       # 正常餵：雲端改身體，再讓她知道、自己回
                r = self._remote({"op": "drug", "name": arg or ""}, path="/pet/body")
                if r.get("error"):
                    raise RuntimeError(r["error"])
                if not r.get("ok"):
                    return app._reply("【情绪|嫌弃】" + (r.get("message") or "這個我不吃。"))
                return {"_feed": r.get("feed") or "（我拿了%s給妳，妳吃下去了）" % arg}
            body = {"op": kind, "name": arg or ""}
            if kind == "scene":
                body["name"] = next((k for k, w in en.SCENE_WORDS.items() if re.search(w, arg or "")), arg)
            if kind == "cycle":
                body["day"] = int(arg or 1)
            r = self._remote(body, path="/pet/body")
            if r.get("error"):
                raise RuntimeError(r["error"])
            snap = self._remote(path="/pet/body")
            line = {"drug": "【情绪|撒娇】咕嘟……吃了。", "scene": "【情绪|慌乱】嗯……", "sick": "【情绪|委屈】嗚……好像不太舒服。",
                    "cure": "【情绪|害羞】……謝謝。", "cycle": "【情绪|嫌弃】……這種事不用特地說出來啦。"}.get(kind, "嗯。")
            if kind == "drug" and r.get("say"):
                line = r["say"]
            if not r.get("ok"):
                line = "【情绪|嫌弃】" + (r.get("message") or "這個不行。")
            return app._reply(line, body=snap if not snap.get("error") else None, note=r.get("message") or None)
        except Exception as e:
            print("[身體] 雲端連不上，改用這台電腦的：%s" % sc.redact(str(e))[:100])
            return None

    def _sync_loop(self):
        """把離線時（或還沒上雲以前）記在這台電腦的記憶，補送到雲端那一份。"""
        time.sleep(20)
        while True:
            try:
                items = self.mem.unsynced() if self.cloud() else []
                if items:
                    send = [{k: m.get(k) for k in ("id", "text", "importance", "tags", "key", "emotion", "at",
                                                   "createdAt", "category", "source")} for m in items[:200]]
                    res = self._remote({"op": "import", "items": send}, timeout=60)
                    if res.get("ok"):
                        self.mem.mark_synced([m["id"] for m in items[:200]])
                        print("[記憶] 已把這台電腦的 %d 條記憶併進雲端（三邊共用）" % len(send))
            except Exception as e:
                print("[記憶] 還沒能同步到雲端，等一下再試：%s" % sc.redact(str(e))[:100])
            time.sleep(600)

    # ---------- 開機時印的說明 ----------
    def banner(self):
        out = []
        if self.mem:
            out.append("記憶星圖：%s（按 ⭐ 看星圖）" % ("雲端模式，跟 Discord、iPhone 共用同一份" if self.cloud()
                                                    else "只存在這台電腦，%d 條" % len(self.mem.active())))
        if self.remote_ok():
            out.append("心情、身體：雲端模式，跟 Discord、iPhone 共用同一份（按 💗 🧪 看）")
        elif self.mood:
            out.append("心情：%s（每 %d 輪判一次；按 💗 看）" % (fmood.mood_label(self.mood.s["mood"]), self.mood.every))
        if self.watch:
            out.append("陪看：%s" % ("可以用了（按 📺）" if self.watch.ocr_ready() else "要先雙擊「安裝陪看.bat」"))
        if self.touch is not None and self.touch.on:
            out.append("摸她：她會回一句話，%s" % ("並記進共用聊天紀錄" if self.remote_ok() else "只記在這個視窗"))
        if self.speak_on:
            out.append("主動搭話：%d 分鐘沒理她後，每 %d 分鐘擲一次骰子（機率 %d%%）"
                       % (self.speak_after, self.speak_every, self.speak_chance * 100))
        return out

    # ---------- 指令 ----------
    def command(self, text):
        app = self.app
        if self.mem:
            kind, arg = self.mem.parse(text)
            if kind == "map":
                return app._reply("【情绪|害羞】……我的記憶給你看，不准笑。", open_map=True)
            if kind == "add":
                if self.cloud():
                    try:
                        r = self._remote({"op": "add", "text": arg, "source": f"{_PU}叫我記的"})
                        r = r if r.get("ok") else {"ok": False, "message": r.get("error", "")}
                    except Exception as e:
                        r = {"ok": False, "message": "雲端連不上：%s" % sc.redact(str(e))[:60]}
                else:
                    r = self.mem.remember(arg, importance=0.5, source=f"{_PU}叫我記的", manual=True)
                if r.get("ok"):
                    return app._reply("【情绪|得意】嗯，記下了。" if not r.get("reinforced") else "【情绪|傲娇】這個我早就記得了。")
                return app._reply("【情绪|委屈】這個記不下來（%s）。" % r.get("message", ""))
            if kind == "forget":
                if self.cloud():
                    try:
                        ok = self._remote({"op": "forget", "id": arg}).get("ok")
                    except Exception:
                        ok = False
                    if ok:
                        return app._reply("【情绪|委屈】好啦，我不記了。", note="刪掉了（星圖打勾「顯示已淡出」可以復原）")
                    return app._reply("【情绪|好奇】我不記得有這件事欸。")
                m = self.mem.forget(arg)
                if m:
                    return app._reply("【情绪|委屈】好啦，我不記了。", note="刪掉：「%s」（星圖打勾「顯示已淡出」可以復原）" % m["text"][:40])
                return app._reply("【情绪|好奇】我不記得有這件事欸。")
        if fmood is not None and fmood.Mood.parse(text) and self.remote_ok():
            try:
                snap = self._remote(path="/pet/mood")
                if not snap.get("error"):
                    return app._reply("【情绪|傲娇】要看我的心情？……給你看就是了。", mood=snap)
            except Exception as e:
                print("[心情] 雲端連不上，改看這台電腦的：%s" % sc.redact(str(e))[:100])
        r = self._cloud_body_cmd(text)
        if r:
            return r
        if self.mood and self.mood.parse(text):
            snap = self.mood.snapshot()
            return app._reply("【情绪|傲娇】要看我的心情？……給你看就是了。", mood=snap)
        if self.watch:
            kind = self.watch.parse(text)
            if kind:
                return self.watch_cmd(kind)
        return None

    def watch_cmd(self, kind):
        app, w = self.app, self.watch
        if kind == "toggle":
            kind = "stop" if w.on else "start"
        if kind == "pick":
            w.pick()
            return app._reply("【情绪|好奇】畫面會變暗，拖一個框蓋住字幕那一行。", note="框好之後按 📺 開始陪看")
        if kind == "stop":
            w.stop()
            return app._reply("【情绪|撒娇】不看了嗎？好吧。", watch=w.status())
        err = w.start()
        if err:
            return app._reply("【情绪|委屈】" + err, watch=w.status())
        return app._reply("【情绪|开心】好，我陪你看！", watch=w.status(),
                          note="📺 陪看中：她會讀框裡的字幕（只在你電腦上辨識）。再按一次 📺 停止，「/陪看 框字幕」重新框位置。")

    # ---------- 每輪聊天 ----------
    def prompt(self, text):
        """回傳要加進系統提示的那幾段（記憶放最前面，免得被長度上限切掉）。"""
        parts = []
        if self.mem and not self.cloud():          # 雲端模式時由 Render 那份記憶負責想起來
            try:
                parts.append(self.mem.prompt_text(text))
                self.mem.note_speech(text)
            except Exception as e:
                print("[記憶] %s" % e)
        if self.mood and not self.remote_ok():     # 雲端模式時 Render 會自己加心情和身體
            try:
                parts.append(self.mood.prompt_text())
            except Exception as e:
                print("[心情] %s" % e)
        if self.watch and self.watch.on:
            parts.append(self.watch.prompt_text())
        return "\n".join(p for p in parts if p)

    def after_reply(self, user_text, reply):
        """拿掉回話裡的【记忆|…】並記下；背景判心情。回傳乾淨的回話。"""
        if self.mem:
            emo = None
            m = re.search(r"【\s*(?:情绪|情緒)\s*[|｜]\s*([^】]+)】", reply or "")
            if m:
                emo = EMO_VALUE.get(sc.to_simplified(m.group(1).strip()) if hasattr(sc, "to_simplified") else m.group(1).strip())
            try:
                reply, got = self.mem.absorb(reply, emotion=emo)
                for g in got:
                    print("[記憶] 她記下了：%s" % g[:50])
                    self.app.push_event("note", text="⭐ 她記下了一件事（星圖多了一顆星）")
            except Exception as e:
                print("[記憶] %s" % e)
        elif fmem:
            reply = fmem.MEM_TAG_RE.sub("", reply or "")
        if self.mood and not self.remote_ok():     # 雲端模式時由 Render 判心情（三邊共用）
            self.mood.after_turn(user_text, reply)
        return reply

    # ---------- 自己開口（擲骰主動搭話、陪看吐槽）----------
    def _say_by_llm(self, instruction, query, tag, fallback):
        app = self.app
        raw = None
        if self.speak_llm and app.brain.ready():
            hint = []
            if self.mem:
                picked = self.mem.recall(query, count_turn=False) if query else []
                if picked:
                    hint.append("【你想起來的事】\n" + "\n".join("- " + m["text"] for m in picked))
            if self.mood:
                hint.append(self.mood.prompt_text())
            if self.watch and self.watch.on:
                hint.append(self.watch.prompt_text())
            system = sc.load_persona() + "\n\n" + app.base_grammar + ("\n" + "\n".join(hint) if hint else "")
            hist = list(app.history[-8:]) + [{"role": "user", "content": instruction}]
            if hist[0]["role"] != "user":
                hist = hist[1:]
            try:
                _who, raw = app.brain.ask(system, hist)
                raw = fmem.MEM_TAG_RE.sub("", raw) if fmem else raw
                raw = re.sub(r"\[MEME:[^\]]*\]", "", raw).strip()
            except Exception as e:
                print("[%s] LLM 沒回應，改用固定台詞：%s" % (tag, sc.redact(str(e))[:120]))
                raw = None
        if not raw:
            if not fallback:
                return False
            raw = fallback
        lines = app.display_lines(raw)
        if not lines or lines == ["……"]:
            return False
        app.history.append({"role": "assistant", "content": raw})
        del app.history[:-14]
        app.to_stage(raw)
        app.push_event("say", text="".join(lines), lines=lines, spoken="".join(lines), tag=tag, staged=True)
        print("[%s] %s" % (tag, " ".join(lines)[:70]))
        return True

    def speak_up_loop(self):
        """取代原本的 miss_loop：沒理她一段時間後，每隔一段時間擲骰子，中了才開口。"""
        app = self.app
        while True:
            time.sleep(30)
            if not self.speak_on:
                continue
            now = datetime.now(TW)
            if not (app.water_start <= now.hour <= app.water_end) or app.miss_streak >= 2:
                continue
            idle = time.time() - app.last_active
            if idle < self.speak_after * 60 or time.time() - self.last_roll < self.speak_every * 60:
                continue
            if app.lock.locked() or (self.watch and self.watch.on):
                continue                                   # 正在聊或在陪看時不插嘴
            self.last_roll = time.time()
            if random.random() >= self.speak_chance:
                print("[主動搭話] 擲骰沒中（%.0f 分鐘沒說話）" % (idle / 60))
                continue
            app.miss_streak += 1
            try:
                if (app.meme_auto and app.media is not None and random.random() < 0.3):
                    app.miss()                             # 原本的「自己做梗圖」那條路
                    continue
                last_user = next((h["content"] for h in reversed(app.history) if h["role"] == "user"), "")
                instr = (f"（系統提示，不是{_PU}說的話：{_PU}已經 %d 分鐘沒說話了。你想主動找他說一句——可以接著之前聊的、"
                         "你想起來的事、你現在的心情，或單純想他。一兩句就好，像傳訊息，不要問「在嗎」。）" % (idle / 60))
                fb = "【情绪|%s】%s" % (random.choice(["委屈", "生气", "撒娇"]), random.choice(
                    ["人呢？", f"{_PU}，你是不是忘記我還在這裡。", "喂，不理我是吧。", "過來陪我一下，不准拒絕。"]))
                self._say_by_llm(instr, last_user, "想你了", fb)
            except Exception as e:
                print("[主動搭話失敗] %s" % e)

    def _watch_talk(self, lines):
        app = self.app
        if app.lock.locked() or time.time() - app.last_active < 40:
            return
        instr = (f"（系統提示，不是{_PU}說的話：你們正在一起看影片。挑最近字幕裡你有感覺的地方，"
                 "自己隨口說一句感想或吐槽，像坐在旁邊一起看，一兩句就好，不要複述字幕。）")
        self._say_by_llm(instr, " ".join(lines[-4:]), "📺 陪看", None)

    # ---------- HTTP ----------
    def handle_get(self, h, u):
        """h 是 stage_ui 的 Handler。處理了就回 True。"""
        app = self.app
        if u.path == "/memory":
            t = (parse_qs(u.query).get("t") or [""])[0]
            import hmac
            if not hmac.compare_digest(t.encode(), app.token.encode()):
                h._send(401, "unauthorized", "text/plain")
                return True
            if not self.map_page.exists():
                h._send(404, "memory_map.html 沒放進資料夾", "text/plain; charset=utf-8")
                return True
            h._send(200, self.map_page.read_text("utf-8").replace("蔚", _PN).replace("__TOKEN__", app.token), "text/html; charset=utf-8")
            return True
        if u.path in ("/api/memory", "/api/mood", "/api/watch"):
            if not h._token_ok():
                h._json({"error": "unauthorized"}, 401)
                return True
            if u.path == "/api/memory":
                if not self.mem:
                    h._json({"error": "記憶沒開（settings.txt 的 MEMORY=0？）"})
                elif self.cloud():
                    try:
                        d = self._remote()
                        d["where"] = "cloud"
                        h._json(d)
                    except Exception as e:
                        d = self.mem.star_map()
                        d["where"] = "local"
                        d["warn"] = "雲端連不上，先顯示這台電腦的記憶（%s）" % sc.redact(str(e))[:60]
                        h._json(d)
                else:
                    d = self.mem.star_map()
                    d["where"] = "local"
                    h._json(d)
            elif u.path == "/api/mood":
                h._json(self.mood.snapshot() if self.mood else {"error": "心情沒開"})
            else:
                h._json(self.watch.status() if self.watch else {"error": "陪看沒載入"})
            return True
        return False

    def handle_post(self, h, path, data):
        if path != "/api/memory":
            return False
        if not self.mem:
            h._json({"error": "記憶沒開"})
            return True
        op = str(data.get("op") or "")
        ident = str(data.get("id") or "")
        if self.cloud() and op in ("add", "forget", "restore", "importance"):
            try:
                body = {k: data.get(k) for k in ("op", "id", "text", "value") if data.get(k) is not None}
                if op == "add":
                    body["source"] = f"{_PU}在星圖上加的"
                h._json(self._remote(body))
            except Exception as e:
                h._json({"error": "雲端連不上：%s" % sc.redact(str(e))[:80]})
            return True
        if op == "add":
            r = self.mem.remember(str(data.get("text") or ""), importance=0.5, source=f"{_PU}在星圖上加的", manual=True)
            h._json(r if r.get("ok") else {"error": r.get("message", "沒記成")})
        elif op == "forget":
            h._json({"ok": bool(self.mem.forget(ident))})
        elif op == "restore":
            h._json({"ok": bool(self.mem.restore(ident))})
        elif op == "importance":
            h._json({"ok": bool(self.mem.set_importance(ident, data.get("value", 0.5)))})
        else:
            h._json({"error": "bad op"}, 400)
        return True
