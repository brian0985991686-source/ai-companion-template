# -*- coding: utf-8 -*-
"""
reddit_api.py ── 用 Reddit 官方 Data API（OAuth）拿梗圖，取代非官方的 meme-api.com。

為什麼：Reddit 的 Data API 條款要求程式透過官方 API、用註冊過的 app 存取；2025-11 起新 app 要依
「Responsible Builder Policy」送審，核准後才拿得到 client id／secret。非商業、個人用量免費（每個 client
每分鐘約 100 次）。不要拿 Reddit 內容訓練 AI、不要存別人的貼文，只傳連結（圖片仍在 Reddit 上）。

環境變數：
  REDDIT_CLIENT_ID=      reddit.com/prefs/apps 建立的 app（類型選 script）的 id
  REDDIT_CLIENT_SECRET=  同上的 secret
  REDDIT_USER_AGENT=     例：python:my-companion:v1.0 (by /u/你的帳號)  ← Reddit 規定要能辨識
  REDDIT_SUBS=memes,wholesomememes   從哪些版拿
"""
import base64
import json
import os
import random
import time
import urllib.parse
import urllib.request

_tok = {"v": "", "exp": 0.0}


def _ua():
    return os.getenv("REDDIT_USER_AGENT", "").strip() or "python:ai-companion-template:v1.0"


def _token():
    if _tok["v"] and time.time() < _tok["exp"] - 60:
        return _tok["v"]
    cid = os.getenv("REDDIT_CLIENT_ID", "").strip()
    sec = os.getenv("REDDIT_CLIENT_SECRET", "").strip()
    if not cid or not sec:
        raise RuntimeError("沒設 REDDIT_CLIENT_ID／REDDIT_CLIENT_SECRET")
    req = urllib.request.Request("https://www.reddit.com/api/v1/access_token",
                                 data=b"grant_type=client_credentials",
                                 headers={"User-Agent": _ua(),
                                          "Authorization": "Basic " + base64.b64encode(
                                              ("%s:%s" % (cid, sec)).encode()).decode()})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8"))
    _tok["v"] = d["access_token"]
    _tok["exp"] = time.time() + int(d.get("expires_in", 3600))
    return _tok["v"]


def random_meme():
    """回傳 (圖片網址, 標題, 貼文網址)；拿不到回 (None, None, None)。"""
    subs = [s.strip() for s in os.getenv("REDDIT_SUBS", "memes,wholesomememes").split(",") if s.strip()]
    sub = random.choice(subs)
    req = urllib.request.Request("https://oauth.reddit.com/r/%s/hot?limit=40" % urllib.parse.quote(sub),
                                 headers={"User-Agent": _ua(), "Authorization": "Bearer " + _token()})
    with urllib.request.urlopen(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8"))
    posts = [c["data"] for c in (d.get("data") or {}).get("children") or []
             if not c["data"].get("over_18") and not c["data"].get("stickied")
             and str(c["data"].get("url", "")).lower().endswith((".jpg", ".jpeg", ".png", ".gif"))]
    if not posts:
        return None, None, None
    p = random.choice(posts)
    return p["url"], p.get("title", ""), "https://www.reddit.com" + p.get("permalink", "")
