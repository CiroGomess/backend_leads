# -*- coding: utf-8 -*-
"""Worker em segundo plano para campanhas de disparo de E-mail via Resend.

Permite enviar e-mails personalizados (HTML gerado pela IA ou modelo HTML responsivo)
em segundo plano respeitando o limite diário definido pelo Admin.
"""
from __future__ import annotations

import random
import threading

import ai_agent
import evolution
import resend_email


def _render_vars(text: str, lead: dict) -> str:
    title = str(lead.get("title") or "sua empresa")
    cat = str(lead.get("category") or "seu segmento")
    addr = str(lead.get("address") or "")
    out = text or ""
    for token, val in (("{empresa}", title), ("{categoria}", cat), ("{endereco}", addr)):
        out = out.replace(token, val).replace(token.upper(), val)
    return out


class EmailCampaignRunner:
    """Executa campanhas de e-mail em threads daemon, com cancelamento imediato."""

    def __init__(self, store, log=print):
        self.store = store
        self.log = log
        self._stops: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def start_campaign(
        self,
        cid: str,
        resend_api_key: str,
        from_email: str,
        openrouter_key: str = "",
        openrouter_model: str = ai_agent.DEFAULT_MODEL,
        referer: str = "http://localhost:3000",
    ):
        stop_ev = threading.Event()
        with self._lock:
            self._stops[cid] = stop_ev
        t = threading.Thread(
            target=self._run,
            args=(cid, resend_api_key, from_email, openrouter_key, openrouter_model, referer, stop_ev),
            daemon=True,
            name=f"email-camp-{cid[:8]}",
        )
        t.start()

    def cancel(self, cid: str):
        with self._lock:
            ev = self._stops.get(cid)
            if ev:
                ev.set()

    def _run(
        self,
        cid: str,
        resend_api_key: str,
        from_email: str,
        openrouter_key: str,
        openrouter_model: str,
        referer: str,
        stop_ev: threading.Event,
    ):
        try:
            camp = self.store.get_email_campaign(cid)
            if not camp:
                return
            owner = camp["owner_user"]
            cfg = camp.get("config") or {}
            targets = self.store.get_email_campaign_targets(cid)
            total = len(targets)

            use_ai = bool(cfg.get("use_ai"))
            offer = str(cfg.get("offer") or "")
            tone = str(cfg.get("tone") or "consultivo")
            sender_name = str(cfg.get("sender_name") or "")
            brand_color = str(cfg.get("brand_color") or "#2563eb")
            custom_instructions = str(cfg.get("custom_instructions") or "")
            reply_to = str(cfg.get("reply_to") or "")
            subject_tpl = str(cfg.get("subject") or "Uma ideia rápida para {empresa}")
            body_tpl = str(cfg.get("body_text") or "")
            html_tpl = str(cfg.get("html_template") or "")
            job_id = str(cfg.get("job_id") or "")
            min_d = max(3, int(cfg.get("min_delay_sec") or 8))
            max_d = max(min_d + 2, int(cfg.get("max_delay_sec") or 18))

            ok_cnt = 0
            fail_cnt = 0

            for idx, item in enumerate(targets):
                if stop_ev.is_set():
                    self.store.update_email_campaign(cid, status="cancelled", status_text="Cancelada pelo usuário")
                    return

                lead = item.get("lead") if isinstance(item.get("lead"), dict) else {}
                raw_email = str(item.get("email") or lead.get("emails") or "")
                email = resend_email.extract_primary_email(raw_email)
                title = str(item.get("title") or lead.get("title") or "Empresa")
                category = str(lead.get("category") or "")
                raw_phone = str(item.get("phone") or lead.get("phone") or "")
                phone_digits = evolution.normalize_whatsapp_number(raw_phone) if raw_phone else ""

                if not email:
                    fail_cnt += 1
                    self.store.update_email_campaign(
                        cid, done=idx + 1, sent_ok=ok_cnt, failed=fail_cnt,
                        status_text=f"E-mail inválido: {title}",
                    )
                    continue

                daily_limit = self.store.get_email_daily_limit()
                if self.store.count_email_sent_today(owner) >= daily_limit:
                    self.store.update_email_campaign(
                        cid, status="done", done=idx, sent_ok=ok_cnt, failed=fail_cnt,
                        status_text=f"Limite diário atingido ({daily_limit}/dia · {ok_cnt} enviados)",
                    )
                    return

                if self.store.is_email_sent(owner, email):
                    self.store.update_email_campaign(
                        cid, done=idx + 1, sent_ok=ok_cnt, failed=fail_cnt,
                        status_text=f"Pulado (já enviado): {title}",
                    )
                    continue

                final_subject = str(item.get("custom_subject") or "").strip()
                final_html = str(item.get("custom_html") or "").strip()
                final_text = ""

                if (not final_html or not final_subject) and use_ai and openrouter_key:
                    self.store.update_email_campaign(
                        cid, status_text=f"Gerando e-mail HTML com IA para {title}…",
                    )
                    ai_res = ai_agent.generate_lead_email(
                        openrouter_key,
                        openrouter_model,
                        lead or {"title": title, "emails": email},
                        offer=offer,
                        tone=tone,
                        sender_name=sender_name,
                        brand_color=brand_color,
                        custom_instructions=custom_instructions,
                        referer=referer,
                    )
                    if ai_res.get("ok") and ai_res.get("html"):
                        final_subject = final_subject or str(ai_res.get("assunto") or "").strip()
                        final_html = str(ai_res["html"]).strip()
                        final_text = str(ai_res.get("texto") or "").strip()
                        try:
                            self.store.record_ai_usage(
                                owner, "email_campaign_ai", ai_res.get("model") or openrouter_model, ai_res.get("usage")
                            )
                        except Exception:
                            pass

                if not final_subject:
                    final_subject = _render_vars(subject_tpl, lead or {"title": title})
                if not final_html:
                    if html_tpl.strip():
                        final_html = _render_vars(html_tpl, lead or {"title": title})
                    else:
                        rendered_body = _render_vars(body_tpl, lead or {"title": title})
                        final_html = resend_email.wrap_plain_text_as_html(
                            subject=final_subject,
                            body_text=rendered_body,
                            lead_title=title,
                            sender_name=sender_name,
                            brand_color=brand_color,
                        )

                if stop_ev.is_set():
                    self.store.update_email_campaign(cid, status="cancelled", status_text="Cancelada pelo usuário")
                    return

                self.store.update_email_campaign(
                    cid, status_text=f"Enviando e-mail para {title} ({email})…",
                )
                res = resend_email.send_email(
                    api_key=resend_api_key,
                    to_email=email,
                    subject=final_subject,
                    html_body=final_html,
                    from_email=from_email,
                    reply_to=reply_to,
                    text_body=final_text,
                )
                if res.get("ok"):
                    ok_cnt += 1
                    self.store.mark_email_sent(
                        owner,
                        email,
                        phone_digits=phone_digits,
                        job_id=job_id,
                        lead_title=title,
                        subject=final_subject,
                        html_body=final_html,
                        resend_id=str(res.get("id") or ""),
                    )
                    if phone_digits:
                        self.store.auto_advance_crm_stage(
                            owner, phone_digits, "abordado", company_name=title, category=category
                        )
                else:
                    fail_cnt += 1

                self.store.update_email_campaign(
                    cid, done=idx + 1, sent_ok=ok_cnt, failed=fail_cnt,
                    status_text=f"{ok_cnt} enviados, {fail_cnt} erro(s)",
                )

                if idx < total - 1 and not stop_ev.is_set():
                    wait_s = random.randint(min_d, max_d)
                    self.store.update_email_campaign(
                        cid, status_text=f"Aguardando {wait_s}s antes do próximo e-mail…",
                    )
                    stop_ev.wait(wait_s)

            if stop_ev.is_set():
                self.store.update_email_campaign(cid, status="cancelled", status_text=f"Cancelada ({ok_cnt} enviados)")
            else:
                self.store.update_email_campaign(
                    cid, status="done", done=total, sent_ok=ok_cnt, failed=fail_cnt,
                    status_text=f"Concluída · {ok_cnt} enviados, {fail_cnt} erro(s)",
                )
            self.log(f"Campanha de E-mail {cid[:8]} finalizada: {ok_cnt} enviados, {fail_cnt} erros")
        except Exception as e:
            self.store.update_email_campaign(cid, status="failed", status_text=f"Erro: {type(e).__name__}: {e}")
        finally:
            with self._lock:
                self._stops.pop(cid, None)
