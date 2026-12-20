# -*- coding: utf-8 -*-
"""Conexão e migração idempotente com o banco PostgreSQL (`web_screpar`) + helper SQLite.

Regras:
- Cria tabelas, colunas e índices SOMENTE se ainda não existirem (`IF NOT EXISTS`).
- Nunca apaga ou recria tabelas existentes.
- Sincroniza usuários, jobs (minerações) e leads (empresas) para o PostgreSQL `web_screpar`
  quando o driver (`psycopg` ou `psycopg2`) estiver instalado e o banco estiver acessível.
- Se o PostgreSQL ainda não estiver rodando localmente, o sistema continua funcionando
  normalmente usando SQLite (`jobs.db` + `users.db`) sem travar.
"""
from __future__ import annotations

import json
import os
import urllib.parse


DEFAULT_DB_NAME = "web_screpar"


def _strip_quotes(v: str) -> str:
    v = (v or "").strip()
    while len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
        v = v[1:-1].strip()
    return v


def normalize_database_url(url: str) -> str:
    u = _strip_quotes(url)
    if not u:
        return ""
    if u.lower().startswith("postgres://"):
        u = "postgresql://" + u[len("postgres://"):]
    return u


def build_database_url(env: dict[str, str] | None = None) -> str:
    src = env or os.environ
    for key in ("DATABASE_URL", "DATABASE_PUBLIC_URL", "DATABASE_PRIVATE_URL", "POSTGRES_URL"):
        val = normalize_database_url(src.get(key, "") or os.environ.get(key, ""))
        if val and "://" in val:
            return val
    host = _strip_quotes(src.get("PGHOST") or os.environ.get("PGHOST") or "")
    if not host:
        return ""
    user = _strip_quotes(src.get("PGUSER") or os.environ.get("PGUSER") or "postgres")
    password = _strip_quotes(src.get("PGPASSWORD") or os.environ.get("PGPASSWORD") or "")
    port = _strip_quotes(src.get("PGPORT") or os.environ.get("PGPORT") or "5432")
    dbname = _strip_quotes(src.get("PGDATABASE") or os.environ.get("PGDATABASE") or DEFAULT_DB_NAME)
    return f"postgresql://{urllib.parse.quote_plus(user)}:{urllib.parse.quote_plus(password)}@{host}:{port}/{dbname}"


def mask_url(url: str) -> str:
    if not url:
        return "(não configurado)"
    try:
        p = urllib.parse.urlsplit(url)
        if p.password:
            netloc = f"{p.username or ''}:***@{p.hostname or ''}" + (f":{p.port}" if p.port else "")
            return urllib.parse.urlunsplit((p.scheme, netloc, p.path, p.query, p.fragment))
    except Exception:
        pass
    return url


def ensure_sqlite_columns(conn, table: str, columns: list[tuple[str, str]]) -> list[str]:
    """Adiciona em `table` apenas as colunas que ainda não existem no SQLite."""
    existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    added = []
    for col, ddl in columns:
        if col not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
            added.append(col)
    return added


def _import_pg_driver():
    try:
        import psycopg  # type: ignore
        return "psycopg", psycopg
    except ImportError:
        pass
    try:
        import psycopg2  # type: ignore
        return "psycopg2", psycopg2
    except ImportError:
        return None, None


PG_SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS clientes (
        id TEXT PRIMARY KEY,
        username VARCHAR(60) NOT NULL UNIQUE,
        nome VARCHAR(160) NOT NULL,
        email VARCHAR(200) NOT NULL DEFAULT '',
        senha_hash TEXT NOT NULL DEFAULT '',
        role VARCHAR(30) NOT NULL DEFAULT 'cliente',
        plano VARCHAR(40) NOT NULL DEFAULT 'Starter',
        ativo BOOLEAN NOT NULL DEFAULT TRUE,
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        ultimo_acesso TIMESTAMPTZ
    )
    """,
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS username VARCHAR(60)",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS role VARCHAR(30) NOT NULL DEFAULT 'cliente'",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS plano VARCHAR(40) NOT NULL DEFAULT 'Starter'",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS ativo BOOLEAN NOT NULL DEFAULT TRUE",
    "ALTER TABLE clientes ADD COLUMN IF NOT EXISTS ultimo_acesso TIMESTAMPTZ",
    """
    CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        nome VARCHAR(200) NOT NULL,
        status VARCHAR(24) NOT NULL DEFAULT 'pending',
        parametros_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        progresso_json JSONB NOT NULL DEFAULT '{}'::jsonb,
        total_lugares INTEGER NOT NULL DEFAULT 0,
        erro TEXT NOT NULL DEFAULT '',
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS owner_user VARCHAR(60) NOT NULL DEFAULT ''",
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS total_lugares INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS erro TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()",
    "CREATE INDEX IF NOT EXISTS idx_jobs_owner_criado ON jobs (owner_user, criado_em DESC)",
    "CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs (status)",
    """
    CREATE TABLE IF NOT EXISTS leads (
        id BIGSERIAL PRIMARY KEY,
        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        place_key VARCHAR(240) NOT NULL,
        place_id VARCHAR(140) NOT NULL DEFAULT '',
        titulo VARCHAR(240) NOT NULL DEFAULT '',
        categoria VARCHAR(160) NOT NULL DEFAULT '',
        telefone VARCHAR(80) NOT NULL DEFAULT '',
        emails TEXT NOT NULL DEFAULT '',
        website TEXT NOT NULL DEFAULT '',
        endereco TEXT NOT NULL DEFAULT '',
        nota VARCHAR(16) NOT NULL DEFAULT '',
        total_avaliacoes VARCHAR(32) NOT NULL DEFAULT '',
        instagram TEXT NOT NULL DEFAULT '',
        facebook TEXT NOT NULL DEFAULT '',
        linkedin TEXT NOT NULL DEFAULT '',
        tiktok TEXT NOT NULL DEFAULT '',
        youtube TEXT NOT NULL DEFAULT '',
        x_twitter TEXT NOT NULL DEFAULT '',
        dados_brutos JSONB,
        coletado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (job_id, place_key)
    )
    """,
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS owner_user VARCHAR(60) NOT NULL DEFAULT ''",
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS place_key VARCHAR(240) NOT NULL DEFAULT ''",
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS instagram TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS facebook TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS linkedin TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS tiktok TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS youtube TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS x_twitter TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE leads ADD COLUMN IF NOT EXISTS dados_brutos JSONB",
    "CREATE INDEX IF NOT EXISTS idx_leads_job ON leads (job_id)",
    "CREATE INDEX IF NOT EXISTS idx_leads_owner ON leads (owner_user)",
    "CREATE UNIQUE INDEX IF NOT EXISTS idx_leads_job_place_key ON leads (job_id, place_key)",
    """
    CREATE TABLE IF NOT EXISTS whatsapp_dispatches (
        id BIGSERIAL PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        phone_digits VARCHAR(32) NOT NULL,
        job_id TEXT NOT NULL DEFAULT '',
        lead_title VARCHAR(240) NOT NULL DEFAULT '',
        mensagem TEXT NOT NULL DEFAULT '',
        enviado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (owner_user, phone_digits)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_wa_dispatch_owner ON whatsapp_dispatches (owner_user)",
    """
    CREATE TABLE IF NOT EXISTS whatsapp_instances (
        owner_user VARCHAR(60) PRIMARY KEY,
        instance_name VARCHAR(64) NOT NULL,
        atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
]


class PostgresSync:
    """Sincronizador opcional e idempotente para o banco PostgreSQL `web_screpar`."""

    def __init__(self, env: dict[str, str] | None = None, log=print):
        self.url = build_database_url(env)
        self.log = log
        self.driver_name, self.driver = _import_pg_driver()
        self.connected = False
        self.status = "sqlite_only"
        self.dbname = DEFAULT_DB_NAME
        if self.url:
            try:
                p = urllib.parse.urlsplit(self.url).path.lstrip("/")
                if p:
                    self.dbname = p
            except Exception:
                pass
        if self.url and self.driver:
            self.ensure_schema()
        elif self.url and not self.driver:
            self.status = "driver_missing"
            self.log(f"banco PostgreSQL ({self.dbname}) configurado no .env, mas driver psycopg2 não está instalado; usando SQLite local")

    def _connect(self):
        return self.driver.connect(self.url, connect_timeout=4)

    def ensure_schema(self) -> bool:
        if not (self.url and self.driver):
            return False
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        for stmt in PG_SCHEMA_STATEMENTS:
                            cur.execute(stmt)
            finally:
                conn.close()
            self.connected = True
            self.status = "connected"
            self.log(f"banco PostgreSQL ({self.dbname}) conectado e tabelas verificadas (IF NOT EXISTS)")
            return True
        except UnicodeDecodeError:
            self.connected = False
            self.status = "auth_failed"
            self.log(f"banco PostgreSQL ({self.dbname}): falha de autenticação (usuário ou senha incorretos no backend/.env); mantendo gravação em SQLite local")
            return False
        except Exception as e:
            self.connected = False
            self.status = f"unreachable:{type(e).__name__}"
            detail = " ".join(str(e).split())[:180]
            self.log(f"banco PostgreSQL ({self.dbname}) indisponível no momento ({type(e).__name__}: {detail}); mantendo gravação em SQLite local")
            return False

    def info(self) -> dict[str, str | bool]:
        return {
            "configured": bool(self.url),
            "connected": self.connected,
            "status": self.status,
            "name": self.dbname,
            "url_masked": mask_url(self.url),
        }

    def sync_job(self, jid: str, owner_user: str, name: str, status: str, data: dict, progress: dict, error: str = ""):
        if not self.connected:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO jobs (id, owner_user, nome, status, parametros_json, progresso_json, total_lugares, erro, atualizado_em)
                            VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s, NOW())
                            ON CONFLICT (id) DO UPDATE SET
                                status = EXCLUDED.status,
                                progresso_json = EXCLUDED.progresso_json,
                                total_lugares = EXCLUDED.total_lugares,
                                erro = EXCLUDED.erro,
                                atualizado_em = NOW()
                            """,
                            (jid, owner_user or "", name[:200], status, json.dumps(data), json.dumps(progress),
                             int((progress or {}).get("places") or 0), (error or "")[:500]),
                        )
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso sync_job PostgreSQL: {type(e).__name__}")

    def sync_leads(self, jid: str, owner_user: str, rows: list[dict]):
        if not (self.connected and rows):
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        for i, r in enumerate(rows):
                            pkey = (r.get("data_id") or r.get("place_id") or r.get("link") or r.get("title") or f"row-{i}")[:240]
                            cur.execute(
                                """
                                INSERT INTO leads (
                                    job_id, owner_user, place_key, place_id, titulo, categoria, telefone,
                                    emails, website, endereco, nota, total_avaliacoes,
                                    instagram, facebook, linkedin, tiktok, youtube, x_twitter, dados_brutos
                                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                                ON CONFLICT (job_id, place_key) DO UPDATE SET
                                    telefone = EXCLUDED.telefone,
                                    emails = EXCLUDED.emails,
                                    website = EXCLUDED.website,
                                    nota = EXCLUDED.nota,
                                    total_avaliacoes = EXCLUDED.total_avaliacoes,
                                    instagram = EXCLUDED.instagram,
                                    facebook = EXCLUDED.facebook,
                                    linkedin = EXCLUDED.linkedin,
                                    tiktok = EXCLUDED.tiktok,
                                    youtube = EXCLUDED.youtube,
                                    x_twitter = EXCLUDED.x_twitter,
                                    dados_brutos = EXCLUDED.dados_brutos
                                """,
                                (
                                    jid, owner_user or "", pkey, (r.get("place_id") or "")[:140],
                                    (r.get("title") or "")[:240], (r.get("category") or "")[:160],
                                    (r.get("phone") or "")[:80], r.get("emails") or "", r.get("website") or "",
                                    r.get("address") or "", str(r.get("review_rating") or "")[:16],
                                    str(r.get("review_count") or "")[:32],
                                    r.get("instagram") or "", r.get("facebook") or "", r.get("linkedin") or "",
                                    r.get("tiktok") or "", r.get("youtube") or "", r.get("x") or "",
                                    json.dumps(r, ensure_ascii=False),
                                ),
                            )
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso sync_leads PostgreSQL: {type(e).__name__}")

    def delete_job(self, jid: str):
        if not self.connected:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute("DELETE FROM jobs WHERE id = %s", (jid,))
            finally:
                conn.close()
        except Exception:
            pass

    def sync_user(self, u: dict, password_hash: str = ""):
        if not self.connected:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO clientes (id, username, nome, email, senha_hash, role, plano, ativo)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO UPDATE SET
                                nome = EXCLUDED.nome,
                                email = EXCLUDED.email,
                                plano = EXCLUDED.plano,
                                ativo = EXCLUDED.ativo
                            """,
                            (u["id"], u["username"], u["name"], u.get("email", ""), password_hash,
                             u.get("role", "cliente"), u.get("plan", "Starter"), bool(u.get("active", True))),
                        )
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso sync_user PostgreSQL: {type(e).__name__}")

    def delete_user(self, uid: str):
        if not self.connected:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute("DELETE FROM clientes WHERE id = %s", (uid,))
            finally:
                conn.close()
        except Exception:
            pass

    def sync_whatsapp_dispatch(self, owner_user: str, phone_digits: str, job_id: str, lead_title: str, message: str):
        if not self.connected or not phone_digits:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO whatsapp_dispatches (owner_user, phone_digits, job_id, lead_title, mensagem, enviado_em)
                            VALUES (%s, %s, %s, %s, %s, NOW())
                            ON CONFLICT (owner_user, phone_digits) DO UPDATE SET
                                job_id = EXCLUDED.job_id,
                                lead_title = EXCLUDED.lead_title,
                                mensagem = EXCLUDED.mensagem,
                                enviado_em = NOW()
                            """,
                            ((owner_user or "").lower(), phone_digits[:32], job_id or "", (lead_title or "")[:240], (message or "")[:2000]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def delete_whatsapp_dispatch(self, owner_user: str, phone_digits: str):
        if not self.connected or not phone_digits:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "DELETE FROM whatsapp_dispatches WHERE LOWER(owner_user) = LOWER(%s) AND phone_digits = %s",
                            (owner_user or "", phone_digits[:32]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def sync_whatsapp_instance(self, owner_user: str, instance_name: str):
        if not self.connected or not instance_name:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO whatsapp_instances (owner_user, instance_name, atualizado_em)
                            VALUES (%s, %s, NOW())
                            ON CONFLICT (owner_user) DO UPDATE SET
                                instance_name = EXCLUDED.instance_name,
                                atualizado_em = NOW()
                            """,
                            ((owner_user or "").lower(), instance_name[:64]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def delete_whatsapp_instance(self, owner_user: str):
        if not self.connected:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "DELETE FROM whatsapp_instances WHERE LOWER(owner_user) = LOWER(%s)",
                            (owner_user or "",),
                        )
            finally:
                conn.close()
        except Exception:
            pass


def database_info(env: dict[str, str] | None = None) -> dict[str, str | bool]:
    url = build_database_url(env)
    dbname = DEFAULT_DB_NAME
    if url:
        try:
            path = urllib.parse.urlsplit(url).path.lstrip("/")
            if path:
                dbname = path
        except Exception:
            pass
    return {
        "configured": bool(url),
        "name": dbname,
        "url_masked": mask_url(url),
    }
