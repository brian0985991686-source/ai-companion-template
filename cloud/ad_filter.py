# -*- coding: utf-8 -*-
"""
ad_filter.py ── 擋掉「遊戲廣告／業配」影片，角色傳給你的影片（YouTube 撈片、B 站日記）都會先過這一關。

只擋廣告，不擋正常的遊戲影片：寶可夢對戰、遊戲實況照樣可以看；
擋的是「手遊推廣、預約下載、新版本 PV、官方宣傳、業配／恰飯／商單、抽卡禮包碼」這類。

想多擋一些字：在 Render 的環境變數加
  AD_BLOCK_EXTRA=字1,字2,字3
想整個關掉：AD_FILTER=0
"""
import os
import re

# 標題／簡介／頻道名出現這些 → 當廣告（繁簡都有）
AD_WORDS = [
    # 業配、贊助
    "業配", "业配", "贊助", "赞助", "廣告", "广告", "恰飯", "恰饭", "商單", "商单", "合作推廣", "合作推广",
    "推廣", "推广", "工商", "sponsored", "sponsor", "#ad", "paid promotion",
    # 手遊宣傳
    "預約", "预约", "預註冊", "预注册", "事前登錄", "事前登录", "立即下載", "立即下载", "免費下載", "免费下载",
    "下載連結", "下载链接", "點擊下載", "点击下载", "公測", "公测", "內測", "内测", "首測", "首测", "開服", "开服",
    "全平台上線", "全平台上线", "正式上線", "正式上线", "雙端上線", "双端上线", "pre-register", "pre-registration",
    "download now", "play now",
    # 官方宣傳片、版本 PV
    "官方PV", "官方pv", "版本PV", "版本pv", "前瞻PV", "前瞻直播", "遊戲宣傳", "游戏宣传", "手遊", "手游",
    "launch trailer", "gameplay trailer", "game trailer",
    # 抽卡、禮包
    "禮包碼", "礼包码", "兌換碼", "兑换码", "序號", "首儲", "首充", "抽卡活動", "限定卡池", "新角色PV",
]

# 遊戲官方帳號（官方帳號發的幾乎都是宣傳）
AD_CHANNELS = [
    "官方", "米哈游", "米哈遊", "hoyoverse", "原神", "崩坏", "崩壞", "绝区零", "絕區零", "鸣潮", "鳴潮",
    "网易游戏", "網易遊戲", "腾讯游戏", "騰訊遊戲", "王者荣耀", "和平精英", "鹰角", "鷹角", "明日方舟", "库洛", "庫洛",
    "叠纸", "疊紙", "莉莉丝", "莉莉絲", "bilibili游戏", "B站游戏", "哔哩哔哩游戏", "garena", "supercell", "riot games",
]

_ON = os.environ.get("AD_FILTER", "1").strip() != "0"


def _extra():
    raw = os.environ.get("AD_BLOCK_EXTRA", "")
    return [w.strip() for w in re.split(r"[,，、]", raw) if w.strip()]


def is_game_ad(title="", desc="", channel="", tags=""):
    """是遊戲廣告／業配就回 True。"""
    if not _ON:
        return False
    if isinstance(tags, (list, tuple)):
        tags = " ".join(str(t) for t in tags)
    text = " ".join(str(x or "") for x in (title, desc, tags)).lower()
    ch = str(channel or "").lower()
    for w in AD_WORDS + _extra():
        if w.lower() in text or w.lower() in ch:
            return True
    for w in AD_CHANNELS:
        if w.lower() in ch:
            return True
    return False
