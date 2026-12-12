# -*- coding: utf-8 -*-
"""
人設設定讀取器  persona.py

角色的名字、使用者的稱呼、稱號、一句話描述、外觀、聲線、Live2D 模型位置，全部從
persona/character.json 讀（可以用環境變數 PERSONA_DIR 指到別的資料夾）。
程式裡所有提到角色名／使用者名的地方都用這裡的值，所以換人設只要改設定檔，不用改程式。

環境變數可以蓋過設定檔（方便在 Render 上不改檔就換）：
    CHAR_NAME   角色名
    OWNER_NAME  使用者名（跟 config.py 共用）
"""
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PERSONA_DIR = os.path.join(BASE_DIR, os.getenv("PERSONA_DIR") or "persona")   # 相對路徑從這個資料夾算


def _load():
    path = os.path.join(PERSONA_DIR, "character.json")
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"⚠️ 找不到 {path}，用內建的預設角色")
    except Exception as e:
        print(f"⚠️ {path} 讀不了（{e}），用內建的預設角色")
    return {}


DATA = _load()

NAME = (os.getenv("CHAR_NAME") or DATA.get("name") or "小汐").strip()
USER = (os.getenv("OWNER_NAME") or DATA.get("user_name") or "你").strip()
TITLE = (DATA.get("title") or "陪伴少女").strip()
DESC = (DATA.get("desc") or TITLE).strip()
APP_NAME = (DATA.get("app_name") or NAME).strip()
VOICE = (os.getenv("TTS_VOICE") or DATA.get("voice") or "zh-TW-HsiaoChenNeural").strip()
TEASE = DATA.get("tease") or {}
LIVE2D = DATA.get("live2d") or {}
MODEL_URL = (os.getenv("LIVE2D_MODEL_URL") or LIVE2D.get("model_url") or "/models/my_model/my_model.model3.json").strip()


def fill(text):
    """把 {name} {user} {title} 換成設定值（沒寫到的大括號原樣保留）。"""
    for k, v in (("{name}", NAME), ("{user}", USER), ("{title}", TITLE), ("{desc}", DESC)):
        text = text.replace(k, v)
    return text


def _read_text(fname):
    path = os.path.join(PERSONA_DIR, fname)
    try:
        with open(path, encoding="utf-8-sig") as f:
            lines = [ln.rstrip("\n") for ln in f if not ln.lstrip().startswith("#")]
        return "\n".join(lines).strip()
    except FileNotFoundError:
        return ""


def persona_text():
    """系統提示（人設全文）。"""
    t = _read_text(DATA.get("persona_file") or "persona.txt")
    if not t:
        t = f"你是「{NAME}」，{DESC}。你在陪你的專屬人類{USER}聊天。用繁體中文、像傳訊息一樣的短句說話。"
    return fill(t)


def look_text():
    """外觀描述（英文，畫圖用）。"""
    return " ".join(_read_text(DATA.get("look_file") or "look.txt").split())[:600]


def web_replacements():
    """網頁檔案送出前要換掉的字（webapp/*.js、index.html）。"""
    pairs = [("鯨魚少女", TITLE), ("蔚", NAME), ("辰", USER), ("__APP_NAME__", APP_NAME),
             ("__MODEL_URL__", MODEL_URL)]
    return [(a, b) for a, b in pairs if a != b]
