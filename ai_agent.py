"""Integração OpenRouter para análise comercial de empresas (leads B2B) e geração de copy de conversão.

Usa apenas a biblioteca padrão do Python (urllib.request), sem dependências extras.
Modelo padrão configurável via OPENROUTER_MODEL (ex.: prime-intellect/intellect-4:free).
"""
import json
import re
import urllib.error
import urllib.request

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "prime-intellect/intellect-4:free"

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
        "Soluções de marketing digital, presença online, criação de sites, automação de atendimento e captação de clientes B2B"
    )

    system_prompt = (
        "Você é um estrategista sênior de vendas B2B e copywriter brasileiro especialista em prospecção ativa por WhatsApp. "
        "Seu trabalho é analisar os dados reais de uma empresa encontrada no Google Maps, identificar gargalos comerciais "
        "concretos (ex.: falta de site, poucas avaliações, nota abaixo do potencial, ausência de redes sociais, oportunidade de posicionamento) "
        "e escrever UMA mensagem de primeiro contato no WhatsApp altamente personalizada e com alta taxa de resposta.\n\n"
        "Regras obrigatórias para a mensagem:\n"
        "1. Escreva em português do Brasil natural, humano e sem clichês de spam (nunca use 'Prezado', 'Venho por meio desta' ou excesso de emojis).\n"
        "2. Seja curto e escaneável: máximo de 3 a 4 frases (ideal entre 45 e 85 palavras).\n"
        "3. Cite o nome real da empresa e pelo menos 1 detalhe real observado no perfil dela.\n"
        "4. Conecte esse detalhe com o serviço oferecido pelo remetente de forma prática.\n"
        "5. Termine com uma pergunta aberta e leve (CTA sem pressão) que facilite a pessoa responder 'sim' ou 'pode mandar'.\n"
        "6. Responda APENAS com um objeto JSON válido contendo exatamente as chaves:\n"
        '   {"diagnostico": ["ponto 1", "ponto 2", "ponto 3"], "dor_principal": "resumo em 1 frase", "mensagem": "texto pronto para WhatsApp"}'
    )

    user_prompt = (
        f"SERVIÇO / PROPOSTA QUE EU VENDO:\n{offer_text}\n\n"
        f"TOM DE VOZ DESEJADO:\n{tone_desc}\n\n"
        f"DADOS REAIS DA EMPRESA (GOOGLE MAPS):\n{_lead_summary(lead)}\n\n"
        "Analise essa empresa e retorne o JSON com diagnostico, dor_principal e mensagem pronta para conversão no WhatsApp."
    )

    payload = {
        "model": chosen_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.7,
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
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", "replace")
            err_json = json.loads(err_body)
            msg = err_json.get("error", {}).get("message") or err_json.get("message") or err_body[:240]
        except Exception:
            msg = err_body[:240] or f"HTTP {e.code}"
        return {"ok": False, "error": f"Erro OpenRouter (HTTP {e.code}): {msg}", "model": chosen_model}
    except urllib.error.URLError as e:
        return {"ok": False, "error": f"Não foi possível conectar à OpenRouter: {e.reason}", "model": chosen_model}
    except Exception as e:
        return {"ok": False, "error": f"Falha ao chamar OpenRouter: {type(e).__name__}: {e}", "model": chosen_model}

    choices = data.get("choices") or []
    message_obj = (choices[0] or {}).get("message") if choices else {}
    content = str((message_obj or {}).get("content") or "").strip()
    if not content:
        # Alguns modelos de raciocínio colocam conteúdo parcial em reasoning se content vier vazio
        content = str((message_obj or {}).get("reasoning") or "").strip()
    if not content:
        return {"ok": False, "error": "O modelo da OpenRouter retornou uma resposta vazia.", "model": chosen_model}

    return _normalize_result(content, lead, data.get("model") or chosen_model, usage=data.get("usage"))
