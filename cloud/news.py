# -*- coding: utf-8 -*-
"""
角色的每日新聞分享（雲端）  news.py ── 每天 3～4 則「她自己讀過、真的有興趣」的新聞，分幾個時段傳給使用者

流程（每一則）：
  1. 從免費 RSS 撈候選（news_topics.json 裡的來源；不用金鑰、不花錢），去掉傳過的。
  2. 她先看標題挑 5 則有興趣的。
  3. 一則一則把「文章全文」抓下來轉成純文字（抓不到、太短、是影片的直接跳過），湊滿 3 篇。
  4. 把 3 篇全文給她讀，她挑最喜歡的一篇，寫下「讀到的重點」和「想跟使用者說的感想」；
     都不喜歡就不傳（寧可少傳，也不亂傳沒讀過的）。
  5. 傳到 Discord（感想＋標題＋連結）、手機 📰 面板看得到；重點寫進聊天紀錄和記憶星圖，之後聊得起來。

  * 一天 3～4 則，時段分散在 9～23 點（news_topics.json 可改），台灣 LIFE_QUIET（預設 0～8 點）不傳，
    兩則至少隔 NEWS_GAP 分鐘；Render 重開漏掉的不會一次補傳。
  * 傳過的連結和標題記著（最近 600 則），不會重複。
  * 資料存在 SQLite kv（news_day／news_seen／news_log），跟原本的備份一起走。

環境變數（都可以不設）：
  NEWS=0              整個關掉
  NEWS_PER_DAY=3-4    一天幾則（也可以寫 3）
  NEWS_GAP=60         兩則之間至少隔幾分鐘
  NEWS_CHANNEL_ID=    想傳到別的頻道就填頻道 ID（不填＝跟她聊天的頻道）
  NEWS_THREAD=0       1＝每天開一個「角色的今日新聞」討論串，新聞都傳在裡面
  NEWS_MENTION=0      傳新聞要不要 @你（1＝要）
  NEWS_FULLTEXT=0     0（預設、建議）＝只讀新聞網站自己放在 RSS 裡的摘要／全文；
                      1＝另外去抓新聞網頁全文、解 Google 新聞轉址（灰色地帶，見說明書）
  （安靜時段沿用 LIFE_QUIET=0-8）

入口：
  Discord   !新聞（叫她現在讀一則分享給你，只有你能用，10 分鐘一次）、!今日新聞（今天傳過哪些）
  手機      GET /api/news、POST /api/news {"op":"more"}（WEB_ACCESS_TOKEN／記住這台裝置）
  桌面      GET /pet/news（Bearer PET_API_TOKEN）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import hashlib
import hmac
import html
import json
import os
import random
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import quote, urlparse

KV_DAY = "news_day"
KV_SEEN = "news_seen"
KV_LOG = "news_log"

TW = timezone(timedelta(hours=8))
HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(HERE, "news_topics.json")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")
MIN_TEXT = 250            # 全文少於這麼多字＝沒讀到，跳過
READ_CHARS = 2600          # 每篇給她讀的字數上限
VIDEO_HOSTS = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com", "twitch.tv",
               "bilibili.com", "vimeo.com", "x.com", "twitter.com")

# news_topics.json 不見或寫壞時用這份（跟 news_topics.json 預設內容一樣）
DEFAULT_CONFIG = {
    "likes": "鯨魚和海洋動物、可愛的動物、白米飯和台灣美食、動漫和遊戲、寶可夢、AI 和電腦科技、程式和繪圖軟體、太空和奇怪的科學發現、世界各地的旅行景點",
    "avoid": "政治口水、社會案件、車禍、死亡災難、八卦醜聞、股市、業配廣告",
    "per_day": [3, 4],
    "window": [9, 23],
    "fetch_per_feed": 15,
    "feeds": [
        {"name": "巴哈姆特 GNN（遊戲動漫）", "url": "https://gnn.gamer.com.tw/rss_utf8.xml"},
        {"name": "科技新報", "url": "https://technews.tw/feed/"},
        {"name": "Yahoo 科技", "url": "https://tw.news.yahoo.com/rss/technology"},
        {"name": "泛科學", "url": "https://pansci.asia/feed"},
        {"name": "研之有物（中研院）", "url": "http://research.sinica.edu.tw/feed/"},
        {"name": "上下游（農業美食）", "url": "https://www.newsmarket.com.tw/feed/"},
        {"name": "自由時報 生活", "url": "https://news.ltn.com.tw/rss/life.xml"},
        {"name": "中央社 娛樂", "url": "https://feeds.feedburner.com/rsscna/stars"},
        {"name": "海洋動物", "query": "鯨魚 OR 海豚 OR 海洋生物 OR 海龜"},
        {"name": "可愛動物", "query": "動物園 OR 貓咪 OR 狗狗 OR 萌寵"},
    ],
}

ITEM_TAGS = ("item", "{http://www.w3.org/2005/Atom}entry")


def _env(k, d):
    v = os.getenv(k)
    return d if v is None or not str(v).strip() else str(v).strip()


def _on(v):
    return str(v).strip().lower() not in ("0", "false", "off", "no")


def _in_quiet(h):
    try:
        import life
        return life._in_quiet(h)
    except Exception:
        return 0 <= h < 8


def _key(link, title):
    t = re.sub(r"\W+", "", (title or "").lower())[:40]
    return hashlib.sha1(((link or "") + "|" + t).encode("utf-8")).hexdigest()[:16], \
        hashlib.sha1(t.encode("utf-8")).hexdigest()[:16]


def _strip_html(s):
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _json_from(text):
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", (text or "").strip(), flags=re.S)
    m = re.search(r"\{.*\}", t, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def _is_video(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in VIDEO_HOSTS)


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            user = json.load(f)
        if isinstance(user, dict):
            cfg.update({k: v for k, v in user.items() if not k.startswith("_")})
    except FileNotFoundError:
        pass
    except Exception as e:
        print("[新聞] news_topics.json 讀不懂，用預設：%s" % str(e)[:100])
    return cfg


def feed_url(feed):
    """{"query": "..."} → Google 新聞台灣繁中搜尋 RSS；{"url": "..."} → 任何 RSS／Atom 原樣。"""
    if feed.get("url"):
        return feed["url"]
    q = quote(str(feed.get("query") or "") + " when:3d")
    return "https://news.google.com/rss/search?q=%s&hl=zh-TW&gl=TW&ceid=TW:zh-Hant" % q


def parse_feed(xml_text, feed_name, limit=15):
    """RSS 2.0 和 Atom 都吃。回傳 [{title, link, source, summary, full, ts, feed}]；full＝RSS 裡附的全文（有的話）。"""
    try:
        root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    except Exception:
        return []
    out = []
    for it in root.iter():
        if it.tag not in ITEM_TAGS:
            continue
        g = {}
        for c in it:
            tag = c.tag.split("}")[-1]
            if tag == "link":
                href = c.attrib.get("href")
                if href and c.attrib.get("rel", "alternate") == "alternate":
                    g["link"] = href
                elif (c.text or "").strip():
                    g["link"] = c.text.strip()
            elif tag in ("title", "description", "summary", "pubDate", "published", "updated", "encoded", "content"):
                g.setdefault(tag, c.text or "")
            elif tag == "source":
                g["source"] = (c.text or "").strip()
        title = _strip_html(g.get("title"))
        link = (g.get("link") or "").strip()
        if not title or not link.startswith("http") or _is_video(link):
            continue
        source = g.get("source") or ""
        if "news.google." in link and not source and " - " in title:
            source = title.rsplit(" - ", 1)[1]
        if source and title.endswith(" - " + source):
            title = title[: -len(" - " + source)].strip()
        summary = _strip_html(g.get("description") or g.get("summary") or "")
        if summary.startswith(title[:15]):
            summary = ""
        full = _strip_html(g.get("encoded") or g.get("content") or "")
        if len(full) < MIN_TEXT and len(summary) >= 600:
            full = summary
        ts = 0.0
        for k in ("pubDate", "published", "updated"):
            if g.get(k):
                try:
                    ts = parsedate_to_datetime(g[k]).timestamp()
                except Exception:
                    try:
                        ts = datetime.fromisoformat(g[k].strip().replace("Z", "+00:00")).timestamp()
                    except Exception:
                        ts = 0.0
                break
        out.append({"title": title[:120], "link": link[:800], "source": source[:30] or feed_name[:30],
                    "summary": summary[:600], "full": full[:6000], "ts": ts, "feed": feed_name})
        if len(out) >= limit:
            break
    return out


# ---------- 網頁 → 純文字 ----------
class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "aside", "form", "header", "figure", "iframe",
            "button", "svg", "select"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.in_article = 0
        self.in_p = 0
        self.buf = []
        self.paras = []         # (在 <article> 裡?, 文字)
        self.ld = []
        self.in_ld = False
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self.in_ld = True
            self.ld.append("")
            return
        if tag == "meta":
            k = (a.get("property") or a.get("name") or "").lower()
            if k in ("og:description", "description", "og:url") and a.get("content"):
                self.meta.setdefault(k, a["content"])
            return
        if tag == "link" and (a.get("rel") or "").lower() == "canonical" and a.get("href"):
            self.meta.setdefault("canonical", a["href"])
        if tag in self.SKIP:
            self.skip += 1
        elif tag == "article":
            self.in_article += 1
        elif tag in ("p", "h2", "h3", "li", "blockquote"):
            self.in_p += 1
        elif tag == "br" and self.in_p:
            self.buf.append("\n")

    def handle_endtag(self, tag):
        if tag == "script" and self.in_ld:
            self.in_ld = False
            return
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag == "article":
            self.in_article = max(0, self.in_article - 1)
        elif tag in ("p", "h2", "h3", "li", "blockquote") and self.in_p:
            self.in_p -= 1
            if not self.in_p:
                t = re.sub(r"[ \t\r\f\v]+", " ", "".join(self.buf)).strip()
                self.buf = []
                if t:
                    self.paras.append((self.in_article > 0, tag, t))

    def handle_data(self, data):
        if self.in_ld:
            self.ld[-1] += data
        elif self.in_p and not self.skip:
            self.buf.append(data)


def _ld_body(blocks):
    for raw in blocks:
        try:
            data = json.loads(raw.strip())
        except Exception:
            continue
        stack = [data]
        while stack:
            x = stack.pop()
            if isinstance(x, list):
                stack.extend(x)
            elif isinstance(x, dict):
                b = x.get("articleBody")
                if isinstance(b, str) and len(_strip_html(b)) >= MIN_TEXT:
                    return _strip_html(b)
                stack.extend(v for v in x.values() if isinstance(v, (dict, list)))
    return ""


JUNK = re.compile(r"(訂閱|追蹤我們|下載.*APP|版權所有|延伸閱讀|相關新聞|更多新聞|點我|按讚|廣告|Copyright|責任編輯|"
                  r"分享至|加入.*LINE|看更多|推薦閱讀|熱門新聞|請繼續往下閱讀|不用抽|不用搶)", re.I)


def extract_text(page):
    """回傳 (正文純文字, meta)。順序：JSON-LD articleBody → <article> 裡的段落 → 全頁段落。"""
    p = _Text()
    try:
        p.feed(page)
        p.close()
    except Exception:
        pass
    body = _ld_body(p.ld)
    if not body:
        def keep(rows):
            out = []
            for _, tag, t in rows:
                if tag == "li" and len(t) < 40:
                    continue
                if len(t) < 12 or (len(t) < 60 and JUNK.search(t)):
                    continue
                out.append(t)
            return out
        art = keep([r for r in p.paras if r[0]])
        body = "\n".join(art) if len("".join(art)) >= MIN_TEXT else "\n".join(keep(p.paras))
    body = re.sub(r"\n{2,}", "\n", body).strip()
    return body, p.meta


class NewsCloud:
    """service.news = NewsCloud(service, memory, ready, channel_id, owner_name)。還原備份完成前不讀不寫。"""

    def __init__(self, service, memory, ready, channel_id=None, owner_name=f"{_PU}"):
        self.service = service
        self.memory = memory
        self.ready = ready
        self.channel_id = channel_id
        self.owner_name = owner_name
        self.on = _on(_env("NEWS", "0"))   # 預設關：會抓新聞網站全文，開之前看 THIRD_PARTY_NOTICES
        self.deliver = None            # bot.py 接上：async deliver(text) → None
        self._lock = asyncio.Lock()
        self._cache = (0.0, [])        # (抓的時間, 候選)
        self._bad = set()              # 這次開機抓不到全文的連結，不再試
        self._last_force = 0.0

    # ---------- 存取 ----------
    def _get(self, key, default):
        try:
            v = json.loads(self.memory.kv_get(key, "") or "null")
            return v if v is not None else default
        except Exception:
            return default

    def _set(self, key, val):
        self.memory.kv_set(key, json.dumps(val, ensure_ascii=False, separators=(",", ":")))

    @staticmethod
    def now():
        return datetime.now(TW)

    # ---------- 今天的時段 ----------
    def _per_day(self, cfg):
        raw = _env("NEWS_PER_DAY", "")
        m = re.match(r"^\s*(\d+)\s*(?:-\s*(\d+))?\s*$", raw) if raw else None
        if m:
            a, b = int(m.group(1)), int(m.group(2) or m.group(1))
        else:
            pd = cfg.get("per_day", [3, 4])
            a, b = (int(pd[0]), int(pd[-1])) if isinstance(pd, list) and pd else (int(pd), int(pd))
        a, b = max(0, min(8, a)), max(0, min(8, b))
        return random.randint(min(a, b), max(a, b))

    def _make_day(self, date, cfg):
        """把可傳的時段平均切幾段，每段隨機挑一個時間，像她滑到才傳。"""
        n = self._per_day(cfg)
        w = cfg.get("window") or [9, 23]
        try:
            lo, hi = int(w[0]) % 24, int(w[1]) % 24 or 24
        except Exception:
            lo, hi = 9, 23
        if hi <= lo:
            lo, hi = 9, 23
        ok = [m for m in range(lo * 60, hi * 60) if not _in_quiet(m // 60)]
        slots = []
        if n and ok:
            seg = len(ok) / n
            for i in range(n):
                a = int(i * seg)
                b = max(a + 1, int((i + 1) * seg) - 20)
                m = ok[random.randrange(a, min(b, len(ok)))]
                slots.append({"at": "%02d:%02d" % (m // 60, m % 60), "status": "", "tries": 0})
        return {"date": date, "slots": slots, "items": []}

    def today(self):
        date = self.now().strftime("%Y-%m-%d")
        d = self._get(KV_DAY, None)
        if not isinstance(d, dict) or d.get("date") != date:
            d = self._make_day(date, load_config())
            self._set(KV_DAY, d)
            print("[新聞] %s 排好 %d 個時段：%s" % (date, len(d["slots"]), "、".join(s["at"] for s in d["slots"])))
        return d

    # ---------- 抓 RSS ----------
    async def _fetch_all(self, sess, cfg):
        if time.time() - self._cache[0] < 90 * 60 and self._cache[1]:
            return self._cache[1]
        feeds = [f for f in (cfg.get("feeds") or []) if isinstance(f, dict) and (f.get("url") or f.get("query"))]
        per = int(cfg.get("fetch_per_feed") or 15)

        async def one(f):
            try:
                async with sess.get(feed_url(f), headers={"User-Agent": UA}) as r:
                    if r.status != 200:
                        print("[新聞] %s 抓不到：HTTP %s" % (f.get("name"), r.status))
                        return []
                    raw = await r.read()
                    got = parse_feed(raw, str(f.get("name") or "新聞"), per)
                    if not got:
                        print("[新聞] %s 讀不到任何新聞（網址可能換了）" % f.get("name"))
                    return got
            except Exception as e:
                print("[新聞] %s 抓不到：%s" % (f.get("name"), str(e)[:80]))
                return []

        got = await asyncio.gather(*(one(f) for f in feeds))
        items = [x for g in got for x in g]
        if items:
            self._cache = (time.time(), items)
        return items

    def _fresh(self, items):
        seen = set(self._get(KV_SEEN, []))
        cutoff = time.time() - 4 * 86400
        out, titles = [], set()
        for it in items:
            k1, k2 = _key(it["link"], it["title"])
            if k1 in seen or k2 in seen or k2 in titles or it["link"] in self._bad:
                continue
            if it["ts"] and it["ts"] < cutoff:
                continue
            titles.add(k2)
            out.append(it)
        return out

    def _mark_seen(self, it):
        seen = self._get(KV_SEEN, [])
        seen.extend(_key(it["link"], it["title"]))
        self._set(KV_SEEN, seen[-1200:])

    # ---------- 抓全文 ----------
    async def _google_real_url(self, sess, url):
        """Google 新聞的連結是轉址頁，要換成原始新聞網址才讀得到內文。換不到回 None。"""
        try:
            m = re.search(r"/(?:rss/)?articles/([^/?#]+)", url)
            if not m:
                return None
            gid = m.group(1)
            async with sess.get("https://news.google.com/rss/articles/%s" % gid,
                                headers={"User-Agent": UA}) as r:
                page = await r.text(errors="ignore")
                if "news.google." not in str(r.url):
                    return str(r.url)
            sg = re.search(r'data-n-a-sg="([^"]+)"', page)
            ts = re.search(r'data-n-a-ts="([^"]+)"', page)
            if not (sg and ts):
                return None
            req = ["garturlreq", [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None,
                                   None, None, 0, 1], "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0],
                   gid, int(ts.group(1)), sg.group(1)]
            body = {"f.req": json.dumps([[["Fbv4je", json.dumps(req), None, "generic"]]])}
            async with sess.post("https://news.google.com/_/DotsSplashUi/data/batchexecute", data=body,
                                 headers={"User-Agent": UA,
                                          "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"}) as r:
                txt = await r.text(errors="ignore")
            part = txt.split("\n\n", 1)[1] if "\n\n" in txt else txt
            real = json.loads(json.loads(part)[0][2])[1]
            return real if isinstance(real, str) and real.startswith("http") else None
        except Exception as e:
            print("[新聞] Google 轉址解不開：%s" % str(e)[:80])
            return None

    async def _read(self, sess, it):
        """回傳全文（純文字）或 None。RSS 本身附全文就直接用。"""
        if len(it.get("full") or "") >= MIN_TEXT:
            return it["full"]
        if _env("NEWS_FULLTEXT", "0") != "1":
            # 合規模式（預設）：只用新聞網站「自己放進 RSS」的內容（摘要／全文），不去抓網頁、不解 Google 轉址
            summ = it.get("summary") or ""
            return summ if len(summ) >= 40 else None
        url = it["link"]
        if "news.google." in (urlparse(url).hostname or ""):
            url = await self._google_real_url(sess, url)
            if not url:
                return None
            it["link"] = url
        if _is_video(url):
            return None
        try:
            async with sess.get(url, headers={"User-Agent": UA, "Accept-Language": "zh-TW,zh;q=0.9"},
                                allow_redirects=True) as r:
                if r.status != 200 or "html" not in (r.headers.get("Content-Type") or "html").lower():
                    return None
                if _is_video(str(r.url)):
                    return None
                raw = await r.content.read(2_000_000)
                cs = r.charset or "utf-8"
            try:
                page = raw.decode(cs, errors="ignore")
            except LookupError:
                page = raw.decode("utf-8", errors="ignore")
        except Exception as e:
            print("[新聞] 讀不到內文 %s：%s" % (url[:60], str(e)[:60]))
            return None
        text, _meta = extract_text(page)
        return text if len(text) >= MIN_TEXT else None

    # ---------- 挑新聞（先看標題 → 讀全文 → 決定） ----------
    async def _ask(self, system, prompt, max_tokens):
        from ai_router import ChatRequest
        res = await self.service.router.generate(ChatRequest(
            system, [{"role": "user", "content": prompt}], max_tokens=max_tokens, temperature=0.8))
        return _json_from(res.text) or {}

    def _persona(self):
        return (f"你是「{_PN}」，{_PD}，喜歡跟%s分享自己覺得有趣的東西。"
                "只回 JSON，不要其他字。" % self.owner_name)

    async def _shortlist(self, cands, cfg, today_titles):
        random.shuffle(cands)
        by, pool = {}, []
        for c in cands:                      # 每個來源最多 5 則，主題才會平均
            if by.get(c["feed"], 0) < 5:
                by[c["feed"]] = by.get(c["feed"], 0) + 1
                pool.append(c)
        pool = pool[:45]
        lines = "\n".join("%d. [%s] %s" % (i, c["feed"], c["title"]) for i, c in enumerate(pool))
        prompt = ("你喜歡：%s。\n不想碰：%s。\n今天已經傳過：%s。\n\n下面是剛滑到的新聞標題：\n%s\n\n"
                  "先挑 6 則你最想點進去看的（照想看的程度排，跟今天傳過的主題不要太像）。\n"
                  '格式：{"pick":[編號,編號,...]}') % (
            cfg.get("likes", ""), cfg.get("avoid", ""), "、".join(today_titles) or "（還沒）", lines)
        order = []
        try:
            got = await self._ask(self._persona(), prompt, 120)
            for i in got.get("pick") or []:
                try:
                    i = int(i)
                except Exception:
                    continue
                if 0 <= i < len(pool) and pool[i] not in order:
                    order.append(pool[i])
        except Exception as e:
            print("[新聞] 看標題挑新聞失敗：%s" % str(e)[:100])
        rest = [c for c in pool if c not in order]
        return order + rest[:6]             # 她挑的優先；不夠或失敗就補幾則隨機的

    async def _decide(self, arts, cfg):
        blocks = "\n\n".join("【第 %d 篇】%s（%s）\n%s" % (i, a["title"], a["source"], a["text"][:READ_CHARS])
                             for i, a in enumerate(arts))
        prompt = (
            "你喜歡：%s。\n不想碰：%s。\n\n你點開了下面幾篇新聞，全文都在這裡，認真讀完：\n\n%s\n\n"
            "讀完後挑一篇你真心想分享給%s的。如果每篇都很無聊、是廣告業配、或你讀不懂內容，就回 {\"i\":-1}。\n"
            "要寫兩樣東西：\n"
            "gist：這篇在講什麼，2～3 個重點，60 字內，只能寫文章裡真的有的內容，不准編造。\n"
            "say：用你平常傳訊息的口氣跟%s說一兩句（50 字內），要提到你讀到的某個具體內容，加上你的感想或吐槽，"
            "可以管他一下。不要 emoji、不要 markdown、不要動作描寫、不要網址。\n"
            '格式：{"i":編號,"gist":"重點","say":"你要說的話"}'
        ) % (cfg.get("likes", ""), cfg.get("avoid", ""), blocks, self.owner_name, self.owner_name)
        got = await self._ask(self._persona(), prompt, 300)
        i = int(got.get("i", -1))
        say = re.sub(r"https?://\S+", "", str(got.get("say") or "")).strip()
        gist = str(got.get("gist") or "").strip()
        if 0 <= i < len(arts) and say and gist:
            return arts[i], gist[:120], say[:120]
        return None, None, None

    # ---------- 分享一則 ----------
    async def share_one(self, slot=None):
        """挑一則、讀全文、送出、記下來。回傳 item dict 或 None。"""
        import aiohttp
        cfg = load_config()
        async with self._lock:
            d = self.today()
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as sess:
                cands = self._fresh(await self._fetch_all(sess, cfg))
                if not cands:
                    print("[新聞] 沒有新的新聞可以分享")
                    return None
                order = await self._shortlist(cands, cfg, [x["title"][:20] for x in d["items"]])
                arts = []
                for it in order:
                    if len(arts) >= 3:
                        break
                    text = await self._read(sess, it)
                    if not text:
                        self._bad.add(it["link"])
                        print("[新聞] 讀不到全文，跳過：%s" % it["title"][:30])
                        continue
                    arts.append(dict(it, text=text))
            if not arts:
                print("[新聞] 挑的幾篇都讀不到全文，這次不傳")
                return None
            try:
                art, gist, say = await self._decide(arts, cfg)
            except Exception as e:
                print("[新聞] 讀完決定失敗：%s" % str(e)[:100])
                return None
            for a in arts:                       # 讀過沒挑的也記成看過，下次不會再讀一次
                if a is not art:
                    self._mark_seen(a)
            if not art:
                print("[新聞] 這幾篇她都不喜歡，這次不傳")
                return None
            item = {"title": art["title"], "link": art["link"], "source": art["source"], "feed": art["feed"],
                    "gist": gist, "say": say, "date": d["date"], "at": self.now().strftime("%H:%M")}
            self._mark_seen(art)
            d = self.today()
            d["items"].append(item)
            if slot is not None and 0 <= slot < len(d["slots"]):
                d["slots"][slot]["status"] = "sent"
            self._set(KV_DAY, d)
            log = self._get(KV_LOG, [])
            log.append(item)
            self._set(KV_LOG, log[-40:])
        self._remember(item)
        if self.deliver is not None:
            try:
                await self.deliver(self.format(item), item)
            except Exception as e:
                print("[新聞] 送到 Discord 失敗：%s" % str(e)[:120])
        print("[新聞] 分享：%s" % item["title"][:40])
        return item

    @staticmethod
    def format(item):
        src = "（%s）" % item["source"] if item.get("source") else ""
        return "%s\n📰 %s%s\n%s" % (item["say"], item["title"], src, item["link"])

    def _remember(self, item):
        try:
            self.memory.add_message(self.channel_id, "assistant",
                                    "%s\n[你讀完一篇新聞分享給%s：%s（%s）。內容重點：%s]"
                                    % (item["say"], self.owner_name, item["title"], item.get("source") or "新聞",
                                       item["gist"]))
        except Exception as e:
            print("[新聞] 寫聊天紀錄失敗：%s" % str(e)[:100])
        try:
            f = self.service.fish.get() if getattr(self.service, "fish", None) else None
            if f is not None:
                f.remember(("%s 我讀了新聞分享給%s：%s，重點是%s" % (item["date"][5:], self.owner_name,
                                                          item["title"][:40], item["gist"]))[:190],
                           importance=0.25, source="新聞分享")
        except Exception as e:
            print("[新聞] 寫進星圖失敗：%s" % str(e)[:100])

    # ---------- 每 5 分鐘 ----------
    async def tick(self):
        if not self.on or not self.ready():
            return
        d = self.today()
        now = self.now()
        if _in_quiet(now.hour):
            return
        hm = now.strftime("%H:%M")
        due = [i for i, s in enumerate(d["slots"]) if not s.get("status") and s["at"] <= hm]
        if not due:
            return
        gap = int(_env("NEWS_GAP", "60")) * 60
        if time.time() - float(self._get("news_last", 0) or 0) < gap:
            return
        i = due[-1]
        for j in due[:-1]:                   # 重開機漏掉好幾個：前面的跳過，只補最近這一則
            d["slots"][j]["status"] = "skipped"
        d["slots"][i]["status"] = "pending"   # 先標記，就算失敗也不會一直重試
        d["slots"][i]["tries"] = d["slots"][i].get("tries", 0) + 1
        self._set(KV_DAY, d)
        self._set("news_last", time.time())
        item = await self.share_one(slot=i)
        if not item:
            d = self.today()
            s = d["slots"][i]
            # 沒讀到喜歡的：30 分鐘後再滑一次（最多 3 次）
            s["status"] = "" if s.get("tries", 1) < 3 else "failed"
            self._set(KV_DAY, d)
            self._set("news_last", time.time() - gap + 30 * 60)

    async def more_now(self):
        """你主動要一則（!新聞、手機按鈕）：10 分鐘一次。"""
        if not self.on or not self.ready():
            return None, "我還沒醒。"
        if time.time() - self._last_force < 600:
            return None, "剛給過你了，先看完那則啦。"
        self._last_force = time.time()
        item = await self.share_one()
        return item, (None if item else "滑了一輪沒看到想給你看的，等一下再說。")

    # ---------- 聊天時她記得自己讀過什麼 ----------
    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        log = self._get(KV_LOG, [])[-4:]
        if not log:
            return ""
        rows = "；".join("%s「%s」重點：%s" % (x.get("date", "")[5:], x["title"][:40], x.get("gist", "")) for x in log)
        return ("【你最近讀完分享給%s的新聞】%s。%s聊到時照這些重點接話；細節記不清就老實說忘了，不要編。"
                % (self.owner_name, rows, self.owner_name))

    def install(self):
        if not self.on:
            return
        svc = self.service
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            try:
                extra = self.prompt_text()
            except Exception:
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system

    # ---------- 給面板 ----------
    def snapshot(self):
        d = self.today()
        log = self._get(KV_LOG, [])
        older = [x for x in log if x.get("date") != d["date"]][-12:]
        nxt = [s["at"] for s in d["slots"] if not s.get("status")]
        cfg = load_config()
        return {"date": d["date"], "today": d["items"], "older": list(reversed(older)),
                "slots": [{"at": s["at"], "status": s.get("status", "")} for s in d["slots"]],
                "next_at": nxt[0] if nxt else None,
                "topics": [f.get("name") for f in cfg.get("feeds", []) if isinstance(f, dict)]}

    def today_text(self):
        d = self.today()
        if not d["items"]:
            nxt = [s["at"] for s in d["slots"] if not s.get("status")]
            return "今天還沒傳新聞給你。" + ("大概 %s 左右。" % nxt[0] if nxt else "")
        return "\n\n".join("%s　%s\n<%s>" % (x["at"], x["title"], x["link"]) for x in d["items"])

    # ---------- Discord ----------
    async def handle_discord(self, message, content, owner_id=None):
        t = (content or "").strip()
        if not self.on or not t:
            return False
        if t in ("!今日新聞", "/今日新聞", "今天的新聞"):
            if self.ready():
                await message.reply(self.today_text()[:1900], mention_author=False)
            return True
        if t in ("!新聞", "/新聞"):
            if owner_id and message.author.id != owner_id:
                return True
            keep = self.deliver
            self.deliver = None                    # 這次直接回在你的訊息底下
            try:
                async with message.channel.typing():
                    item, err = await self.more_now()
            finally:
                self.deliver = keep
            await message.reply(self.format(item) if item else err, mention_author=False)
            return True
        return False


# ---------- HTTP 入口 ----------
def register(app, news):
    """GET/POST /api/news（手機）、GET /pet/news（桌面）。"""
    from aiohttp import web
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()
    pet_token = os.getenv("PET_API_TOKEN", "").strip()

    def _tok(request):
        a = request.headers.get("Authorization", "")
        if a.lower().startswith("bearer "):
            return a[7:].strip()
        return (request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()

    def ok_web(request):
        return len(web_token) >= 16 and hmac.compare_digest(_tok(request).encode(), web_token.encode())

    def ok_pet(request):
        return len(pet_token) >= 16 and hmac.compare_digest(_tok(request).encode(), pet_token.encode())

    async def get_news(request):
        if not (ok_web(request) or ok_pet(request)):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not news.on:
            return web.json_response({"error": "新聞分享關著（NEWS=0）"}, status=503)
        if not news.ready():
            return web.json_response({"error": "還在醒來，等 10～30 秒"}, status=503)
        return web.json_response(news.snapshot())

    async def post_news(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        if data.get("op") != "more":
            return web.json_response({"error": "bad op"}, status=400)
        item, err = await news.more_now()
        return web.json_response({"item": item, "reply": item["say"] if item else err})

    app.router.add_get("/api/news", get_news)
    app.router.add_post("/api/news", post_news)
    app.router.add_get("/pet/news", get_news)
    print("新聞分享入口已啟用：/api/news、/pet/news")
