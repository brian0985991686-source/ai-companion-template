# -*- coding: utf-8 -*-
"""
yt_api.py ── 用 YouTube 官方的 YouTube Data API v3 搜尋影片（取代 yt-dlp 自動搜尋）。

為什麼：YouTube 服務條款不允許用非官方的自動化方式存取服務；官方給程式用的管道是 YouTube Data API。
怎麼申請：Google Cloud Console → 建專案 → 啟用「YouTube Data API v3」→ 憑證 → 建立 API 金鑰
         （建議把金鑰限制成只能呼叫 YouTube Data API v3）。詳見說明書。
額度：官方「determine quota cost」頁面（2026-12 查）寫 search.list 每次 1 單位、每天另有 100 次上限，
      其他呼叫共用每天 10,000 單位。超過當天就搜不到，隔天重置。
只用到 search.list（type=video, safeSearch=strict），不下載影片、不存資料；顯示時附官方網址。
"""
import json
import os
import urllib.parse
import urllib.request

API = "https://www.googleapis.com/youtube/v3/search"


def search(query, n=3, key=None, region="TW", lang="zh-Hant"):
    key = (key or os.getenv("YOUTUBE_API_KEY", "")).strip()
    if not key:
        raise RuntimeError("沒設 YOUTUBE_API_KEY（YouTube Data API v3 金鑰）")
    q = urllib.parse.urlencode({"part": "snippet", "type": "video", "maxResults": max(1, min(int(n), 25)),
                                "q": query, "safeSearch": "strict", "regionCode": region,
                                "relevanceLanguage": lang, "key": key})
    with urllib.request.urlopen(API + "?" + q, timeout=15) as r:
        data = json.loads(r.read().decode("utf-8"))
    out = []
    for it in data.get("items") or []:
        vid = (it.get("id") or {}).get("videoId")
        sn = it.get("snippet") or {}
        if not vid:
            continue
        th = (sn.get("thumbnails") or {}).get("medium") or (sn.get("thumbnails") or {}).get("default") or {}
        out.append({"id": vid, "title": sn.get("title") or vid, "description": sn.get("description") or "",
                    "channel": sn.get("channelTitle") or "", "url": "https://www.youtube.com/watch?v=" + vid,
                    "thumb": th.get("url", "")})
    return out
