"""Worker em segundo plano para disparos WhatsApp em lotes com cadência anti-ban.

Permite ao usuário iniciar uma campanha de 20, 50 ou 200 empresas e fechar a aba/navegador:
o servidor continua enviando com intervalo aleatório, pausa entre lotes, geração opcional
com IA (OpenRouter), trava anti-duplicidade e atualização automática do Funil CRM.
"""
from __future__ import annotations

import random
import threading
import time

import ai_agent
import evolution


def _render_template(tpl: str, lead: dict) -> str:
    title = str(lead.get("title") or "sua empresa")
    cat = str(lead.get("category") or "seu segmento")
    addr = str(lead.get("address") or "")
    out = tpl or ""
    for token, val in (("{empresa}", title), ("{categoria}", cat), ("{endereco}", addr)):
        out = out.replace(token, val).replace(token.upper(), val)
    return out


class CampaignRunner:
    """Gerencia a execução de campanhas WhatsApp em threads daemon, com cancelamento imediato."""

    def __init__(self, store, log=print):
        self.store = store
        self.log = log
        self._stops: dict[str, threading.Event] = {}
        self._lock = threading.Lock()

    def start_campaign(self, cid: str, evo_url: str, evo_key: str, instance: str,
                       openrouter_key: str = "", openrouter_model: str = ai_agent.DEFAULT_MODEL,
                       referer: str = "http://localhost:3000"):
        stop_ev = threading.Event()
        with self._lock:
            self._stops[cid] = stop_ev
        t = threading.Thread(
            target=self._run,
            args=(cid, evo_url, evo_key, instance, openrouter_key, openrouter_model, referer, stop_ev),
            daemon=True,
            name=f"wa-camp-{cid[:8]}",
        )
        t.start()

    def cancel(self, cid: str):
        with self._lock:
            ev = self._stops.get(cid)
            if ev:
                ev.set()

    def _run(self, cid: str, evo_url: str, evo_key: str, instance: str,
             openrouter_key: str, openrouter_model: str, referer: str, stop_ev: threading.Event):
        try:
            camp = self.store.get_campaign(cid)
            if not camp:
                return
            owner = camp["owner_user"]
            cfg = camp.get("config") or {}
            targets = self.store.get_campaign_targets(cid)
            total = len(targets)
            min_d = max(15, int(cfg.get("min_delay_sec") or 45))
            max_d = max(min_d + 10, int(cfg.get("max_delay_sec") or 90))
            use_batches = bool(cfg.get("use_batches", True))
            batch_size = min(15, max(1, int(cfg.get("batch_size") or 5)))
            pause_min = max(5, int(cfg.get("batch_pause_min") or 15))
            use_ai = bool(cfg.get("use_ai"))
            offer = str(cfg.get("offer") or "")
            tone = str(cfg.get("tone") or "consultivo")
            template = str(cfg.get("template") or "")
            job_id = str(cfg.get("job_id") or "")
            btotal = max(1, (total + batch_size - 1) // batch_size) if (use_batches and total > batch_size) else 1

            ok_cnt = 0
            fail_cnt = 0

            for idx, item in enumerate(targets):
                if stop_ev.is_set():
                    self.store.update_campaign(cid, status="cancelled", status_text="Cancelada pelo usuário")
                    return
                lead = item.get("lead") if isinstance(item.get("lead"), dict) else {}
                phone = str(item.get("phone") or lead.get("phone") or "")
                title = str(item.get("title") or lead.get("title") or "Empresa")
                category = str(lead.get("category") or "")
                custom_msg = str(item.get("custom_message") or "").strip()
                digits = evolution.normalize_whatsapp_number(phone)
                bcur = (idx // batch_size) + 1 if use_batches else 1

                if not digits or len(digits) < 10:
                    fail_cnt += 1
                    self.store.update_campaign(
                        cid, done=idx + 1, sent_ok=ok_cnt, failed=fail_cnt,
                        batch_cur=bcur, batch_total=btotal,
                        status_text=f"Telefone inválido: {title}",
                    )
                    continue

                if self.store.count_whatsapp_sent_today(owner) >= self.store.DAILY_DISPATCH_LIMIT:
                    self.store.update_campaign(
                        cid, status="done", done=idx, sent_ok=ok_cnt, failed=fail_cnt,
                        batch_cur=bcur, batch_total=btotal,
                        status_text=f"Limite diário de segurança atingido ({self.store.DAILY_DISPATCH_LIMIT}/dia · {ok_cnt} enviadas)",
                    )
                    return

                if self.store.is_blacklisted(owner, digits):
                    self.store.update_campaign(
                        cid, done=idx + 1, sent_ok=ok_cnt, failed=fail_cnt,
                        batch_cur=bcur, batch_total=btotal,
                        status_text=f"Pulado (bloqueado opt-out): {title}",
                    )
                    continue

                if self.store.is_whatsapp_sent(owner, digits):
                    self.store.update_campaign(
                        cid, done=idx + 1, sent_ok=ok_cnt, failed=fail_cnt,
                        batch_cur=bcur, batch_total=btotal,
                        status_text=f"Pulado (já enviado): {title}",
                    )
                    continue

                final_text = custom_msg
                if not final_text and use_ai and openrouter_key:
                    self.store.update_campaign(
                        cid, batch_cur=bcur, batch_total=btotal,
                        status_text=f"Lote {bcur}/{btotal} · Analisando {title} com IA…",
                    )
                    ai_res = ai_agent.analyze_lead(
                        openrouter_key, openrouter_model, lead or {"title": title},
                        offer=offer, tone=tone, referer=referer,
                    )
                    if ai_res.get("ok") and ai_res.get("mensagem"):
                        final_text = str(ai_res["mensagem"]).strip()
                        try:
                            self.store.record_ai_usage(owner, "campaign_ai", ai_res.get("model") or openrouter_model, ai_res.get("usage"))
                        except Exception:
                            pass
                if not final_text:
                    final_text = _render_template(template, lead or {"title": title})

                if stop_ev.is_set():
                    self.store.update_campaign(cid, status="cancelled", status_text="Cancelada pelo usuário")
                    return

                self.store.update_campaign(
                    cid, batch_cur=bcur, batch_total=btotal,
                    status_text=f"Lote {bcur}/{btotal} · Enviando para {title}…",
                )
                res = evolution.send_text(evo_url, evo_key, instance, phone, final_text)
                if res.get("ok"):
                    ok_cnt += 1
                    self.store.mark_whatsapp_sent(owner, digits, job_id=job_id, lead_title=title, message=final_text)
                    self.store.save_whatsapp_message(
                        owner, instance, digits,
                        str(res.get("msg_id") or f"camp-{cid[:8]}-{idx}"),
                        True, "", final_text, int(time.time()),
                    )
                    self.store.auto_advance_crm_stage(owner, digits, "abordado", company_name=title, category=category)
                else:
                    fail_cnt += 1

                self.store.update_campaign(
                    cid, done=idx + 1, sent_ok=ok_cnt, failed=fail_cnt,
                    batch_cur=bcur, batch_total=btotal,
                    status_text=f"Lote {bcur}/{btotal} · {ok_cnt} enviadas, {fail_cnt} erro(s)",
                )

                has_more = idx < total - 1
                if has_more and not stop_ev.is_set():
                    finished_batch = use_batches and pause_min > 0 and ((idx + 1) % batch_size == 0)
                    if finished_batch:
                        base_s = pause_min * 60
                        jitter = random.randint(-min(90, base_s // 5), min(120, base_s // 5))
                        wait_s = max(120, base_s + jitter)
                        for rem in range(wait_s, 0, -5):
                            if stop_ev.is_set():
                                break
                            mm, ss = divmod(rem, 60)
                            self.store.update_campaign(
                                cid,
                                status_text=f"Pausa anti-ban após lote {bcur}/{btotal} · retoma em {mm:02d}:{ss:02d}",
                            )
                            stop_ev.wait(min(5, rem))
                    else:
                        wait_s = min_d if min_d == max_d else random.randint(min_d, max_d)
                        self.store.update_campaign(
                            cid,
                            status_text=f"Lote {bcur}/{btotal} · Aguardando {wait_s}s antes do próximo envio…",
                        )
                        stop_ev.wait(wait_s)

            if stop_ev.is_set():
                self.store.update_campaign(cid, status="cancelled", status_text=f"Cancelada ({ok_cnt} enviadas)")
            else:
                self.store.update_campaign(
                    cid, status="done", done=total, sent_ok=ok_cnt, failed=fail_cnt,
                    status_text=f"Concluída · {ok_cnt} enviadas, {fail_cnt} erro(s)",
                )
            self.log(f"Campanha WhatsApp {cid[:8]} finalizada: {ok_cnt} enviadas, {fail_cnt} erros")
        except Exception as e:
            self.store.update_campaign(cid, status="failed", status_text=f"Erro: {type(e).__name__}: {e}")
        finally:
            with self._lock:
                self._stops.pop(cid, None)
