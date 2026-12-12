"""表情包系統：由 memes_config.json 管理，找不到圖時安全降級（只傳文字，不報錯）。"""
import json
import os
import random

MEMES_DIR = "memes"
MEMES_CONFIG = "memes_config.json"


def load_memes():
    try:
        with open(MEMES_CONFIG, "r", encoding="utf-8") as f:
            data = json.load(f)
        items = data.get("memes", []) if isinstance(data, dict) else data
    except FileNotFoundError:
        return []
    except Exception as e:
        print(f"⚠️ 讀取 {MEMES_CONFIG} 失敗：{e}")
        return []

    usable = []
    for m in items:
        if not isinstance(m, dict) or not m.get("id"):
            continue
        fn = m.get("filename")
        path = os.path.join(MEMES_DIR, fn) if fn else None
        has_file = bool(path and os.path.exists(path))
        if has_file or m.get("url"):
            m["_path"] = path if has_file else None
            usable.append(m)
    print(f"表情包載入完成：{len(usable)} 張可用")
    return usable


MEMES = load_memes()


def prompt_section():
    lines = [f"- {m['id']}｜{'、'.join(m.get('tags', []))}｜{m.get('description', '')}" for m in MEMES]
    return (
        "【表情包】你現在可以傳一張表情包，但只有情緒真的到位、想吐槽或鬥嘴時才傳，大部分時候不要傳。"
        "要傳的話，在回覆最後單獨一行輸出 [MEME: 圖片id]。不想傳就完全不要寫這個標記。可用清單：\n"
        + "\n".join(lines)
    )


def pick(key):
    if not key:
        return None
    key = key.strip().lower()
    for m in MEMES:
        if m["id"].lower() == key:
            return m
    matches = [m for m in MEMES
               if any(key == t.lower() or t.lower() in key for t in m.get("tags", []))]
    return random.choice(matches) if matches else None


async def send_meme(channel, meme):
    try:
        if meme.get("_path"):
            import discord
            await channel.send(file=discord.File(meme["_path"]))
        elif meme.get("url"):
            await channel.send(meme["url"])
        else:
            return False
        return True
    except Exception as e:
        print(f"表情包發送失敗：{e}")
        return False