# -*- coding: utf-8 -*-
"""Gerenciamento de usuários/clientes (SQLite + PBKDF2-HMAC-SHA256, biblioteca padrão).

Permite que o administrador (definido por USER_ADMIN/PASSWORD_ADMIN no .env) crie,
ative, desative e exclua usuários que acessam o sistema para buscar empresas (leads B2B).
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from datetime import datetime, timezone


USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,40}$")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def hash_password(password: str, salt_hex: str | None = None) -> str:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return f"pbkdf2_sha256${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, digest_hex = stored.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        calc = hash_password(password, salt_hex).split("$", 2)[2]
        return hmac.compare_digest(calc, digest_hex)
    except Exception:
        return False


class UserStore:
    """Persistência local de usuários em `<data_dir>/users.db`."""

    def __init__(self, folder: str, pg_sync=None):
        os.makedirs(folder, exist_ok=True)
        self.path = os.path.join(folder, "users.db")
        self.pg = pg_sync
        self._lock = threading.Lock()
        self._last_touch: dict[str, float] = {}
        with self._conn() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    name TEXT NOT NULL,
                    email TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'cliente',
                    plan TEXT NOT NULL DEFAULT 'Starter',
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    last_login TEXT NOT NULL DEFAULT ''
                )
            """)
            existing = {r[1] for r in c.execute("PRAGMA table_info(users)").fetchall()}
            for col, ddl in (
                ("email", "TEXT NOT NULL DEFAULT ''"),
                ("role", "TEXT NOT NULL DEFAULT 'cliente'"),
                ("plan", "TEXT NOT NULL DEFAULT 'Starter'"),
                ("active", "INTEGER NOT NULL DEFAULT 1"),
                ("last_login", "TEXT NOT NULL DEFAULT ''"),
            ):
                if col not in existing:
                    c.execute(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
        if self.pg and getattr(self.pg, "connected", False):
            self.hydrate_from_postgres()

    def hydrate_from_postgres(self) -> None:
        if not (self.pg and getattr(self.pg, "connected", False)):
            return
        pg_users = self.pg.fetch_users()
        if not pg_users:
            return
        with self._lock, self._conn() as c:
            for u in pg_users:
                if not u.get("username"):
                    continue
                c.execute(
                    "INSERT INTO users (id, username, name, email, password_hash, role, plan, active, created_at, last_login) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(id) DO UPDATE SET "
                    "username=excluded.username, name=excluded.name, email=excluded.email, "
                    "password_hash=CASE WHEN excluded.password_hash <> '' THEN excluded.password_hash ELSE users.password_hash END, "
                    "role=excluded.role, plan=excluded.plan, active=excluded.active, last_login=excluded.last_login",
                    (u["id"], u["username"], u["name"], u["email"], u["password_hash"], u["role"],
                     u["plan"], 1 if u["active"] else 0, u["created_at"] or utc_now(), u["last_login"] or ""),
                )

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        return c

    @staticmethod
    def _public(row: sqlite3.Row) -> dict:
        return {
            "id": row["id"],
            "username": row["username"],
            "name": row["name"],
            "email": row["email"],
            "role": row["role"],
            "plan": row["plan"],
            "active": bool(row["active"]),
            "created_at": row["created_at"],
            "last_login": row["last_login"],
        }

    def list_all(self) -> list[dict]:
        with self._lock, self._conn() as c:
            rows = c.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
            return [self._public(r) for r in rows]

    def get_by_username(self, username: str) -> sqlite3.Row | None:
        with self._lock, self._conn() as c:
            return c.execute("SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username.strip(),)).fetchone()

    def create(self, username: str, name: str, password: str, email: str = "", plan: str = "Starter", reserved_admin: str = "") -> dict:
        username = (username or "").strip()
        name = (name or "").strip()
        email = (email or "").strip()
        plan = (plan or "Starter").strip()[:40] or "Starter"
        if not USERNAME_RE.fullmatch(username):
            raise ValueError("Usuário deve ter de 3 a 40 caracteres (letras, números, ponto, hífen ou _).")
        if reserved_admin and username.lower() == reserved_admin.strip().lower():
            raise ValueError("Este nome de usuário é reservado ao administrador principal.")
        if not name or len(name) > 120:
            raise ValueError("Informe o nome completo (até 120 caracteres).")
        if not password or len(password) < 4:
            raise ValueError("A senha deve ter pelo menos 4 caracteres.")
        uid = str(uuid.uuid4())
        now = utc_now()
        pw_hash = hash_password(password)
        with self._lock, self._conn() as c:
            try:
                c.execute(
                    "INSERT INTO users (id, username, name, email, password_hash, role, plan, active, created_at) "
                    "VALUES (?, ?, ?, ?, ?, 'cliente', ?, 1, ?)",
                    (uid, username, name, email[:160], pw_hash, plan, now),
                )
            except sqlite3.IntegrityError:
                raise ValueError("Já existe um usuário cadastrado com esse login.")
            row = c.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            pub = self._public(row)
        if self.pg:
            self.pg.sync_user(pub, pw_hash)
        return pub

    def authenticate(self, username: str, password: str) -> tuple[dict | None, str | None]:
        """Retorna (user_public, None) se autenticado, ou (None, motivo) em caso de falha."""
        row = self.get_by_username(username)
        if not row:
            return None, "Usuário ou senha inválidos."
        if not verify_password(password, row["password_hash"]):
            return None, "Usuário ou senha inválidos."
        if not row["active"]:
            return None, "Esta conta está desativada. Fale com o administrador."
        now = utc_now()
        with self._lock, self._conn() as c:
            c.execute("UPDATE users SET last_login = ? WHERE id = ?", (now, row["id"]))
            updated = c.execute("SELECT * FROM users WHERE id = ?", (row["id"],)).fetchone()
            pub = self._public(updated)
            self._last_touch[pub["username"].lower()] = time.monotonic()
        if self.pg:
            self.pg.sync_user_last_login(pub["id"], now)
        return pub, None

    def touch_last_login(self, username: str, min_interval_sec: int = 300) -> None:
        """Atualiza ultimo_acesso (SQLite + PostgreSQL) quando um cliente ativo usa a sessão JWT."""
        uname = (username or "").strip().lower()
        if not uname:
            return
        mono = time.monotonic()
        with self._lock:
            prev = self._last_touch.get(uname, 0.0)
            if prev and (mono - prev) < min_interval_sec:
                return
            with self._conn() as c:
                row = c.execute(
                    "SELECT id FROM users WHERE username = ? COLLATE NOCASE AND active = 1",
                    (uname,),
                ).fetchone()
                if not row:
                    return
                now = utc_now()
                c.execute("UPDATE users SET last_login = ? WHERE id = ?", (now, row["id"]))
                uid = row["id"]
            self._last_touch[uname] = mono
        if self.pg:
            self.pg.sync_user_last_login(uid, now)

    def is_active_user(self, username: str) -> dict | None:
        row = self.get_by_username(username)
        if not row or not row["active"]:
            return None
        return self._public(row)

    def set_active(self, uid: str, active: bool) -> dict | None:
        with self._lock, self._conn() as c:
            cur = c.execute("UPDATE users SET active = ? WHERE id = ?", (1 if active else 0, uid))
            if cur.rowcount == 0:
                return None
            row = c.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            pub = self._public(row)
        if self.pg:
            self.pg.sync_user(pub)
        return pub

    def delete(self, uid: str) -> bool:
        with self._lock, self._conn() as c:
            cur = c.execute("DELETE FROM users WHERE id = ?", (uid,))
            gone = cur.rowcount > 0
        if gone and self.pg:
            self.pg.delete_user(uid)
        return gone
