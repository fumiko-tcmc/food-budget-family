"""Sample realistic family receipts seeder for instant preview & testing."""

from __future__ import annotations

from datetime import date, timedelta

from ai_service import build_audit_facts, generate_rule_based_audit
from config import CLOSING_DAY, DEFAULT_MONTHLY_BUDGET
from cycle_utils import calculate_cycle_progress, get_cycle_key_for_date, today_jst
from db import BaseRepository


def seed_demo_data(repo: BaseRepository, reference_date: date | None = None) -> int:
    """Populate realistic multi-month receipts for a 4-person Kansai family.

    Returns the number of receipts created.
    """
    ref = reference_date or today_jst()

    # Build dates relative to current date so current cycle and past 2 cycles look rich
    samples = [
        # --- 2 cycles ago (~65..40 days ago) ---
        {
            "days_ago": 62,
            "store": "万代",
            "recorded_by": "パパ",
            "total": 24800,
            "items": [
                {"item_name": "若鶏ササミ大パック", "unit_price": 680, "quantity": 2, "subtotal": 1360},
                {"item_name": "豚合挽きミンチ特盛", "unit_price": 980, "quantity": 2, "subtotal": 1960},
                {"item_name": "山本かじの十割そば", "unit_price": 328, "quantity": 4, "subtotal": 1312},
                {"item_name": "極小粒納豆 3P", "unit_price": 98, "quantity": 4, "subtotal": 392},
                {"item_name": "絹ごし豆腐 3P", "unit_price": 118, "quantity": 3, "subtotal": 354},
                {"item_name": "赤玉ミックス卵 10個", "unit_price": 218, "quantity": 2, "subtotal": 436},
                {"item_name": "キャベツ 1玉", "unit_price": 198, "quantity": 1, "subtotal": 198},
                {"item_name": "玉ねぎ ネット", "unit_price": 298, "quantity": 1, "subtotal": 298},
            ],
        },
        {
            "days_ago": 55,
            "store": "コープこうべ",
            "recorded_by": "ママ",
            "total": 26500,
            "items": [
                {"item_name": "コープ 納豆 3P", "unit_price": 108, "quantity": 3, "subtotal": 324},
                {"item_name": "国産鶏ササミ", "unit_price": 498, "quantity": 2, "subtotal": 996},
                {"item_name": "本鮪入りお造り盛り合わせ", "unit_price": 1580, "quantity": 1, "subtotal": 1580},
                {"item_name": "キリン一番搾り 6缶", "unit_price": 1280, "quantity": 1, "subtotal": 1280},
            ],
        },
        {
            "days_ago": 48,
            "store": "グルメシティ",
            "recorded_by": "パパ",
            "total": 29200,
            "items": [
                {"item_name": "十割蕎麦 乾麺", "unit_price": 298, "quantity": 3, "subtotal": 894},
                {"item_name": "木綿豆腐", "unit_price": 88, "quantity": 4, "subtotal": 352},
                {"item_name": "赤玉卵 10個", "unit_price": 228, "quantity": 2, "subtotal": 456},
            ],
        },
        # --- Previous cycle (~35..15 days ago) ---
        {
            "days_ago": 34,
            "store": "万代",
            "recorded_by": "パパ",
            "total": 27400,
            "items": [
                {"item_name": "若鶏ササミ ジャンボパック", "unit_price": 650, "quantity": 2, "subtotal": 1300},
                {"item_name": "仕込み用 合挽ミンチ", "unit_price": 890, "quantity": 2, "subtotal": 1780},
                {"item_name": "十割蕎麦 200g", "unit_price": 278, "quantity": 4, "subtotal": 1112},
                {"item_name": "おかめ納豆", "unit_price": 95, "quantity": 4, "subtotal": 380},
                {"item_name": "赤玉卵 10個", "unit_price": 198, "quantity": 2, "subtotal": 396},
            ],
        },
        {
            "days_ago": 27,
            "store": "イカリスーパー",
            "recorded_by": "ママ",
            "total": 23600,
            "items": [
                {"item_name": "国産うなぎ蒲焼", "unit_price": 2480, "quantity": 1, "subtotal": 2480},
                {"item_name": "いかり特製プリン", "unit_price": 380, "quantity": 4, "subtotal": 1520},
                {"item_name": "赤ワイン ボトル", "unit_price": 1680, "quantity": 1, "subtotal": 1680},
                {"item_name": "丸大豆醤油 1L", "unit_price": 420, "quantity": 1, "subtotal": 420},
            ],
        },
        {
            "days_ago": 20,
            "store": "コープこうべ",
            "recorded_by": "パパ",
            "total": 25800,
            "items": [
                {"item_name": "コープ 充填豆腐", "unit_price": 128, "quantity": 4, "subtotal": 512},
                {"item_name": "豚ミンチ 大パック", "unit_price": 780, "quantity": 2, "subtotal": 1560},
                {"item_name": "キャベツ", "unit_price": 218, "quantity": 1, "subtotal": 218},
                {"item_name": "ブロッコリー", "unit_price": 198, "quantity": 2, "subtotal": 396},
            ],
        },
        # --- Current cycle (recent) ---
        {
            "days_ago": 14,
            "store": "万代",
            "recorded_by": "パパ",
            "total": 18900,
            "items": [
                {"item_name": "若鶏ササミ大パック", "unit_price": 648, "quantity": 2, "subtotal": 1296},
                {"item_name": "十割蕎麦 乾麺", "unit_price": 298, "quantity": 4, "subtotal": 1192},
                {"item_name": "おかめ納豆 3P", "unit_price": 98, "quantity": 4, "subtotal": 392},
                {"item_name": "木綿豆腐", "unit_price": 78, "quantity": 4, "subtotal": 312},
                {"item_name": "仕込み用 鶏ミンチ", "unit_price": 580, "quantity": 2, "subtotal": 1160},
                {"item_name": "赤玉卵 10個", "unit_price": 228, "quantity": 2, "subtotal": 456},
                {"item_name": "ごま油 400g", "unit_price": 498, "quantity": 1, "subtotal": 498},
            ],
        },
        {
            "days_ago": 7,
            "store": "コープこうべ",
            "recorded_by": "ママ",
            "total": 21400,
            "items": [
                {"item_name": "コープ 若鶏ササミ", "unit_price": 520, "quantity": 2, "subtotal": 1040},
                {"item_name": "合挽ミンチ", "unit_price": 880, "quantity": 2, "subtotal": 1760},
                {"item_name": "刺身盛り合わせ 4種", "unit_price": 1480, "quantity": 1, "subtotal": 1480},
                {"item_name": "スーパードライ 6缶", "unit_price": 1260, "quantity": 1, "subtotal": 1260},
                {"item_name": "ミックス卵 10個", "unit_price": 238, "quantity": 1, "subtotal": 238},
                {"item_name": "人参 3本袋", "unit_price": 178, "quantity": 1, "subtotal": 178},
            ],
        },
        {
            "days_ago": 2,
            "store": "グルメシティ",
            "recorded_by": "パパ",
            "total": 16900,
            "items": [
                {"item_name": "十割蕎麦 200g", "unit_price": 288, "quantity": 3, "subtotal": 864},
                {"item_name": "絹ごし豆腐", "unit_price": 88, "quantity": 4, "subtotal": 352},
                {"item_name": "極小粒納豆", "unit_price": 98, "quantity": 4, "subtotal": 392},
                {"item_name": "赤玉卵 10個", "unit_price": 248, "quantity": 1, "subtotal": 248},
                {"item_name": "シュークリーム", "unit_price": 148, "quantity": 2, "subtotal": 296},
                {"item_name": "ロールケーキ", "unit_price": 498, "quantity": 1, "subtotal": 498},
            ],
        },
    ]

    created = 0
    # Insert chronologically so audit facts & duplicate checks are realistic
    for sample in samples:
        p_date = ref - timedelta(days=sample["days_ago"])
        cycle_key = get_cycle_key_for_date(p_date, CLOSING_DAY)
        existing_cycle_receipts = repo.list_receipts(cycle_key=cycle_key)
        spent_after = sum(int(r["total_amount"]) for r in existing_cycle_receipts) + sample["total"]
        budget_info = repo.get_cycle_budget(cycle_key)
        prog = calculate_cycle_progress(
            cycle_key=cycle_key,
            total_spent=spent_after,
            budget=int(budget_info.get("budget_amount", DEFAULT_MONTHLY_BUDGET)),
            as_of=p_date,
        )
        recent_items = repo.list_recent_items(days=14, reference_date=p_date)
        from config import classify_item

        enriched_items = []
        for it in sample["items"]:
            cat, norm = classify_item(it["item_name"])
            enriched_items.append({**it, "category": cat, "normalized_name": norm})

        facts = build_audit_facts(
            purchase_date=p_date,
            store_name=sample["store"],
            total_amount=sample["total"],
            recorded_by=sample["recorded_by"],
            items=enriched_items,
            cycle_progress=prog,
            cycle_receipts=existing_cycle_receipts,
            recent_items=recent_items,
        )
        audit = generate_rule_based_audit(facts)
        repo.create_receipt(
            purchase_date=p_date,
            store_name=sample["store"],
            total_amount=sample["total"],
            recorded_by=sample["recorded_by"],
            items=enriched_items,
            input_type="text",
            store_raw=sample["store"],
            raw_input_text="デモデータ",
            audit=audit,
        )
        created += 1

    return created
