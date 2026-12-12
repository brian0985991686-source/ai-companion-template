# -*- coding: utf-8 -*-
"""
整理貼圖：把你找好的貼圖交給角色用。  雙擊「整理貼圖.bat」

  1. 把貼圖（png / jpg / gif / webp）丟進「貼圖」資料夾（跟 Demo.exe 同一個資料夾裡）
  2. 雙擊「整理貼圖.bat」，它會：
     * 請 Gemini 看每一張貼圖，寫「這張是什麼、什麼時候用」和關鍵字（只送貼圖本身，不送別的）
       （沒有 Gemini 金鑰或失敗時，就用檔名當說明，所以檔名取得像「得意」「翻白眼」會更準）
     * 放進電腦版的「梗圖」資料夾 → 電腦聊天視窗馬上能用
     * 做出「給GitHub的貼圖」資料夾：裡面的 memes 資料夾和 memes_config.json
       整包上傳到 GitHub 倉庫（跟 bot.py 同一層），Discord 版就能用
  3. 已經整理過的貼圖不會重做；想重新描述某張，就把它從「梗圖」資料夾刪掉再跑一次。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import base64
import json
import mimetypes
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "貼圖"
DESK = HERE / "梗圖"
DESK_INDEX = DESK / "memes.json"
OUT = HERE / "給GitHub的貼圖"
OUT_MEMES = OUT / "memes"
OUT_CFG = OUT / "memes_config.json"
EXTS = (".png", ".jpg", ".jpeg", ".gif", ".webp")
GEMINI = "https://generativelanguage.googleapis.com/v1beta/"

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def settings():
    cfg = {}
    p = HERE / "settings.txt"
    if p.exists():
        for line in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip()
    return cfg


def slug(text, used):
    base = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:24] or "sticker"
    s, n = base, 2
    while s in used:
        s = "%s_%d" % (base, n)
        n += 1
    used.add(s)
    return s


def describe(path, cfg):
    """回傳 dict(name, description, tags)；失敗回 None。"""
    key = (cfg.get("GEMINI_API_KEY") or "").strip()
    if not key:
        return None
    models = [m.strip() for m in (cfg.get("GEMINI_MODEL") or "gemini-2.5-flash").split(",") if m.strip()]
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    data = path.read_bytes()
    if len(data) > 7 * 2 ** 20:
        return None
    prompt = (f"這是一張聊天用的貼圖／表情包。給一個桌面寵物「{_PN}」（傲嬌的{_PT}）用。"
              "只回一個 JSON：{\"name\": 英文短名（2～3 個英文單字）, "
              "\"description\": 一句繁體中文，說明圖上是什麼表情或內容、適合在什麼情境傳, "
              "\"tags\": 3～6 個繁體中文關鍵字陣列（情緒、情境）}")
    body = {"contents": [{"parts": [{"text": prompt},
                                    {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.4}}
    for m in models:
        req = urllib.request.Request(GEMINI + "models/%s:generateContent" % m, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                j = json.loads(r.read().decode("utf-8"))
            text = j["candidates"][0]["content"]["parts"][0]["text"]
            mm = re.search(r"\{.*\}", text, re.S)
            d = json.loads(mm.group(0)) if mm else {}
            if d.get("description"):
                tags = d.get("tags") if isinstance(d.get("tags"), list) else []
                return dict(name=str(d.get("name") or ""), description=str(d["description"])[:80],
                            tags=[str(t)[:10] for t in tags][:6])
        except urllib.error.HTTPError as e:
            print("    Gemini %s 回 HTTP %s" % (m, e.code))
            if e.code == 429:
                time.sleep(20)
        except Exception as e:
            print("    Gemini %s 失敗：%s" % (m, str(e)[:80]))
    return None


def load_json(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def main():
    SRC.mkdir(exist_ok=True)
    DESK.mkdir(exist_ok=True)
    OUT_MEMES.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in SRC.iterdir() if p.suffix.lower() in EXTS)
    if not files:
        print("「貼圖」資料夾是空的。把貼圖丟進去：\n  %s\n再雙擊一次。" % SRC)
        return 0
    cfg = settings()
    desk = load_json(DESK_INDEX, [])
    desk = desk if isinstance(desk, list) else []
    gh = load_json(OUT_CFG, {"memes": []})
    gh_items = gh.get("memes", []) if isinstance(gh, dict) else (gh if isinstance(gh, list) else [])
    done_src = {it.get("source") for it in desk if it.get("source")}
    used = {it.get("id") for it in gh_items}
    n_mid = max([int(m.group(1)) for it in desk for m in [re.fullmatch(r"m(\d+)", str(it.get("id", "")))] if m] or [0])
    new = 0
    for p in files:
        if p.name in done_src:
            continue
        print("▶ %s" % p.name)
        info = describe(p, cfg)
        if info:
            print("    %s｜%s" % (info["description"], "、".join(info["tags"])))
        else:
            stem = re.sub(r"[_\-\d]+", " ", p.stem).strip() or p.stem
            info = dict(name="", description=stem, tags=[stem])
            print("    （沒問到 Gemini，用檔名當說明：%s）" % stem)
        n_mid += 1
        mid = "m%d" % n_mid
        dname = "%s_%s%s" % (mid, re.sub(r'[\\/:*?"<>|\s]+', "", info["description"])[:12] or "sticker", p.suffix.lower())
        shutil.copy2(p, DESK / dname)
        desk.append(dict(id=mid, file=dname, caption=info["description"], tags=info["tags"],
                         created=time.strftime("%Y-%m-%dT%H:%M:%S"), by=f"{_PU}的貼圖", source=p.name))
        gid = slug(info.get("name") or p.stem, used)
        gname = gid + p.suffix.lower()
        shutil.copy2(p, OUT_MEMES / gname)
        gh_items.append(dict(id=gid, filename=gname, tags=info["tags"], description=info["description"]))
        new += 1
        DESK_INDEX.write_text(json.dumps(desk, ensure_ascii=False, indent=1), encoding="utf-8")
        OUT_CFG.write_text(json.dumps({"memes": gh_items}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n完成：新整理 %d 張（全部 %d 張）。" % (new, len(gh_items)))
    print("• 電腦版：重開聊天視窗就能用（「來張貼圖」或她自己挑）。")
    print("• Discord＋手機版：把「%s」裡的 memes 資料夾和 memes_config.json 上傳到 GitHub 倉庫，跟 bot.py 放同一層。" % OUT.name)
    print("  （GitHub 網頁：倉庫首頁 → Add file → Upload files → 把這兩個直接拖進去 → Commit。Render 會自己重新部署）")
    try:
        import os
        os.startfile(str(OUT))          # Windows：直接打開資料夾，方便拖去 GitHub
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
