"""Configuration constants, store normalization, and item classification rules."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

# App defaults
APP_TITLE = "レッツ豪華外食✨️"
APP_SUBTITLE = "4人家族の食費監査 ＆ 豪華外食枠マックス化ダッシュボード"
DEFAULT_MONTHLY_BUDGET = 100_000
CLOSING_DAY = 10  # 毎月10日締め（11日〜翌月10日）
DEFAULT_GEMINI_MODEL = "gemini-3.6-flash"

DEFAULT_FAMILY_MEMBERS = ["パパ", "ママ"]
DEFAULT_QUICK_SEARCH_TAGS = [
    "卵",
    "十割蕎麦",
    "ササミ",
    "納豆",
    "豆腐",
    "ミンチ",
    "調味料",
    "野菜",
    "刺身",
    "酒",
]

KNOWN_STORES = [
    "万代",
    "グルメシティ",
    "コープこうべ",
    "イカリスーパー",
    "ライフ",
    "イオン",
    "業務スーパー",
    "コストコ",
    "その他",
]

# Store name normalization patterns (ordered by specificity)
STORE_ALIAS_PATTERNS: list[tuple[str, str]] = [
    (r"万代|ﾏﾝﾀﾞｲ|マンダイ|mandai", "万代"),
    (r"グルメシティ|ｸﾞﾙﾒｼﾃｨ|gourmet\s*city|ダイエー.*グルメ", "グルメシティ"),
    (r"コープこうべ|ｺｰﾌﾟこうべ|ｺｰﾌﾟｺｳﾍﾞ|コープ|ｺｰﾌﾟ|coop|生協", "コープこうべ"),
    (r"イカリスーパー|いかりスーパー|いかり|ｲｶﾘ|ikari", "イカリスーパー"),
    (r"ライフ|ﾗｲﾌ|life", "ライフ"),
    (r"業務スーパー|ｷﾞｮｳﾑｽｰﾊﾟｰ", "業務スーパー"),
    (r"コストコ|ｺｽﾄｺ|costco", "コストコ"),
    (r"イオン|ｲｵﾝ|aeon|マックスバリュ|ﾏｯｸｽﾊﾞﾘｭ", "イオン"),
]

# Category labels for UI
CATEGORY_LABELS: dict[str, str] = {
    "daily_infra": "💪 デイリーインフラ",
    "weekend_treat": "🥂 週末ご褒美枠",
    "stock_watch": "📦 在庫注意（卵・調味料・野菜）",
    "general": "🛒 一般食材・日用品",
}

CATEGORY_SHORT_LABELS: dict[str, str] = {
    "daily_infra": "インフラ",
    "weekend_treat": "ご褒美枠",
    "stock_watch": "在庫注意",
    "general": "一般",
}

# Keyword rules for item classification & normalization
DAILY_INFRA_KEYWORDS: list[tuple[str, str]] = [
    (r"ササミ|ささみ|鶏ささみ|若鶏ささみ|ササミ肉", "ササミ"),
    (r"十割蕎麦|十割そば|10割そば|10割蕎麦|十割ソバ", "十割蕎麦"),
    (r"納豆|なっとう|ﾅｯﾄｳ", "納豆"),
    (r"豆腐|とうふ|ﾄｳﾌ|木綿|絹ごし|充填豆腐", "豆腐"),
    (r"ミンチ|ﾐﾝﾁ|ひき肉|挽肉|挽き肉|合挽|合い挽き|鶏ミンチ|豚ミンチ", "ミンチ"),
    (r"鶏むね|鶏胸|むね肉|ムネ肉", "鶏むね肉"),
    (r"もやし|モヤシ", "もやし"),
    (r"オートミール|玄米|もち麦", "主食インフラ"),
]

WEEKEND_TREAT_KEYWORDS: list[tuple[str, str]] = [
    (r"鰻|うなぎ|ウナギ|蒲焼|かば焼き", "鰻"),
    (r"刺身|さしみ|お造り|造り盛|刺盛|マグロ赤身|本鮪|サーモン刺身|鰹たたき", "刺身盛り"),
    (r"ビール|ﾋﾞｰﾙ|発泡酒|第3のビール|チューハイ|ﾁｭｰﾊｲ|ハイボール|ワイン|ﾜｲﾝ|日本酒|焼酎|清酒|サワー|ストロング|一番搾り|スーパードライ|プレモル|エビス|角瓶|酒", "酒類"),
    (r"ケーキ|ｹｰｷ|シュークリーム|プリン|ﾌﾟﾘﾝ|タルト|エクレア|モンブラン|ロールケーキ|ティラミス|アイス|ｱｲｽ|ハーゲンダッツ|チョコ|ﾁｮｺ|スイーツ|ｽｲｰﾂ|和菓子|大福|どら焼|クッキー|ドーナツ|菓子", "スイーツ"),
    (r"黒毛和牛|ステーキ|ｽﾃｰｷ|すき焼き用|焼肉用|ローストビーフ", "高級肉"),
    (r"寿司|すし|握り盛|海鮮丼", "寿司・海鮮"),
]

STOCK_WATCH_KEYWORDS: list[tuple[str, str]] = [
    (r"卵|たまご|タマゴ|ﾀﾏｺﾞ|玉子|赤玉|白玉|ミックス玉子|M玉|L玉", "卵"),
    (r"醤油|しょうゆ|しょう油|味噌|みそ|みりん|味醂|料理酒|酢|ポン酢|ぽん酢|めんつゆ|麺つゆ|白だし|だし|出汁|ケチャップ|マヨネーズ|ソース|ドレッシング|ごま油|オリーブオイル|サラダ油|こめ油|焼肉のたれ|塩こしょう|コンソメ|鶏ガラ|オイスター|豆板醤|チューブ|にんにく|しょうが|わさび|からし|七味|スパイス|砂糖|塩", "調味料"),
    (r"キャベツ|ｷｬﾍﾞﾂ|レタス|ﾚﾀｽ|白菜|はくさい|玉ねぎ|たまねぎ|玉葱|人参|にんじん|じゃがいも|ジャガイモ|馬鈴薯|大根|だいこん|トマト|とまと|ミニトマト|きゅうり|胡瓜|ピーマン|なす|茄子|ねぎ|ネギ|長ねぎ|白ねぎ|青ねぎ|ほうれん草|小松菜|ブロッコリー|きのこ|しめじ|えのき|まいたけ|エリンギ|しいたけ|ごぼう|れんこん|かぼちゃ|アボカド|パプリカ|ニラ|水菜|ベビーリーフ|カット野菜|サラダ", "野菜"),
]

WEEKDAY_NAMES_JA = ["月", "火", "水", "木", "金", "土", "日"]


def normalize_store_name(raw_name: str | None) -> str:
    """Normalize store names to consistent canonical forms."""
    text = (raw_name or "").strip()
    if not text:
        return "その他"
    for pattern, canonical in STORE_ALIAS_PATTERNS:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return canonical
    # Clean trailing branch names slightly if excessively long
    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned[:40]


def classify_item(item_name: str, suggested_category: str | None = None, suggested_normalized: str | None = None) -> tuple[str, str]:
    """Deterministically classify item category & normalized name, refining LLM guesses."""
    name = (item_name or "").strip()
    combined = f"{name} {(suggested_normalized or '').strip()}"

    for pattern, norm in DAILY_INFRA_KEYWORDS:
        if re.search(pattern, combined, flags=re.IGNORECASE):
            return "daily_infra", norm

    for pattern, norm in WEEKEND_TREAT_KEYWORDS:
        if re.search(pattern, combined, flags=re.IGNORECASE):
            return "weekend_treat", norm

    for pattern, norm in STOCK_WATCH_KEYWORDS:
        if re.search(pattern, combined, flags=re.IGNORECASE):
            # Keep specific vegetable/seasoning name if helpful, prefixing or using canonical for eggs
            if norm == "卵":
                return "stock_watch", "卵"
            specific = (suggested_normalized or "").strip()
            if specific and len(specific) <= 20:
                return "stock_watch", specific
            return "stock_watch", name[:20] if name else norm

    valid_cats = {"daily_infra", "weekend_treat", "stock_watch", "general"}
    cat = suggested_category if suggested_category in valid_cats else "general"
    norm_final = (suggested_normalized or name or "品目").strip()[:24]
    return cat, norm_final


LOCAL_SECRETS_PATH = Path(__file__).resolve().parent / ".streamlit" / "secrets.toml"


def get_secret(key: str, default: str = "") -> str:
    """Read secret from session override, Streamlit secrets, or environment variables."""
    try:
        import streamlit as st

        override = st.session_state.get(f"_secret_override_{key}")
        if override:
            return str(override).strip()
        if key in st.secrets:
            val: Any = st.secrets[key]
            if val is not None and str(val).strip():
                return str(val).strip()
    except Exception:
        pass
    return os.environ.get(key, default).strip()


def save_local_secret(key: str, value: str) -> bool:
    """Persist a secret into local .streamlit/secrets.toml and activate it immediately."""
    cleaned = value.strip()
    os.environ[key] = cleaned
    try:
        import streamlit as st

        st.session_state[f"_secret_override_{key}"] = cleaned
    except Exception:
        pass

    try:
        LOCAL_SECRETS_PATH.parent.mkdir(parents=True, exist_ok=True)
        lines: list[str] = []
        if LOCAL_SECRETS_PATH.exists():
            lines = LOCAL_SECRETS_PATH.read_text(encoding="utf-8").splitlines()

        escaped = cleaned.replace("\\", "\\\\").replace('"', '\\"')
        new_line = f'{key} = "{escaped}"'
        replaced = False
        pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
        for idx, ln in enumerate(lines):
            if pattern.match(ln):
                lines[idx] = new_line
                replaced = True
                break
        if not replaced:
            lines.append(new_line)

        LOCAL_SECRETS_PATH.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
        return True
    except Exception:
        return False
