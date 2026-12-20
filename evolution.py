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


def connect_qrcode(base_url: str, apikey: str, instance: str) -> dict[str, Any]:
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
        code, cdata = _req("POST", f"{url}/instance/create", key, {
            "instanceName": inst,
            "token": "",
            "qrcode": True,
            "integration": "WHATSAPP-BAILEYS",
        })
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


def send_text(base_url: str, apikey: str, instance: str, phone: str, text: str) -> dict[str, Any]:
    url = clean_url(base_url)
    key = (apikey or "").strip()
    inst = (instance or "").strip()
    number = normalize_whatsapp_number(phone)
    if not url or not key:
        return {"ok": False, "phone": phone, "message": "Evolution API não configurada."}
    if len(number) < 10:
        return {"ok": False, "phone": phone, "message": "Número de telefone inválido."}
    if not (text or "").strip():
        return {"ok": False, "phone": phone, "message": "Mensagem vazia."}
    try:
        code, data = _req("POST", f"{url}/message/sendText/{urllib.parse.quote(inst)}", key, {
            "number": number,
            "text": text.strip(),
        })
        if code in (200, 201):
            return {"ok": True, "phone": number, "message": "Enviada com sucesso."}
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
                        "phone": number,
                        "message": "Este número não possui WhatsApp ativo (telefone fixo ou não cadastrado).",
                    }
            if '"exists": false' in raw_str.lower() or "not exists" in raw_str.lower():
                return {
                    "ok": False,
                    "phone": number,
                    "message": "Este número não possui WhatsApp ativo (telefone fixo ou não cadastrado).",
                }
            msg_val = data.get("message") or data.get("error") or data.get("raw") or ""
            detail = (", ".join(str(x) for x in msg_val) if isinstance(msg_val, list) else str(msg_val))[:200]
        return {"ok": False, "phone": number, "message": f"Falha no envio (HTTP {code}){': ' + detail if detail else ''}."}
    except Exception as e:
        return {"ok": False, "phone": number, "message": f"Erro de conexão: {_err_detail(e)}"}
