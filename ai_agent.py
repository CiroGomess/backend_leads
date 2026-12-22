"""Integração OpenRouter para análise comercial de empresas (leads B2B) e geração de copy de conversão.

Usa apenas a biblioteca padrão do Python (urllib.request), sem dependências extras.
Modelo padrão configurável via OPENROUTER_MODEL (ex.: prime-intellect/intellect-4:free).
"""
import json
import re
import urllib.error
import urllib.request

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "meta-llama/llama-3.3-70b-instruct:free"
FREE_FALLBACK_MODELS = (
    "google/gemma-3-27b-it:free",
    "meta-llama/llama-3.3-70b-instruct:free",
    "mistralai/mistral-small-3.1-24b-instruct:free",
    "openrouter/free",
)

TONE_GUIDES = {
    "consultivo": "Tom consultivo, profissional e respeitoso, como um especialista que olhou o perfil da empresa antes de chamar.",
    "direto": "Tom direto ao ponto, objetivo e executivo, sem rodeios, focado em resultado prático rápido.",
    "amigavel": "Tom leve, próximo e humano, como uma conversa natural de WhatsApp entre empreendedores locais.",
}


def _lead_summary(lead):
    """Monta um resumo factual da empresa com os dados coletados do Google Maps."""
    lead = lead if isinstance(lead, dict) else {}
    title = str(lead.get("title") or "Empresa").strip()
    category = str(lead.get("category") or "Não informada").strip()
    address = str(lead.get("address") or "Não informado").strip()
    website = str(lead.get("website") or "").strip()
    emails = str(lead.get("emails") or "").strip()
    rating = str(lead.get("review_rating") or "").strip()
    reviews = str(lead.get("review_count") or "").strip()
    phone = str(lead.get("phone") or "").strip()

    socials = []
    for key, label in (
        ("instagram", "Instagram"),
        ("facebook", "Facebook"),
        ("linkedin", "LinkedIn"),
        ("youtube", "YouTube"),
        ("tiktok", "TikTok"),
    ):
        val = str(lead.get(key) or "").strip()
        if val:
            socials.append(f"{label}: {val}")

    lines = [
        f"- Nome da empresa: {title}",
        f"- Segmento/Categoria: {category}",
        f"- Endereço/Localização: {address}",
        f"- Telefone/WhatsApp: {phone or 'Informado'}",
        f"- Site oficial: {website if website else 'NÃO POSSUI SITE CADASTRADO NO GOOGLE MAPS (oportunidade forte)'}",
        f"- E-mail comercial: {emails if emails else 'Não encontrado'}",
        f"- Nota no Google Maps: {rating if rating else 'Sem nota'} ({reviews if reviews else '0'} avaliações)",
        f"- Redes sociais encontradas: {', '.join(socials) if socials else 'Nenhuma rede social encontrada no perfil/site'}",
    ]
    return "\n".join(lines)


def _extract_json_block(text):
    """Extrai um objeto JSON de respostas que possam vir com markdown ou texto de raciocínio."""
    raw = (text or "").strip()
    if not raw:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, flags=re.S | re.I)
    candidates = []
    if fenced:
        candidates.append(fenced.group(1))
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(raw[start:end + 1])
    candidates.append(raw)
    for cand in candidates:
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict):
                return parsed
        except (ValueError, TypeError):
            continue
    return None


def _normalize_result(content, lead, model_used, usage=None):
    parsed = _extract_json_block(content)
    title = str((lead or {}).get("title") or "sua empresa").strip()
    if parsed:
        diag = parsed.get("diagnostico") or parsed.get("pontos") or []
        if isinstance(diag, str):
            diag = [diag]
        diag = [str(item).strip() for item in diag if str(item).strip()][:4]
        dor = str(parsed.get("dor_principal") or parsed.get("oportunidade") or "").strip()
        msg = str(parsed.get("mensagem") or parsed.get("message") or "").strip()
        if msg:
            return {
                "ok": True,
                "model": model_used,
                "diagnostico": diag or [f"Análise comercial concluída para {title}."],
                "dor_principal": dor or "Oportunidade de melhorar captação de clientes e conversão digital.",
                "mensagem": msg,
                "usage": usage or {},
            }
    # Fallback limpo caso o modelo responda em texto puro
    cleaned = re.sub(r"```[a-zA-Z]*|```", "", (content or "")).strip()
    return {
        "ok": True,
        "model": model_used,
        "diagnostico": [f"Análise gerada diretamente pela IA para {title}."],
        "dor_principal": "Potencial de aumento de visibilidade e geração de novos clientes.",
        "mensagem": cleaned or f"Olá, equipe da {title}! Vi o perfil de vocês no Google Maps e notei uma oportunidade prática para atrair mais clientes. Posso compartilhar uma ideia rápida?",
        "usage": usage or {},
    }


def analyze_lead(api_key, model, lead, offer="", tone="consultivo", timeout=45, referer="http://localhost:3000"):
    """Analisa os dados de uma empresa e gera diagnóstico + mensagem de WhatsApp focada em conversão."""
    key = (api_key or "").strip()
    if not key:
        return {
            "ok": False,
            "error": "OPENROUTER_API_KEY não configurada no backend/.env. Cole sua chave da OpenRouter e reinicie o backend.",
        }

    chosen_model = (model or DEFAULT_MODEL).strip() or DEFAULT_MODEL
    tone_key = (tone or "consultivo").strip().lower()
    tone_desc = TONE_GUIDES.get(tone_key, TONE_GUIDES["consultivo"])
    offer_text = (offer or "").strip() or (
        "Soluções comerciais B2B sob medida para ajudar empresas locais a economizar, crescer e melhorar seus resultados"
    )

    system_prompt = (
        "Você é um SDR / copywriter brasileiro sênior especialista em prospecção B2B de alta conversão pelo WhatsApp.\n"
        "Você se adapta 100% ao ramo e à oferta de quem está prospectando (pode ser construção civil, engenharia, advocacia empresarial, "
        "contabilidade, energia solar, fornecedor/atacado, seguros, consultoria, marketing digital ou qualquer outra profissão).\n"
        "Sua missão é analisar os dados REAIS de uma empresa do Google Maps e criar:\n"
        "1) Um diagnóstico comercial curto, inteligente e 100% fiel aos fatos (nunca invente fatos nem chame nota 4.7-5.0 de 'moderada' — nota alta é autoridade e prova social!).\n"
        "2) UMA mensagem de primeiro contato no WhatsApp que realmente gera resposta e converte o dono ou gestor da empresa.\n\n"
        "REGRAS INEGOCIÁVEIS DE IDIOMA E ADAPTAÇÃO:\n"
        "- Escreva 100% em Português do Brasil (PT-BR) natural, fluido e correto. NUNCA misture palavras em inglês ('Hi', 'Hello'), alemão ('eine') ou português de Portugal ('sítio' — use sempre 'site').\n"
        "- Adapte 100% o argumento à OFERTA REAL do remetente. SÓ mencione falta de site ou redes sociais se a oferta do remetente for de marketing digital, sites, tráfego ou presença online! Se o remetente for de outro ramo (ex.: construção, advocacia, contabilidade, energia solar, fornecedor, seguros), conecte o segmento, localização e porte da empresa diretamente ao benefício da oferta do remetente.\n"
        "- NUNCA invente palavras estranhas ou fatos que não existem nos dados da empresa.\n\n"
        "ESTRUTURA DE ALTA CONVERSÃO PARA A MENSAGEM DE WHATSAPP:\n"
        "1. Abertura humana e personalizada: cumprimente a empresa pelo nome (ex.: 'Olá, equipe da [Nome]! Tudo bem?') e, se fizer sentido, elogie brevemente a reputação/avaliações reais ou atuação na região.\n"
        "2. Conexão inteligente com a realidade da empresa: mostre em 1 frase que você conhece o segmento dela e conecte a uma dor ou oportunidade prática que a OFERTA do remetente resolve.\n"
        "3. Benefício claro e direto: apresente o ganho prático da oferta sem parecer panfleto genérico.\n"
        "4. CTA de baixa fricção (fácil de responder 'sim'): termine com uma pergunta leve oferecendo algo de valor imediato (ex.: 'Posso te mandar uma apresentação rápida sem compromisso?' ou 'Faz sentido trocarmos uma ideia rápida de 2 minutos sobre isso?'). Nunca tente fechar venda na primeira mensagem.\n"
        "5. Tamanho ideal: 3 a 4 frases curtas (entre 50 e 95 palavras), fácil de ler na tela do celular.\n\n"
        "Responda EXCLUSIVAMENTE com um JSON válido no formato exato:\n"
        '{"diagnostico": ["observação real 1", "observação real 2", "observação real 3"], "dor_principal": "resumo comercial claro em 1 frase", "mensagem": "mensagem pronta para enviar no WhatsApp"}'
    )

    user_prompt = (
        f"SERVIÇO / PROPOSTA QUE EU VENDO:\n{offer_text}\n\n"
        f"TOM DE VOZ DESEJADO:\n{tone_desc}\n\n"
        f"DADOS REAIS DA EMPRESA (GOOGLE MAPS):\n{_lead_summary(lead)}\n\n"
        "Analise essa empresa e retorne o JSON com diagnostico, dor_principal e mensagem pronta para conversão no WhatsApp."
    )

    # Monta a fila de tentativas: primeiro o modelo pedido; se for :free e der 429/502/503/404,
    # tenta automaticamente outros modelos gratuitos disponíveis na OpenRouter.
    models_to_try = [chosen_model]
    if chosen_model.endswith(":free") or chosen_model == "openrouter/free":
        for fb in FREE_FALLBACK_MODELS:
            if fb not in models_to_try:
                models_to_try.append(fb)

    last_error = ""
    last_code = 0

    for current_model in models_to_try:
        payload = {
            "model": current_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.45,
        }

        req = urllib.request.Request(
            OPENROUTER_URL,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "HTTP-Referer": referer or "http://localhost:3000",
                "X-Title": "Maps Leads B2B",
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "replace")
                data = json.loads(raw)
        except urllib.error.HTTPError as e:
            last_code = e.code
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", "replace")
                err_json = json.loads(err_body)
                msg = err_json.get("error", {}).get("message") or err_json.get("message") or err_body[:240]
            except Exception:
                msg = err_body[:240] or f"HTTP {e.code}"
            last_error = f"Erro OpenRouter (HTTP {e.code}): {msg}"
            # 429 (limite/fila no provedor gratuito), 404 (modelo indisponível), 502/503 -> tenta próximo fallback
            if e.code in (429, 404, 500, 502, 503, 504):
                continue
            return {"ok": False, "error": last_error, "model": current_model}
        except urllib.error.URLError as e:
            return {"ok": False, "error": f"Não foi possível conectar à OpenRouter: {e.reason}", "model": current_model}
        except Exception as e:
            return {"ok": False, "error": f"Falha ao chamar OpenRouter: {type(e).__name__}: {e}", "model": current_model}

        choices = data.get("choices") or []
        message_obj = (choices[0] or {}).get("message") if choices else {}
        content = str((message_obj or {}).get("content") or "").strip()
        if not content:
            content = str((message_obj or {}).get("reasoning") or "").strip()
        if not content:
            last_error = "O modelo da OpenRouter retornou uma resposta vazia."
            continue

        return _normalize_result(content, lead, data.get("model") or current_model, usage=data.get("usage"))

    if last_code == 429:
        return {
            "ok": False,
            "error": (
                "Os modelos gratuitos da OpenRouter estão temporariamente congestionados (HTTP 429). "
                "Aguarde alguns segundos e tente novamente, ou configure um modelo pago de baixo custo em OPENROUTER_MODEL no .env (ex.: openai/gpt-4o-mini)."
            ),
            "model": chosen_model,
        }
    return {"ok": False, "error": last_error or "Não foi possível obter resposta da OpenRouter.", "model": chosen_model}


def suggest_chat_reply(api_key, model, contact_name, messages, offer="", goal="", tone="consultivo", timeout=45, referer="http://localhost:3000"):
    """Analisa uma conversa de WhatsApp e sugere uma resposta de alta conversão para o usuário revisar e enviar."""
    key = (api_key or "").strip()
    if not key:
        return {
            "ok": False,
            "error": "OPENROUTER_API_KEY não configurada no backend/.env.",
        }

    chosen_model = (model or DEFAULT_MODEL).strip() or DEFAULT_MODEL
    tone_desc = TONE_GUIDES.get((tone or "consultivo").strip().lower(), TONE_GUIDES["consultivo"])
    offer_text = (offer or "").strip() or (
        "Soluções comerciais B2B sob medida conforme o perfil do vendedor"
    )
    goal_text = (goal or "").strip() or "Avançar a conversa para converter o cliente (agendar conversa rápida ou enviar proposta/exemplo)"

    transcript_lines = []
    for m in (messages or [])[-20:]:
        if not isinstance(m, dict):
            continue
        txt = str(m.get("text") or "").strip()
        if not txt:
            continue
        who = "VENDEDOR (Você)" if m.get("from_me") else f"CLIENTE ({contact_name or 'Lead'})"
        transcript_lines.append(f"{who}: {txt}")
    transcript = "\n".join(transcript_lines) or "(Ainda sem mensagens anteriores)"

    system_prompt = (
        "Você é um closer/SDR brasileiro sênior especialista em vendas B2B pelo WhatsApp.\n"
        "Leia o histórico real da conversa abaixo entre o VENDEDOR e o CLIENTE, entenda exatamente o momento "
        "(se o cliente respondeu com mensagem automática, demonstrou interesse, fez uma pergunta, levantou objeção ou ainda não respondeu) "
        "e sugira UMA resposta pronta para o vendedor enviar no WhatsApp que conduza o cliente naturalmente para a conversão.\n\n"
        "REGRAS OBRIGATÓRIAS:\n"
        "- Escreva 100% em Português do Brasil (PT-BR) natural, humano e direto. NUNCA misture palavras em inglês ou outros idiomas.\n"
        "- Se o cliente enviou uma mensagem automática de recepção/horário, reconheça educadamente pelo nome (se houver) e direcione com naturalidade para o responsável ou para a proposta.\n"
        "- Seja curto e conversacional (2 a 4 frases, 35 a 80 palavras), fácil de ler no WhatsApp, sem parecer texto robótico.\n"
        "- Termine com uma pergunta leve de avanço (CTA de baixa fricção).\n"
        "- Classifique também a etapa comercial exata dessa conversa em 'etapa_sugerida' usando UMA destas opções: 'abordado', 'respondeu', 'reuniao', 'proposta', 'fechado', 'perdido'.\n"
        "- Responda APENAS com um JSON válido no formato exato:\n"
        '{"temperatura": "Quente | Morno | Frio | Automática", "etapa_sugerida": "abordado|respondeu|reuniao|proposta|fechado|perdido", "leitura": "análise objetiva em 1-2 frases do momento da conversa", "resposta": "texto pronto para colar no campo do WhatsApp"}'
    )

    user_prompt = (
        f"EMPRESA / CONTATO: {contact_name or 'Cliente'}\n"
        f"SERVIÇO OFERECIDO PELO VENDEDOR: {offer_text}\n"
        f"OBJETIVO AGORA: {goal_text}\n"
        f"TOM DE VOZ: {tone_desc}\n\n"
        f"HISTÓRICO DA CONVERSA:\n{transcript}\n\n"
        "Retorne o JSON com temperatura, leitura e resposta sugerida."
    )

    models_to_try = [chosen_model]
    if chosen_model.endswith(":free") or chosen_model == "openrouter/free":
        for fb in FREE_FALLBACK_MODELS:
            if fb not in models_to_try:
                models_to_try.append(fb)

    last_error = ""
    last_code = 0

    for current_model in models_to_try:
        payload = {
            "model": current_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.45,
        }
        req = urllib.request.Request(
            OPENROUTER_URL,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "HTTP-Referer": referer or "http://localhost:3000",
                "X-Title": "Maps Leads B2B",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            last_code = e.code
            try:
                err_body = e.read().decode("utf-8", "replace")
                err_json = json.loads(err_body)
                msg = err_json.get("error", {}).get("message") or err_json.get("message") or err_body[:200]
            except Exception:
                msg = f"HTTP {e.code}"
            last_error = f"Erro OpenRouter (HTTP {e.code}): {msg}"
            if e.code in (429, 404, 500, 502, 503, 504):
                continue
            return {"ok": False, "error": last_error, "model": current_model}
        except Exception as e:
            return {"ok": False, "error": f"Falha ao chamar OpenRouter: {type(e).__name__}: {e}", "model": current_model}

        choices = data.get("choices") or []
        message_obj = (choices[0] or {}).get("message") if choices else {}
        content = str((message_obj or {}).get("content") or (message_obj or {}).get("reasoning") or "").strip()
        if not content:
            last_error = "A OpenRouter retornou resposta vazia."
            continue

        parsed = _extract_json_block(content)
        model_used = data.get("model") or current_model
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        if parsed and str(parsed.get("resposta") or parsed.get("mensagem") or "").strip():
            valid_stages = ("novo", "abordado", "respondeu", "reuniao", "proposta", "fechado", "perdido")
            raw_stage = str(parsed.get("etapa_sugerida") or "").strip().lower()
            etapa = raw_stage if raw_stage in valid_stages else ""
            return {
                "ok": True,
                "model": model_used,
                "temperatura": str(parsed.get("temperatura") or "Morno").strip(),
                "etapa_sugerida": etapa,
                "leitura": str(parsed.get("leitura") or "Análise concluída com base no histórico da conversa.").strip(),
                "resposta": str(parsed.get("resposta") or parsed.get("mensagem") or "").strip(),
                "usage": usage,
            }
        cleaned = re.sub(r"```[a-zA-Z]*|```", "", content).strip()
        return {
            "ok": True,
            "model": model_used,
            "temperatura": "Morno",
            "leitura": "Sugestão gerada pela IA com base nas últimas mensagens.",
            "resposta": cleaned,
            "usage": usage,
        }

    if last_code == 429:
        return {
            "ok": False,
            "error": "Modelos gratuitos da OpenRouter temporariamente congestionados (HTTP 429). Tente novamente em alguns segundos.",
            "model": chosen_model,
        }
    return {"ok": False, "error": last_error or "Não foi possível gerar sugestão.", "model": chosen_model}


def get_account_credits(api_key, timeout=12):
    """Consulta saldo/créditos e consumo da conta OpenRouter (`/api/v1/credits` + `/api/v1/key`)."""
    key = (api_key or "").strip()
    if not key:
        return {"ok": False, "error": "OPENROUTER_API_KEY não configurada."}

    headers = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": "MapsLeadsB2B/2.5",
    }

    def _get(url):
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8", "replace"))
        except Exception:
            return 0, {}

    out = {
        "ok": False,
        "total_credits": None,
        "total_usage": None,
        "remaining_credits": None,
        "key_label": "",
        "key_usage": None,
        "key_usage_daily": None,
        "key_usage_monthly": None,
        "key_limit": None,
        "key_limit_remaining": None,
        "is_free_tier": None,
    }

    c_code, c_data = _get("https://openrouter.ai/api/v1/credits")
    if c_code == 200 and isinstance(c_data, dict):
        d = c_data.get("data") if isinstance(c_data.get("data"), dict) else c_data
        tc = d.get("total_credits")
        tu = d.get("total_usage")
        if tc is not None and tu is not None:
            out["ok"] = True
            out["total_credits"] = round(float(tc), 6)
            out["total_usage"] = round(float(tu), 6)
            out["remaining_credits"] = round(max(0.0, float(tc) - float(tu)), 6)

    k_code, k_data = _get("https://openrouter.ai/api/v1/key")
    if k_code == 200 and isinstance(k_data, dict):
        d = k_data.get("data") if isinstance(k_data.get("data"), dict) else k_data
        out["ok"] = True
        out["key_label"] = str(d.get("label") or "").strip()
        if d.get("usage") is not None:
            out["key_usage"] = round(float(d["usage"]), 6)
        if d.get("usage_daily") is not None:
            out["key_usage_daily"] = round(float(d["usage_daily"]), 6)
        if d.get("usage_monthly") is not None:
            out["key_usage_monthly"] = round(float(d["usage_monthly"]), 6)
        if d.get("limit") is not None:
            out["key_limit"] = round(float(d["limit"]), 6)
        if d.get("limit_remaining") is not None:
            out["key_limit_remaining"] = round(float(d["limit_remaining"]), 6)
        if "is_free_tier" in d:
            out["is_free_tier"] = bool(d.get("is_free_tier"))

    return out


_PRICING_CACHE: dict = {"ts": 0.0, "models": {}}


def get_models_pricing(api_key="", ttl=1800, timeout=15):
    """Busca preços reais por 1M de tokens e janela de contexto direto da API pública da OpenRouter (`/api/v1/models`)."""
    import time as _time
    now = _time.time()
    if _PRICING_CACHE["models"] and (now - _PRICING_CACHE["ts"]) < ttl:
        return _PRICING_CACHE["models"]

    headers = {
        "Accept": "application/json",
        "User-Agent": "MapsLeadsB2B/2.5",
    }
    if (api_key or "").strip():
        headers["Authorization"] = f"Bearer {api_key.strip()}"

    req = urllib.request.Request("https://openrouter.ai/api/v1/models", headers=headers, method="GET")
    pricing_map = {}
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = json.loads(resp.read().decode("utf-8", "replace"))
        items = raw.get("data") if isinstance(raw, dict) else []
        for item in items or []:
            if not isinstance(item, dict):
                continue
            mid = str(item.get("id") or "").strip()
            if not mid:
                continue
            pr = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
            try:
                p_in = float(pr.get("prompt") or 0) * 1_000_000
                p_out = float(pr.get("completion") or 0) * 1_000_000
            except (ValueError, TypeError):
                p_in, p_out = 0.0, 0.0
            if p_in < 0:
                p_in = 0.0
            if p_out < 0:
                p_out = 0.0
            pricing_map[mid] = {
                "prompt_per_m": round(p_in, 4),
                "completion_per_m": round(p_out, 4),
                "context_length": int(item.get("context_length") or 0),
                "is_free": (p_in == 0.0 and p_out == 0.0),
            }
        if pricing_map:
            _PRICING_CACHE["ts"] = now
            _PRICING_CACHE["models"] = pricing_map
    except Exception:
        pass
    return _PRICING_CACHE["models"]


_FX_CACHE: dict = {"ts": 0.0, "rate": 5.80, "source": "fallback"}


def get_usd_brl_rate(ttl=3600, timeout=6):
    """Retorna a cotação comercial atual de 1 USD em BRL (com cache de 1h)."""
    import time as _time
    now = _time.time()
    if _FX_CACHE["ts"] > 0 and (now - _FX_CACHE["ts"]) < ttl:
        return {"rate": _FX_CACHE["rate"], "source": _FX_CACHE["source"]}

    sources = (
        ("https://economia.awesomeapi.com.br/json/last/USD-BRL", "awesomeapi"),
        ("https://open.er-api.com/v6/latest/USD", "open.er-api"),
    )
    for url, label in sources:
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "ProspexAI/2.5"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            rate = 0.0
            if label == "awesomeapi" and isinstance(data, dict):
                bid = (data.get("USDBRL") or {}).get("bid")
                rate = float(bid or 0.0)
            elif label == "open.er-api" and isinstance(data, dict):
                rate = float((data.get("rates") or {}).get("BRL") or 0.0)
            if 2.0 <= rate <= 15.0:
                _FX_CACHE["ts"] = now
                _FX_CACHE["rate"] = round(rate, 4)
                _FX_CACHE["source"] = label
                return {"rate": _FX_CACHE["rate"], "source": label}
        except Exception:
            continue
    return {"rate": _FX_CACHE["rate"], "source": _FX_CACHE["source"]}


def generate_lead_email(
    api_key,
    model,
    lead,
    offer="",
    tone="consultivo",
    sender_name="",
    brand_color="#2563eb",
    custom_instructions="",
    timeout=55,
    referer="http://localhost:3000",
):
    """Analisa uma empresa e gera Assunto + HTML responsivo (Web e Mobile) focado em conversão B2B."""
    import resend_email

    key = (api_key or "").strip()
    if not key:
        return {
            "ok": False,
            "error": "OPENROUTER_API_KEY não configurada no backend/.env.",
        }

    chosen_model = (model or DEFAULT_MODEL).strip() or DEFAULT_MODEL
    tone_desc = TONE_GUIDES.get((tone or "consultivo").strip().lower(), TONE_GUIDES["consultivo"])
    offer_text = (offer or "").strip() or (
        "Soluções comerciais B2B sob medida para ajudar empresas locais a crescer e atrair novos clientes"
    )
    lead = lead if isinstance(lead, dict) else {}
    title = str(lead.get("title") or "Empresa").strip()
    color = brand_color if re.match(r"^#[0-9a-fA-F]{6}$", brand_color or "") else "#2563eb"
    sender_label = (sender_name or "").strip() or "Equipe Comercial"
    extra_style = (custom_instructions or "").strip()

    system_prompt = (
        "Você é um designer de e-mails comerciais e copywriter B2B brasileiro sênior.\n"
        "Sua tarefa é analisar os dados reais de uma empresa do Google Maps e criar um e-mail comercial HTML "
        "moderno, elegante, curto, escaneável e 100% responsivo (perfeito em Web/Desktop e em Mobile 375px).\n\n"
        "REGRAS DE COPY (PT-BR):\n"
        "- Escreva 100% em Português do Brasil natural, sem palavras em inglês ou clichês de spam ('PROMOÇÃO IMPERDÍVEL', 'CLIQUE AQUI GRÁTIS').\n"
        "- Assunto (subject): curto, curioso e profissional (4 a 9 palavras), mencionando o nome da empresa ou segmento.\n"
        "- Preheader: frase curta de resumo (6 a 12 palavras) que aparece na caixa de entrada.\n"
        "- Corpo: abertura personalizada para a empresa real, 1 parágrafo conectando a oferta à realidade dela, "
        "2 a 3 tópicos curtos de benefício prático (com ícones sutis ou marcadores limpos) e 1 CTA claro de baixa fricção.\n"
        "- Adapte 100% à OFERTA REAL do remetente (não fale de criação de site se a oferta for de outro ramo!).\n\n"
        "REGRAS DE HTML RESPONSIVO (WEB + MOBILE):\n"
        f"- Use cor de destaque principal {color} e paleta neutra limpa (#f1f5f9 fundo, #ffffff card, #0f172a títulos, #334155 texto, #64748b rodapé).\n"
        "- Use layout baseado em <table> com inline CSS, width='100%' e max-width:580px centralizado, padding confortável, "
        "border-radius:16px, tipografia system-ui/sans-serif, botões com padding generoso (12px 22px) que funcionam bem no toque do celular.\n"
        "- NÃO use JavaScript, <form>, imagens externas quebradas ou fontes externas pesadas.\n"
        "- Inclua meta viewport e um rodapé discreto com a assinatura do remetente e aviso educado de descadastro ('Se preferir não receber novas mensagens, basta responder este e-mail').\n\n"
        "Responda EXCLUSIVAMENTE com um JSON válido no formato exato:\n"
        '{"assunto": "Assunto do e-mail", "preheader": "Resumo curto", '
        '"diagnostico": ["ponto real 1", "ponto real 2"], '
        '"dor_principal": "oportunidade em 1 frase", '
        '"html": "<!DOCTYPE html>...", '
        '"texto": "versão texto puro do e-mail"}'
    )

    user_prompt = (
        f"REMETENTE / ASSINATURA: {sender_label}\n"
        f"COR DA MARCA: {color}\n"
        f"SERVIÇO / PROPOSTA QUE EU VENDO:\n{offer_text}\n\n"
        f"TOM DE VOZ DESEJADO:\n{tone_desc}\n\n"
        + (f"PERSONALIZAÇÃO EXTRA SOLICITADA PELO USUÁRIO:\n{extra_style}\n\n" if extra_style else "")
        + f"DADOS REAIS DA EMPRESA (GOOGLE MAPS):\n{_lead_summary(lead)}\n\n"
        "Gere o JSON completo com assunto, preheader, diagnostico, dor_principal, html (responsivo web/mobile) e texto."
    )

    models_to_try = [chosen_model]
    if chosen_model.endswith(":free") or chosen_model == "openrouter/free":
        for fb in FREE_FALLBACK_MODELS:
            if fb not in models_to_try:
                models_to_try.append(fb)

    last_error = ""
    for current_model in models_to_try:
        payload = {
            "model": current_model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.45,
        }
        req = urllib.request.Request(
            OPENROUTER_URL,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
                "HTTP-Referer": referer or "http://localhost:3000",
                "X-Title": "Maps Leads B2B",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", "replace")
                msg = json.loads(err_body).get("error", {}).get("message") or err_body[:240]
            except Exception:
                msg = err_body[:240] or f"HTTP {e.code}"
            last_error = f"Erro OpenRouter (HTTP {e.code}): {msg}"
            if e.code in (429, 404, 500, 502, 503, 504):
                continue
            return {"ok": False, "error": last_error, "model": current_model}
        except Exception as e:
            return {"ok": False, "error": f"Falha ao chamar OpenRouter: {type(e).__name__}: {e}", "model": current_model}

        choices = data.get("choices") or []
        msg_obj = (choices[0] or {}).get("message") if choices else {}
        content = str((msg_obj or {}).get("content") or (msg_obj or {}).get("reasoning") or "").strip()
        if not content:
            last_error = "Resposta vazia da IA."
            continue

        parsed = _extract_json_block(content) or {}
        assunto = str(parsed.get("assunto") or parsed.get("subject") or f"Uma ideia prática para a {title}").strip()
        preheader = str(parsed.get("preheader") or "").strip()
        diag = parsed.get("diagnostico") or []
        if isinstance(diag, str):
            diag = [diag]
        diag = [str(x).strip() for x in diag if str(x).strip()][:4]
        dor = str(parsed.get("dor_principal") or "Oportunidade comercial identificada para esta empresa.").strip()
        html_out = str(parsed.get("html") or "").strip()
        texto_out = str(parsed.get("texto") or "").strip()

        if not html_out or "<" not in html_out:
            fallback_txt = texto_out or re.sub(r"```[a-zA-Z]*|```", "", content).strip()
            html_out = resend_email.wrap_plain_text_as_html(
                subject=assunto,
                body_text=fallback_txt,
                lead_title=title,
                sender_name=sender_label,
                brand_color=color,
            )
        elif "<html" not in html_out.lower():
            html_out = (
                "<!DOCTYPE html><html lang='pt-BR'><head><meta charset='UTF-8'/>"
                "<meta name='viewport' content='width=device-width,initial-scale=1.0'/></head>"
                f"<body style='margin:0;padding:16px;background:#f1f5f9;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;'>{html_out}</body></html>"
            )

        if not texto_out:
            texto_out = resend_email.html_to_plain_text(html_out)

        return {
            "ok": True,
            "model": data.get("model") or current_model,
            "assunto": assunto,
            "preheader": preheader,
            "diagnostico": diag or [f"Análise comercial concluída para {title}."],
            "dor_principal": dor,
            "html": html_out,
            "texto": texto_out,
            "usage": data.get("usage") or {},
        }

    return {"ok": False, "error": last_error or "Não foi possível gerar o e-mail com a IA.", "model": chosen_model}
