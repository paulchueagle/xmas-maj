"""Standalone HTTP server for 聖誕雀魂盃 2026 tournament registration and admin."""

from __future__ import annotations

import csv
import hmac
import io
import json
import mimetypes
import os
import random
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = (BASE_DIR / "static").resolve()

HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "xmas2026")
MAX_PLAYERS = int(os.environ.get("MAX_PLAYERS", "64"))
DB_PATH = Path(os.environ.get("DB_PATH", str(BASE_DIR / "data" / "tournament.db")))

EVENT_NAME = "聖誕雀魂盃 2026"
EVENT_TIME = "2026-12-25T20:00:00+08:00"
ALLOWED_RANKS = ["初心", "雀士", "雀傑", "雀豪", "雀聖", "魂天"]
RANK_TIER = {rank: idx for idx, rank in enumerate(ALLOWED_RANKS)}
SEAT_WINDS = ["東家", "南家", "西家", "北家"]
SESSION_COOKIE_NAME = "admin_session"
SESSION_TTL_SECONDS = 86400
TZ_TAIPEI = timezone(timedelta(hours=8))

DB_LOCK = threading.Lock()
SESSION_LOCK = threading.Lock()
SESSIONS: dict[str, float] = {}

MAHJONG_ID_RE = re.compile(r"^\d{5,12}$")


def now_taipei_iso() -> str:
    return datetime.now(TZ_TAIPEI).isoformat(timespec="seconds")


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with DB_LOCK:
        conn = get_connection()
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS registrations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    mahjong_nickname TEXT NOT NULL,
                    mahjong_id TEXT NOT NULL UNIQUE,
                    discord_id TEXT NOT NULL,
                    discord_id_norm TEXT NOT NULL UNIQUE,
                    rank TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('confirmed', 'waitlist')),
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
        finally:
            conn.close()


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "mahjong_nickname": row["mahjong_nickname"],
        "mahjong_id": row["mahjong_id"],
        "discord_id": row["discord_id"],
        "rank": row["rank"],
        "status": row["status"],
        "created_at": row["created_at"],
    }


def get_counts(conn: sqlite3.Connection) -> tuple[int, int]:
    confirmed_count = conn.execute(
        "SELECT COUNT(*) FROM registrations WHERE status = 'confirmed'"
    ).fetchone()[0]
    waitlist_count = conn.execute(
        "SELECT COUNT(*) FROM registrations WHERE status = 'waitlist'"
    ).fetchone()[0]
    return int(confirmed_count), int(waitlist_count)


def get_saved_tables(conn: sqlite3.Connection) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT value FROM meta WHERE key = 'saved_tables'"
    ).fetchone()
    if not row:
        return None
    try:
        return json.loads(row["value"])
    except json.JSONDecodeError:
        return None


def save_tables(conn: sqlite3.Connection, payload: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO meta (key, value) VALUES ('saved_tables', ?)
        ON CONFLICT(key) DO UPDATE SET value = excluded.value
        """,
        (json.dumps(payload, ensure_ascii=False),),
    )


def create_session() -> str:
    token = secrets.token_urlsafe(32)
    expiry = time.time() + SESSION_TTL_SECONDS
    with SESSION_LOCK:
        now = time.time()
        expired = [k for k, v in SESSIONS.items() if v <= now]
        for k in expired:
            del SESSIONS[k]
        SESSIONS[token] = expiry
    return token


def is_valid_session(token: str | None) -> bool:
    if not token:
        return False
    now = time.time()
    with SESSION_LOCK:
        expiry = SESSIONS.get(token)
        if expiry is None:
            return False
        if expiry <= now:
            del SESSIONS[token]
            return False
        return True


def revoke_session(token: str | None) -> None:
    if not token:
        return
    with SESSION_LOCK:
        SESSIONS.pop(token, None)


def build_table_assignments(
    players: list[dict[str, Any]], mode: str
) -> dict[str, Any]:
    player_count = len(players)
    if player_count == 0:
        return {
            "mode": mode,
            "generated_at": now_taipei_iso(),
            "table_count": 0,
            "player_count": 0,
            "tables": [],
            "discord_text": "目前尚無正取參賽者，無法進行分桌。",
        }

    table_count = (player_count + 3) // 4
    pool = list(players)

    if mode == "balanced":
        # Group by rank tier (highest first), shuffle within each tier for variety,
        # then snake-draft across tables so average skill stays balanced.
        by_tier: dict[int, list[dict[str, Any]]] = {}
        for p in pool:
            tier = RANK_TIER.get(p["rank"], 0)
            by_tier.setdefault(tier, []).append(p)
        ordered: list[dict[str, Any]] = []
        for tier in sorted(by_tier.keys(), reverse=True):
            bucket = by_tier[tier]
            random.shuffle(bucket)
            ordered.extend(bucket)

        buckets: list[list[dict[str, Any]]] = [[] for _ in range(table_count)]
        for idx, player in enumerate(ordered):
            round_idx = idx // table_count
            pos = idx % table_count
            target_table = pos if round_idx % 2 == 0 else (table_count - 1 - pos)
            buckets[target_table].append(player)
        for bucket in buckets:
            random.shuffle(bucket)
    else:
        random.shuffle(pool)
        buckets = [pool[i * 4 : (i + 1) * 4] for i in range(table_count)]

    tables: list[dict[str, Any]] = []
    mode_label = "段位均衡分桌" if mode == "balanced" else "完全隨機分桌"
    lines = [
        f"🎄 **{EVENT_NAME} 分桌名單** 🀄",
        "📅 **時間**：2026/12/25（五）20:00 (UTC+8)",
        f"🎲 **分桌方式**：{mode_label}（共 {player_count} 人 / {table_count} 桌）",
        "",
    ]

    for idx, members in enumerate(buckets, start=1):
        table_players = []
        lines.append(f"**【第 {idx} 桌】**")
        for seat_idx, member in enumerate(members):
            wind = SEAT_WINDS[seat_idx] if seat_idx < len(SEAT_WINDS) else f"席次 {seat_idx + 1}"
            entry = {
                "seat": wind,
                "id": member["id"],
                "mahjong_nickname": member["mahjong_nickname"],
                "mahjong_id": member["mahjong_id"],
                "discord_id": member["discord_id"],
                "rank": member["rank"],
            }
            table_players.append(entry)
            lines.append(
                f"- {wind}：{member['mahjong_nickname']}（{member['rank']}｜雀魂 ID: `{member['mahjong_id']}`｜DC: `{member['discord_id']}`）"
            )
        lines.append("")
        tables.append({"table_number": idx, "table_name": f"第 {idx} 桌", "players": table_players})

    lines.append("請各位選手於 **19:45** 前至 Discord 報到並確認好友 ID！")

    return {
        "mode": mode,
        "generated_at": now_taipei_iso(),
        "table_count": table_count,
        "player_count": player_count,
        "tables": tables,
        "discord_text": "\n".join(lines),
    }


class TournamentHandler(BaseHTTPRequestHandler):
    server_version = "ChristmasMahjongCup/1.0"

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console logs readable with timestamp.
        timestamp = datetime.now(TZ_TAIPEI).strftime("%H:%M:%S")
        print(f"[{timestamp}] {self.address_string()} - {format % args}")

    def get_session_token(self) -> str | None:
        cookie_header = self.headers.get("Cookie")
        if not cookie_header:
            return None
        cookie = SimpleCookie()
        try:
            cookie.load(cookie_header)
        except Exception:
            return None
        morsel = cookie.get(SESSION_COOKIE_NAME)
        return morsel.value if morsel else None

    def is_authenticated(self) -> bool:
        return is_valid_session(self.get_session_token())

    def send_json(
        self,
        status: int,
        payload: Any,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, file_path: Path) -> None:
        if not file_path.is_file():
            self.send_json(HTTPStatus.NOT_FOUND, {"error": "找不到資源"})
            return
        mime_type, _ = mimetypes.guess_type(str(file_path))
        if file_path.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif file_path.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif file_path.suffix == ".js":
            content_type = "application/javascript; charset=utf-8"
        else:
            content_type = mime_type or "application/octet-stream"

        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def read_json_body(self) -> dict[str, Any] | None:
        content_length = int(self.headers.get("Content-Length", "0") or "0")
        if content_length <= 0 or content_length > 65536:
            return None
        raw = self.rfile.read(content_length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    def require_auth(self) -> bool:
        if not self.is_authenticated():
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "尚未登入或登入已逾時，請重新輸入管理密碼。"})
            return False
        return True

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            self.send_file(STATIC_DIR / "index.html")
            return
        if path == "/admin":
            self.send_file(STATIC_DIR / "admin.html")
            return
        if path.startswith("/static/"):
            rel = path[len("/static/") :]
            if not rel:
                self.send_json(HTTPStatus.NOT_FOUND, {"error": "找不到檔案"})
                return
            candidate = (STATIC_DIR / rel).resolve()
            if STATIC_DIR not in candidate.parents:
                self.send_json(HTTPStatus.FORBIDDEN, {"error": "禁止存取此路徑"})
                return
            self.send_file(candidate)
            return

        if path == "/api/status":
            self.handle_status()
            return
        if path == "/api/admin/me":
            self.send_json(HTTPStatus.OK, {"authenticated": self.is_authenticated()})
            return
        if path == "/api/admin/registrations":
            if self.require_auth():
                self.handle_admin_list()
            return
        if path == "/api/admin/export.csv":
            if self.require_auth():
                self.handle_export_csv()
            return
        if path == "/api/admin/tables":
            if self.require_auth():
                self.handle_get_tables()
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"error": "找不到 API 路徑"})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/register":
            self.handle_register()
            return
        if path == "/api/admin/login":
            self.handle_login()
            return
        if path == "/api/admin/logout":
            self.handle_logout()
            return
        if path == "/api/admin/tables/generate":
            if self.require_auth():
                self.handle_generate_tables()
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"error": "找不到 API 路徑"})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/admin/registrations/"):
            if not self.require_auth():
                return
            raw_id = path[len("/api/admin/registrations/") :]
            if not raw_id.isdigit():
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": "無效的報名編號"})
                return
            qs = parse_qs(parsed.query)
            auto_promote = qs.get("auto_promote", ["true"])[0].lower() != "false"
            self.handle_delete_registration(int(raw_id), auto_promote)
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"error": "找不到 API 路徑"})

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/admin/registrations/"):
            if not self.require_auth():
                return
            raw_id = path[len("/api/admin/registrations/") :]
            if not raw_id.isdigit():
                self.send_json(HTTPStatus.BAD_REQUEST, {"error": "無效的報名編號"})
                return
            self.handle_patch_registration(int(raw_id))
            return

        self.send_json(HTTPStatus.NOT_FOUND, {"error": "找不到 API 路徑"})

    def handle_status(self) -> None:
        conn = get_connection()
        try:
            confirmed_count, waitlist_count = get_counts(conn)
        finally:
            conn.close()
        self.send_json(
            HTTPStatus.OK,
            {
                "event_name": EVENT_NAME,
                "event_time": EVENT_TIME,
                "max_players": MAX_PLAYERS,
                "confirmed_count": confirmed_count,
                "waitlist_count": waitlist_count,
                "remaining_seats": max(0, MAX_PLAYERS - confirmed_count),
            },
        )

    def handle_register(self) -> None:
        body = self.read_json_body()
        if body is None:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "請提供有效的 JSON 報名資料"})
            return

        nickname = str(body.get("mahjong_nickname", "")).strip()
        mahjong_id = re.sub(r"\s+", "", str(body.get("mahjong_id", "")))
        discord_id = str(body.get("discord_id", "")).strip()
        rank = str(body.get("rank", "")).strip()

        if not (1 <= len(nickname) <= 40):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "請填寫 1 到 40 字以內的雀魂暱稱。"})
            return
        if not MAHJONG_ID_RE.match(mahjong_id):
            self.send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "雀魂好友 ID 格式不正確，請輸入 5 到 12 位純數字 ID。"},
            )
            return
        if not (2 <= len(discord_id) <= 64):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "請填寫 2 到 64 字以內的 Discord ID。"})
            return
        if rank not in ALLOWED_RANKS:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "請選擇有效的雀魂段位。"})
            return

        discord_id_norm = discord_id.lower()
        created_at = now_taipei_iso()

        with DB_LOCK:
            conn = get_connection()
            try:
                conn.execute("BEGIN IMMEDIATE")
                existing_mj = conn.execute(
                    "SELECT id FROM registrations WHERE mahjong_id = ?",
                    (mahjong_id,),
                ).fetchone()
                if existing_mj:
                    conn.execute("ROLLBACK")
                    self.send_json(
                        HTTPStatus.CONFLICT,
                        {"error": f"雀魂 ID「{mahjong_id}」已經報名過囉！如需修改請聯絡群組管理員。"},
                    )
                    return

                existing_dc = conn.execute(
                    "SELECT id FROM registrations WHERE discord_id_norm = ?",
                    (discord_id_norm,),
                ).fetchone()
                if existing_dc:
                    conn.execute("ROLLBACK")
                    self.send_json(
                        HTTPStatus.CONFLICT,
                        {"error": f"Discord ID「{discord_id}」已經報名過囉！每人限報名一次。"},
                    )
                    return

                confirmed_count, waitlist_count = get_counts(conn)
                if confirmed_count < MAX_PLAYERS:
                    status = "confirmed"
                    position = confirmed_count + 1
                else:
                    status = "waitlist"
                    position = waitlist_count + 1

                cur = conn.execute(
                    """
                    INSERT INTO registrations (
                        mahjong_nickname, mahjong_id, discord_id, discord_id_norm,
                        rank, status, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        nickname,
                        mahjong_id,
                        discord_id,
                        discord_id_norm,
                        rank,
                        status,
                        created_at,
                    ),
                )
                reg_id = cur.lastrowid
                conn.execute("COMMIT")

                new_confirmed, new_waitlist = get_counts(conn)
                self.send_json(
                    HTTPStatus.CREATED,
                    {
                        "id": reg_id,
                        "mahjong_nickname": nickname,
                        "mahjong_id": mahjong_id,
                        "discord_id": discord_id,
                        "rank": rank,
                        "status": status,
                        "position": position,
                        "created_at": created_at,
                        "counts": {
                            "max_players": MAX_PLAYERS,
                            "confirmed_count": new_confirmed,
                            "waitlist_count": new_waitlist,
                            "remaining_seats": max(0, MAX_PLAYERS - new_confirmed),
                        },
                    },
                )
            except sqlite3.IntegrityError:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                self.send_json(
                    HTTPStatus.CONFLICT,
                    {"error": "此雀魂 ID 或 Discord ID 已經報名過囉！"},
                )
            except Exception as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                self.send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"伺服器寫入失敗：{exc}"},
                )
            finally:
                conn.close()

    def handle_login(self) -> None:
        body = self.read_json_body()
        if body is None:
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "請提供密碼"})
            return
        password = str(body.get("password", ""))
        if not hmac.compare_digest(password.encode("utf-8"), ADMIN_PASSWORD.encode("utf-8")):
            self.send_json(HTTPStatus.UNAUTHORIZED, {"error": "管理密碼錯誤，請再試一次。"})
            return

        token = create_session()
        cookie_val = (
            f"{SESSION_COOKIE_NAME}={token}; HttpOnly; SameSite=Strict; "
            f"Path=/; Max-Age={SESSION_TTL_SECONDS}"
        )
        self.send_json(
            HTTPStatus.OK,
            {"authenticated": True},
            extra_headers={"Set-Cookie": cookie_val},
        )

    def handle_logout(self) -> None:
        revoke_session(self.get_session_token())
        cookie_val = (
            f"{SESSION_COOKIE_NAME}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0"
        )
        self.send_json(
            HTTPStatus.OK,
            {"authenticated": False},
            extra_headers={"Set-Cookie": cookie_val},
        )

    def handle_admin_list(self) -> None:
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT id, mahjong_nickname, mahjong_id, discord_id, rank, status, created_at
                FROM registrations
                ORDER BY status ASC, id ASC
                """
            ).fetchall()
            confirmed_count, waitlist_count = get_counts(conn)
            saved_tables = get_saved_tables(conn)
        finally:
            conn.close()

        items = [row_to_dict(r) for r in rows]
        rank_breakdown: dict[str, int] = {r: 0 for r in ALLOWED_RANKS}
        for item in items:
            if item["rank"] in rank_breakdown:
                rank_breakdown[item["rank"]] += 1

        self.send_json(
            HTTPStatus.OK,
            {
                "max_players": MAX_PLAYERS,
                "confirmed_count": confirmed_count,
                "waitlist_count": waitlist_count,
                "remaining_seats": max(0, MAX_PLAYERS - confirmed_count),
                "rank_breakdown": rank_breakdown,
                "registrations": items,
                "saved_tables": saved_tables,
            },
        )

    def handle_delete_registration(self, reg_id: int, auto_promote: bool) -> None:
        with DB_LOCK:
            conn = get_connection()
            try:
                conn.execute("BEGIN IMMEDIATE")
                target = conn.execute(
                    "SELECT * FROM registrations WHERE id = ?", (reg_id,)
                ).fetchone()
                if not target:
                    conn.execute("ROLLBACK")
                    self.send_json(HTTPStatus.NOT_FOUND, {"error": "找不到該筆報名資料"})
                    return

                conn.execute("DELETE FROM registrations WHERE id = ?", (reg_id,))
                promoted: dict[str, Any] | None = None

                if auto_promote and target["status"] == "confirmed":
                    next_waitlist = conn.execute(
                        """
                        SELECT * FROM registrations
                        WHERE status = 'waitlist'
                        ORDER BY id ASC
                        LIMIT 1
                        """
                    ).fetchone()
                    if next_waitlist:
                        conn.execute(
                            "UPDATE registrations SET status = 'confirmed' WHERE id = ?",
                            (next_waitlist["id"],),
                        )
                        promoted_row = conn.execute(
                            "SELECT * FROM registrations WHERE id = ?",
                            (next_waitlist["id"],),
                        ).fetchone()
                        if promoted_row:
                            promoted = row_to_dict(promoted_row)

                conn.execute("COMMIT")
                self.send_json(
                    HTTPStatus.OK,
                    {"deleted": True, "deleted_id": reg_id, "promoted": promoted},
                )
            except Exception as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                self.send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"刪除失敗：{exc}"},
                )
            finally:
                conn.close()

    def handle_patch_registration(self, reg_id: int) -> None:
        body = self.read_json_body()
        if body is None or body.get("status") not in ("confirmed", "waitlist"):
            self.send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "請指定有效狀態（confirmed 或 waitlist）"},
            )
            return

        new_status = str(body["status"])
        with DB_LOCK:
            conn = get_connection()
            try:
                conn.execute("BEGIN IMMEDIATE")
                target = conn.execute(
                    "SELECT * FROM registrations WHERE id = ?", (reg_id,)
                ).fetchone()
                if not target:
                    conn.execute("ROLLBACK")
                    self.send_json(HTTPStatus.NOT_FOUND, {"error": "找不到該筆報名資料"})
                    return

                if target["status"] != new_status and new_status == "confirmed":
                    confirmed_count, _ = get_counts(conn)
                    if confirmed_count >= MAX_PLAYERS:
                        conn.execute("ROLLBACK")
                        self.send_json(
                            HTTPStatus.CONFLICT,
                            {"error": f"正取名額已滿（{MAX_PLAYERS} 人），無法直接遞補。請先移除或調動其他正取選手。"},
                        )
                        return

                conn.execute(
                    "UPDATE registrations SET status = ? WHERE id = ?",
                    (new_status, reg_id),
                )
                updated = conn.execute(
                    "SELECT * FROM registrations WHERE id = ?", (reg_id,)
                ).fetchone()
                conn.execute("COMMIT")
                self.send_json(HTTPStatus.OK, {"registration": row_to_dict(updated)})
            except Exception as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                self.send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"更新失敗：{exc}"},
                )
            finally:
                conn.close()

    def handle_export_csv(self) -> None:
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT id, status, mahjong_nickname, mahjong_id, discord_id, rank, created_at
                FROM registrations
                ORDER BY status ASC, id ASC
                """
            ).fetchall()
        finally:
            conn.close()

        buf = io.StringIO()
        buf.write("\ufeff")
        writer = csv.writer(buf)
        writer.writerow(["編號", "狀態", "雀魂暱稱", "雀魂ID", "Discord ID", "段位", "報名時間"])
        for row in rows:
            status_label = "正取" if row["status"] == "confirmed" else "候補"
            writer.writerow(
                [
                    row["id"],
                    status_label,
                    row["mahjong_nickname"],
                    row["mahjong_id"],
                    row["discord_id"],
                    row["rank"],
                    row["created_at"],
                ]
            )

        data = buf.getvalue().encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header(
            "Content-Disposition",
            'attachment; filename="christmas-mahjong-registrations.csv"',
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def handle_generate_tables(self) -> None:
        body = self.read_json_body() or {}
        mode = str(body.get("mode", "random")).strip()
        if mode not in ("random", "balanced"):
            self.send_json(HTTPStatus.BAD_REQUEST, {"error": "無效的分桌模式"})
            return

        with DB_LOCK:
            conn = get_connection()
            try:
                rows = conn.execute(
                    """
                    SELECT id, mahjong_nickname, mahjong_id, discord_id, rank, status, created_at
                    FROM registrations
                    WHERE status = 'confirmed'
                    ORDER BY id ASC
                    """
                ).fetchall()
                players = [row_to_dict(r) for r in rows]
                assignment = build_table_assignments(players, mode)
                conn.execute("BEGIN IMMEDIATE")
                save_tables(conn, assignment)
                conn.execute("COMMIT")
            except Exception as exc:
                try:
                    conn.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                self.send_json(
                    HTTPStatus.INTERNAL_SERVER_ERROR,
                    {"error": f"產生分桌失敗：{exc}"},
                )
                return
            finally:
                conn.close()

        self.send_json(HTTPStatus.OK, assignment)

    def handle_get_tables(self) -> None:
        conn = get_connection()
        try:
            saved = get_saved_tables(conn)
        finally:
            conn.close()
        self.send_json(HTTPStatus.OK, {"saved_tables": saved})


def run_server() -> None:
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), TournamentHandler)
    print(f"=== {EVENT_NAME} 報名系統已啟動 ===")
    print(f"前台報名頁：http://localhost:{PORT}/")
    print(f"管理員後台：http://localhost:{PORT}/admin")
    print(f"資料庫位置：{DB_PATH}")
    print(f"正取人數上限：{MAX_PLAYERS} 人")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在關閉伺服器...")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()
