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
    """
    CREATE TABLE IF NOT EXISTS whatsapp_messages (
        id BIGSERIAL PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        instance_name VARCHAR(64) NOT NULL DEFAULT '',
        phone_digits VARCHAR(32) NOT NULL,
        msg_id VARCHAR(140) NOT NULL,
        from_me BOOLEAN NOT NULL DEFAULT FALSE,
        push_name VARCHAR(160) NOT NULL DEFAULT '',
        texto TEXT NOT NULL DEFAULT '',
        msg_timestamp BIGINT NOT NULL DEFAULT 0,
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (owner_user, msg_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_wa_msg_owner_phone ON whatsapp_messages (owner_user, phone_digits, msg_timestamp)",
    """
    CREATE TABLE IF NOT EXISTS crm_deals (
        id BIGSERIAL PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        phone_digits VARCHAR(32) NOT NULL,
        company_name VARCHAR(240) NOT NULL DEFAULT '',
        category VARCHAR(160) NOT NULL DEFAULT '',
        stage VARCHAR(32) NOT NULL DEFAULT 'abordado',
        deal_value NUMERIC(12,2) NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '',
        last_contact_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (owner_user, phone_digits)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_crm_deals_owner ON crm_deals (owner_user, stage)",
    """
    CREATE TABLE IF NOT EXISTS quick_replies (
        id TEXT PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        shortcut VARCHAR(40) NOT NULL,
        title VARCHAR(120) NOT NULL DEFAULT '',
        content TEXT NOT NULL DEFAULT '',
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (owner_user, shortcut)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_quick_replies_owner ON quick_replies (owner_user)",
    """
    CREATE TABLE IF NOT EXISTS crm_tasks (
        id TEXT PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        phone_digits VARCHAR(32) NOT NULL DEFAULT '',
        lead_name VARCHAR(240) NOT NULL DEFAULT '',
        title VARCHAR(240) NOT NULL DEFAULT '',
        due_at VARCHAR(40) NOT NULL DEFAULT '',
        done BOOLEAN NOT NULL DEFAULT FALSE,
        notes TEXT NOT NULL DEFAULT '',
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_crm_tasks_owner ON crm_tasks (owner_user, done, due_at)",
    """
    CREATE TABLE IF NOT EXISTS contact_tags (
        id BIGSERIAL PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        phone_digits VARCHAR(32) NOT NULL,
        tag VARCHAR(48) NOT NULL,
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (owner_user, phone_digits, tag)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_contact_tags_owner ON contact_tags (owner_user, phone_digits)",
    """
    CREATE TABLE IF NOT EXISTS whatsapp_blacklist (
        id BIGSERIAL PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        phone_digits VARCHAR(32) NOT NULL,
        contact_name VARCHAR(240) NOT NULL DEFAULT '',
        reason VARCHAR(240) NOT NULL DEFAULT '',
        blocked_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (owner_user, phone_digits)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_wa_blacklist_owner ON whatsapp_blacklist (owner_user)",
    """
    CREATE TABLE IF NOT EXISTS app_settings (
        setting_key VARCHAR(80) PRIMARY KEY,
        setting_value TEXT NOT NULL DEFAULT '',
        atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS ai_usage_logs (
        id TEXT PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        action VARCHAR(40) NOT NULL DEFAULT '',
        model VARCHAR(160) NOT NULL DEFAULT '',
        prompt_tokens INTEGER NOT NULL DEFAULT 0,
        completion_tokens INTEGER NOT NULL DEFAULT 0,
        total_tokens INTEGER NOT NULL DEFAULT 0,
        cost_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
        criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_ai_usage_owner ON ai_usage_logs (owner_user, criado_em)",
    """
    CREATE TABLE IF NOT EXISTS email_dispatches (
        id BIGSERIAL PRIMARY KEY,
        owner_user VARCHAR(60) NOT NULL DEFAULT '',
        email VARCHAR(240) NOT NULL,
        phone_digits VARCHAR(32) NOT NULL DEFAULT '',
        job_id TEXT NOT NULL DEFAULT '',
        lead_title VARCHAR(240) NOT NULL DEFAULT '',
        subject VARCHAR(240) NOT NULL DEFAULT '',
        html_body TEXT NOT NULL DEFAULT '',
        resend_id VARCHAR(120) NOT NULL DEFAULT '',
        enviado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        UNIQUE (owner_user, email)
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_email_dispatch_owner ON email_dispatches (owner_user)",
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
            last_login = (u.get("last_login") or "").strip() or None
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO clientes (id, username, nome, email, senha_hash, role, plano, ativo, ultimo_acesso)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO UPDATE SET
                                nome = EXCLUDED.nome,
                                email = EXCLUDED.email,
                                plano = EXCLUDED.plano,
                                ativo = EXCLUDED.ativo,
                                ultimo_acesso = COALESCE(EXCLUDED.ultimo_acesso, clientes.ultimo_acesso)
                            """,
                            (u["id"], u["username"], u["name"], u.get("email", ""), password_hash,
                             u.get("role", "cliente"), u.get("plan", "Starter"), bool(u.get("active", True)),
                             last_login),
                        )
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso sync_user PostgreSQL: {type(e).__name__}")

    def sync_user_last_login(self, uid: str, last_login: str):
        if not (self.connected and uid and last_login):
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "UPDATE clientes SET ultimo_acesso = %s WHERE id = %s",
                            (last_login, uid),
                        )
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso sync_user_last_login PostgreSQL: {type(e).__name__}")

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

    # ── Leitura direta do PostgreSQL (fonte de verdade em produção/Railway) ──
    def fetch_jobs(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, owner_user, nome, status, parametros_json, progresso_json, erro, criado_em "
                        "FROM jobs ORDER BY criado_em ASC"
                    )
                    out = []
                    for r in cur.fetchall():
                        data_obj = r[4] if isinstance(r[4], dict) else json.loads(r[4] or "{}")
                        prog_obj = r[5] if isinstance(r[5], dict) else json.loads(r[5] or "{}")
                        dt = r[7].isoformat(timespec="seconds") if hasattr(r[7], "isoformat") else str(r[7] or "")
                        out.append({
                            "id": str(r[0]),
                            "owner_user": str(r[1] or ""),
                            "name": str(r[2] or ""),
                            "status": str(r[3] or "ok"),
                            "data": data_obj,
                            "progress": prog_obj,
                            "error": str(r[6] or ""),
                            "date": dt,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_jobs PostgreSQL: {type(e).__name__}: {e}")
            return []

    def fetch_leads(self, job_id: str | None = None) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    base_sql = (
                        "SELECT job_id, owner_user, place_key, place_id, titulo, categoria, telefone, "
                        "emails, website, endereco, nota, total_avaliacoes, instagram, facebook, linkedin, "
                        "tiktok, youtube, x_twitter, dados_brutos, coletado_em FROM leads "
                    )
                    if job_id:
                        cur.execute(base_sql + "WHERE job_id = %s ORDER BY id ASC", (job_id,))
                    else:
                        cur.execute(base_sql + "ORDER BY id ASC")
                    out = []
                    for r in cur.fetchall():
                        raw = r[18] if isinstance(r[18], dict) else (json.loads(r[18]) if r[18] else {})
                        dt = r[19].isoformat(timespec="seconds") if hasattr(r[19], "isoformat") else str(r[19] or "")
                        out.append({
                            "job_id": str(r[0]),
                            "owner_user": str(r[1] or ""),
                            "place_key": str(r[2] or ""),
                            "place_id": str(r[3] or ""),
                            "title": str(r[4] or ""),
                            "category": str(r[5] or ""),
                            "phone": str(r[6] or ""),
                            "emails": str(r[7] or ""),
                            "website": str(r[8] or ""),
                            "address": str(r[9] or ""),
                            "review_rating": str(r[10] or ""),
                            "review_count": str(r[11] or ""),
                            "instagram": str(r[12] or ""),
                            "facebook": str(r[13] or ""),
                            "linkedin": str(r[14] or ""),
                            "tiktok": str(r[15] or ""),
                            "youtube": str(r[16] or ""),
                            "x": str(r[17] or ""),
                            "raw": raw if isinstance(raw, dict) else {},
                            "collected_at": dt,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_leads PostgreSQL: {type(e).__name__}: {e}")
            return []

    def fetch_users(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, username, nome, email, senha_hash, role, plano, ativo, criado_em, ultimo_acesso "
                        "FROM clientes ORDER BY criado_em ASC"
                    )
                    out = []
                    for r in cur.fetchall():
                        c_dt = r[8].isoformat(timespec="seconds") if hasattr(r[8], "isoformat") else str(r[8] or "")
                        l_dt = r[9].isoformat(timespec="seconds") if hasattr(r[9], "isoformat") else str(r[9] or "")
                        out.append({
                            "id": str(r[0]),
                            "username": str(r[1] or ""),
                            "name": str(r[2] or ""),
                            "email": str(r[3] or ""),
                            "password_hash": str(r[4] or ""),
                            "role": str(r[5] or "cliente"),
                            "plan": str(r[6] or "Starter"),
                            "active": bool(r[7]),
                            "created_at": c_dt,
                            "last_login": l_dt,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_users PostgreSQL: {type(e).__name__}: {e}")
            return []

    def fetch_whatsapp_dispatches(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT owner_user, phone_digits, job_id, lead_title, mensagem, enviado_em "
                        "FROM whatsapp_dispatches ORDER BY id ASC"
                    )
                    out = []
                    for r in cur.fetchall():
                        dt = r[5].isoformat(timespec="seconds") if hasattr(r[5], "isoformat") else str(r[5] or "")
                        out.append({
                            "owner_user": str(r[0] or ""),
                            "phone_digits": str(r[1] or ""),
                            "job_id": str(r[2] or ""),
                            "lead_title": str(r[3] or ""),
                            "message": str(r[4] or ""),
                            "sent_at": dt,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_whatsapp_dispatches PostgreSQL: {type(e).__name__}: {e}")
            return []

    def fetch_whatsapp_instances(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT owner_user, instance_name, atualizado_em FROM whatsapp_instances")
                    out = []
                    for r in cur.fetchall():
                        dt = r[2].isoformat(timespec="seconds") if hasattr(r[2], "isoformat") else str(r[2] or "")
                        out.append({
                            "owner_user": str(r[0] or ""),
                            "instance_name": str(r[1] or ""),
                            "updated_at": dt,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_whatsapp_instances PostgreSQL: {type(e).__name__}: {e}")
            return []

    def sync_whatsapp_message(self, owner_user: str, instance_name: str, phone_digits: str,
                              msg_id: str, from_me: bool, push_name: str, text: str, timestamp: int):
        if not self.connected or not phone_digits or not msg_id or not text:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO whatsapp_messages
                                (owner_user, instance_name, phone_digits, msg_id, from_me, push_name, texto, msg_timestamp)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (owner_user, msg_id) DO UPDATE SET
                                texto = EXCLUDED.texto,
                                msg_timestamp = GREATEST(whatsapp_messages.msg_timestamp, EXCLUDED.msg_timestamp)
                            """,
                            ((owner_user or "").lower(), (instance_name or "")[:64], phone_digits[:32],
                             msg_id[:140], bool(from_me), (push_name or "")[:160], text[:4000], int(timestamp or 0)),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_whatsapp_messages(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT owner_user, instance_name, phone_digits, msg_id, from_me, push_name, texto, msg_timestamp "
                        "FROM whatsapp_messages ORDER BY msg_timestamp ASC, id ASC"
                    )
                    return [
                        {
                            "owner_user": str(r[0] or ""),
                            "instance_name": str(r[1] or ""),
                            "phone_digits": str(r[2] or ""),
                            "msg_id": str(r[3] or ""),
                            "from_me": bool(r[4]),
                            "push_name": str(r[5] or ""),
                            "text": str(r[6] or ""),
                            "timestamp": int(r[7] or 0),
                        }
                        for r in cur.fetchall()
                    ]
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_whatsapp_messages PostgreSQL: {type(e).__name__}: {e}")
            return []

    def sync_crm_deal(self, d: dict):
        if not self.connected or not d.get("phone_digits"):
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO crm_deals
                                (owner_user, phone_digits, company_name, category, stage, deal_value, notes, last_contact_at, updated_at)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, COALESCE(%s::timestamptz, NOW()), NOW())
                            ON CONFLICT (owner_user, phone_digits) DO UPDATE SET
                                company_name = CASE WHEN EXCLUDED.company_name <> '' THEN EXCLUDED.company_name ELSE crm_deals.company_name END,
                                category = CASE WHEN EXCLUDED.category <> '' THEN EXCLUDED.category ELSE crm_deals.category END,
                                stage = EXCLUDED.stage,
                                deal_value = EXCLUDED.deal_value,
                                notes = EXCLUDED.notes,
                                last_contact_at = EXCLUDED.last_contact_at,
                                updated_at = NOW()
                            """,
                            ((d.get("owner_user") or "").lower(), d["phone_digits"][:32],
                             (d.get("company_name") or "")[:240], (d.get("category") or "")[:160],
                             (d.get("stage") or "abordado")[:32], float(d.get("deal_value") or 0),
                             (d.get("notes") or "")[:4000], d.get("last_contact_at") or None),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def delete_crm_deal(self, owner_user: str, phone_digits: str):
        if not self.connected or not phone_digits:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "DELETE FROM crm_deals WHERE LOWER(owner_user) = LOWER(%s) AND phone_digits = %s",
                            (owner_user or "", phone_digits[:32]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_crm_deals(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT owner_user, phone_digits, company_name, category, stage, deal_value, notes, last_contact_at, updated_at "
                        "FROM crm_deals ORDER BY updated_at DESC"
                    )
                    out = []
                    for r in cur.fetchall():
                        lc = r[7].isoformat(timespec="seconds") if hasattr(r[7], "isoformat") else str(r[7] or "")
                        up = r[8].isoformat(timespec="seconds") if hasattr(r[8], "isoformat") else str(r[8] or "")
                        out.append({
                            "owner_user": str(r[0] or ""),
                            "phone_digits": str(r[1] or ""),
                            "company_name": str(r[2] or ""),
                            "category": str(r[3] or ""),
                            "stage": str(r[4] or "abordado"),
                            "deal_value": float(r[5] or 0),
                            "notes": str(r[6] or ""),
                            "last_contact_at": lc,
                            "updated_at": up,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_crm_deals PostgreSQL: {type(e).__name__}: {e}")
            return []

    def sync_quick_reply(self, qr: dict):
        if not self.connected or not qr.get("id"):
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO quick_replies (id, owner_user, shortcut, title, content)
                            VALUES (%s, %s, %s, %s, %s)
                            ON CONFLICT (owner_user, shortcut) DO UPDATE SET
                                title = EXCLUDED.title,
                                content = EXCLUDED.content
                            """,
                            (qr["id"], (qr.get("owner_user") or "").lower(), qr["shortcut"][:40],
                             (qr.get("title") or "")[:120], (qr.get("content") or "")[:3000]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def delete_quick_reply(self, owner_user: str, qid: str):
        if not self.connected or not qid:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "DELETE FROM quick_replies WHERE LOWER(owner_user) = LOWER(%s) AND id = %s",
                            (owner_user or "", qid),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_quick_replies(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT id, owner_user, shortcut, title, content FROM quick_replies ORDER BY shortcut ASC")
                    return [
                        {
                            "id": str(r[0]),
                            "owner_user": str(r[1] or ""),
                            "shortcut": str(r[2] or ""),
                            "title": str(r[3] or ""),
                            "content": str(r[4] or ""),
                        }
                        for r in cur.fetchall()
                    ]
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_quick_replies PostgreSQL: {type(e).__name__}: {e}")
            return []

    # ── Tarefas / Lembretes do CRM ──
    def sync_crm_task(self, t: dict):
        if not self.connected or not t.get("id"):
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO crm_tasks (id, owner_user, phone_digits, lead_name, title, due_at, done, notes)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO UPDATE SET
                                phone_digits = EXCLUDED.phone_digits,
                                lead_name = EXCLUDED.lead_name,
                                title = EXCLUDED.title,
                                due_at = EXCLUDED.due_at,
                                done = EXCLUDED.done,
                                notes = EXCLUDED.notes
                            """,
                            (t["id"], (t.get("owner_user") or "").lower(), (t.get("phone_digits") or "")[:32],
                             (t.get("lead_name") or "")[:240], (t.get("title") or "")[:240],
                             (t.get("due_at") or "")[:40], bool(t.get("done")), (t.get("notes") or "")[:2000]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def delete_crm_task(self, owner_user: str, tid: str):
        if not self.connected or not tid:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "DELETE FROM crm_tasks WHERE LOWER(owner_user) = LOWER(%s) AND id = %s",
                            (owner_user or "", tid),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_crm_tasks(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, owner_user, phone_digits, lead_name, title, due_at, done, notes, criado_em "
                        "FROM crm_tasks ORDER BY due_at ASC"
                    )
                    out = []
                    for r in cur.fetchall():
                        cr = r[8].isoformat(timespec="seconds") if hasattr(r[8], "isoformat") else str(r[8] or "")
                        out.append({
                            "id": str(r[0]), "owner_user": str(r[1] or ""), "phone_digits": str(r[2] or ""),
                            "lead_name": str(r[3] or ""), "title": str(r[4] or ""), "due_at": str(r[5] or ""),
                            "done": bool(r[6]), "notes": str(r[7] or ""), "created_at": cr,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_crm_tasks PostgreSQL: {type(e).__name__}: {e}")
            return []

    # ── Etiquetas / Tags de Contatos ──
    def sync_contact_tag(self, owner_user: str, phone_digits: str, tag: str):
        if not self.connected or not phone_digits or not tag:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "INSERT INTO contact_tags (owner_user, phone_digits, tag) VALUES (%s, %s, %s) "
                            "ON CONFLICT (owner_user, phone_digits, tag) DO NOTHING",
                            ((owner_user or "").lower(), phone_digits[:32], tag[:48]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def delete_contact_tag(self, owner_user: str, phone_digits: str, tag: str):
        if not self.connected or not phone_digits or not tag:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "DELETE FROM contact_tags WHERE LOWER(owner_user) = LOWER(%s) AND phone_digits = %s AND tag = %s",
                            (owner_user or "", phone_digits[:32], tag[:48]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_contact_tags(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT owner_user, phone_digits, tag FROM contact_tags")
                    return [{"owner_user": str(r[0] or ""), "phone_digits": str(r[1] or ""), "tag": str(r[2] or "")} for r in cur.fetchall()]
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_contact_tags PostgreSQL: {type(e).__name__}: {e}")
            return []

    # ── Lista de Bloqueio (Opt-out / Blacklist) ──
    def sync_blacklist(self, owner_user: str, phone_digits: str, contact_name: str, reason: str):
        if not self.connected or not phone_digits:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO whatsapp_blacklist (owner_user, phone_digits, contact_name, reason, blocked_at)
                            VALUES (%s, %s, %s, %s, NOW())
                            ON CONFLICT (owner_user, phone_digits) DO UPDATE SET
                                contact_name = COALESCE(NULLIF(EXCLUDED.contact_name, ''), whatsapp_blacklist.contact_name),
                                reason = EXCLUDED.reason,
                                blocked_at = NOW()
                            """,
                            ((owner_user or "").lower(), phone_digits[:32], (contact_name or "")[:240], (reason or "")[:240]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def delete_blacklist(self, owner_user: str, phone_digits: str):
        if not self.connected or not phone_digits:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "DELETE FROM whatsapp_blacklist WHERE LOWER(owner_user) = LOWER(%s) AND phone_digits = %s",
                            (owner_user or "", phone_digits[:32]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_blacklist(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT owner_user, phone_digits, contact_name, reason, blocked_at FROM whatsapp_blacklist ORDER BY blocked_at DESC")
                    out = []
                    for r in cur.fetchall():
                        dt = r[4].isoformat(timespec="seconds") if hasattr(r[4], "isoformat") else str(r[4] or "")
                        out.append({
                            "owner_user": str(r[0] or ""), "phone_digits": str(r[1] or ""),
                            "contact_name": str(r[2] or ""), "reason": str(r[3] or ""), "blocked_at": dt,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_blacklist PostgreSQL: {type(e).__name__}: {e}")
            return []

    # ── Configurações globais (ex.: modelo OpenRouter ativo) ──
    def sync_setting(self, key: str, value: str):
        if not self.connected or not key:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO app_settings (setting_key, setting_value, atualizado_em)
                            VALUES (%s, %s, NOW())
                            ON CONFLICT (setting_key) DO UPDATE SET
                                setting_value = EXCLUDED.setting_value,
                                atualizado_em = NOW()
                            """,
                            (key[:80], str(value or "")[:4000]),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_settings(self) -> dict[str, str]:
        if not self.connected:
            return {}
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT setting_key, setting_value FROM app_settings")
                    return {str(r[0]): str(r[1] or "") for r in cur.fetchall()}
            finally:
                conn.close()
        except Exception:
            return {}

    # ── Logs de consumo de IA (tokens e custo por usuário) ──
    def sync_ai_usage(self, rec: dict):
        if not self.connected or not rec.get("id"):
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO ai_usage_logs (id, owner_user, action, model, prompt_tokens, completion_tokens, total_tokens, cost_usd)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO NOTHING
                            """,
                            (rec["id"], (rec.get("owner_user") or "").lower(), (rec.get("action") or "")[:40],
                             (rec.get("model") or "")[:160], int(rec.get("prompt_tokens") or 0),
                             int(rec.get("completion_tokens") or 0), int(rec.get("total_tokens") or 0),
                             float(rec.get("cost_usd") or 0.0)),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_ai_usage(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT id, owner_user, action, model, prompt_tokens, completion_tokens, total_tokens, cost_usd, criado_em "
                        "FROM ai_usage_logs ORDER BY criado_em DESC LIMIT 5000"
                    )
                    out = []
                    for r in cur.fetchall():
                        dt = r[8].isoformat(timespec="seconds") if hasattr(r[8], "isoformat") else str(r[8] or "")
                        out.append({
                            "id": str(r[0]), "owner_user": str(r[1] or ""), "action": str(r[2] or ""),
                            "model": str(r[3] or ""), "prompt_tokens": int(r[4] or 0),
                            "completion_tokens": int(r[5] or 0), "total_tokens": int(r[6] or 0),
                            "cost_usd": float(r[7] or 0.0), "created_at": dt,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_ai_usage PostgreSQL: {type(e).__name__}: {e}")
            return []

    # ── Histórico de envios de E-mail (Resend) ──
    def sync_email_dispatch(
        self,
        owner_user: str,
        email: str,
        phone_digits: str = "",
        job_id: str = "",
        lead_title: str = "",
        subject: str = "",
        html_body: str = "",
        resend_id: str = "",
    ):
        if not self.connected or not email:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO email_dispatches
                                (owner_user, email, phone_digits, job_id, lead_title, subject, html_body, resend_id)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (owner_user, email) DO UPDATE SET
                                phone_digits = CASE WHEN EXCLUDED.phone_digits <> '' THEN EXCLUDED.phone_digits ELSE email_dispatches.phone_digits END,
                                job_id = EXCLUDED.job_id,
                                lead_title = EXCLUDED.lead_title,
                                subject = EXCLUDED.subject,
                                html_body = EXCLUDED.html_body,
                                resend_id = EXCLUDED.resend_id,
                                enviado_em = NOW()
                            """,
                            (
                                (owner_user or "").lower(),
                                email.lower()[:240],
                                (phone_digits or "")[:32],
                                job_id or "",
                                (lead_title or "")[:240],
                                (subject or "")[:240],
                                (html_body or "")[:50000],
                                (resend_id or "")[:120],
                            ),
                        )
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso sync_email_dispatch PostgreSQL: {type(e).__name__}: {e}")

    def delete_email_dispatch(self, owner_user: str, email: str):
        if not self.connected or not email:
            return
        try:
            conn = self._connect()
            try:
                with conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            "DELETE FROM email_dispatches WHERE LOWER(owner_user) = LOWER(%s) AND LOWER(email) = LOWER(%s)",
                            (owner_user or "", email),
                        )
            finally:
                conn.close()
        except Exception:
            pass

    def fetch_email_dispatches(self) -> list[dict]:
        if not self.connected:
            return []
        try:
            conn = self._connect()
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT owner_user, email, phone_digits, job_id, lead_title, subject, html_body, resend_id, enviado_em "
                        "FROM email_dispatches ORDER BY enviado_em DESC"
                    )
                    out = []
                    for r in cur.fetchall():
                        dt = r[8].isoformat(timespec="seconds") if hasattr(r[8], "isoformat") else str(r[8] or "")
                        out.append({
                            "owner_user": str(r[0] or ""),
                            "email": str(r[1] or "").lower(),
                            "phone_digits": str(r[2] or ""),
                            "job_id": str(r[3] or ""),
                            "lead_title": str(r[4] or ""),
                            "subject": str(r[5] or ""),
                            "html_body": str(r[6] or ""),
                            "resend_id": str(r[7] or ""),
                            "sent_at": dt,
                        })
                    return out
            finally:
                conn.close()
        except Exception as e:
            self.log(f"aviso fetch_email_dispatches PostgreSQL: {type(e).__name__}: {e}")
            return []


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
