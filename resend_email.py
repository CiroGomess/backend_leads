# -*- coding: utf-8 -*-
"""Integração com a API oficial do Resend para disparo de e-mails comerciais B2B.

Usa apenas a biblioteca padrão do Python (urllib.request), sem dependências extras.
"""
from __future__ import annotations

import html as _html
import json
import re
import urllib.error
import urllib.request

RESEND_EMAILS_URL = "https://api.resend.com/emails"
DEFAULT_FROM_EMAIL = "Maps Leads <onboarding@resend.dev>"
EMAIL_VALID_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


def normalize_email(raw: str) -> str:
    """Normaliza um endereço de e-mail para minúsculas e valida sintaxe básica."""
    s = (raw or "").strip().lower()
    if "<" in s and ">" in s:
        s = s.split("<", 1)[1].split(">", 1)[0].strip()
    s = s.strip(" ,;:\"'()[]")
    return s if EMAIL_VALID_RE.match(s) else ""


def extract_emails_list(raw: str) -> list[str]:
    """Extrai todos os e-mails válidos de uma string separada por vírgula, ponto e vírgula ou espaço."""
    if not raw:
        return []
    out: list[str] = []
    for part in re.split(r"[\s,;]+", str(raw)):
        e = normalize_email(part)
        if e and e not in out:
            out.append(e)
    return out


def extract_primary_email(raw: str) -> str:
    """Retorna o primeiro e-mail válido encontrado."""
    found = extract_emails_list(raw)
    return found[0] if found else ""


def html_to_plain_text(html_body: str) -> str:
    """Converte HTML simples para versão texto puro (fallback para clientes de e-mail)."""
    if not html_body:
        return ""
    text = re.sub(r"<style[^>]*>.*?</style>", "", html_body, flags=re.S | re.I)
    text = re.sub(r"<script[^>]*>.*?</script>", "", text, flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</(p|div|li|tr|h[1-6])>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = _html.unescape(text)
    lines = [ln.strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


def wrap_plain_text_as_html(
    subject: str,
    body_text: str,
    lead_title: str = "",
    sender_name: str = "",
    cta_label: str = "",
    cta_url: str = "",
    brand_color: str = "#2563eb",
) -> str:
    """Gera um e-mail HTML responsivo (Web e Mobile) limpo a partir de texto simples."""
    safe_subject = _html.escape((subject or "Proposta comercial").strip())
    safe_sender = _html.escape((sender_name or "Equipe Comercial").strip())
    safe_lead = _html.escape((lead_title or "").strip())
    color = brand_color if re.match(r"^#[0-9a-fA-F]{6}$", brand_color or "") else "#2563eb"

    paragraphs = []
    for block in re.split(r"\n\s*\n", (body_text or "").strip()):
        lines = [_html.escape(ln.strip()) for ln in block.splitlines() if ln.strip()]
        if lines:
            paragraphs.append(
                f'<p style="margin:0 0 14px 0;font-size:15px;line-height:1.65;color:#334155;">'
                f'{"<br/>".join(lines)}</p>'
            )
    body_html = "\n".join(paragraphs) or (
        '<p style="margin:0 0 14px 0;font-size:15px;line-height:1.65;color:#334155;">Olá! Tudo bem?</p>'
    )

    cta_html = ""
    if cta_label and cta_url:
        cta_html = (
            '<div style="margin:24px 0 8px 0;">'
            f'<a href="{_html.escape(cta_url)}" style="display:inline-block;background:{color};color:#ffffff;'
            'text-decoration:none;font-weight:600;font-size:14px;padding:12px 22px;border-radius:10px;">'
            f'{_html.escape(cta_label)}</a></div>'
        )

    header_badge = (
        f'<div style="font-size:11px;font-weight:700;letter-spacing:0.06em;text-transform:uppercase;'
        f'color:{color};margin-bottom:6px;">Para {safe_lead}</div>'
        if safe_lead
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{safe_subject}</title>
</head>
<body style="margin:0;padding:0;background-color:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#f1f5f9;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="max-width:580px;background-color:#ffffff;border-radius:16px;border:1px solid #e2e8f0;overflow:hidden;">
          <tr>
            <td style="height:4px;background:{color};font-size:0;line-height:0;">&nbsp;</td>
          </tr>
          <tr>
            <td style="padding:28px 28px 20px 28px;">
              {header_badge}
              <h1 style="margin:0 0 18px 0;font-size:20px;line-height:1.3;color:#0f172a;font-weight:700;">{safe_subject}</h1>
              {body_html}
              {cta_html}
            </td>
          </tr>
          <tr>
            <td style="padding:16px 28px 22px 28px;border-top:1px solid #f1f5f9;background-color:#f8fafc;">
              <p style="margin:0;font-size:13px;font-weight:600;color:#0f172a;">{safe_sender}</p>
              <p style="margin:4px 0 0 0;font-size:11px;color:#94a3b8;">Se preferir não receber novas mensagens, basta responder este e-mail avisando.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def send_email(
    api_key: str,
    to_email: str,
    subject: str,
    html_body: str,
    from_email: str = "",
    reply_to: str = "",
    text_body: str = "",
    timeout: int = 25,
) -> dict:
    """Envia um e-mail via API oficial do Resend (POST https://api.resend.com/emails)."""
    key = (api_key or "").strip()
    if not key:
        return {
            "ok": False,
            "error": "RESEND_API_KEY não configurada no backend/.env. Adicione sua chave do Resend e reinicie o servidor.",
        }
    clean_to = normalize_email(to_email)
    if not clean_to:
        return {"ok": False, "error": f"E-mail de destino inválido: {to_email!r}"}
    clean_subject = (subject or "").strip()
    if not clean_subject:
        return {"ok": False, "error": "Informe o assunto do e-mail."}
    clean_html = (html_body or "").strip()
    if not clean_html:
        return {"ok": False, "error": "O corpo HTML do e-mail está vazio."}

    sender = (from_email or "").strip() or DEFAULT_FROM_EMAIL
    payload: dict = {
        "from": sender,
        "to": [clean_to],
        "subject": clean_subject[:240],
        "html": clean_html,
        "text": (text_body or "").strip() or html_to_plain_text(clean_html),
    }
    clean_reply = normalize_email(reply_to)
    if clean_reply:
        payload["reply_to"] = clean_reply

    req = urllib.request.Request(
        RESEND_EMAILS_URL,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "MapsLeadsB2B/2.5",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            data = json.loads(raw) if raw else {}
            return {
                "ok": True,
                "id": str(data.get("id") or ""),
                "to": clean_to,
                "from": sender,
                "subject": clean_subject,
            }
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", "replace")
            err_json = json.loads(err_body)
            msg = err_json.get("message") or err_json.get("error") or err_body[:260]
        except Exception:
            msg = err_body[:260] or f"HTTP {e.code}"
        return {
            "ok": False,
            "status_code": e.code,
            "error": f"Erro Resend (HTTP {e.code}): {msg}",
        }
    except urllib.error.URLError as e:
        return {"ok": False, "error": f"Não foi possível conectar ao Resend: {e.reason}"}
    except Exception as e:
        return {"ok": False, "error": f"Falha ao enviar e-mail: {type(e).__name__}: {e}"}
