"""レッツ豪華外食✨️ - Family Food Expense & AI Cost Auditor Web App."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd
import streamlit as st

from ai_service import (
    build_audit_facts,
    generate_audit_report,
    is_gemini_configured,
    parse_receipt_image,
    parse_receipt_text,
)
from charts import (
    build_cycle_pace_chart,
    build_item_price_trend_chart,
    build_monthly_surplus_chart,
    build_store_share_chart,
    build_weekday_chart,
)
from config import (
    APP_SUBTITLE,
    APP_TITLE,
    CATEGORY_LABELS,
    CATEGORY_SHORT_LABELS,
    CLOSING_DAY,
    DEFAULT_FAMILY_MEMBERS,
    DEFAULT_MONTHLY_BUDGET,
    DEFAULT_QUICK_SEARCH_TAGS,
    KNOWN_STORES,
    WEEKDAY_NAMES_JA,
    get_secret,
    normalize_store_name,
    save_local_secret,
)
from cycle_utils import (
    CycleProgress,
    calculate_cycle_progress,
    format_cycle_label,
    format_date_with_weekday,
    get_cycle_key_for_date,
    list_recent_cycle_keys,
    today_jst,
)
from db import (
    DEFAULT_SQLITE_PATH,
    BaseRepository,
    SQLiteRepository,
    SupabaseRepository,
    get_repository,
    migrate_sqlite_to_supabase,
)
from seed_demo import seed_demo_data

st.set_page_config(
    page_title=APP_TITLE,
    page_icon="🍽️",
    layout="wide",
    initial_sidebar_state="collapsed",
)


# ---------------------------------------------------------------------------
# Custom CSS (Responsive Mobile + PC, Positive & High-Visibility Palette)
# ---------------------------------------------------------------------------
CUSTOM_CSS = """
<style>
.block-container {
    padding-top: 4.2rem !important;
    padding-bottom: 3rem;
    max-width: 1120px;
}

header[data-testid="stHeader"] {
    background: rgba(248, 250, 252, 0.92);
    backdrop-filter: blur(6px);
}

/* Header */
.app-topbar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 0.75rem;
}
.app-brand {
    font-size: 1.45rem;
    font-weight: 800;
    color: #0F172A;
    letter-spacing: -0.02em;
}
.app-badge {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.78rem;
    font-weight: 600;
    padding: 4px 10px;
    border-radius: 999px;
}
.badge-cloud { background: #CCFBF1; color: #115E59; border: 1px solid #99F6E4; }
.badge-local { background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A; }

/* Hero Dashboard Card */
.hero-card {
    border-radius: 18px;
    padding: 1.35rem 1.5rem;
    color: #FFFFFF;
    margin-bottom: 1rem;
    box-shadow: 0 10px 25px -8px rgba(15, 23, 42, 0.22);
}
.hero-good {
    background: linear-gradient(135deg, #0F766E 0%, #0D9488 55%, #D97706 100%);
}
.hero-warn {
    background: linear-gradient(135deg, #B45309 0%, #D97706 60%, #EA580C 100%);
}
.hero-over {
    background: linear-gradient(135deg, #991B1B 0%, #DC2626 65%, #EF4444 100%);
}
.hero-top-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
}
.hero-kicker {
    font-size: 0.9rem;
    font-weight: 700;
    opacity: 0.95;
    letter-spacing: 0.02em;
}
.status-pill {
    background: rgba(255, 255, 255, 0.22);
    backdrop-filter: blur(4px);
    border: 1px solid rgba(255, 255, 255, 0.45);
    padding: 4px 12px;
    border-radius: 999px;
    font-weight: 800;
    font-size: 0.85rem;
}
.hero-amount {
    font-size: clamp(2.1rem, 6vw, 3.1rem);
    font-weight: 900;
    line-height: 1.15;
    margin: 0.35rem 0 0.5rem 0;
    letter-spacing: -0.03em;
}
.hero-sub {
    font-size: 0.92rem;
    opacity: 0.94;
    margin-bottom: 0.75rem;
}

/* Custom progress bar with ideal pace marker */
.pace-bar-wrap {
    position: relative;
    width: 100%;
    height: 14px;
    background: rgba(255, 255, 255, 0.28);
    border-radius: 999px;
    overflow: visible;
    margin: 0.4rem 0 0.7rem 0;
}
.pace-bar-fill {
    height: 100%;
    border-radius: 999px;
    background: #FFFFFF;
    transition: width 0.3s ease;
}
.pace-ideal-marker {
    position: absolute;
    top: -5px;
    width: 3px;
    height: 24px;
    background: #FEF08A;
    border-radius: 2px;
    box-shadow: 0 0 6px rgba(0,0,0,0.45);
}
.hero-metrics-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
    margin-top: 0.75rem;
}
.hero-mini-box {
    background: rgba(15, 23, 42, 0.18);
    border-radius: 10px;
    padding: 0.55rem 0.7rem;
}
.hero-mini-label {
    font-size: 0.72rem;
    opacity: 0.88;
}
.hero-mini-val {
    font-size: 1.02rem;
    font-weight: 800;
}

/* Audit Report Card */
.audit-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-left: 5px solid #0F766E;
    border-radius: 14px;
    padding: 1.15rem 1.25rem;
    box-shadow: 0 4px 14px -4px rgba(15, 23, 42, 0.08);
    margin: 0.6rem 0 1rem 0;
}
.audit-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 6px;
    margin-bottom: 0.65rem;
}
.audit-title {
    font-size: 1.05rem;
    font-weight: 800;
    color: #0F172A;
}
.audit-meta {
    font-size: 0.8rem;
    color: #475569;
    font-weight: 600;
}
.audit-progress-box {
    background: #F0FDFA;
    border: 1px solid #CCFBF1;
    color: #115E59;
    border-radius: 10px;
    padding: 0.6rem 0.85rem;
    font-weight: 700;
    font-size: 0.94rem;
    margin-bottom: 0.8rem;
}
.audit-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    margin-bottom: 0.8rem;
}
.audit-good-box {
    background: #F0FDF4;
    border: 1px solid #BBF7D0;
    border-radius: 10px;
    padding: 0.7rem 0.85rem;
}
.audit-bad-box {
    background: #FEF2F2;
    border: 1px solid #FECACA;
    border-radius: 10px;
    padding: 0.7rem 0.85rem;
}
.audit-sec-title {
    font-size: 0.84rem;
    font-weight: 800;
    margin-bottom: 0.35rem;
}
.audit-list {
    margin: 0;
    padding-left: 1.1rem;
    font-size: 0.88rem;
    line-height: 1.5;
    color: #1E293B;
}
.audit-next-box {
    background: #FFFBEB;
    border: 1px solid #FDE68A;
    border-radius: 10px;
    padding: 0.75rem 0.9rem;
    font-size: 0.9rem;
    line-height: 1.55;
    color: #78350F;
}

/* Search summary cards */
.kpi-card {
    background: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
    padding: 0.85rem 1rem;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
}
.kpi-label { font-size: 0.78rem; color: #64748B; font-weight: 600; }
.kpi-val { font-size: 1.25rem; font-weight: 800; color: #0F172A; margin-top: 2px; }
.kpi-sub { font-size: 0.78rem; color: #475569; margin-top: 2px; }

/* Responsive tweaks for mobile */
@media (max-width: 640px) {
    .hero-metrics-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .audit-grid {
        grid-template-columns: 1fr;
    }
    .hero-card {
        padding: 1.05rem 1.1rem;
    }
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Helpers & Session Initialization
# ---------------------------------------------------------------------------
def _get_repo() -> BaseRepository:
    if "repo" not in st.session_state:
        repo, warn = get_repository()
        st.session_state["repo"] = repo
        st.session_state["repo_warning"] = warn
    return st.session_state["repo"]


def _check_auth() -> None:
    app_password = get_secret("APP_PASSWORD")
    if not app_password:
        st.session_state["authenticated"] = True
        return
    if st.session_state.get("authenticated"):
        return

    st.markdown(f"<div class='app-brand'>🍽️ {APP_TITLE}</div>", unsafe_allow_html=True)
    st.caption(APP_SUBTITLE)
    st.info("家族共有アプリのため、合言葉を入力してログインしてください。")
    with st.form("family_login_form", clear_on_submit=False):
        pw = st.text_input("家族の合言葉（パスワード）", type="password", placeholder="合言葉を入力")
        submitted = st.form_submit_button("🔓 ログイン", type="primary", width="stretch")
        if submitted:
            if pw == app_password:
                st.session_state["authenticated"] = True
                st.rerun()
            else:
                st.error("合言葉が違います。もう一度確認してください。")
    st.stop()


def _render_hero_card(progress: CycleProgress, cycle_receipts: list[dict[str, Any]]) -> None:
    css_cls = {
        "good": "hero-good",
        "warn": "hero-warn",
        "over": "hero-over",
    }.get(progress.status_code, "hero-good")
    status_icon = {"good": "🟢", "warn": "🟡", "over": "🔴"}.get(progress.status_code, "🟢")
    weekday_visits = sum(1 for r in cycle_receipts if r.get("is_weekday_visit"))

    bar_width = min(max(progress.burn_rate_pct, 0.0), 100.0)
    ideal_pos = min(max(progress.ideal_rate_pct, 0.0), 100.0)

    if progress.remaining_budget >= 0:
        hero_main = f"¥{progress.remaining_budget:,}"
        hero_kicker = "✨ 現時点の「豪華外食」確定枠（予算残高）"
    else:
        hero_main = f"-¥{abs(progress.remaining_budget):,}"
        hero_kicker = "🚨 予算オーバー（豪華外食枠 ¥0）"

    pace_diff_sign = "+" if progress.pace_diff > 0 else ""
    pace_diff_text = f"理想比 {pace_diff_sign}¥{progress.pace_diff:,}"

    st.markdown(
        f"""
        <div class="hero-card {css_cls}">
            <div class="hero-top-row">
                <div class="hero-kicker">{hero_kicker}</div>
                <div class="status-pill">{status_icon} {progress.status_label}（{pace_diff_text}）</div>
            </div>
            <div class="hero-amount">{hero_main}</div>
            <div class="hero-sub">
                累計支出 <b>¥{progress.total_spent:,}</b> ／ 予算 ¥{progress.budget:,}
                （消化率 <b>{progress.burn_rate_pct:.1f}%</b> ｜ 理想ペース {progress.ideal_rate_pct:.1f}%）
            </div>
            <div class="pace-bar-wrap" title="白バー：実消化率 / 黄マーカー：理想消化ペース">
                <div class="pace-bar-fill" style="width: {bar_width}%;"></div>
                <div class="pace-ideal-marker" style="left: calc({ideal_pos}% - 1.5px);"></div>
            </div>
            <div class="hero-metrics-grid">
                <div class="hero-mini-box">
                    <div class="hero-mini-label">対象サイクル</div>
                    <div class="hero-mini-val">{progress.start_date.month}/{progress.start_date.day}〜{progress.end_date.month}/{progress.end_date.day}</div>
                </div>
                <div class="hero-mini-box">
                    <div class="hero-mini-label">締め日まで</div>
                    <div class="hero-mini-val">{"締め済み" if progress.is_closed else f"あと {progress.remaining_days} 日"}</div>
                </div>
                <div class="hero-mini-box">
                    <div class="hero-mini-label">登録レシート</div>
                    <div class="hero-mini-val">{len(cycle_receipts)} 件</div>
                </div>
                <div class="hero-mini-box">
                    <div class="hero-mini-label">平日接触（月〜木）</div>
                    <div class="hero-mini-val">{weekday_visits} 回</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_audit_card(receipt: dict[str, Any], heading_prefix: str = "🕶️ AIコスト監査官「レッツ豪華外食✨️」") -> None:
    p_date = date.fromisoformat(str(receipt["purchase_date"])[:10])
    d_label = format_date_with_weekday(p_date)
    weekday_tag = "⚠️ 平日接触" if receipt.get("is_weekday_visit") else "🟢 週末枠"
    good_html = "".join(f"<li>{g}</li>" for g in (receipt.get("audit_good") or ["記録完了"]))
    bad_html = "".join(f"<li>{b}</li>" for b in (receipt.get("audit_bad") or ["特段の指摘なし"]))
    next_html = str(receipt.get("audit_next_action") or "").replace("\n", "<br>")
    progress_eval = receipt.get("audit_progress") or "監査レポート生成済み"

    st.markdown(
        f"""
        <div class="audit-card">
            <div class="audit-header">
                <div class="audit-title">{heading_prefix}</div>
                <div class="audit-meta">{d_label} ・ {receipt.get('store_name','')} ・ ¥{int(receipt.get('total_amount',0)):,} ・ {receipt.get('recorded_by','')} ・ {weekday_tag}</div>
            </div>
            <div class="audit-progress-box">📌 {progress_eval}</div>
            <div class="audit-grid">
                <div class="audit-good-box">
                    <div class="audit-sec-title" style="color:#166534;">✅ いいとこ</div>
                    <ul class="audit-list">{good_html}</ul>
                </div>
                <div class="audit-bad-box">
                    <div class="audit-sec-title" style="color:#991B1B;">⚠️ アカンとこ</div>
                    <ul class="audit-list">{bad_html}</ul>
                </div>
            </div>
            <div class="audit-next-box">
                <div class="audit-sec-title" style="color:#92400E;">🎯 豪華外食枠を最大化する次の一手</div>
                <div>{next_html}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _run_registration_pipeline(
    repo: BaseRepository,
    parsed: dict[str, Any],
    recorded_by: str,
    input_type: str,
) -> dict[str, Any]:
    """Compute facts, run AI auditor, and persist receipt + items in one action."""
    p_date: date = parsed["purchase_date"]
    store_name: str = normalize_store_name(parsed["store_name"])
    total_amount: int = int(parsed["total_amount"])
    items: list[dict[str, Any]] = parsed.get("items", [])

    cycle_key = get_cycle_key_for_date(p_date, CLOSING_DAY)
    cycle_receipts = repo.list_receipts(cycle_key=cycle_key)
    budget_info = repo.get_cycle_budget(cycle_key)
    budget_amount = int(budget_info.get("budget_amount", DEFAULT_MONTHLY_BUDGET))

    spent_after = sum(int(r["total_amount"]) for r in cycle_receipts) + total_amount
    progress = calculate_cycle_progress(
        cycle_key=cycle_key,
        total_spent=spent_after,
        budget=budget_amount,
        as_of=max(today_jst(), p_date) if get_cycle_key_for_date(today_jst()) == cycle_key else p_date,
    )
    recent_items = repo.list_recent_items(days=21, reference_date=p_date)

    facts = build_audit_facts(
        purchase_date=p_date,
        store_name=store_name,
        total_amount=total_amount,
        recorded_by=recorded_by,
        items=items,
        cycle_progress=progress,
        cycle_receipts=cycle_receipts,
        recent_items=recent_items,
    )
    audit = generate_audit_report(facts)

    created = repo.create_receipt(
        purchase_date=p_date,
        store_name=store_name,
        total_amount=total_amount,
        recorded_by=recorded_by,
        items=items,
        input_type=input_type,
        store_raw=parsed.get("store_raw", store_name),
        raw_input_text=parsed.get("raw_input_text", ""),
        audit=audit,
    )
    return created


def _render_receipt_editor(
    repo: BaseRepository,
    receipt: dict[str, Any],
    family_members: list[str],
    key_prefix: str,
) -> None:
    """Inline editor to fix OCR typos and optionally re-run AI auditor."""
    items = repo.get_receipt_items(receipt["id"])
    p_date = date.fromisoformat(str(receipt["purchase_date"])[:10])

    c1, c2, c3, c4 = st.columns([1.2, 1.3, 1.0, 0.9])
    with c1:
        new_date = st.date_input("購入日", value=p_date, key=f"{key_prefix}_date")
    with c2:
        new_store = st.text_input("店舗名", value=receipt.get("store_name", ""), key=f"{key_prefix}_store")
    with c3:
        new_total = st.number_input(
            "支払総額（円）",
            min_value=0,
            step=10,
            value=int(receipt.get("total_amount", 0)),
            key=f"{key_prefix}_total",
        )
    with c4:
        rec_idx = family_members.index(receipt["recorded_by"]) if receipt.get("recorded_by") in family_members else 0
        new_recorder = st.selectbox("登録者", options=family_members, index=rec_idx, key=f"{key_prefix}_rec")

    item_df = pd.DataFrame(
        [
            {
                "item_name": it.get("item_name", ""),
                "normalized_name": it.get("normalized_name", ""),
                "category": it.get("category", "general"),
                "unit_price": int(it.get("unit_price", 0) or 0),
                "quantity": float(it.get("quantity", 1) or 1),
                "subtotal": int(it.get("subtotal", 0) or 0),
            }
            for it in items
        ]
        or [
            {
                "item_name": "",
                "normalized_name": "",
                "category": "general",
                "unit_price": 0,
                "quantity": 1.0,
                "subtotal": 0,
            }
        ]
    )

    edited_df = st.data_editor(
        item_df,
        num_rows="dynamic",
        width="stretch",
        key=f"{key_prefix}_items",
        column_config={
            "item_name": st.column_config.TextColumn("商品名", required=False),
            "normalized_name": st.column_config.TextColumn("検索用名"),
            "category": st.column_config.SelectboxColumn(
                "分類",
                options=["daily_infra", "weekend_treat", "stock_watch", "general"],
                required=True,
            ),
            "unit_price": st.column_config.NumberColumn("単価(円)", min_value=0, step=10),
            "quantity": st.column_config.NumberColumn("数量", min_value=0.1, step=0.5),
            "subtotal": st.column_config.NumberColumn("小計(円)", min_value=0, step=10),
        },
    )

    b1, b2, b3 = st.columns([1.2, 1.4, 0.9])
    with b1:
        save_only = st.button("💾 修正を保存", key=f"{key_prefix}_save", width="stretch")
    with b2:
        save_reaudit = st.button(
            "🔄 修正してAI再監査",
            key=f"{key_prefix}_reaudit",
            type="primary",
            width="stretch",
        )
    with b3:
        delete_clicked = st.button("🗑️ 削除", key=f"{key_prefix}_del", width="stretch")

    if save_only or save_reaudit:
        clean_items = [
            row
            for row in edited_df.to_dict(orient="records")
            if str(row.get("item_name") or "").strip()
        ]
        new_audit = None
        if save_reaudit:
            with st.spinner("監査官「レッツ豪華外食✨️」が再監査中..."):
                cycle_key = get_cycle_key_for_date(new_date, CLOSING_DAY)
                cycle_receipts = repo.list_receipts(cycle_key=cycle_key)
                other_spent = sum(
                    int(r["total_amount"]) for r in cycle_receipts if r["id"] != receipt["id"]
                )
                budget_amount = int(repo.get_cycle_budget(cycle_key).get("budget_amount", DEFAULT_MONTHLY_BUDGET))
                prog = calculate_cycle_progress(
                    cycle_key=cycle_key,
                    total_spent=other_spent + int(new_total),
                    budget=budget_amount,
                    as_of=max(today_jst(), new_date) if get_cycle_key_for_date(today_jst()) == cycle_key else new_date,
                )
                recent_items = repo.list_recent_items(days=21, reference_date=new_date)
                facts = build_audit_facts(
                    purchase_date=new_date,
                    store_name=normalize_store_name(new_store),
                    total_amount=int(new_total),
                    recorded_by=new_recorder,
                    items=clean_items,
                    cycle_progress=prog,
                    cycle_receipts=cycle_receipts,
                    recent_items=recent_items,
                    exclude_receipt_id=receipt["id"],
                )
                new_audit = generate_audit_report(facts)

        repo.update_receipt(
            receipt_id=receipt["id"],
            purchase_date=new_date,
            store_name=new_store,
            total_amount=int(new_total),
            recorded_by=new_recorder,
            items=clean_items,
            audit=new_audit,
        )
        st.session_state["flash_success"] = "レシートを更新しました。"
        st.rerun()

    if delete_clicked:
        repo.delete_receipt(receipt["id"])
        if st.session_state.get("last_registered_id") == receipt["id"]:
            st.session_state.pop("last_registered_id", None)
        st.session_state["flash_success"] = "レシートを削除しました。"
        st.rerun()


# ---------------------------------------------------------------------------
# Main Application
# ---------------------------------------------------------------------------
def main() -> None:
    _check_auth()
    repo = _get_repo()
    settings = repo.get_settings()
    family_members: list[str] = settings.get("family_members") or list(DEFAULT_FAMILY_MEMBERS)
    quick_tags: list[str] = settings.get("quick_search_tags") or list(DEFAULT_QUICK_SEARCH_TAGS)

    today = today_jst()
    current_cycle_key = get_cycle_key_for_date(today, CLOSING_DAY)
    all_summaries = repo.list_all_receipt_summaries()
    existing_cycles = {r["cycle_key"] for r in all_summaries}
    recent_cycles = list_recent_cycle_keys(today, months_back=11, closing_day=CLOSING_DAY)
    cycle_options = sorted(set(recent_cycles) | existing_cycles | {current_cycle_key}, reverse=True)

    if "selected_cycle" not in st.session_state or st.session_state["selected_cycle"] not in cycle_options:
        st.session_state["selected_cycle"] = current_cycle_key

    # Sidebar: Settings, Cloud status, Cycle Budget & Demo Data
    with st.sidebar:
        st.markdown(f"### ⚙️ {APP_TITLE} 設定")
        if repo.is_cloud():
            st.success("☁️ Supabase クラウド同期中")
            # Offer 1-click migration if local SQLite file exists with real receipts
            local_real: list[dict[str, Any]] = []
            local_check_repo: SQLiteRepository | None = None
            if DEFAULT_SQLITE_PATH.exists():
                local_check_repo = SQLiteRepository()
                local_real = [
                    r for r in local_check_repo.list_receipts(limit=500)
                    if r.get("raw_input_text") != "デモデータ"
                ]
            if local_real and local_check_repo is not None:
                with st.expander(f"🚀 ローカルデータ移行（{len(local_real)}件）", expanded=False):
                    st.caption("このPCのローカルに保存していた実レシートをSupabaseクラウドへコピーします（重複は自動スキップ）。")
                    if st.button("☁️ クラウドへ一括コピー", type="primary", width="stretch"):
                        try:
                            mig, skp = migrate_sqlite_to_supabase(local_check_repo, repo)
                            st.session_state["flash_success"] = f"クラウドへ {mig}件 移行しました（既存スキップ {skp}件）！"
                            st.rerun()
                        except Exception as exc:
                            st.error(f"移行エラー: {exc}")
        else:
            st.warning("💻 ローカルSQLiteモード（テスト用）")
            with st.expander("☁️ 家族共有クラウド（Supabase）設定", expanded=False):
                st.caption("Supabase の Project URL と API キー（anon / publishable）を貼ると、家族全員のスマホとリアルタイム同期できます。")
                sb_url_in = st.text_input("Supabase Project URL", placeholder="https://xxxx.supabase.co", key="sb_url_in")
                sb_key_in = st.text_input("Supabase API キー", type="password", placeholder="eyJ... / sb_publishable_...", key="sb_key_in")
                if st.button("☁️ クラウド接続をテスト＆保存", type="primary", width="stretch"):
                    if not sb_url_in.strip() or not sb_key_in.strip():
                        st.error("URLとAPIキーの両方を入力してください。")
                    else:
                        try:
                            test_sb = SupabaseRepository(sb_url_in.strip(), sb_key_in.strip())
                            test_sb._request("GET", "app_settings", params={"select": "key", "limit": "1"})
                            save_local_secret("SUPABASE_URL", sb_url_in.strip())
                            save_local_secret("SUPABASE_KEY", sb_key_in.strip())
                            st.session_state["repo"] = test_sb
                            st.session_state["repo_warning"] = None
                            st.session_state["flash_success"] = "Supabase クラウドに接続しました！"
                            st.rerun()
                        except Exception as exc:
                            st.error(f"接続失敗: {exc}\n（先に Supabase SQL Editor で supabase_schema.sql を実行してください）")

        if is_gemini_configured():
            st.success("🤖 Gemini AI連携：有効（画像OCR＆AI監査）")
        else:
            st.info("🤖 Gemini APIキー未設定（テキスト解析＆ルール監査で動作中）")

        with st.expander("🔑 Gemini API キー設定", expanded=(not is_gemini_configured())):
            st.caption("Google AI Studio で取得したキーを貼ると、レシート写真OCR＆AIコスト監査官がすぐ有効になります。")
            api_key_input = st.text_input(
                "Gemini API キー",
                type="password",
                placeholder="AIzaSy...",
                key="sidebar_gemini_key_input",
            )
            if st.button("🔑 保存して有効化", type="primary", width="stretch"):
                if not api_key_input.strip():
                    st.error("APIキーを入力してください。")
                else:
                    saved = save_local_secret("GEMINI_API_KEY", api_key_input.strip())
                    st.session_state["flash_success"] = (
                        "Gemini APIキーを保存して有効化しました！レシート画像OCRが使えます。"
                        if saved
                        else "このセッションでGemini APIキーを有効化しました。"
                    )
                    st.rerun()

        st.divider()
        st.markdown("#### 👨‍👩‍👧‍👦 家族メンバー・予算設定")
        members_str = st.text_input(
            "登録者メンバー（カンマ区切り）",
            value=", ".join(family_members),
            help="例: パパ, ママ",
        )
        default_budget_input = st.number_input(
            "毎月の基本予算（円）",
            min_value=10_000,
            max_value=500_000,
            step=5_000,
            value=int(settings.get("monthly_budget", DEFAULT_MONTHLY_BUDGET)),
        )
        if st.button("設定を保存", width="stretch"):
            parsed_members = [m.strip() for m in members_str.replace("、", ",").split(",") if m.strip()]
            settings["family_members"] = parsed_members or list(DEFAULT_FAMILY_MEMBERS)
            settings["monthly_budget"] = int(default_budget_input)
            repo.save_settings(settings)
            st.success("保存しました")
            st.rerun()

        st.divider()
        sel_ck = st.session_state["selected_cycle"]
        cb_info = repo.get_cycle_budget(sel_ck)
        st.markdown(f"#### 🍽️ {sel_ck} 外食メモ・予算")
        cycle_budget_val = st.number_input(
            "このサイクルの予算（円）",
            min_value=10_000,
            max_value=500_000,
            step=5_000,
            value=int(cb_info.get("budget_amount", DEFAULT_MONTHLY_BUDGET)),
            key=f"sb_budget_{sel_ck}",
        )
        dining_memo_val = st.text_area(
            "豪華外食メモ（行ったお店など）",
            value=str(cb_info.get("dining_memo", "") or ""),
            height=70,
            placeholder="例: 12/12 家族で焼肉〇〇（¥24,000）！",
            key=f"sb_memo_{sel_ck}",
        )
        if st.button("このサイクルの予算/メモ保存", width="stretch"):
            repo.upsert_cycle_budget(sel_ck, int(cycle_budget_val), dining_memo_val)
            st.success("保存しました")
            st.rerun()

        st.divider()
        with st.expander("🧪 動作確認用デモデータ"):
            st.caption("過去3サイクル分のサンプルレシート（万代・コープこうべ・イカリ・グルメシティ）を一括投入・削除できます。")
            if st.button("デモデータを投入する", width="stretch"):
                cnt = seed_demo_data(repo, reference_date=today)
                st.success(f"{cnt}件のサンプルレシートを登録しました！")
                st.rerun()
            if st.button("🧹 デモデータだけ削除する", width="stretch"):
                deleted = repo.delete_demo_receipts()
                st.session_state.pop("last_registered_id", None)
                if deleted > 0:
                    st.session_state["flash_success"] = f"デモデータ {deleted}件を削除しました（実レシートはそのまま残しています）。"
                else:
                    st.session_state["flash_success"] = "削除対象のデモデータはありませんでした。"
                st.rerun()

        if get_secret("APP_PASSWORD"):
            st.divider()
            if st.button("🔒 ログアウト", width="stretch"):
                st.session_state["authenticated"] = False
                st.rerun()

    # Top Header Bar
    conn_badge = (
        '<span class="app-badge badge-cloud">☁️ 家族クラウド同期中</span>'
        if repo.is_cloud()
        else '<span class="app-badge badge-local">💻 ローカルモード</span>'
    )
    head_l, head_r = st.columns([2.2, 1.4])
    with head_l:
        st.markdown(
            f'<div class="app-topbar"><span class="app-brand">🍽️ {APP_TITLE}</span>{conn_badge}</div>',
            unsafe_allow_html=True,
        )
    with head_r:
        selected_cycle = st.selectbox(
            "集計サイクル",
            options=cycle_options,
            index=cycle_options.index(st.session_state["selected_cycle"]),
            format_func=lambda k: format_cycle_label(k, CLOSING_DAY),
            label_visibility="collapsed",
        )
        st.session_state["selected_cycle"] = selected_cycle

    if st.session_state.get("repo_warning"):
        st.warning(st.session_state["repo_warning"])

    if st.session_state.get("flash_success"):
        st.toast(st.session_state.pop("flash_success"), icon="✅")

    # Fetch selected cycle data
    cycle_receipts = repo.list_receipts(cycle_key=selected_cycle)
    cycle_budget_row = repo.get_cycle_budget(selected_cycle)
    cycle_budget = int(cycle_budget_row.get("budget_amount", DEFAULT_MONTHLY_BUDGET))
    cycle_spent = sum(int(r.get("total_amount", 0) or 0) for r in cycle_receipts)
    progress = calculate_cycle_progress(
        cycle_key=selected_cycle,
        total_spent=cycle_spent,
        budget=cycle_budget,
        as_of=today,
        closing_day=CLOSING_DAY,
    )

    # Tabs
    tab_home, tab_history, tab_search, tab_analytics = st.tabs(
        ["🏠 ホーム / 即登録", "🧾 履歴・明細", "🔍 在庫・単価サーチ", "📊 外食枠推移・分析"]
    )

    # =========================================================================
    # TAB 1: HOME & ONE-ACTION RECEIPT REGISTRATION
    # =========================================================================
    with tab_home:
        _render_hero_card(progress, cycle_receipts)

        if not all_summaries:
            with st.container(border=True):
                c_msg, c_btn = st.columns([3, 1.2])
                with c_msg:
                    st.markdown("**👋 まだレシートが登録されていません。** 下から最初のレシートを登録するか、デモデータで使い心地を試せます。")
                with c_btn:
                    if st.button("✨ デモデータで試す", width="stretch"):
                        seed_demo_data(repo, reference_date=today)
                        st.session_state["flash_success"] = "サンプルレシートを投入しました！"
                        st.rerun()

        # One-Action Receipt Input Panel
        with st.container(border=True):
            st.markdown("#### 📥 ワンアクション レシート登録")
            col_mode, col_who = st.columns([2.3, 1.1])
            with col_mode:
                input_mode = st.radio(
                    "入力方法",
                    options=["📷 レシート画像", "📸 カメラ撮影", "📝 テキスト貼付", "✍️ 手入力"],
                    horizontal=True,
                    label_visibility="collapsed",
                )
            with col_who:
                recorder = st.radio(
                    "登録者",
                    options=family_members,
                    horizontal=True,
                    label_visibility="collapsed",
                )

            if input_mode == "📷 レシート画像":
                if not is_gemini_configured():
                    st.info("画面左上の「>>」を開き、「🔑 Gemini API キー設定」にキーを貼ると、レシート写真OCRがすぐ使えます！")
                uploaded_file = st.file_uploader(
                    "レシート写真を選択（スマホのライブラリ・撮影どちらもOK）",
                    type=["png", "jpg", "jpeg", "webp"],
                    label_visibility="collapsed",
                )
                if uploaded_file is not None:
                    with st.expander("🖼️ 選択した画像プレビュー", expanded=False):
                        st.image(uploaded_file, width="stretch")
                if st.button(
                    "⚡ 画像を解析して登録 ＆ AI監査を実行",
                    type="primary",
                    width="stretch",
                    disabled=(uploaded_file is None or not is_gemini_configured()),
                ):
                    try:
                        with st.spinner("レシート画像を解析してAIコスト監査官がレポート作成中..."):
                            parsed = parse_receipt_image(uploaded_file.getvalue())
                            created = _run_registration_pipeline(repo, parsed, recorder, input_type="image")
                        st.session_state["last_registered_id"] = created["id"]
                        st.session_state["selected_cycle"] = created["cycle_key"]
                        st.session_state["flash_success"] = f"{created['store_name']} ¥{created['total_amount']:,} を登録＆監査しました！"
                        st.rerun()
                    except Exception as exc:
                        st.error(f"画像解析に失敗しました: {exc}")

            elif input_mode == "📸 カメラ撮影":
                if not is_gemini_configured():
                    st.info("カメラ画像OCRには `GEMINI_API_KEY` の設定が必要です。")
                camera_photo = st.camera_input("レシート全体が収まるように撮影")
                if st.button(
                    "⚡ 撮影レシートを登録 ＆ AI監査を実行",
                    type="primary",
                    width="stretch",
                    disabled=(camera_photo is None or not is_gemini_configured()),
                ):
                    try:
                        with st.spinner("撮影画像を解析してAIコスト監査官がレポート作成中..."):
                            parsed = parse_receipt_image(camera_photo.getvalue())
                            created = _run_registration_pipeline(repo, parsed, recorder, input_type="image")
                        st.session_state["last_registered_id"] = created["id"]
                        st.session_state["selected_cycle"] = created["cycle_key"]
                        st.session_state["flash_success"] = f"{created['store_name']} ¥{created['total_amount']:,} を登録＆監査しました！"
                        st.rerun()
                    except Exception as exc:
                        st.error(f"撮影画像の解析に失敗しました: {exc}")

            elif input_mode == "📝 テキスト貼付":
                sample_placeholder = (
                    "例:\n"
                    "万代 〇〇店\n"
                    f"{today.strftime('%Y/%m/%d')}\n"
                    "若鶏ササミ大パック ×2 1,280\n"
                    "十割蕎麦 ×3 894\n"
                    "赤玉卵 10個 238\n"
                    "刺身盛り合わせ 1,480\n"
                    "合計 5,420"
                )
                receipt_text = st.text_area(
                    "レシート文字起こし・ネットスーパー明細などをそのままペースト",
                    height=150,
                    placeholder=sample_placeholder,
                    label_visibility="collapsed",
                )
                if st.button(
                    "⚡ テキスト解析して登録 ＆ AI監査を実行",
                    type="primary",
                    width="stretch",
                    disabled=not receipt_text.strip(),
                ):
                    try:
                        with st.spinner("レシート内容を解析してAIコスト監査官がレポート作成中..."):
                            parsed = parse_receipt_text(receipt_text)
                            if parsed["total_amount"] <= 0:
                                st.error("合計金額を読み取れませんでした。金額行を含めるか「手入力」をご利用ください。")
                            else:
                                created = _run_registration_pipeline(repo, parsed, recorder, input_type="text")
                                st.session_state["last_registered_id"] = created["id"]
                                st.session_state["selected_cycle"] = created["cycle_key"]
                                st.session_state["flash_success"] = f"{created['store_name']} ¥{created['total_amount']:,} を登録＆監査しました！"
                                st.rerun()
                    except Exception as exc:
                        st.error(f"テキスト解析に失敗しました: {exc}")

            else:  # ✍️ 手入力
                m1, m2, m3 = st.columns([1.1, 1.3, 1.1])
                with m1:
                    man_date = st.date_input("購入日", value=today, key="manual_date")
                with m2:
                    man_store_choice = st.selectbox("店舗", options=KNOWN_STORES, key="manual_store_sel")
                    man_store = (
                        st.text_input("店舗名を入力", key="manual_store_other")
                        if man_store_choice == "その他"
                        else man_store_choice
                    )
                with m3:
                    man_total = st.number_input("支払総額（円）", min_value=0, step=100, value=0, key="manual_total")
                man_memo = st.text_input(
                    "主な購入品（任意・カンマ区切り 例: ササミ, 卵, 納豆, ビール）",
                    key="manual_memo",
                )
                if st.button(
                    "⚡ 手入力で登録 ＆ AI監査を実行",
                    type="primary",
                    width="stretch",
                    disabled=(man_total <= 0),
                ):
                    man_items = []
                    if man_memo.strip():
                        parts = [p.strip() for p in man_memo.replace("、", ",").split(",") if p.strip()]
                        avg_p = int(round(man_total / max(len(parts), 1)))
                        for p in parts:
                            man_items.append(
                                {"item_name": p, "unit_price": avg_p, "quantity": 1, "subtotal": avg_p}
                            )
                    parsed_manual = {
                        "purchase_date": man_date,
                        "store_name": man_store or "その他",
                        "store_raw": man_store or "その他",
                        "total_amount": int(man_total),
                        "items": man_items,
                        "raw_input_text": man_memo,
                    }
                    with st.spinner("AIコスト監査官がレポート作成中..."):
                        created = _run_registration_pipeline(repo, parsed_manual, recorder, input_type="manual")
                    st.session_state["last_registered_id"] = created["id"]
                    st.session_state["selected_cycle"] = created["cycle_key"]
                    st.session_state["flash_success"] = f"{created['store_name']} ¥{created['total_amount']:,} を登録＆監査しました！"
                    st.rerun()

        # Latest Audit Report Display + Quick Correction
        # Prefer the just-registered receipt, otherwise the most recently CREATED receipt in this cycle
        target_receipt: dict[str, Any] | None = None
        last_id = st.session_state.get("last_registered_id")
        if last_id:
            for r in cycle_receipts:
                if r["id"] == last_id:
                    target_receipt = r
                    break
        if target_receipt is None and cycle_receipts:
            target_receipt = max(cycle_receipts, key=lambda r: str(r.get("created_at", "")))

        if target_receipt:
            title_prefix = (
                "🕶️ 登録直後のAI監査レポート「レッツ豪華外食✨️」"
                if last_id and target_receipt["id"] == last_id
                else "🕶️ 最新のAI監査レポート「レッツ豪華外食✨️」"
            )
            _render_audit_card(target_receipt, heading_prefix=title_prefix)

            ra_col1, ra_col2 = st.columns([2.2, 1.0])
            with ra_col1:
                st.caption("※ 過去のレシートを後から追加した場合、右のボタンで最新の累計支出をもとに再監査できます。")
            with ra_col2:
                if st.button("🔄 最新累計でAI再監査", key=f"home_reaudit_now_{target_receipt['id']}", width="stretch"):
                    with st.spinner("最新データで再監査中..."):
                        t_date = date.fromisoformat(str(target_receipt["purchase_date"])[:10])
                        t_items = repo.get_receipt_items(target_receipt["id"])
                        recent_items = repo.list_recent_items(days=21, reference_date=t_date)
                        facts = build_audit_facts(
                            purchase_date=t_date,
                            store_name=target_receipt.get("store_name", ""),
                            total_amount=int(target_receipt.get("total_amount", 0)),
                            recorded_by=target_receipt.get("recorded_by", "パパ"),
                            items=t_items,
                            cycle_progress=progress,
                            cycle_receipts=cycle_receipts,
                            recent_items=recent_items,
                            exclude_receipt_id=target_receipt["id"],
                        )
                        refreshed_audit = generate_audit_report(facts)
                        repo.update_receipt(
                            receipt_id=target_receipt["id"],
                            purchase_date=t_date,
                            store_name=target_receipt.get("store_name", ""),
                            total_amount=int(target_receipt.get("total_amount", 0)),
                            recorded_by=target_receipt.get("recorded_by", "パパ"),
                            items=t_items,
                            audit=refreshed_audit,
                        )
                        st.session_state["last_registered_id"] = target_receipt["id"]
                        st.session_state["flash_success"] = "最新の累計支出でAI監査レポートを更新しました！"
                        st.rerun()

            with st.expander("✏️ 読み取り内容を確認・修正する（品目・金額・店舗）", expanded=False):
                _render_receipt_editor(
                    repo=repo,
                    receipt=target_receipt,
                    family_members=family_members,
                    key_prefix=f"home_edit_{target_receipt['id']}",
                )

    # =========================================================================
    # TAB 2: RECEIPT HISTORY & MANAGEMENT
    # =========================================================================
    with tab_history:
        st.markdown(f"#### 🧾 レシート履歴（{format_cycle_label(selected_cycle)}）")
        f1, f2, f3 = st.columns([1.4, 1.2, 1.2])
        stores_in_cycle = sorted({r.get("store_name", "その他") for r in cycle_receipts})
        with f1:
            filter_store = st.selectbox("店舗で絞り込み", options=["すべての店舗"] + stores_in_cycle)
        with f2:
            filter_member = st.selectbox("登録者で絞り込み", options=["全員"] + family_members)
        with f3:
            only_weekday = st.toggle("⚠️ 平日接触（月〜木）のみ表示", value=False)

        filtered = [
            r
            for r in cycle_receipts
            if (filter_store == "すべての店舗" or r.get("store_name") == filter_store)
            and (filter_member == "全員" or r.get("recorded_by") == filter_member)
            and (not only_weekday or r.get("is_weekday_visit"))
        ]

        if not filtered:
            st.info("該当するレシートがありません。")
        else:
            s_total = sum(int(r.get("total_amount", 0) or 0) for r in filtered)
            s_avg = int(round(s_total / len(filtered)))
            st.caption(f"表示中: **{len(filtered)}件** ｜ 合計 **¥{s_total:,}** ｜ 1回あたり平均 **¥{s_avg:,}**")

            for r in filtered:
                p_date = date.fromisoformat(str(r["purchase_date"])[:10])
                wk_badge = "⚠️平日" if r.get("is_weekday_visit") else "🟢週末"
                header = (
                    f"{format_date_with_weekday(p_date)} ｜ {r.get('store_name','')} ｜ "
                    f"¥{int(r.get('total_amount',0)):,} ｜ {r.get('recorded_by','')} ｜ {wk_badge}"
                )
                with st.expander(header, expanded=False):
                    _render_audit_card(r, heading_prefix="🕶️ この買い物の監査レポート")
                    items = repo.get_receipt_items(r["id"])
                    if items:
                        df_show = pd.DataFrame(
                            [
                                {
                                    "商品名": it.get("item_name", ""),
                                    "分類": CATEGORY_SHORT_LABELS.get(it.get("category", "general"), "一般"),
                                    "単価": f"¥{int(it.get('unit_price', 0) or 0):,}",
                                    "数量": it.get("quantity", 1),
                                    "小計": f"¥{int(it.get('subtotal', 0) or 0):,}",
                                }
                                for it in items
                            ]
                        )
                        st.dataframe(df_show, width="stretch", hide_index=True)

                    with st.expander("✏️ このレシートを編集 / 削除"):
                        _render_receipt_editor(
                            repo=repo,
                            receipt=r,
                            family_members=family_members,
                            key_prefix=f"hist_edit_{r['id']}",
                        )

    # =========================================================================
    # TAB 3: STOCK & PURCHASE PRICE SEARCH
    # =========================================================================
    with tab_search:
        st.markdown("#### 🔍 在庫・過去単価スピード検索")
        st.caption("「十割蕎麦はいくらで買った？」「卵を最後に買ったのはいつ？」をスマホで買い物中に1秒チェック。")

        if "search_query" not in st.session_state:
            st.session_state["search_query"] = ""

        # Quick search tag chips
        chip_cols = st.columns(min(len(quick_tags), 5))
        for idx, tag in enumerate(quick_tags[:10]):
            col = chip_cols[idx % len(chip_cols)]
            if col.button(f"#{tag}", key=f"chip_{tag}", width="stretch"):
                st.session_state["search_query"] = tag
                st.rerun()

        q_col, clr_col = st.columns([4.2, 0.8])
        with q_col:
            query = st.text_input(
                "品目名・店舗名で検索",
                value=st.session_state["search_query"],
                placeholder="例: 十割蕎麦、卵、ササミ、納豆、豆腐、万代...",
                label_visibility="collapsed",
            )
            st.session_state["search_query"] = query
        with clr_col:
            if st.button("クリア", width="stretch"):
                st.session_state["search_query"] = ""
                st.rerun()

        results = repo.search_items(query=query, limit=120)

        if not results:
            st.info(f"「{query}」に一致する購入履歴はまだありません。" if query else "まだ品目履歴がありません。")
        else:
            if query.strip():
                latest = results[0]
                latest_d = date.fromisoformat(str(latest["purchase_date"])[:10])
                days_since = (today - latest_d).days
                days_label = "今日" if days_since == 0 else (f"{days_since}日前" if days_since > 0 else f"{abs(days_since)}日後")

                priced = [it for it in results if int(it.get("unit_price", 0) or 0) > 0]
                cheapest = min(priced, key=lambda x: int(x["unit_price"])) if priced else latest
                avg_price = (
                    int(round(sum(int(x["unit_price"]) for x in priced) / len(priced)))
                    if priced
                    else 0
                )

                k1, k2, k3, k4 = st.columns(4)
                with k1:
                    st.markdown(
                        f"""<div class="kpi-card">
                            <div class="kpi-label">🗓️ 最終購入日</div>
                            <div class="kpi-val">{days_label}</div>
                            <div class="kpi-sub">{format_date_with_weekday(latest_d)} ・ {latest.get('store_name','')} ({latest.get('recorded_by','')})</div>
                        </div>""",
                        unsafe_allow_html=True,
                    )
                with k2:
                    st.markdown(
                        f"""<div class="kpi-card">
                            <div class="kpi-label">🏷️ 直近単価</div>
                            <div class="kpi-val">¥{int(latest.get('unit_price',0) or 0):,}</div>
                            <div class="kpi-sub">{latest.get('item_name','')[:18]}</div>
                        </div>""",
                        unsafe_allow_html=True,
                    )
                with k3:
                    st.markdown(
                        f"""<div class="kpi-card">
                            <div class="kpi-label">👑 過去最安値</div>
                            <div class="kpi-val" style="color:#0F766E;">¥{int(cheapest.get('unit_price',0) or 0):,}</div>
                            <div class="kpi-sub">{cheapest.get('store_name','')} ({str(cheapest.get('purchase_date',''))[:10]})</div>
                        </div>""",
                        unsafe_allow_html=True,
                    )
                with k4:
                    st.markdown(
                        f"""<div class="kpi-card">
                            <div class="kpi-label">📊 平均単価 / 回数</div>
                            <div class="kpi-val">¥{avg_price:,}</div>
                            <div class="kpi-sub">累計 {len(results)} 回の購入記録</div>
                        </div>""",
                        unsafe_allow_html=True,
                    )

                if len(priced) >= 2:
                    st.plotly_chart(build_item_price_trend_chart(priced, query), width="stretch")

            df_res = pd.DataFrame(
                [
                    {
                        "購入日": str(it.get("purchase_date", ""))[:10],
                        "店舗": it.get("store_name", ""),
                        "商品名": it.get("item_name", ""),
                        "検索タグ": it.get("normalized_name", ""),
                        "分類": CATEGORY_SHORT_LABELS.get(it.get("category", "general"), "一般"),
                        "単価": int(it.get("unit_price", 0) or 0),
                        "数量": float(it.get("quantity", 1) or 1),
                        "小計": int(it.get("subtotal", 0) or 0),
                        "登録者": it.get("recorded_by", ""),
                    }
                    for it in results
                ]
            )
            st.dataframe(
                df_res,
                width="stretch",
                hide_index=True,
                column_config={
                    "単価": st.column_config.NumberColumn(format="¥%d"),
                    "小計": st.column_config.NumberColumn(format="¥%d"),
                },
            )

    # =========================================================================
    # TAB 4: LUXURY DINING SURPLUS HISTORY & ANALYTICS
    # =========================================================================
    with tab_analytics:
        st.markdown("#### 📊 豪華外食枠 推移 ＆ コスト構造分析")

        # Build monthly cycle summaries across cycles with data (plus current)
        budgets_map = repo.list_cycle_budgets()
        default_b = int(settings.get("monthly_budget", DEFAULT_MONTHLY_BUDGET))
        spent_by_cycle: dict[str, int] = {}
        for r in all_summaries:
            ck = r["cycle_key"]
            spent_by_cycle[ck] = spent_by_cycle.get(ck, 0) + int(r.get("total_amount", 0) or 0)

        active_cycles = sorted(set(spent_by_cycle.keys()) | {current_cycle_key})[-12:]
        monthly_rows = []
        for ck in active_cycles:
            b_amt = int(budgets_map.get(ck, {}).get("budget_amount", default_b))
            sp_amt = spent_by_cycle.get(ck, 0)
            monthly_rows.append(
                {
                    "cycle_key": ck,
                    "budget": b_amt,
                    "total_spent": sp_amt,
                    "remaining_budget": b_amt - sp_amt,
                    "dining_memo": budgets_map.get(ck, {}).get("dining_memo", ""),
                }
            )

        # Top row charts: Monthly surplus bar + Current cycle pace line
        ch1, ch2 = st.columns(2)
        with ch1:
            st.plotly_chart(build_monthly_surplus_chart(monthly_rows), width="stretch")
        with ch2:
            st.plotly_chart(
                build_cycle_pace_chart(selected_cycle, cycle_receipts, budget=cycle_budget, as_of=today),
                width="stretch",
            )

        # Second row charts: Store share + Weekday leak breakdown
        ch3, ch4 = st.columns(2)
        with ch3:
            st.plotly_chart(build_store_share_chart(cycle_receipts), width="stretch")
        with ch4:
            st.plotly_chart(build_weekday_chart(cycle_receipts), width="stretch")

        # Category breakdown for current cycle
        cycle_item_totals = {"daily_infra": 0, "weekend_treat": 0, "stock_watch": 0, "general": 0}
        for r in cycle_receipts:
            for it in repo.get_receipt_items(r["id"]):
                c = it.get("category", "general")
                cycle_item_totals[c] = cycle_item_totals.get(c, 0) + int(it.get("subtotal", 0) or 0)

        st.markdown(f"##### 🗂️ カテゴリ別内訳（{format_cycle_label(selected_cycle)}・品目明細ベース）")
        cat_cols = st.columns(4)
        for col, cat_key in zip(cat_cols, ["daily_infra", "weekend_treat", "stock_watch", "general"]):
            col.metric(CATEGORY_LABELS[cat_key], f"¥{cycle_item_totals.get(cat_key, 0):,}")

        # Monthly surplus ledger table
        st.markdown("##### 🏆 サイクル別 豪華外食枠レコード")
        ledger_df = pd.DataFrame(
            [
                {
                    "サイクル": format_cycle_label(row["cycle_key"]),
                    "予算": row["budget"],
                    "累計支出": row["total_spent"],
                    "豪華外食 確定枠": row["remaining_budget"],
                    "外食メモ": row["dining_memo"],
                }
                for row in reversed(monthly_rows)
            ]
        )
        st.dataframe(
            ledger_df,
            width="stretch",
            hide_index=True,
            column_config={
                "予算": st.column_config.NumberColumn(format="¥%d"),
                "累計支出": st.column_config.NumberColumn(format="¥%d"),
                "豪華外食 確定枠": st.column_config.NumberColumn(format="¥%d"),
            },
        )


if __name__ == "__main__":
    main()
