# -*- coding: utf-8 -*-
"""Integração com a Evolution API (WhatsApp Baileys) usando apenas biblioteca padrão.

Baseado no fluxo validado do projeto Monetizar:
- Verifica status (`GET /instance/connectionState/{instance}` + `fetchInstances`)
- Gera QR Code (`POST /instance/create` + `GET /instance/connect/{instance}`)
- Desconecta (`DELETE /instance/logout/{instance}` + `DELETE /instance/delete/{instance}`)
- Envia mensagem de texto (`POST /message/sendText/{instance}`)
"""
from __future__ import annotations

import json
import random
import re
import secrets
import string
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

TIMEOUT = 15


def clean_url(raw: str) -> str:
    u = (raw or "").strip().strip('"').strip("'").rstrip("/")
    if not u:
        return ""
    if not u.startswith(("http://", "https://")):
        scheme = "http://" if u.startswith(("localhost", "127.0.0.1")) else "https://"
        u = scheme + u
    if u.endswith("/manager"):
        u = u[:-8].rstrip("/")
    return u


def _err_detail(e: Exception) -> str:
    if isinstance(e, urllib.error.URLError):
        return f"URLError ({e.reason})"
    return f"{type(e).__name__}: {e}"


def clean_instance_name(prefix: str, username: str) -> str:
    base = re.sub(r"[^a-zA-Z0-9_-]+", "_", f"{prefix}_{username}".strip("_")).lower()
    return base[:48] or "mapsleads"


def generate_instance_name(prefix: str = "mapsleads") -> str:
    """Gera nome único para a Evolution API: prefixo + 8 letras maiúsculas aleatórias (ex.: mapsleadsDFSHJWUK)."""
    clean_prefix = re.sub(r"[^a-zA-Z0-9_-]+", "", (prefix or "mapsleads").strip()) or "mapsleads"
    suffix = "".join(secrets.choice(string.ascii_uppercase) for _ in range(8))
    return f"{clean_prefix[:36]}{suffix}"


def format_phone_br(raw: str) -> str:
    if not raw:
        return ""
    num = raw.split("@")[0].split(":")[0]
    digits = re.sub(r"\D", "", num)
    if len(digits) == 13 and digits.startswith("55"):
        return f"+55 ({digits[2:4]}) {digits[4:9]}-{digits[9:]}"
    if len(digits) == 12 and digits.startswith("55"):
        return f"+55 ({digits[2:4]}) {digits[4:8]}-{digits[8:]}"
    return f"+{digits}" if len(digits) >= 10 else raw


def normalize_whatsapp_number(phone: str) -> str:
    """Converte telefone brasileiro para dígitos internacionais (ex.: 5511999998888)."""
    digits = re.sub(r"\D", "", phone or "")
    if not digits:
        return ""
    if digits.startswith("0") and len(digits) in (11, 12):
        digits = digits[1:]
    if len(digits) in (10, 11) and not digits.startswith("55"):
        digits = "55" + digits
    return digits


def phone_variants_br(phone: str) -> list[str]:
    """Retorna variantes com e sem o 9º dígito brasileiro para casar JIDs do WhatsApp com leads."""
    d = normalize_whatsapp_number(phone)
    if not d:
        return []
    out = [d]
    if d.startswith("55"):
        if len(d) == 13 and d[4] == "9":
            out.append(d[:4] + d[5:])
        elif len(d) == 12:
            out.append(d[:4] + "9" + d[4:])
    return out


def canonical_phone_key(phone: str) -> str:
    """Chave estável de comparação: no Brasil ignora diferença de 9º dígito (55 + DDD + 8 últimos)."""
    d = normalize_whatsapp_number(phone)
    if d.startswith("55") and len(d) == 13 and d[4] == "9":
        return d[:4] + d[5:]
    return d


def normalize_qr_base64(raw: str | None) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if s.startswith("data:image"):
        return s
    return f"data:image/png;base64,{s}"


def _req(method: str, url: str, apikey: str, payload: dict | None = None) -> tuple[int, Any]:
    headers = {
        "apikey": apikey,
        "Accept": "application/json",
        "User-Agent": "MapsLeadsB2B/2.5",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(raw) if raw else {}
            except ValueError:
                return resp.status, {"raw": raw[:300]}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace") if e.fp else ""
        try:
            return e.code, json.loads(raw) if raw else {}
        except ValueError:
            return e.code, {"raw": raw[:300]}


def get_status(base_url: str, apikey: str, instance: str) -> dict[str, Any]:
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    if not url or not key:
        return {
            "configurado": False,
            "conectado": False,
            "estado": "nao_configurado",
            "instancia": inst,
            "numero": "",
            "perfil": "",
            "mensagem": "Configure EVOLUTION_API_URL e EVOLUTION_API_KEY nas variáveis de ambiente do backend.",
        }
    if not inst:
        return {
            "configurado": True,
            "conectado": False,
            "estado": "nao_criada",
            "instancia": "",
            "numero": "",
            "perfil": "",
            "mensagem": "Pronto para conectar. Clique em Conectar WhatsApp para gerar o QR Code.",
        }
    try:
        code, data = _req("GET", f"{url}/instance/connectionState/{urllib.parse.quote(inst)}", key)
        if code in (400, 404):
            return {
                "configurado": True,
                "conectado": False,
                "estado": "nao_criada",
                "instancia": inst,
                "numero": "",
                "perfil": "",
                "mensagem": "Instância pronta para conectar. Clique em Gerar QR Code.",
            }
        if code not in (200, 201):
            return {
                "configurado": True,
                "conectado": False,
                "estado": "erro",
                "instancia": inst,
                "numero": "",
                "perfil": "",
                "mensagem": f"Evolution API respondeu HTTP {code}. Verifique a URL e a API Key.",
            }
        state = "close"
        if isinstance(data, dict):
            if isinstance(data.get("instance"), dict):
                state = str(data["instance"].get("state", "close"))
            elif "state" in data:
                state = str(data["state"])
            elif isinstance(data.get("connectionStatus"), dict):
                state = str(data["connectionStatus"].get("state", "close"))
        state_l = state.lower()
        connected = state_l == "open"
        numero, perfil = "", ""
        if connected:
            try:
                fc, fdata = _req("GET", f"{url}/instance/fetchInstances?instanceName={urllib.parse.quote(inst)}", key)
                if fc in (200, 201):
                    info = fdata[0] if isinstance(fdata, list) and fdata else (fdata if isinstance(fdata, dict) else {})
                    owner = str(info.get("ownerJid") or info.get("owner") or info.get("number") or "")
                    numero = format_phone_br(owner)
                    p_name = str(info.get("profileName") or "").strip()
                    if p_name.lower() != inst.lower():
                        perfil = p_name
            except Exception:
                pass
        return {
            "configurado": True,
            "conectado": connected,
            "estado": state_l,
            "instancia": inst,
            "numero": numero,
            "perfil": perfil,
            "mensagem": "WhatsApp conectado e pronto para envios!" if connected else "Aguardando leitura do QR Code.",
        }
    except Exception as e:
        return {
            "configurado": True,
            "conectado": False,
            "estado": "offline",
            "instancia": inst,
            "numero": "",
            "perfil": "",
            "mensagem": f"Não foi possível conectar à Evolution API ({url}): {_err_detail(e)}",
        }


def set_webhook(base_url: str, apikey: str, instance: str, webhook_url: str) -> bool:
    """Registra automaticamente o webhook da instância na Evolution API para receber mensagens em tempo real."""
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    wh = (webhook_url or "").strip()
    if not (url and key and inst and wh.startswith(("http://", "https://"))):
        return False
    events = ["MESSAGES_UPSERT", "CONNECTION_UPDATE"]
    payloads = [
        {
            "webhook": {
                "enabled": True,
                "url": wh,
                "webhookByEvents": False,
                "webhookBase64": False,
                "events": events,
            }
        },
        {
            "enabled": True,
            "url": wh,
            "webhook_by_events": False,
            "webhook_base64": False,
            "events": events,
        },
    ]
    for payload in payloads:
        try:
            code, _ = _req("POST", f"{url}/webhook/set/{urllib.parse.quote(inst)}", key, payload)
            if code in (200, 201):
                return True
        except Exception:
            continue
    return False


def connect_qrcode(base_url: str, apikey: str, instance: str, webhook_url: str = "") -> dict[str, Any]:
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    if not url or not key:
        return {"sucesso": False, "conectado": False, "estado": "nao_configurado",
                "mensagem": "Configure EVOLUTION_API_URL e EVOLUTION_API_KEY no backend/.env."}
    st = get_status(url, key, inst)
    if st.get("conectado"):
        return {**st, "sucesso": True, "qrcode": None, "mensagem": "WhatsApp já está conectado!"}

    # Limpa instância antiga não autenticada para garantir QR Code novo
    if st.get("estado") not in ("nao_criada", "offline"):
        for ep in (f"/instance/logout/{urllib.parse.quote(inst)}", f"/instance/delete/{urllib.parse.quote(inst)}"):
            try:
                _req("DELETE", url + ep, key)
            except Exception:
                pass

    try:
        create_payload: dict[str, Any] = {
            "instanceName": inst,
            "token": "",
            "qrcode": True,
            "integration": "WHATSAPP-BAILEYS",
        }
        if webhook_url and webhook_url.startswith(("http://", "https://")):
            create_payload["webhook"] = {
                "url": webhook_url,
                "byEvents": False,
                "base64": False,
                "events": ["MESSAGES_UPSERT", "CONNECTION_UPDATE"],
            }
        code, cdata = _req("POST", f"{url}/instance/create", key, create_payload)
        if webhook_url:
            set_webhook(url, key, inst, webhook_url)
        if code in (200, 201) and isinstance(cdata, dict):
            qr = cdata.get("base64") or (cdata.get("qrcode") or {}).get("base64")
            if qr:
                return {
                    "sucesso": True,
                    "conectado": False,
                    "estado": "connecting",
                    "qrcode": normalize_qr_base64(qr),
                    "instancia": inst,
                    "mensagem": "QR Code gerado! Escaneie com o WhatsApp do celular.",
                }
        code2, gdata = _req("GET", f"{url}/instance/connect/{urllib.parse.quote(inst)}", key)
        if code2 in (200, 201) and isinstance(gdata, dict):
            qr = gdata.get("base64") or (gdata.get("qrcode") or {}).get("base64")
            if qr:
                return {
                    "sucesso": True,
                    "conectado": False,
                    "estado": "connecting",
                    "qrcode": normalize_qr_base64(qr),
                    "instancia": inst,
                    "mensagem": "Aponte a câmera do WhatsApp para o QR Code.",
                }
        return {"sucesso": False, "conectado": False, "estado": "falha_qrcode", "instancia": inst,
                "mensagem": f"Evolution API não retornou QR Code (HTTP {code2})."}
    except Exception as e:
        return {"sucesso": False, "conectado": False, "estado": "erro", "instancia": inst,
                "mensagem": f"Erro de comunicação com a Evolution API ({url}): {_err_detail(e)}"}


def disconnect(base_url: str, apikey: str, instance: str) -> dict[str, Any]:
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    if not url or not key:
        return {"sucesso": False, "mensagem": "Evolution API não configurada."}
    try:
        try:
            _req("DELETE", f"{url}/instance/logout/{urllib.parse.quote(inst)}", key)
        except Exception:
            pass
        code, _ = _req("DELETE", f"{url}/instance/delete/{urllib.parse.quote(inst)}", key)
        ok = code in (200, 201, 204, 404)
        return {
            "sucesso": ok,
            "conectado": False,
            "estado": "nao_criada",
            "instancia": inst,
            "mensagem": "WhatsApp desconectado com sucesso." if ok else f"Erro ao desconectar (HTTP {code}).",
        }
    except Exception as e:
        return {"sucesso": False, "mensagem": f"Erro ao desconectar: {_err_detail(e)}"}


def resolve_whatsapp_number(base_url: str, apikey: str, instance: str, phone: str) -> dict[str, Any]:
    """Consulta o servidor do WhatsApp (com e sem 9º dígito BR) para obter o JID exato cadastrado.

    Evita que mensagens sejam enviadas para uma variante inexistente (ex.: com 9º dígito quando a conta
    no WhatsApp foi registrada sem ele), garantindo 100% de sincronia entre o sistema e o celular.
    """
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    number = normalize_whatsapp_number(phone)
    variants = phone_variants_br(number)
    if not (url and key and inst and variants):
        return {"checked": False, "exists": None, "number": number}
    try:
        code, data = _req(
            "POST",
            f"{url}/chat/whatsappNumbers/{urllib.parse.quote(inst)}",
            key,
            {"numbers": variants},
        )
        if code in (200, 201) and isinstance(data, list) and data:
            for item in data:
                if isinstance(item, dict) and item.get("exists") is True:
                    jid_raw = str(item.get("jid") or item.get("number") or "")
                    resolved = normalize_whatsapp_number(jid_raw.split("@")[0].split(":")[0])
                    return {"checked": True, "exists": True, "number": resolved or number}
            # Se todos vieram com exists=False explicitamente
            if all(isinstance(item, dict) and item.get("exists") is False for item in data):
                return {"checked": True, "exists": False, "number": number}
    except Exception:
        pass
    return {"checked": False, "exists": None, "number": number}


def send_text(base_url: str, apikey: str, instance: str, phone: str, text: str) -> dict[str, Any]:
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    number = normalize_whatsapp_number(phone)
    if not url or not key:
        return {"ok": False, "phone": phone, "message": "Integração WhatsApp não configurada."}
    if len(number) < 10:
        return {"ok": False, "phone": phone, "message": "Número de telefone inválido."}
    if not (text or "").strip():
        return {"ok": False, "phone": phone, "message": "Mensagem vazia."}
    # Resolve o JID exato registrado no WhatsApp (trata 9º dígito BR e confirma que o número existe)
    resolved = resolve_whatsapp_number(url, key, inst, number)
    if resolved["checked"] and resolved["exists"] is False:
        return {
            "ok": False,
            "phone": number,
            "message": "Este número não possui WhatsApp ativo (telefone fixo ou não cadastrado).",
        }
    target_number = resolved["number"] or number
    try:
        # Simula presença humana "digitando..." (2,5s a 5,5s) antes de entregar a mensagem
        typing_ms = random.randint(2500, 5500)
        code, data = _req("POST", f"{url}/message/sendText/{urllib.parse.quote(inst)}", key, {
            "number": target_number,
            "text": text.strip(),
            "delay": typing_ms,
        })
        if code in (200, 201):
            msg_id = ""
            status_str = ""
            if isinstance(data, dict):
                k = data.get("key")
                if isinstance(k, dict) and k.get("id"):
                    msg_id = str(k["id"]).strip()
                status_str = str(data.get("status") or "").strip().upper()
            if not msg_id or status_str in ("ERROR", "FAILED"):
                return {
                    "ok": False,
                    "phone": target_number,
                    "message": "O WhatsApp não confirmou a entrega no celular (sem ID de confirmação). Verifique se a conexão está ativa.",
                }
            return {"ok": True, "phone": target_number, "msg_id": msg_id, "message": "Enviada com sucesso."}
        detail = ""
        raw_str = ""
        if isinstance(data, dict):
            raw_str = json.dumps(data, ensure_ascii=False)
            resp_obj = data.get("response")
            if isinstance(resp_obj, dict) and isinstance(resp_obj.get("message"), list):
                first = resp_obj["message"][0] if resp_obj["message"] else {}
                if isinstance(first, dict) and first.get("exists") is False:
                    return {
                        "ok": False,
                        "phone": target_number,
                        "message": "Este número não possui WhatsApp ativo (telefone fixo ou não cadastrado).",
                    }
            if '"exists": false' in raw_str.lower() or "not exists" in raw_str.lower():
                return {
                    "ok": False,
                    "phone": target_number,
                    "message": "Este número não possui WhatsApp ativo (telefone fixo ou não cadastrado).",
                }
            msg_val = data.get("message") or data.get("error") or data.get("raw") or ""
            detail = (", ".join(str(x) for x in msg_val) if isinstance(msg_val, list) else str(msg_val))[:200]
        return {"ok": False, "phone": target_number, "message": f"Falha no envio (HTTP {code}){': ' + detail if detail else ''}."}
    except Exception as e:
        return {"ok": False, "phone": target_number, "message": f"Erro de conexão: {_err_detail(e)}"}


def _extract_message_text(msg_obj: Any) -> str:
    """Extrai texto legível de um objeto message do Baileys / Evolution API v2."""
    if not isinstance(msg_obj, dict):
        return ""
    if isinstance(msg_obj.get("conversation"), str) and msg_obj["conversation"].strip():
        return msg_obj["conversation"].strip()
    ext = msg_obj.get("extendedTextMessage")
    if isinstance(ext, dict) and isinstance(ext.get("text"), str):
        return ext["text"].strip()
    doc = msg_obj.get("documentMessage")
    if not isinstance(doc, dict):
        dwc = msg_obj.get("documentWithCaptionMessage")
        if isinstance(dwc, dict) and isinstance(dwc.get("message"), dict):
            doc = dwc["message"].get("documentMessage")
    if isinstance(doc, dict):
        fname = str(doc.get("fileName") or doc.get("title") or "").strip()
        cap = str(doc.get("caption") or "").strip()
        tag = f"[Documento: {fname}]" if fname else "[Documento]"
        return f"{tag} {cap}".strip() if cap else tag
    loc = msg_obj.get("locationMessage")
    if isinstance(loc, dict):
        lat = loc.get("degreesLatitude")
        lon = loc.get("degreesLongitude")
        lname = str(loc.get("name") or loc.get("address") or "").strip()
        coords = f"{lat},{lon}" if (lat is not None and lon is not None) else ""
        detail = " · ".join(x for x in (lname, coords) if x)
        return f"[Localização] {detail}".strip() if detail else "[Localização]"
    ct = msg_obj.get("contactMessage")
    if isinstance(ct, dict):
        cname = str(ct.get("displayName") or "").strip()
        return f"[Contato] {cname}".strip() if cname else "[Contato]"
    for media_key, fallback_lbl in (
        ("imageMessage", "[Imagem]"),
        ("videoMessage", "[Vídeo]"),
        ("audioMessage", "[Áudio]"),
        ("stickerMessage", "[Figurinha]"),
    ):
        part = msg_obj.get(media_key)
        if isinstance(part, dict):
            cap = str(part.get("caption") or "").strip()
            return f"{fallback_lbl} {cap}".strip() if cap else fallback_lbl
    eph = msg_obj.get("ephemeralMessage")
    if isinstance(eph, dict) and isinstance(eph.get("message"), dict):
        return _extract_message_text(eph["message"])
    v_once = msg_obj.get("viewOnceMessage") or msg_obj.get("viewOnceMessageV2")
    if isinstance(v_once, dict) and isinstance(v_once.get("message"), dict):
        return _extract_message_text(v_once["message"])
    return ""


def is_individual_phone(phone: str) -> bool:
    """Retorna True apenas para números individuais reais (E.164: 10 a 15 dígitos; bloqueia grupos/canais 120363...)."""
    d = normalize_whatsapp_number(phone)
    if not d or not d.isdigit():
        return False
    if not (10 <= len(d) <= 15):
        return False
    if d.startswith("120363"):
        return False
    return True


def _jid_to_digits(jid: str) -> str:
    s = str(jid or "").strip().lower()
    if not s:
        return ""
    # Bloqueia grupos (@g.us), canais (@newsletter), listas (@broadcast), status e @lid
    if any(bad in s for bad in ("@g.us", "@newsletter", "@broadcast", "status@", "@lid", "@call")):
        return ""
    # Se tiver domínio explícito, aceita apenas contatos individuais (@s.whatsapp.net ou @c.us)
    if "@" in s and not s.endswith(("@s.whatsapp.net", "@c.us")):
        return ""
    user_part = s.split("@")[0].split(":")[0]
    if "-" in user_part:
        return ""
    d = normalize_whatsapp_number(user_part)
    return d if is_individual_phone(d) else ""


def extract_phone_from_key(key_obj: Any, fallback_obj: Any = None) -> str:
    """Extrai o telefone real APENAS de chats individuais 1-a-1 (suporta @lid via remoteJidAlt/senderPn).

    Bloqueia 100% mensagens de grupos (@g.us), canais (@newsletter), transmissões (@broadcast/status@)
    e qualquer mensagem que possua `participant` / `participantAlt` (exclusivos de grupos/comunidades).
    """
    k = key_obj if isinstance(key_obj, dict) else {}
    f = fallback_obj if isinstance(fallback_obj, dict) else {}

    # 1. Rejeita imediatamente se remoteJid for grupo, canal, status ou broadcast
    raw_remote = str(k.get("remoteJid") or f.get("remoteJid") or "").strip().lower()
    if any(bad in raw_remote for bad in ("@g.us", "@newsletter", "@broadcast", "status@", "@call")):
        return ""

    # 2. Em chats 1-a-1 não existe participant; presença indica grupo/comunidade/lista
    if k.get("participant") or k.get("participantAlt") or f.get("participant"):
        return ""

    # 3. Extrai o telefone real (incluindo fallback remoteJidAlt/senderPn para contas Business @lid)
    for candidate in (
        k.get("remoteJid"),
        k.get("remoteJidAlt"),
        k.get("senderPn"),
        f.get("remoteJid"),
        f.get("remoteJidAlt"),
    ):
        d = _jid_to_digits(str(candidate or ""))
        if d and is_individual_phone(d):
            return d
    return ""


def find_chats(base_url: str, apikey: str, instance: str) -> list[dict[str, Any]]:
    """Lista chats individuais recentes na Evolution API v2 (`POST /chat/findChats/{instance}`)."""
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    if not (url and key and inst):
        return []
    try:
        code, data = _req("POST", f"{url}/chat/findChats/{urllib.parse.quote(inst)}", key, {})
        if code not in (200, 201) or not isinstance(data, list):
            return []
        chats = []
        for item in data:
            if not isinstance(item, dict):
                continue
            jid = str(item.get("remoteJid") or item.get("id") or "")
            digits = _jid_to_digits(jid)
            if not digits or len(digits) < 10:
                continue
            last_msg_obj = item.get("lastMessage") if isinstance(item.get("lastMessage"), dict) else {}
            last_key = last_msg_obj.get("key") if isinstance(last_msg_obj.get("key"), dict) else {}
            last_from_me = bool(last_key.get("fromMe"))
            last_text = _extract_message_text(last_msg_obj.get("message"))
            ts = int(last_msg_obj.get("messageTimestamp") or item.get("updatedAtTimestamp") or 0)
            updated_iso = str(item.get("updatedAt") or "")
            chat_name = str(item.get("name") or item.get("pushName") or item.get("verifiedName") or "").strip()
            if not chat_name and not last_from_me:
                chat_name = str(last_msg_obj.get("pushName") or "").strip()
            chats.append({
                "phone_digits": digits,
                "remote_jid": jid if "@" in jid else f"{digits}@s.whatsapp.net",
                "name": chat_name,
                "avatar": str(item.get("profilePicUrl") or item.get("profilePictureUrl") or "").strip(),
                "last_message": last_text,
                "last_from_me": last_from_me,
                "timestamp": ts,
                "updated_at": updated_iso,
                "unread_count": int(item.get("unreadCount") or 0),
            })
        return chats
    except Exception:
        return []


_CONTACTS_CACHE: dict[str, tuple[float, dict[str, dict[str, str]]]] = {}


def find_contacts(base_url: str, apikey: str, instance: str, ttl: int = 60) -> dict[str, dict[str, str]]:
    """Busca agenda/contatos salvos na Evolution API (`POST /chat/findContacts/{instance}`) com cache curto."""
    import time as _time
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    if not (url and key and inst):
        return {}
    now = _time.time()
    cached = _CONTACTS_CACHE.get(inst)
    if cached and (now - cached[0]) < ttl:
        return cached[1]
    contacts: dict[str, dict[str, str]] = {}
    try:
        code, data = _req("POST", f"{url}/chat/findContacts/{urllib.parse.quote(inst)}", key, {})
        if code in (200, 201) and isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    continue
                jid = str(item.get("remoteJid") or item.get("id") or "")
                digits = _jid_to_digits(jid)
                if not digits:
                    continue
                ckey = canonical_phone_key(digits)
                cname = str(
                    item.get("name")
                    or item.get("pushName")
                    or item.get("verifiedName")
                    or ""
                ).strip()
                # Ignora se o "nome" for apenas o próprio telefone/JID
                if cname and (cname.endswith("@s.whatsapp.net") or re.sub(r"\D", "", cname) == digits):
                    cname = ""
                avatar = str(item.get("profilePicUrl") or item.get("profilePictureUrl") or "").strip()
                prev = contacts.get(ckey)
                if not prev:
                    contacts[ckey] = {"name": cname, "avatar": avatar}
                else:
                    if cname and not prev["name"]:
                        prev["name"] = cname
                    if avatar and not prev["avatar"]:
                        prev["avatar"] = avatar
    except Exception:
        pass
    if len(_CONTACTS_CACHE) > 30:
        _CONTACTS_CACHE.clear()
    _CONTACTS_CACHE[inst] = (now, contacts)
    return contacts


def find_messages(base_url: str, apikey: str, instance: str, phone: str, limit: int = 80) -> list[dict[str, Any]]:
    """Busca o histórico de mensagens de um contato na Evolution API v2 (`POST /chat/findMessages/{instance}`)."""
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    digits = normalize_whatsapp_number(phone)
    if not (url and key and inst and digits):
        return []
    jid = f"{digits}@s.whatsapp.net"
    try:
        code, data = _req(
            "POST",
            f"{url}/chat/findMessages/{urllib.parse.quote(inst)}",
            key,
            {"where": {"key": {"remoteJid": jid}}, "limit": limit},
        )
        if code not in (200, 201):
            return []
        records = []
        if isinstance(data, list):
            records = data
        elif isinstance(data, dict):
            msgs = data.get("messages")
            if isinstance(msgs, dict) and isinstance(msgs.get("records"), list):
                records = msgs["records"]
            elif isinstance(msgs, list):
                records = msgs
            elif isinstance(data.get("records"), list):
                records = data["records"]
        out = []
        for rec in records:
            if not isinstance(rec, dict):
                continue
            k = rec.get("key") if isinstance(rec.get("key"), dict) else {}
            rec_digits = extract_phone_from_key(k, rec)
            if rec_digits and canonical_phone_key(rec_digits) != canonical_phone_key(digits):
                continue
            text = _extract_message_text(rec.get("message"))
            if not text:
                continue
            ts = int(rec.get("messageTimestamp") or 0)
            out.append({
                "id": str(k.get("id") or rec.get("id") or f"{ts}-{len(out)}"),
                "from_me": bool(k.get("fromMe")),
                "text": text,
                "timestamp": ts,
                "push_name": str(rec.get("pushName") or "").strip(),
            })
        out.sort(key=lambda m: m["timestamp"])
        return out
    except Exception:
        return []


_PIC_CACHE: dict[str, str] = {}
_MEDIA_CACHE: dict[str, dict[str, str]] = {}


def get_media_base64(base_url: str, apikey: str, instance: str, msg_id: str,
                     phone: str = "", from_me: bool = False) -> dict[str, Any]:
    """Baixa o conteúdo base64 de uma mensagem de mídia (áudio, imagem, vídeo) via Evolution API v2."""
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    mid = (msg_id or "").strip()
    if not (url and key and inst and mid):
        return {"ok": False, "message": "Dados insuficientes para carregar mídia."}
    ck = f"{inst}:{mid}"
    if ck in _MEDIA_CACHE:
        return {"ok": True, **_MEDIA_CACHE[ck]}

    candidates: list[dict[str, Any]] = []
    variants = phone_variants_br(phone) if phone else []
    for v in variants:
        candidates.append({
            "message": {"key": {"id": mid, "remoteJid": f"{v}@s.whatsapp.net", "fromMe": bool(from_me)}},
            "convertToMp4": False,
        })
    candidates.append({
        "message": {"key": {"id": mid}},
        "convertToMp4": False,
    })

    last_err = ""
    for payload in candidates:
        try:
            code, data = _req(
                "POST",
                f"{url}/chat/getBase64FromMediaMessage/{urllib.parse.quote(inst)}",
                key,
                payload,
            )
            if code in (200, 201) and isinstance(data, dict):
                b64 = str(data.get("base64") or "").strip()
                if b64:
                    mime = str(data.get("mimetype") or data.get("mimeType") or "application/octet-stream").strip()
                    fname = str(data.get("fileName") or "").strip()
                    if b64.startswith("data:"):
                        data_url = b64
                    else:
                        data_url = f"data:{mime};base64,{b64}"
                    res_obj = {"data_url": data_url, "mimetype": mime, "filename": fname}
                    if len(_MEDIA_CACHE) > 60:
                        _MEDIA_CACHE.clear()
                    _MEDIA_CACHE[ck] = res_obj
                    return {"ok": True, **res_obj}
            else:
                last_err = f"HTTP {code}"
        except Exception as e:
            last_err = _err_detail(e)
            continue
    return {"ok": False, "message": f"Não foi possível carregar a mídia do WhatsApp ({last_err or 'indisponível'})."}


def fetch_profile_pic(base_url: str, apikey: str, instance: str, phone: str) -> str:
    """Busca a URL da foto de perfil do contato no WhatsApp (com cache em memória)."""
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    digits = normalize_whatsapp_number(phone)
    if not (url and key and inst and digits):
        return ""
    ck = f"{inst}:{digits}"
    if ck in _PIC_CACHE:
        return _PIC_CACHE[ck]
    pic = ""
    try:
        code, data = _req(
            "POST",
            f"{url}/chat/fetchProfilePictureUrl/{urllib.parse.quote(inst)}",
            key,
            {"number": digits},
        )
        if code in (200, 201) and isinstance(data, dict):
            pic = str(data.get("profilePictureUrl") or data.get("wpiUrl") or data.get("url") or "").strip()
    except Exception:
        pic = ""
    if len(_PIC_CACHE) > 500:
        _PIC_CACHE.clear()
    _PIC_CACHE[ck] = pic
    return pic


def check_whatsapp_numbers(base_url: str, apikey: str, instance: str, phones: list[str]) -> dict[str, Any]:
    """Valida em lote quais telefones possuem conta ativa no WhatsApp (`POST /chat/whatsappNumbers/{instance}`)."""
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    if not (url and key and inst):
        return {"ok": False, "error": "WhatsApp não conectado na Evolution API.", "results": {}}
    normalized = []
    seen = set()
    for p in phones or []:
        d = normalize_whatsapp_number(str(p or ""))
        if len(d) >= 10 and d not in seen:
            seen.add(d)
            normalized.append(d)
    if not normalized:
        return {"ok": True, "results": {}}
    results: dict[str, bool] = {}
    # Valida em blocos de até 50 números por requisição
    for start in range(0, len(normalized), 50):
        chunk = normalized[start:start + 50]
        try:
            code, data = _req(
                "POST",
                f"{url}/chat/whatsappNumbers/{urllib.parse.quote(inst)}",
                key,
                {"numbers": chunk},
            )
            if code in (200, 201) and isinstance(data, list):
                for item in data:
                    if not isinstance(item, dict):
                        continue
                    num = normalize_whatsapp_number(str(item.get("number") or item.get("jid") or ""))
                    if num:
                        results[num] = bool(item.get("exists"))
            elif code not in (200, 201):
                return {"ok": False, "error": f"Evolution API retornou HTTP {code} ao validar números.", "results": results}
        except Exception as e:
            return {"ok": False, "error": f"Erro ao validar números: {_err_detail(e)}", "results": results}
    return {"ok": True, "results": results}


def send_media(base_url: str, apikey: str, instance: str, phone: str,
               media_base64: str, mediatype: str = "image", mimetype: str = "image/png",
               filename: str = "arquivo", caption: str = "") -> dict[str, Any]:
    """Envia imagem, PDF/documento ou vídeo via Evolution API (`POST /message/sendMedia/{instance}`)."""
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    number = normalize_whatsapp_number(phone)
    if not (url and key and inst):
        return {"ok": False, "message": "WhatsApp não conectado."}
    if len(number) < 10:
        return {"ok": False, "message": "Número de telefone inválido."}
    raw_b64 = (media_base64 or "").strip()
    if "," in raw_b64 and raw_b64.startswith("data:"):
        raw_b64 = raw_b64.split(",", 1)[1]
    if not raw_b64:
        return {"ok": False, "message": "Arquivo vazio."}
    resolved = resolve_whatsapp_number(url, key, inst, number)
    if resolved["checked"] and resolved["exists"] is False:
        return {"ok": False, "phone": number, "message": "Este número não possui WhatsApp ativo."}
    target_number = resolved["number"] or number
    mtype = mediatype if mediatype in ("image", "document", "video") else "document"
    payload = {
        "number": target_number,
        "mediatype": mtype,
        "mimetype": mimetype or ("image/png" if mtype == "image" else "application/pdf"),
        "caption": (caption or "").strip(),
        "media": raw_b64,
        "fileName": (filename or "arquivo").strip()[:120],
    }
    try:
        code, data = _req("POST", f"{url}/message/sendMedia/{urllib.parse.quote(inst)}", key, payload)
        if code in (200, 201):
            msg_id = ""
            if isinstance(data, dict) and isinstance(data.get("key"), dict):
                msg_id = str(data["key"].get("id") or "").strip()
            if not msg_id:
                return {"ok": False, "phone": target_number, "message": "O WhatsApp não confirmou o envio da mídia no celular."}
            return {"ok": True, "phone": target_number, "msg_id": msg_id, "message": "Mídia enviada com sucesso."}
        detail = ""
        if isinstance(data, dict):
            detail = str(data.get("message") or data.get("error") or data.get("raw") or "")[:160]
        return {"ok": False, "phone": target_number, "message": f"Falha ao enviar mídia (HTTP {code}){': ' + detail if detail else ''}."}
    except Exception as e:
        return {"ok": False, "phone": target_number, "message": f"Erro de conexão: {_err_detail(e)}"}
