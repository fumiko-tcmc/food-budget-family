"""Unified persistence layer supporting Supabase (PostgREST) and local SQLite."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from config import (
    CLOSING_DAY,
    DEFAULT_FAMILY_MEMBERS,
    DEFAULT_MONTHLY_BUDGET,
    DEFAULT_QUICK_SEARCH_TAGS,
    classify_item,
    get_secret,
    normalize_store_name,
)
from cycle_utils import get_cycle_key_for_date, get_cycle_range, is_weekday_contact

JST = timezone(timedelta(hours=9))
DEFAULT_SQLITE_PATH = Path(__file__).resolve().parent / "data" / "local_food_budget.db"


def _now_iso() -> str:
    return datetime.now(JST).isoformat()


def _parse_json_list(val: Any) -> list[str]:
    if isinstance(val, list):
        return [str(x) for x in val if str(x).strip()]
    if isinstance(val, str) and val.strip():
        try:
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return [str(x) for x in parsed if str(x).strip()]
        except json.JSONDecodeError:
            return [val.strip()]
    return []


def _parse_date_str(val: Any) -> str:
    if isinstance(val, date) and not isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, datetime):
        return val.date().isoformat()
    return str(val)[:10]


def _prepare_receipt_and_items(
    purchase_date: date,
    store_name: str,
    total_amount: int,
    recorded_by: str,
    items: list[dict[str, Any]],
    input_type: str = "image",
    store_raw: str = "",
    raw_input_text: str = "",
    audit: dict[str, Any] | None = None,
    receipt_id: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rid = receipt_id or str(uuid.uuid4())
    canonical_store = normalize_store_name(store_name or store_raw)
    cycle_key = get_cycle_key_for_date(purchase_date, CLOSING_DAY)
    dow = purchase_date.weekday()
    weekday_flag = is_weekday_contact(purchase_date)
    now = _now_iso()

    audit_data = audit or {}
    receipt_row = {
        "id": rid,
        "cycle_key": cycle_key,
        "purchase_date": purchase_date.isoformat(),
        "day_of_week": dow,
        "is_weekday_visit": weekday_flag,
        "store_name": canonical_store,
        "store_raw": (store_raw or store_name or "").strip(),
        "total_amount": max(int(total_amount), 0),
        "recorded_by": (recorded_by or "パパ").strip(),
        "input_type": input_type,
        "raw_input_text": (raw_input_text or "")[:8000],
        "audit_progress": str(audit_data.get("progress_eval", "") or "").strip(),
        "audit_good": _parse_json_list(audit_data.get("good_points", [])),
        "audit_bad": _parse_json_list(audit_data.get("bad_points", [])),
        "audit_next_action": str(audit_data.get("next_action", "") or "").strip(),
        "created_at": now,
        "updated_at": now,
    }

    item_rows: list[dict[str, Any]] = []
    for raw_item in items:
        item_name = str(raw_item.get("item_name", "") or "").strip()
        if not item_name:
            continue
        cat, norm = classify_item(
            item_name,
            suggested_category=raw_item.get("category"),
            suggested_normalized=raw_item.get("normalized_name"),
        )
        try:
            qty = float(raw_item.get("quantity", 1) or 1)
        except (TypeError, ValueError):
            qty = 1.0
        if qty <= 0:
            qty = 1.0
        try:
            unit_price = int(round(float(raw_item.get("unit_price", 0) or 0)))
        except (TypeError, ValueError):
            unit_price = 0
        try:
            subtotal_raw = raw_item.get("subtotal")
            subtotal = int(round(float(subtotal_raw))) if subtotal_raw not in (None, "") else int(round(unit_price * qty))
        except (TypeError, ValueError):
            subtotal = int(round(unit_price * qty))
        if unit_price == 0 and subtotal > 0:
            unit_price = int(round(subtotal / qty))

        item_rows.append(
            {
                "id": str(raw_item.get("id") or uuid.uuid4()),
                "receipt_id": rid,
                "item_name": item_name[:120],
                "normalized_name": norm[:60],
                "category": cat,
                "unit_price": max(unit_price, 0),
                "quantity": round(qty, 2),
                "subtotal": max(subtotal, 0),
                "purchase_date": purchase_date.isoformat(),
                "store_name": canonical_store,
                "created_at": now,
            }
        )
    return receipt_row, item_rows


class BaseRepository:
    backend_name: str = "unknown"

    def is_cloud(self) -> bool:
        return self.backend_name == "supabase"

    def get_settings(self) -> dict[str, Any]:
        raise NotImplementedError

    def save_settings(self, settings: dict[str, Any]) -> None:
        raise NotImplementedError

    def get_cycle_budget(self, cycle_key: str) -> dict[str, Any]:
        raise NotImplementedError

    def upsert_cycle_budget(self, cycle_key: str, budget_amount: int, dining_memo: str = "") -> dict[str, Any]:
        raise NotImplementedError

    def list_cycle_budgets(self) -> dict[str, dict[str, Any]]:
        raise NotImplementedError

    def create_receipt(
        self,
        purchase_date: date,
        store_name: str,
        total_amount: int,
        recorded_by: str,
        items: list[dict[str, Any]],
        input_type: str = "image",
        store_raw: str = "",
        raw_input_text: str = "",
        audit: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError

    def update_receipt(
        self,
        receipt_id: str,
        purchase_date: date,
        store_name: str,
        total_amount: int,
        recorded_by: str,
        items: list[dict[str, Any]],
        audit: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        raise NotImplementedError

    def delete_receipt(self, receipt_id: str) -> None:
        raise NotImplementedError

    def delete_demo_receipts(self) -> int:
        raise NotImplementedError

    def list_receipts(self, cycle_key: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        raise NotImplementedError

    def get_receipt_items(self, receipt_id: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    def list_recent_items(self, days: int = 30, reference_date: date | None = None) -> list[dict[str, Any]]:
        raise NotImplementedError

    def search_items(self, query: str, limit: int = 100) -> list[dict[str, Any]]:
        raise NotImplementedError

    def list_all_receipt_summaries(self) -> list[dict[str, Any]]:
        raise NotImplementedError


def migrate_sqlite_to_supabase(
    sqlite_repo: "SQLiteRepository",
    supabase_repo: "SupabaseRepository",
    skip_demo: bool = True,
) -> tuple[int, int]:
    """Copy receipts and items from local SQLite to Supabase, skipping existing IDs.

    Returns (migrated_count, skipped_count).
    """
    local_receipts = sqlite_repo.list_receipts(limit=1000)
    existing_remote_ids = {r["id"] for r in supabase_repo.list_all_receipt_summaries()}
    migrated = 0
    skipped = 0

    for rec in reversed(local_receipts):
        if skip_demo and rec.get("raw_input_text") == "デモデータ":
            continue
        if rec["id"] in existing_remote_ids:
            skipped += 1
            continue
        items = sqlite_repo.get_receipt_items(rec["id"])
        # Preserve original UUID & audit fields cleanly
        rec_payload = {
            "id": rec["id"],
            "cycle_key": rec["cycle_key"],
            "purchase_date": _parse_date_str(rec["purchase_date"]),
            "day_of_week": int(rec["day_of_week"]),
            "is_weekday_visit": bool(rec["is_weekday_visit"]),
            "store_name": rec["store_name"],
            "store_raw": rec.get("store_raw", rec["store_name"]),
            "total_amount": int(rec["total_amount"]),
            "recorded_by": rec.get("recorded_by", "パパ"),
            "input_type": rec.get("input_type", "image"),
            "raw_input_text": rec.get("raw_input_text", ""),
            "audit_progress": rec.get("audit_progress", ""),
            "audit_good": _parse_json_list(rec.get("audit_good")),
            "audit_bad": _parse_json_list(rec.get("audit_bad")),
            "audit_next_action": rec.get("audit_next_action", ""),
            "created_at": rec.get("created_at") or _now_iso(),
            "updated_at": rec.get("updated_at") or _now_iso(),
        }
        supabase_repo._request("POST", "receipts", json_body=rec_payload, prefer="return=minimal")
        if items:
            item_payloads = [
                {
                    "id": it["id"],
                    "receipt_id": rec["id"],
                    "item_name": it["item_name"],
                    "normalized_name": it.get("normalized_name", ""),
                    "category": it.get("category", "general"),
                    "unit_price": int(it.get("unit_price", 0) or 0),
                    "quantity": float(it.get("quantity", 1) or 1),
                    "subtotal": int(it.get("subtotal", 0) or 0),
                    "purchase_date": _parse_date_str(it.get("purchase_date") or rec["purchase_date"]),
                    "store_name": it.get("store_name") or rec["store_name"],
                    "created_at": it.get("created_at") or _now_iso(),
                }
                for it in items
            ]
            supabase_repo._request("POST", "receipt_items", json_body=item_payloads, prefer="return=minimal")
        migrated += 1

    # Sync settings and cycle budgets
    try:
        supabase_repo.save_settings(sqlite_repo.get_settings())
        for ck, cb in sqlite_repo.list_cycle_budgets().items():
            supabase_repo.upsert_cycle_budget(ck, int(cb.get("budget_amount", DEFAULT_MONTHLY_BUDGET)), cb.get("dining_memo", ""))
    except Exception:
        pass

    return migrated, skipped


class SQLiteRepository(BaseRepository):
    backend_name = "sqlite"

    def __init__(self, db_path: Path | str = DEFAULT_SQLITE_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS receipts (
                    id TEXT PRIMARY KEY,
                    cycle_key TEXT NOT NULL,
                    purchase_date TEXT NOT NULL,
                    day_of_week INTEGER NOT NULL,
                    is_weekday_visit INTEGER NOT NULL DEFAULT 0,
                    store_name TEXT NOT NULL,
                    store_raw TEXT NOT NULL DEFAULT '',
                    total_amount INTEGER NOT NULL,
                    recorded_by TEXT NOT NULL DEFAULT 'パパ',
                    input_type TEXT NOT NULL DEFAULT 'image',
                    raw_input_text TEXT NOT NULL DEFAULT '',
                    audit_progress TEXT NOT NULL DEFAULT '',
                    audit_good TEXT NOT NULL DEFAULT '[]',
                    audit_bad TEXT NOT NULL DEFAULT '[]',
                    audit_next_action TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_receipts_cycle_date
                    ON receipts (cycle_key, purchase_date DESC);

                CREATE TABLE IF NOT EXISTS receipt_items (
                    id TEXT PRIMARY KEY,
                    receipt_id TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'general',
                    unit_price INTEGER NOT NULL DEFAULT 0,
                    quantity REAL NOT NULL DEFAULT 1,
                    subtotal INTEGER NOT NULL DEFAULT 0,
                    purchase_date TEXT NOT NULL,
                    store_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (receipt_id) REFERENCES receipts(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_items_receipt_id
                    ON receipt_items (receipt_id);
                CREATE INDEX IF NOT EXISTS idx_items_date
                    ON receipt_items (purchase_date DESC);

                CREATE TABLE IF NOT EXISTS cycle_budgets (
                    cycle_key TEXT PRIMARY KEY,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    budget_amount INTEGER NOT NULL DEFAULT 100000,
                    dining_memo TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    def _row_to_receipt(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["is_weekday_visit"] = bool(d.get("is_weekday_visit"))
        d["audit_good"] = _parse_json_list(d.get("audit_good"))
        d["audit_bad"] = _parse_json_list(d.get("audit_bad"))
        return d

    def get_settings(self) -> dict[str, Any]:
        defaults = {
            "family_members": list(DEFAULT_FAMILY_MEMBERS),
            "monthly_budget": DEFAULT_MONTHLY_BUDGET,
            "closing_day": CLOSING_DAY,
            "quick_search_tags": list(DEFAULT_QUICK_SEARCH_TAGS),
        }
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = 'family_config'").fetchone()
            if not row:
                return defaults
            try:
                loaded = json.loads(row["value"])
                if isinstance(loaded, dict):
                    defaults.update(loaded)
            except json.JSONDecodeError:
                pass
        return defaults

    def save_settings(self, settings: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value, updated_at)
                VALUES ('family_config', ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (json.dumps(settings, ensure_ascii=False), _now_iso()),
            )

    def get_cycle_budget(self, cycle_key: str) -> dict[str, Any]:
        start_d, end_d = get_cycle_range(cycle_key, CLOSING_DAY)
        default_budget = int(self.get_settings().get("monthly_budget", DEFAULT_MONTHLY_BUDGET))
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM cycle_budgets WHERE cycle_key = ?", (cycle_key,)).fetchone()
            if row:
                return dict(row)
        return {
            "cycle_key": cycle_key,
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "budget_amount": default_budget,
            "dining_memo": "",
        }

    def upsert_cycle_budget(self, cycle_key: str, budget_amount: int, dining_memo: str = "") -> dict[str, Any]:
        start_d, end_d = get_cycle_range(cycle_key, CLOSING_DAY)
        now = _now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO cycle_budgets (cycle_key, start_date, end_date, budget_amount, dining_memo, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(cycle_key) DO UPDATE SET
                    budget_amount = excluded.budget_amount,
                    dining_memo = excluded.dining_memo,
                    updated_at = excluded.updated_at
                """,
                (cycle_key, start_d.isoformat(), end_d.isoformat(), int(budget_amount), dining_memo.strip(), now),
            )
        return self.get_cycle_budget(cycle_key)

    def list_cycle_budgets(self) -> dict[str, dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM cycle_budgets").fetchall()
            return {r["cycle_key"]: dict(r) for r in rows}

    def create_receipt(
        self,
        purchase_date: date,
        store_name: str,
        total_amount: int,
        recorded_by: str,
        items: list[dict[str, Any]],
        input_type: str = "image",
        store_raw: str = "",
        raw_input_text: str = "",
        audit: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        rec, item_rows = _prepare_receipt_and_items(
            purchase_date=purchase_date,
            store_name=store_name,
            total_amount=total_amount,
            recorded_by=recorded_by,
            items=items,
            input_type=input_type,
            store_raw=store_raw,
            raw_input_text=raw_input_text,
            audit=audit,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO receipts (
                    id, cycle_key, purchase_date, day_of_week, is_weekday_visit,
                    store_name, store_raw, total_amount, recorded_by, input_type,
                    raw_input_text, audit_progress, audit_good, audit_bad,
                    audit_next_action, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rec["id"],
                    rec["cycle_key"],
                    rec["purchase_date"],
                    rec["day_of_week"],
                    1 if rec["is_weekday_visit"] else 0,
                    rec["store_name"],
                    rec["store_raw"],
                    rec["total_amount"],
                    rec["recorded_by"],
                    rec["input_type"],
                    rec["raw_input_text"],
                    rec["audit_progress"],
                    json.dumps(rec["audit_good"], ensure_ascii=False),
                    json.dumps(rec["audit_bad"], ensure_ascii=False),
                    rec["audit_next_action"],
                    rec["created_at"],
                    rec["updated_at"],
                ),
            )
            for it in item_rows:
                conn.execute(
                    """
                    INSERT INTO receipt_items (
                        id, receipt_id, item_name, normalized_name, category,
                        unit_price, quantity, subtotal, purchase_date, store_name, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        it["id"],
                        it["receipt_id"],
                        it["item_name"],
                        it["normalized_name"],
                        it["category"],
                        it["unit_price"],
                        it["quantity"],
                        it["subtotal"],
                        it["purchase_date"],
                        it["store_name"],
                        it["created_at"],
                    ),
                )
        rec["items"] = item_rows
        return rec

    def update_receipt(
        self,
        receipt_id: str,
        purchase_date: date,
        store_name: str,
        total_amount: int,
        recorded_by: str,
        items: list[dict[str, Any]],
        audit: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._connect() as conn:
            existing = conn.execute("SELECT * FROM receipts WHERE id = ?", (receipt_id,)).fetchone()
            if not existing:
                raise ValueError(f"Receipt not found: {receipt_id}")
            existing_d = self._row_to_receipt(existing)

        effective_audit = audit if audit is not None else {
            "progress_eval": existing_d["audit_progress"],
            "good_points": existing_d["audit_good"],
            "bad_points": existing_d["audit_bad"],
            "next_action": existing_d["audit_next_action"],
        }
        rec, item_rows = _prepare_receipt_and_items(
            purchase_date=purchase_date,
            store_name=store_name,
            total_amount=total_amount,
            recorded_by=recorded_by,
            items=items,
            input_type=existing_d["input_type"],
            store_raw=existing_d["store_raw"],
            raw_input_text=existing_d["raw_input_text"],
            audit=effective_audit,
            receipt_id=receipt_id,
        )
        rec["created_at"] = existing_d["created_at"]

        with self._connect() as conn:
            conn.execute(
                """
                UPDATE receipts SET
                    cycle_key = ?, purchase_date = ?, day_of_week = ?, is_weekday_visit = ?,
                    store_name = ?, total_amount = ?, recorded_by = ?,
                    audit_progress = ?, audit_good = ?, audit_bad = ?,
                    audit_next_action = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    rec["cycle_key"],
                    rec["purchase_date"],
                    rec["day_of_week"],
                    1 if rec["is_weekday_visit"] else 0,
                    rec["store_name"],
                    rec["total_amount"],
                    rec["recorded_by"],
                    rec["audit_progress"],
                    json.dumps(rec["audit_good"], ensure_ascii=False),
                    json.dumps(rec["audit_bad"], ensure_ascii=False),
                    rec["audit_next_action"],
                    rec["updated_at"],
                    receipt_id,
                ),
            )
            conn.execute("DELETE FROM receipt_items WHERE receipt_id = ?", (receipt_id,))
            for it in item_rows:
                conn.execute(
                    """
                    INSERT INTO receipt_items (
                        id, receipt_id, item_name, normalized_name, category,
                        unit_price, quantity, subtotal, purchase_date, store_name, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        it["id"],
                        it["receipt_id"],
                        it["item_name"],
                        it["normalized_name"],
                        it["category"],
                        it["unit_price"],
                        it["quantity"],
                        it["subtotal"],
                        it["purchase_date"],
                        it["store_name"],
                        it["created_at"],
                    ),
                )
        rec["items"] = item_rows
        return rec

    def delete_receipt(self, receipt_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM receipt_items WHERE receipt_id = ?", (receipt_id,))
            conn.execute("DELETE FROM receipts WHERE id = ?", (receipt_id,))

    def delete_demo_receipts(self) -> int:
        with self._connect() as conn:
            rows = conn.execute("SELECT id FROM receipts WHERE raw_input_text = 'デモデータ'").fetchall()
            ids = [r["id"] for r in rows]
            for rid in ids:
                conn.execute("DELETE FROM receipt_items WHERE receipt_id = ?", (rid,))
                conn.execute("DELETE FROM receipts WHERE id = ?", (rid,))
        return len(ids)

    def list_receipts(self, cycle_key: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if cycle_key:
                rows = conn.execute(
                    """
                    SELECT * FROM receipts
                    WHERE cycle_key = ?
                    ORDER BY purchase_date DESC, created_at DESC
                    LIMIT ?
                    """,
                    (cycle_key, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM receipts
                    ORDER BY purchase_date DESC, created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [self._row_to_receipt(r) for r in rows]

    def get_receipt_items(self, receipt_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM receipt_items WHERE receipt_id = ? ORDER BY rowid ASC",
                (receipt_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_recent_items(self, days: int = 30, reference_date: date | None = None) -> list[dict[str, Any]]:
        ref = reference_date or date.today()
        cutoff = (ref - timedelta(days=days)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT ri.*, r.recorded_by
                FROM receipt_items ri
                JOIN receipts r ON r.id = ri.receipt_id
                WHERE ri.purchase_date >= ? AND ri.purchase_date <= ?
                ORDER BY ri.purchase_date DESC, ri.created_at DESC
                """,
                (cutoff, ref.isoformat()),
            ).fetchall()
        return [dict(r) for r in rows]

    def search_items(self, query: str, limit: int = 100) -> list[dict[str, Any]]:
        q = (query or "").strip()
        with self._connect() as conn:
            if not q:
                rows = conn.execute(
                    """
                    SELECT ri.*, r.recorded_by
                    FROM receipt_items ri
                    JOIN receipts r ON r.id = ri.receipt_id
                    ORDER BY ri.purchase_date DESC, ri.created_at DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                like = f"%{q}%"
                rows = conn.execute(
                    """
                    SELECT ri.*, r.recorded_by
                    FROM receipt_items ri
                    JOIN receipts r ON r.id = ri.receipt_id
                    WHERE ri.item_name LIKE ? OR ri.normalized_name LIKE ? OR ri.store_name LIKE ?
                    ORDER BY ri.purchase_date DESC, ri.created_at DESC
                    LIMIT ?
                    """,
                    (like, like, like, limit),
                ).fetchall()
        return [dict(r) for r in rows]

    def list_all_receipt_summaries(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, cycle_key, purchase_date, day_of_week, is_weekday_visit,
                       store_name, total_amount, recorded_by
                FROM receipts
                ORDER BY purchase_date ASC
                """
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["is_weekday_visit"] = bool(d["is_weekday_visit"])
            out.append(d)
        return out


class SupabaseRepository(BaseRepository):
    """Lightweight, zero-conflict Supabase PostgREST client."""

    backend_name = "supabase"

    def __init__(self, url: str, api_key: str, timeout: int = 15) -> None:
        self.base_url = url.rstrip("/") + "/rest/v1"
        self.api_key = api_key.strip()
        self.timeout = timeout
        self.headers = {
            "apikey": self.api_key,
            "Content-Type": "application/json",
        }
        # Legacy JWT anon keys require Authorization: Bearer; new sb_publishable_ keys use apikey only
        if not self.api_key.startswith("sb_"):
            self.headers["Authorization"] = f"Bearer {self.api_key}"

    def _request(
        self,
        method: str,
        table: str,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        prefer: str | None = None,
    ) -> Any:
        headers = dict(self.headers)
        if prefer:
            headers["Prefer"] = prefer
        resp = requests.request(
            method=method,
            url=f"{self.base_url}/{table}",
            headers=headers,
            params=params,
            json=json_body,
            timeout=self.timeout,
        )
        if not resp.ok:
            raise RuntimeError(f"Supabase API error ({resp.status_code}): {resp.text[:300]}")
        if not resp.text:
            return None
        return resp.json()

    def _normalize_receipt(self, row: dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["purchase_date"] = _parse_date_str(d.get("purchase_date", ""))
        d["is_weekday_visit"] = bool(d.get("is_weekday_visit"))
        d["audit_good"] = _parse_json_list(d.get("audit_good"))
        d["audit_bad"] = _parse_json_list(d.get("audit_bad"))
        return d

    def get_settings(self) -> dict[str, Any]:
        defaults = {
            "family_members": list(DEFAULT_FAMILY_MEMBERS),
            "monthly_budget": DEFAULT_MONTHLY_BUDGET,
            "closing_day": CLOSING_DAY,
            "quick_search_tags": list(DEFAULT_QUICK_SEARCH_TAGS),
        }
        rows = self._request("GET", "app_settings", params={"key": "eq.family_config", "select": "value"})
        if rows and isinstance(rows, list) and isinstance(rows[0].get("value"), dict):
            defaults.update(rows[0]["value"])
        return defaults

    def save_settings(self, settings: dict[str, Any]) -> None:
        self._request(
            "POST",
            "app_settings",
            json_body={"key": "family_config", "value": settings, "updated_at": _now_iso()},
            prefer="resolution=merge-duplicates,return=minimal",
        )

    def get_cycle_budget(self, cycle_key: str) -> dict[str, Any]:
        start_d, end_d = get_cycle_range(cycle_key, CLOSING_DAY)
        rows = self._request("GET", "cycle_budgets", params={"cycle_key": f"eq.{cycle_key}", "select": "*"})
        if rows:
            return rows[0]
        default_budget = int(self.get_settings().get("monthly_budget", DEFAULT_MONTHLY_BUDGET))
        return {
            "cycle_key": cycle_key,
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "budget_amount": default_budget,
            "dining_memo": "",
        }

    def upsert_cycle_budget(self, cycle_key: str, budget_amount: int, dining_memo: str = "") -> dict[str, Any]:
        start_d, end_d = get_cycle_range(cycle_key, CLOSING_DAY)
        payload = {
            "cycle_key": cycle_key,
            "start_date": start_d.isoformat(),
            "end_date": end_d.isoformat(),
            "budget_amount": int(budget_amount),
            "dining_memo": dining_memo.strip(),
            "updated_at": _now_iso(),
        }
        rows = self._request(
            "POST",
            "cycle_budgets",
            json_body=payload,
            prefer="resolution=merge-duplicates,return=representation",
        )
        return rows[0] if rows else payload

    def list_cycle_budgets(self) -> dict[str, dict[str, Any]]:
        rows = self._request("GET", "cycle_budgets", params={"select": "*"}) or []
        return {r["cycle_key"]: r for r in rows}

    def create_receipt(
        self,
        purchase_date: date,
        store_name: str,
        total_amount: int,
        recorded_by: str,
        items: list[dict[str, Any]],
        input_type: str = "image",
        store_raw: str = "",
        raw_input_text: str = "",
        audit: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        rec, item_rows = _prepare_receipt_and_items(
            purchase_date=purchase_date,
            store_name=store_name,
            total_amount=total_amount,
            recorded_by=recorded_by,
            items=items,
            input_type=input_type,
            store_raw=store_raw,
            raw_input_text=raw_input_text,
            audit=audit,
        )
        self._request("POST", "receipts", json_body=rec, prefer="return=minimal")
        if item_rows:
            self._request("POST", "receipt_items", json_body=item_rows, prefer="return=minimal")
        rec["items"] = item_rows
        return rec

    def update_receipt(
        self,
        receipt_id: str,
        purchase_date: date,
        store_name: str,
        total_amount: int,
        recorded_by: str,
        items: list[dict[str, Any]],
        audit: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        rows = self._request("GET", "receipts", params={"id": f"eq.{receipt_id}", "select": "*"})
        if not rows:
            raise ValueError(f"Receipt not found: {receipt_id}")
        existing = self._normalize_receipt(rows[0])
        effective_audit = audit if audit is not None else {
            "progress_eval": existing["audit_progress"],
            "good_points": existing["audit_good"],
            "bad_points": existing["audit_bad"],
            "next_action": existing["audit_next_action"],
        }
        rec, item_rows = _prepare_receipt_and_items(
            purchase_date=purchase_date,
            store_name=store_name,
            total_amount=total_amount,
            recorded_by=recorded_by,
            items=items,
            input_type=existing["input_type"],
            store_raw=existing["store_raw"],
            raw_input_text=existing["raw_input_text"],
            audit=effective_audit,
            receipt_id=receipt_id,
        )
        patch_body = {
            "cycle_key": rec["cycle_key"],
            "purchase_date": rec["purchase_date"],
            "day_of_week": rec["day_of_week"],
            "is_weekday_visit": rec["is_weekday_visit"],
            "store_name": rec["store_name"],
            "total_amount": rec["total_amount"],
            "recorded_by": rec["recorded_by"],
            "audit_progress": rec["audit_progress"],
            "audit_good": rec["audit_good"],
            "audit_bad": rec["audit_bad"],
            "audit_next_action": rec["audit_next_action"],
            "updated_at": rec["updated_at"],
        }
        self._request("PATCH", "receipts", params={"id": f"eq.{receipt_id}"}, json_body=patch_body, prefer="return=minimal")
        self._request("DELETE", "receipt_items", params={"receipt_id": f"eq.{receipt_id}"})
        if item_rows:
            self._request("POST", "receipt_items", json_body=item_rows, prefer="return=minimal")
        rec["items"] = item_rows
        return rec

    def delete_receipt(self, receipt_id: str) -> None:
        self._request("DELETE", "receipts", params={"id": f"eq.{receipt_id}"})

    def delete_demo_receipts(self) -> int:
        rows = self._request(
            "GET",
            "receipts",
            params={"raw_input_text": "eq.デモデータ", "select": "id"},
        ) or []
        if rows:
            self._request("DELETE", "receipts", params={"raw_input_text": "eq.デモデータ"})
        return len(rows)

    def list_receipts(self, cycle_key: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "select": "*",
            "order": "purchase_date.desc,created_at.desc",
            "limit": str(limit),
        }
        if cycle_key:
            params["cycle_key"] = f"eq.{cycle_key}"
        rows = self._request("GET", "receipts", params=params) or []
        return [self._normalize_receipt(r) for r in rows]

    def get_receipt_items(self, receipt_id: str) -> list[dict[str, Any]]:
        rows = self._request(
            "GET",
            "receipt_items",
            params={"receipt_id": f"eq.{receipt_id}", "select": "*", "order": "created_at.asc"},
        ) or []
        return rows

    def list_recent_items(self, days: int = 30, reference_date: date | None = None) -> list[dict[str, Any]]:
        ref = reference_date or date.today()
        cutoff = (ref - timedelta(days=days)).isoformat()
        # PostgREST supports embedding parent receipt recorded_by via foreign key
        rows = self._request(
            "GET",
            "receipt_items",
            params={
                "select": "*,receipts(recorded_by)",
                "purchase_date": f"gte.{cutoff}",
                "order": "purchase_date.desc,created_at.desc",
                "limit": "500",
            },
        ) or []
        result = []
        for r in rows:
            if _parse_date_str(r.get("purchase_date")) > ref.isoformat():
                continue
            item = dict(r)
            parent = item.pop("receipts", None)
            item["recorded_by"] = parent.get("recorded_by", "") if isinstance(parent, dict) else ""
            result.append(item)
        return result

    def search_items(self, query: str, limit: int = 100) -> list[dict[str, Any]]:
        q = (query or "").strip()
        params: dict[str, Any] = {
            "select": "*,receipts(recorded_by)",
            "order": "purchase_date.desc,created_at.desc",
            "limit": str(limit),
        }
        if q:
            # Escape commas/parens in PostgREST or filter
            safe_q = q.replace(",", " ").replace("(", "").replace(")", "")
            params["or"] = f"(item_name.ilike.*{safe_q}*,normalized_name.ilike.*{safe_q}*,store_name.ilike.*{safe_q}*)"
        rows = self._request("GET", "receipt_items", params=params) or []
        result = []
        for r in rows:
            item = dict(r)
            parent = item.pop("receipts", None)
            item["recorded_by"] = parent.get("recorded_by", "") if isinstance(parent, dict) else ""
            result.append(item)
        return result

    def list_all_receipt_summaries(self) -> list[dict[str, Any]]:
        rows = self._request(
            "GET",
            "receipts",
            params={
                "select": "id,cycle_key,purchase_date,day_of_week,is_weekday_visit,store_name,total_amount,recorded_by",
                "order": "purchase_date.asc",
                "limit": "2000",
            },
        ) or []
        return [
            {
                **r,
                "purchase_date": _parse_date_str(r.get("purchase_date", "")),
                "is_weekday_visit": bool(r.get("is_weekday_visit")),
            }
            for r in rows
        ]


def get_repository() -> tuple[BaseRepository, str | None]:
    """Instantiate SupabaseRepository if configured, otherwise fallback to SQLiteRepository.

    Returns (repo, warning_message).
    """
    sb_url = get_secret("SUPABASE_URL")
    sb_key = get_secret("SUPABASE_KEY")
    if sb_url and sb_key and "your-project-ref" not in sb_url:
        try:
            repo = SupabaseRepository(sb_url, sb_key)
            # Lightweight connectivity probe
            repo._request("GET", "app_settings", params={"select": "key", "limit": "1"})
            return repo, None
        except Exception as exc:
            return (
                SQLiteRepository(),
                f"Supabase接続に失敗したためローカルSQLiteで起動しました（詳細: {exc}）",
            )
    return SQLiteRepository(), None
