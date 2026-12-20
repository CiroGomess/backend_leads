# -*- coding: utf-8 -*-
"""Autenticação JWT (RFC 7519 · HS256) com biblioteca padrão do Python.

- Gera e valida tokens JWT padrão (`header.payload.signature`).
- Expiração padrão de 180 dias (6 meses), configurável via `JWT_EXPIRE_DAYS` no `.env`.
- Compatível tanto com cookie `HttpOnly` quanto com cabeçalho `Authorization: Bearer <token>`.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from datetime import datetime, timezone


DEFAULT_EXPIRE_DAYS = 180  # 6 meses


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    pad = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + pad).encode("ascii"))


def create_jwt(secret: str, subject: str, role: str = "cliente", name: str = "", expire_days: int = DEFAULT_EXPIRE_DAYS) -> tuple[str, int, str]:
    """Cria um JWT HS256 e retorna `(token, expires_in_seconds, expires_at_iso)`."""
    now = int(time.time())
    ttl = max(60, int(expire_days) * 86400)
    exp = now + ttl
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": subject,
        "role": role,
        "name": name or subject,
        "iat": now,
        "exp": exp,
    }
    h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{h_b64}.{p_b64}".encode("ascii")
    sig = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    token = f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"
    exp_iso = datetime.fromtimestamp(exp, timezone.utc).isoformat(timespec="seconds")
    return token, ttl, exp_iso


def verify_jwt(secret: str, token: str) -> dict | None:
    """Valida assinatura HS256 e expiração. Retorna o payload dict ou None."""
    if not secret or not token:
        return None
    parts = token.strip().split(".")
    if len(parts) != 3:
        return None
    h_b64, p_b64, s_b64 = parts
    try:
        header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
        if header.get("alg") != "HS256":
            return None
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        expected_sig = _b64url_encode(
            hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        )
        if not hmac.compare_digest(s_b64, expected_sig):
            return None
        payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
        exp = int(payload.get("exp") or 0)
        if exp <= int(time.time()):
            return None
        if not payload.get("sub") or payload.get("role") not in ("admin", "cliente"):
            return None
        return payload
    except Exception:
        return None
