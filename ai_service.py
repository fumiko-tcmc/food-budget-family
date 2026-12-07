"""Gemini multimodal receipt parser and AI Cost Auditor 'レッツ豪華外食✨️'."""

from __future__ import annotations

import io
import json
import re
import time
import unicodedata
from datetime import date, datetime
from typing import Any

from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from config import (
    DEFAULT_GEMINI_MODEL,
    WEEKDAY_NAMES_JA,
    classify_item,
    get_secret,
    normalize_store_name,
)
from cycle_utils import CycleProgress, is_weekday_contact, today_jst


# ---------------------------------------------------------------------------
# Structured output schemas for Gemini
# ---------------------------------------------------------------------------
class ExtractedItemSchema(BaseModel):
    item_name: str = Field(description="レシートに記載された商品名")
    normalized_name: str = Field(description="検索・ダブり検知用の標準化した品目名（例: 卵, 十割蕎麦, ササミ, 納豆, 豆腐, ミンチ, キャベツ）")
    category: str = Field(
        description="daily_infra(ササミ/十割蕎麦/納豆/豆腐/ミンチ等の定番インフラ), weekend_treat(鰻/刺身/酒類/スイーツ/高級肉等のご褒美枠), stock_watch(卵/調味料/野菜), general(その他)"
    )
    unit_price: int = Field(description="単価（税込またはレシート表記の整数・円）")
    quantity: float = Field(description="数量（通常は1、複数ならその個数）")
    subtotal: int = Field(description="小計金額（整数・円）")


class ExtractedReceiptSchema(BaseModel):
    purchase_date: str = Field(description="購入日 YYYY-MM-DD 形式。不明なら空文字")
    store_name: str = Field(description="店舗名（万代, グルメシティ, コープこうべ, イカリスーパー 等）")
    total_amount: int = Field(description="レシートの支払総額（円・整数・日用品も含む総額）")
    items: list[ExtractedItemSchema] = Field(description="購入品目の配列")
    summary_text: str = Field(description="レシート内容の簡潔な文字起こしメモ")


class AuditReportSchema(BaseModel):
    progress_eval: str = Field(description="進捗評価（1行のみ・50文字以内・スマートで端的に）")
    good_points: list[str] = Field(description="いいとこ（1〜2点・各短文）")
    bad_points: list[str] = Field(description="アカンとこ（1〜2点・各短文）")
    next_action: str = Field(description="豪華外食枠を最大化する次の一手（2〜3行・具体的アクションのみ）")


# ---------------------------------------------------------------------------
# Gemini client helper
# ---------------------------------------------------------------------------
def is_gemini_configured() -> bool:
    return bool(get_secret("GEMINI_API_KEY"))


def _get_gemini_client():
    from google import genai

    api_key = get_secret("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY が未設定です。")
    return genai.Client(api_key=api_key)


FALLBACK_MODELS = [
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]


def _get_candidate_models() -> list[str]:
    configured = get_secret("GEMINI_MODEL", "")
    candidates = [configured] if configured else []
    for m in FALLBACK_MODELS:
        if m not in candidates:
            candidates.append(m)
    return candidates


def _generate_content_resilient(client, contents, config):
    """Try recommended Flash models with automatic retry & fallback on 503/429/404."""
    last_exc: Exception | None = None
    retryable_keywords = (
        "not found",
        "404",
        "deprecated",
        "unsupported",
        "invalid argument",
        "503",
        "unavailable",
        "high demand",
        "overloaded",
        "429",
        "resource_exhausted",
        "quota",
        "rate limit",
    )
    for model_name in _get_candidate_models():
        for attempt in range(2):
            try:
                return client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                is_transient = any(k in msg for k in ("503", "unavailable", "high demand", "overloaded"))
                if is_transient and attempt == 0:
                    time.sleep(1.5)
                    continue
                if any(k in msg for k in retryable_keywords):
                    break  # Move to next fallback model
                raise
    if last_exc:
        raise last_exc
    raise RuntimeError("利用可能なGeminiモデルが見つかりませんでした。")


def _prepare_image_bytes(image_bytes: bytes, max_edge: int = 1600) -> tuple[bytes, str]:
    """Fix EXIF rotation and resize receipt image for fast, accurate Vision OCR."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        elif img.mode == "L":
            img = img.convert("RGB")
        w, h = img.size
        if max(w, h) > max_edge:
            scale = max_edge / float(max(w, h))
            img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=88, optimize=True)
        return out.getvalue(), "image/jpeg"


def _coerce_date(date_str: str | None) -> date:
    if date_str:
        m = re.search(r"(\d{4})[-/年](\d{1,2})[-/月](\d{1,2})", str(date_str))
        if m:
            try:
                return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                pass
    return today_jst()


def _postprocess_extracted(raw: dict[str, Any], raw_text_fallback: str = "") -> dict[str, Any]:
    p_date = _coerce_date(raw.get("purchase_date"))
    store_raw = str(raw.get("store_name", "") or "").strip()
    store_norm = normalize_store_name(store_raw)

    items_out: list[dict[str, Any]] = []
    sum_subtotals = 0
    for item in raw.get("items", []) or []:
        name = str(item.get("item_name", "") or "").strip()
        if not name:
            continue
        cat, norm = classify_item(
            name,
            suggested_category=item.get("category"),
            suggested_normalized=item.get("normalized_name"),
        )
        try:
            qty = float(item.get("quantity", 1) or 1)
        except (TypeError, ValueError):
            qty = 1.0
        if qty <= 0:
            qty = 1.0
        try:
            unit_p = int(round(float(item.get("unit_price", 0) or 0)))
        except (TypeError, ValueError):
            unit_p = 0
        try:
            sub = int(round(float(item.get("subtotal", 0) or 0)))
        except (TypeError, ValueError):
            sub = 0
        if sub <= 0 and unit_p > 0:
            sub = int(round(unit_p * qty))
        if unit_p <= 0 and sub > 0:
            unit_p = int(round(sub / qty))

        sum_subtotals += max(sub, 0)
        items_out.append(
            {
                "item_name": name,
                "normalized_name": norm,
                "category": cat,
                "unit_price": max(unit_p, 0),
                "quantity": round(qty, 2),
                "subtotal": max(sub, 0),
            }
        )

    try:
        total_amount = int(round(float(raw.get("total_amount", 0) or 0)))
    except (TypeError, ValueError):
        total_amount = 0
    if total_amount <= 0 and sum_subtotals > 0:
        total_amount = sum_subtotals

    return {
        "purchase_date": p_date,
        "store_name": store_norm,
        "store_raw": store_raw or store_norm,
        "total_amount": max(total_amount, 0),
        "items": items_out,
        "raw_input_text": str(raw.get("summary_text") or raw_text_fallback or "").strip(),
    }


RECEIPT_EXTRACTION_PROMPT = """あなたは日本のスーパーマーケットのレシート解析の専門家です。
与えられたレシート画像またはテキストから、以下の情報を正確に抽出してJSONで返してください。

【ルール】
1. 支払総額（total_amount）は、日用品やレジ袋も含めたレシート最終支払総額（税込）をそのまま整数で抽出する（除外計算しない）。値引き・割引がある場合は総額に反映された最終支払額を使う。
2. 店舗名（store_name）は「万代」「グルメシティ」「コープこうべ」「イカリスーパー」など日本の店舗名を正確に読み取る。
3. 購入日（purchase_date）は YYYY-MM-DD 形式。西暦が2桁（例: 26/12/06）なら 2026-12-06 に補完する。年が書かれていない場合は現在年に補完する。
4. 購入品目（items）はすべての商品を漏れなく抽出し、以下で分類する:
   - daily_infra: ササミ、十割蕎麦、納豆、豆腐、仕込み用ミンチ（ひき肉）、鶏むね肉、もやし等のデイリーインフラ食材
   - weekend_treat: 鰻、刺身盛り、酒類（ビール・チューハイ・ワイン・日本酒等）、スイーツ・菓子・アイス、高級肉・寿司等のご褒美系
   - stock_watch: 卵、調味料全般（醤油・味噌・油・たれ・だし・チューブ類等）、野菜全般
   - general: 上記以外の一般食品・日用品
5. normalized_name には検索しやすい標準的な日本語品目名を入れる（例:「若鶏ササミ大パック」→「ササミ」、「赤玉ミックス10個」→「卵」、「山本かじの十割そば」→「十割蕎麦」）。
6. 金額はすべて整数（円）。"""


def parse_receipt_image(image_bytes: bytes) -> dict[str, Any]:
    """Extract structured receipt data from an uploaded photo using Gemini Vision."""
    from google.genai import types

    jpeg_bytes, mime_type = _prepare_image_bytes(image_bytes)
    client = _get_gemini_client()
    today_hint = today_jst().isoformat()

    response = _generate_content_resilient(
        client=client,
        contents=[
            types.Part.from_bytes(data=jpeg_bytes, mime_type=mime_type),
            f"{RECEIPT_EXTRACTION_PROMPT}\n参考: 本日の日付は {today_hint} です。",
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ExtractedReceiptSchema,
            temperature=0.1,
        ),
    )
    parsed = json.loads(response.text)
    result = _postprocess_extracted(parsed)
    result["parser_engine"] = "gemini_vision"
    return result


def parse_receipt_text(receipt_text: str) -> dict[str, Any]:
    """Extract structured receipt data from pasted text (Gemini first, smart regex fallback)."""
    cleaned_text = (receipt_text or "").strip()
    if not cleaned_text:
        raise ValueError("レシートテキストが空です。")

    if is_gemini_configured():
        try:
            from google.genai import types

            client = _get_gemini_client()
            today_hint = today_jst().isoformat()
            response = _generate_content_resilient(
                client=client,
                contents=f"{RECEIPT_EXTRACTION_PROMPT}\n参考: 本日の日付は {today_hint} です。\n\n--- レシートテキスト ---\n{cleaned_text}",
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ExtractedReceiptSchema,
                    temperature=0.1,
                ),
            )
            parsed = json.loads(response.text)
            result = _postprocess_extracted(parsed, raw_text_fallback=cleaned_text)
            result["parser_engine"] = "gemini_text"
            return result
        except Exception:
            pass

    result = fallback_parse_receipt_text(cleaned_text)
    result["parser_engine"] = "local_regex"
    return result


def _extract_yen_candidates(line: str) -> list[int]:
    """Extract plausible yen amounts from a normalized line, ignoring dates/times/counts/barcodes."""
    # Strip dates, times, phone numbers, and percentages first
    cleaned = re.sub(r"20\d{2}[/\-年.]\d{1,2}[/\-月.]\d{1,2}", " ", line)
    cleaned = re.sub(r"\d{1,2}:\d{2}(?::\d{2})?", " ", cleaned)
    cleaned = re.sub(r"\d{2,4}-\d{2,4}-\d{3,4}", " ", cleaned)
    cleaned = re.sub(r"\d+(?:\.\d+)?%", " ", cleaned)
    cleaned = re.sub(r"\d+\s*(?:点|個|本|袋|パック|g|kg|ml|L)", " ", cleaned, flags=re.IGNORECASE)

    amounts: list[int] = []
    # Prefer explicitly yen-marked numbers first
    for m in re.finditer(r"[¥￥]\s*([0-9][0-9,]{0,7})|([0-9][0-9,]{0,7})\s*円", cleaned):
        raw_num = m.group(1) or m.group(2)
        val = int(raw_num.replace(",", ""))
        if 1 <= val <= 500_000:
            amounts.append(val)
    if amounts:
        return amounts

    # Otherwise bare numbers (skip long barcode/receipt IDs >= 7 digits without commas)
    for m in re.finditer(r"(?<![\d-])([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{2,6})(?!\d)", cleaned):
        raw_num = m.group(1)
        val = int(raw_num.replace(",", ""))
        if 10 <= val <= 500_000:
            amounts.append(val)
    return amounts


def _is_pure_price_line(line: str) -> int | None:
    """Return price if a line is just a standalone price (common in iPhone/Google Lens OCR)."""
    s = line.strip()
    m = re.fullmatch(
        r"(?:[¥￥]\s*)?([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{2,6})\s*(?:円)?\s*[*※軽外内税込\(\)（）]*",
        s,
    )
    if not m:
        return None
    # Reject bare 4-digit years like 2026
    raw = m.group(1)
    if "," not in raw and not re.search(r"[¥￥円*※軽外内]", s):
        val = int(raw)
        if 1990 <= val <= 2035:
            return None
    val = int(raw.replace(",", ""))
    return val if 1 <= val <= 500_000 else None


def fallback_parse_receipt_text(receipt_text: str) -> dict[str, Any]:
    """Robust offline Japanese receipt parser supporting standard, OCR 2-line, and chat formats."""
    normalized_text = unicodedata.normalize("NFKC", receipt_text or "")
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in normalized_text.splitlines() if ln.strip()]
    today = today_jst()

    # 1. Detect date
    detected_date = today
    for ln in lines[:15]:
        m = re.search(r"(20\d{2})[/\-年.](\d{1,2})[/\-月.](\d{1,2})", ln)
        if m:
            try:
                detected_date = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                break
            except ValueError:
                pass
        m2 = re.search(r"(?<!\d)(\d{1,2})[/\-月](\d{1,2})日?(?!\d)", ln)
        if m2 and not re.search(r"円|¥|個|g|ml|%", ln):
            try:
                detected_date = date(today.year, int(m2.group(1)), int(m2.group(2)))
                break
            except ValueError:
                pass

    # 2. Detect store name (search whole text for known stores first, then top lines)
    store_raw = ""
    for ln in lines:
        norm = normalize_store_name(ln)
        if norm in ("万代", "グルメシティ", "コープこうべ", "イカリスーパー", "ライフ", "イオン", "業務スーパー", "コストコ"):
            store_raw = ln
            break
    if not store_raw:
        for ln in lines[:8]:
            if any(k in ln for k in ("スーパー", "マーケット", "マート", "ストア", "ドラッグ", "店")):
                store_raw = ln
                break
    if not store_raw and lines:
        if not re.search(r"\d{3,}", lines[0]) and len(lines[0]) <= 30:
            store_raw = lines[0]

    # 3. Detect total & line items (including 2-line OCR and inline formats)
    total_amount = 0
    items: list[dict[str, Any]] = []

    total_keywords_re = re.compile(
        r"(お買上(?:げ)?合計|税込合計|支払(?:い)?合計|お支払(?:い)?(?:金額|合計)?|ご請求(?:金額|額)?|合\s*計(?:金額)?|総\s*額|^計(?:\s|$|[:：\(]))"
    )
    meta_skip_re = re.compile(
        r"(小\s*計|外税|内税|消費税|対象額|8%|10%|軽減税率|お預り|お預かり|お釣|釣銭|クレジット|PayPay|電子マネー|バーコード|コード決済|現金|ポイント|会員|レジ|担当|領収書|電話|TEL|〒|住所|登録番号|T\d{13}|点数|買上点)"
    )

    i = 0
    while i < len(lines):
        ln = lines[i]

        # 0. Inline comma/space-separated chat note: "ササミ 680円、卵 238円、合計 5420円"
        inline_matches = list(
            re.finditer(
                r"([^\s、,，/・\d¥￥]{1,20}?)\s*(?:[¥￥]\s*([0-9,]+)|([0-9,]+)\s*円)",
                ln,
            )
        )
        if len(inline_matches) >= 2:
            for im in inline_matches:
                iname = im.group(1).strip()
                iprice = int((im.group(2) or im.group(3)).replace(",", ""))
                if total_keywords_re.search(iname):
                    total_amount = iprice
                elif not meta_skip_re.search(iname):
                    cat, norm = classify_item(iname)
                    items.append(
                        {
                            "item_name": iname,
                            "normalized_name": norm,
                            "category": cat,
                            "unit_price": iprice,
                            "quantity": 1.0,
                            "subtotal": iprice,
                        }
                    )
            i += 1
            continue

        # A. Explicit total line (amount on same line OR next 1-2 lines)
        if total_keywords_re.search(ln) and "小計" not in ln:
            cands = _extract_yen_candidates(ln)
            if cands:
                total_amount = cands[-1]
                i += 1
                continue
            # Look ahead 1-2 lines for OCR column split ("合計" -> "\n¥5,420")
            for offset in (1, 2):
                if i + offset < len(lines):
                    nxt_price = _is_pure_price_line(lines[i + offset])
                    if nxt_price is not None:
                        total_amount = nxt_price
                        i += offset + 1
                        break
            else:
                i += 1
            continue

        if meta_skip_re.search(ln):
            i += 1
            continue

        # B. Single-line item: "<name> [xQty] [¥]<price>[円]"
        m_item = re.match(
            r"^(.+?)\s+(?:[x×\*]\s*(\d+(?:\.\d+)?)\s+)?[¥￥]?\s*([0-9]{1,3}(?:,[0-9]{3})+|[0-9]{2,6})\s*円?\s*[*※軽外内税込]*$",
            ln,
        )
        if not m_item:
            # Also handle no-space Japanese item + price like "卵238円" or "ササミ¥680"
            m_item = re.match(
                r"^([^\d¥￥]{1,}?)\s*(?:[x×\*]\s*(\d+(?:\.\d+)?)\s*)?(?:[¥￥]\s*([0-9,]+)|([0-9,]+)\s*円)\s*[*※軽外内税込]*$",
                ln,
            )
            if m_item:
                name_g = m_item.group(1)
                qty_g = m_item.group(2)
                price_g = m_item.group(3) or m_item.group(4)
            else:
                name_g = qty_g = price_g = None
        else:
            name_g = m_item.group(1)
            qty_g = m_item.group(2)
            price_g = m_item.group(3)

        if name_g and price_g:
            name = name_g.strip(" ・　-•:：")
            qty = float(qty_g) if qty_g else 1.0
            price = int(price_g.replace(",", ""))
            if name and 1 <= price <= 300_000 and not re.fullmatch(r"[\d/\-:年月日\(\)（）]+", name):
                m_qty_in_name = re.search(r"[x×\*]\s*(\d+(?:\.\d+)?)\s*$", name)
                if m_qty_in_name and not qty_g:
                    qty = float(m_qty_in_name.group(1))
                    name = name[: m_qty_in_name.start()].strip()
                unit_p = int(round(price / qty)) if qty > 0 else price
                cat, norm = classify_item(name)
                items.append(
                    {
                        "item_name": name,
                        "normalized_name": norm,
                        "category": cat,
                        "unit_price": unit_p,
                        "quantity": round(qty, 2),
                        "subtotal": price,
                    }
                )
                i += 1
                continue

        # C. Two-line OCR split: current line is item name, next line is pure price
        if i + 1 < len(lines) and _is_pure_price_line(ln) is None:
            nxt_price = _is_pure_price_line(lines[i + 1])
            if nxt_price is not None and not re.fullmatch(r"[\d/\-:年月日\(\)（）]+", ln) and len(ln) <= 45:
                name = ln.strip(" ・　-•:：")
                if name and not meta_skip_re.search(name) and name != store_raw:
                    cat, norm = classify_item(name)
                    items.append(
                        {
                            "item_name": name,
                            "normalized_name": norm,
                            "category": cat,
                            "unit_price": nxt_price,
                            "quantity": 1.0,
                            "subtotal": nxt_price,
                        }
                    )
                    i += 2
                    continue

        i += 1

    # 4. Final fallback for total_amount if explicit total line wasn't matched
    if total_amount == 0 and items:
        total_amount = sum(it["subtotal"] for it in items)

    if total_amount == 0:
        # Last resort: scan all explicit yen amounts across entire text and pick largest
        all_yen: list[int] = []
        for ln in lines:
            if not re.search(r"(お預|お釣|釣銭|ポイント|残高)", ln):
                all_yen.extend(_extract_yen_candidates(ln))
        if all_yen:
            total_amount = max(all_yen)

    return _postprocess_extracted(
        {
            "purchase_date": detected_date.isoformat(),
            "store_name": store_raw or "その他",
            "total_amount": total_amount,
            "items": items,
            "summary_text": receipt_text,
        },
        raw_text_fallback=receipt_text,
    )


# ---------------------------------------------------------------------------
# Deterministic Audit Context Builder
# ---------------------------------------------------------------------------
def build_audit_facts(
    purchase_date: date,
    store_name: str,
    total_amount: int,
    recorded_by: str,
    items: list[dict[str, Any]],
    cycle_progress: CycleProgress,
    cycle_receipts: list[dict[str, Any]],
    recent_items: list[dict[str, Any]],
    exclude_receipt_id: str | None = None,
) -> dict[str, Any]:
    """Pre-compute exact audit signals in Python so LLM never hallucinates facts."""
    weekday_ja = WEEKDAY_NAMES_JA[purchase_date.weekday()]
    weekday_visit = is_weekday_contact(purchase_date)

    # Count weekday visits in this cycle (including current receipt)
    existing_weekday_visits = sum(
        1
        for r in cycle_receipts
        if r.get("id") != exclude_receipt_id and bool(r.get("is_weekday_visit"))
    )
    total_weekday_visits = existing_weekday_visits + (1 if weekday_visit else 0)

    # Categorize current receipt items
    infra_items = [it for it in items if it.get("category") == "daily_infra"]
    treat_items = [it for it in items if it.get("category") == "weekend_treat"]
    stock_items = [it for it in items if it.get("category") == "stock_watch"]

    infra_total = sum(int(it.get("subtotal", 0) or 0) for it in infra_items)
    treat_total = sum(int(it.get("subtotal", 0) or 0) for it in treat_items)

    # Check duplicate sweets within this receipt
    sweet_items = [it for it in treat_items if it.get("normalized_name") == "スイーツ"]

    # Detect duplicate / overstock buying against recent 14 days history (across all family members)
    duplicates: list[dict[str, Any]] = []
    seen_dup_keys: set[str] = set()
    for cur in stock_items:
        cur_norm = str(cur.get("normalized_name", "") or "").strip()
        cur_name = str(cur.get("item_name", "") or "").strip()
        if not cur_norm:
            continue
        for past in recent_items:
            if exclude_receipt_id and past.get("receipt_id") == exclude_receipt_id:
                continue
            past_norm = str(past.get("normalized_name", "") or "").strip()
            past_name = str(past.get("item_name", "") or "").strip()
            if not past_norm:
                continue
            try:
                past_date = datetime.strptime(str(past.get("purchase_date", ""))[:10], "%Y-%m-%d").date()
            except ValueError:
                continue
            days_ago = (purchase_date - past_date).days
            if days_ago < 0 or days_ago > 14:
                continue

            is_match = (
                cur_norm == past_norm
                or (len(cur_norm) >= 2 and (cur_norm in past_name or past_norm in cur_name))
            )
            if is_match:
                key = f"{cur_norm}:{past.get('purchase_date')}"
                if key not in seen_dup_keys:
                    seen_dup_keys.add(key)
                    duplicates.append(
                        {
                            "item": cur_norm,
                            "current_item_name": cur_name,
                            "past_item_name": past_name,
                            "days_ago": days_ago,
                            "past_date": past_date.isoformat(),
                            "past_store": past.get("store_name", ""),
                            "past_recorded_by": past.get("recorded_by", ""),
                        }
                    )
                break

    return {
        "purchase_date": purchase_date.isoformat(),
        "weekday_ja": weekday_ja,
        "is_weekday_visit": weekday_visit,
        "cycle_weekday_visits": total_weekday_visits,
        "store_name": store_name,
        "total_amount": total_amount,
        "recorded_by": recorded_by,
        "cycle_label": cycle_progress.label,
        "cycle_budget": cycle_progress.budget,
        "cycle_spent": cycle_progress.total_spent,
        "remaining_luxury_budget": cycle_progress.remaining_budget,
        "burn_rate_pct": cycle_progress.burn_rate_pct,
        "ideal_rate_pct": cycle_progress.ideal_rate_pct,
        "remaining_days": cycle_progress.remaining_days,
        "status_label": cycle_progress.status_label,
        "infra_items": [{"name": it["normalized_name"], "subtotal": it["subtotal"]} for it in infra_items],
        "infra_total": infra_total,
        "treat_items": [{"name": it["item_name"], "type": it["normalized_name"], "subtotal": it["subtotal"]} for it in treat_items],
        "treat_total": treat_total,
        "duplicate_sweets_count": len(sweet_items),
        "stock_duplicates": duplicates,
        "item_count": len(items),
    }


# ---------------------------------------------------------------------------
# AI Cost Auditor 「レッツ豪華外食✨️」
# ---------------------------------------------------------------------------
AUDITOR_SYSTEM_PROMPT = """あなたは4人家族（共働き・平日調理リソースゼロ・週末まとめ買い＆冷凍仕込み前提）の専属コスト監査官「レッツ豪華外食✨️」です。
至上命題は「月予算10万円（毎月10日締め）の中で食費を最適化し、月末の豪華外食確定枠を最大化すること」です。

【トーン＆マナー（厳守）】
- ビジネスカジュアルかつスマート。関西のスーパー事情（万代・グルメシティ・コープこうべ・イカリスーパー等）も理解したプロの監査官。
- 長文・説教・レシピ提案・おべんちゃらは完全禁止。要点のみ短く鋭く出力する。
- 事実データ（JSON）にない品目や数値を捏造しない。

【監査ロジック】
1. 平日（月〜木）の店舗接触（買い足し）は厳しく指摘する（is_weekday_visit が true なら必ず「アカンとこ」で言及）。
2. 卵・調味料・野菜のダブり買い／過剰ストック（stock_duplicates に該当あり）を鋭く指摘する。家族間のダブりなら誰と被ったかも簡潔に触れる。
3. 週末ご褒美枠（鰻・刺身盛り・酒類・スイーツ重複など treat_items）の高止まりや重複をチェックする。
4. デイリーインフラ（ササミ、十割蕎麦、納豆、豆腐、仕込み用ミンチ等 infra_items）のまとめ買いは高く評価する。

【出力フォーマット（JSON）】
- progress_eval: 進捗評価（1行のみ・50文字以内。残予算＝豪華外食枠やペースに言及）
- good_points: 「いいとこ」（1〜2点の配列。各項目35文字以内の短文）
- bad_points: 「アカンとこ」（1〜2点の配列。各項目42文字以内の短文。問題が本当に無ければ「特段のムダ買いなし。規律維持。」等の1点のみ）
- next_action: 「豪華外食枠を最大化する次の一手」（2〜3行・具体的アクションのみ。レシピ提案禁止）"""


def generate_audit_report(facts: dict[str, Any]) -> dict[str, Any]:
    """Generate audit report from Gemini (or deterministic rule-based fallback)."""
    if is_gemini_configured():
        try:
            from google.genai import types

            client = _get_gemini_client()
            user_prompt = (
                "以下の確定監査データをもとに、専属コスト監査官「レッツ豪華外食✨️」として"
                "短く鋭い監査レポートをJSONで出力してください。\n\n"
                f"```json\n{json.dumps(facts, ensure_ascii=False, indent=2)}\n```"
            )
            response = _generate_content_resilient(
                client=client,
                contents=user_prompt,
                config=types.GenerateContentConfig(
                    system_instruction=AUDITOR_SYSTEM_PROMPT,
                    response_mime_type="application/json",
                    response_schema=AuditReportSchema,
                    temperature=0.3,
                ),
            )
            parsed = json.loads(response.text)
            return {
                "progress_eval": str(parsed.get("progress_eval", "")).strip(),
                "good_points": [str(x).strip() for x in (parsed.get("good_points") or []) if str(x).strip()][:2],
                "bad_points": [str(x).strip() for x in (parsed.get("bad_points") or []) if str(x).strip()][:2],
                "next_action": str(parsed.get("next_action", "")).strip(),
                "engine": "gemini",
            }
        except Exception:
            pass

    return generate_rule_based_audit(facts)


def generate_rule_based_audit(facts: dict[str, Any]) -> dict[str, Any]:
    """Smart, persona-faithful fallback auditor when Gemini API key is not configured."""
    rem = int(facts["remaining_luxury_budget"])
    burn = float(facts["burn_rate_pct"])
    ideal = float(facts["ideal_rate_pct"])
    status = facts["status_label"]
    rem_days = int(facts["remaining_days"])

    if rem < 0:
        progress = f"【{status}】予算¥{abs(rem):,}超過。外食枠ゼロ、今月は即座に防衛モードへ。"
    elif status == "警戒":
        progress = f"【{status}】消化率{burn:.1f}%（理想{ideal:.1f}%）。現時点の外食枠は¥{rem:,}、引き締め要。"
    else:
        progress = f"【{status}】消化率{burn:.1f}%で良好。豪華外食枠¥{rem:,}をキープ中（残{rem_days}日）。"

    good: list[str] = []
    if facts["infra_items"]:
        names = "・".join(dict.fromkeys(x["name"] for x in facts["infra_items"]))
        good.append(f"インフラ枠（{names}）を計画的に確保（計¥{facts['infra_total']:,}）。")
    if not facts["is_weekday_visit"]:
        good.append(f"{facts['weekday_ja']}曜の週末まとめ買い運用を遵守。")
    if facts["treat_total"] == 0 and len(good) < 2:
        good.append("ご褒美枠の出費ゼロで外食予算をしっかり温存。")
    if not good:
        good.append(f"レシート即登録で支出¥{facts['total_amount']:,}をリアルタイム可視化。")

    bad: list[str] = []
    if facts["is_weekday_visit"]:
        bad.append(
            f"平日（{facts['weekday_ja']}曜）の店舗接触を検知（今期{facts['cycle_weekday_visits']}回目）。ついで買いの温床。"
        )
    if facts["stock_duplicates"]:
        d0 = facts["stock_duplicates"][0]
        who = f"({d0['past_recorded_by']})" if d0.get("past_recorded_by") else ""
        bad.append(f"「{d0['item']}」が{d0['days_ago']}日前{who}の購入分とダブり。在庫確認漏れ。")
    if facts["duplicate_sweets_count"] >= 2 and len(bad) < 2:
        bad.append(f"スイーツ類が{facts['duplicate_sweets_count']}品重複。ご褒美枠（¥{facts['treat_total']:,}）が膨張。")
    elif facts["treat_total"] >= 2500 and len(bad) < 2:
        t_names = "・".join(dict.fromkeys(x["type"] for x in facts["treat_items"]))
        bad.append(f"週末ご褒美枠（{t_names}）が¥{facts['treat_total']:,}と高止まり。")
    if not bad:
        bad.append("目立ったムダ買い・重複なし。この規律を継続。")

    actions: list[str] = []
    if facts["is_weekday_visit"]:
        actions.append("次週は月〜木の店舗立寄りゼロを徹底し、不足品は冷凍ストックで乗り切る。")
    elif facts["stock_duplicates"]:
        dup_item = facts["stock_duplicates"][0]["item"]
        actions.append(f"買い物前に「在庫サーチ」で{dup_item}・調味料の最終購入日を10秒チェック。")
    if facts["treat_total"] >= 2000:
        actions.append("週末ご褒美は「1カテゴリー1品・合計1,500円以内」に上限設定して外食枠へ回す。")
    if rem > 0 and rem_days > 0:
        daily_allow = int(rem / max(rem_days, 1))
        actions.append(f"残り{rem_days}日を週1回まとめ買いに集約し、外食枠¥{max(rem - int(rem * 0.25), 10000):,}以上を確定させる（日割目安¥{daily_allow:,}）。")
    else:
        actions.append("10日締めまで冷凍庫・乾物の在庫一掃に集中し、新規買い出しを最小限に抑える。")

    return {
        "progress_eval": progress,
        "good_points": good[:2],
        "bad_points": bad[:2],
        "next_action": "\n".join(actions[:2]),
        "engine": "rule_based",
    }
