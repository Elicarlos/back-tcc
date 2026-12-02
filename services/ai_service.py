import json
import asyncio
from typing import Dict, List, Optional
import google.generativeai as genai
import google.api_core.exceptions
from core.config import settings

if settings.GEMINI_API_KEY:
    genai.configure(api_key=settings.GEMINI_API_KEY)

_modelo_gemini_cache = None
_modelos_candidatos_cache: List[str] = []
_gemini_semaphore = asyncio.Semaphore(1)

MODELOS_PADRAO_PRIORIDADE = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-flash-latest",
    "gemini-2.5-pro",
    "gemini-2.0-flash",
    "gemini-2.0-flash-lite",
]


def _extrair_json_seguro(texto: str) -> Optional[Dict]:
    """Extrai e faz parse de um objeto JSON retornado pelo Gemini sem corromper chaves aninhadas."""
    if not texto:
        return None
    limpo = texto.strip()
    if "```json" in limpo:
        limpo = limpo.split("```json", 1)[1].split("```", 1)[0].strip()
    elif "```" in limpo:
        limpo = limpo.split("```", 1)[1].split("```", 1)[0].strip()

    try:
        parsed = json.loads(limpo)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        inicio = limpo.find("{")
        fim = limpo.rfind("}")
        if inicio != -1 and fim != -1 and fim > inicio:
            try:
                parsed = json.loads(limpo[inicio : fim + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
        return None


def listar_modelos_disponiveis():
    """Lista todos os modelos disponíveis na API"""
    try:
        models = genai.list_models()
        modelos_validos = []
        print("Modelos disponíveis na API:")
        for model in models:
            if 'generateContent' in model.supported_generation_methods:
                print(f"  - {model.name} (suporta generateContent)")
                modelos_validos.append(model.name)
        return modelos_validos
    except Exception as e:
        print(f"Erro ao listar modelos: {e}")
        return []


def obter_candidatos_gemini() -> List[str]:
    """Monta lista ordenada de modelos Gemini válidos, priorizando modelos 2.5 ativos."""
    global _modelos_candidatos_cache
    if _modelos_candidatos_cache:
        return _modelos_candidatos_cache

    modelo_preferencial = (settings.GEMINI_MODEL or "gemini-2.5-flash").strip()
    modelos_disponiveis = listar_modelos_disponiveis()
    candidatos: List[str] = []

    if modelos_disponiveis:
        # 1. Tenta o modelo configurado no ambiente (desde que exista na conta)
        nomes_pref = [
            modelo_preferencial,
            f"models/{modelo_preferencial}",
            modelo_preferencial.replace("models/", ""),
        ]
        for nome in nomes_pref:
            for disponivel in modelos_disponiveis:
                if disponivel.lower() == nome.lower() or disponivel.replace("models/", "").lower() == nome.replace("models/", "").lower():
                    if disponivel not in candidatos:
                        candidatos.append(disponivel)

        # 2. Adiciona os modelos recomendados disponíveis em ordem de prioridade
        for padrao in MODELOS_PADRAO_PRIORIDADE:
            for disponivel in modelos_disponiveis:
                curto = disponivel.replace("models/", "").lower()
                if curto == padrao or (padrao in curto and "preview" not in curto and "exp" not in curto):
                    if disponivel not in candidatos:
                        candidatos.append(disponivel)

        # 3. Qualquer outro modelo gemini com generateContent como último recurso
        for disponivel in modelos_disponiveis:
            if "gemini" in disponivel.lower() and disponivel not in candidatos:
                candidatos.append(disponivel)
    else:
        for nome in [modelo_preferencial, *MODELOS_PADRAO_PRIORIDADE]:
            if nome and nome not in candidatos:
                candidatos.append(nome)

    _modelos_candidatos_cache = candidatos
    return candidatos


def obter_modelo_gemini(excluir: Optional[set] = None):
    """Obtém um modelo Gemini válido, com suporte a rotacionar caso algum falhe."""
    global _modelo_gemini_cache
    excluir = excluir or set()

    if _modelo_gemini_cache is not None and _modelo_gemini_cache.model_name not in excluir:
        return _modelo_gemini_cache

    for nome in obter_candidatos_gemini():
        if nome in excluir:
            continue
        try:
            print(f"[OK] Usando modelo Gemini: {nome}")
            model = genai.GenerativeModel(model_name=nome)
            _modelo_gemini_cache = model
            return model
        except Exception as e:
            print(f"Erro ao instanciar modelo {nome}: {e}")

    print("[AVISO] Erro: Nenhum modelo Gemini disponível.")
    return None


async def executar_chamada_gemini_com_retry(
    prompt: str,
    temperature: float = 0.3,
    max_tokens: Optional[int] = None,
    response_mime_type: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    mime_type: Optional[str] = None
) -> Optional[str]:
    """
    Executa a chamada ao Gemini de forma centralizada e resiliente.
    - Garante concorrência máxima de 1 usando semáforo.
    - Rotaciona automaticamente para outro modelo disponível em caso de 404 ou cota 0 (429).
    - Usa asyncio.to_thread para não bloquear o event loop do FastAPI.
    """
    global _gemini_semaphore, _modelo_gemini_cache

    async with _gemini_semaphore:
        await asyncio.sleep(0.5)

        modelos_com_falha: set = set()
        tentativas = 4
        delay = 1.5

        for tentativa in range(1, tentativas + 1):
            model = obter_modelo_gemini(excluir=modelos_com_falha)
            if model is None:
                print("[ERRO] Nenhum modelo Gemini disponível após fallbacks.")
                return None

            try:
                config_args = {"temperature": temperature}
                if response_mime_type:
                    config_args["response_mime_type"] = response_mime_type

                generation_config = genai.types.GenerationConfig(**config_args)

                if image_bytes and mime_type:
                    contents = [
                        prompt,
                        {
                            "mime_type": mime_type,
                            "data": image_bytes,
                        },
                    ]
                    response = await asyncio.to_thread(
                        model.generate_content,
                        contents,
                        generation_config=generation_config,
                    )
                else:
                    response = await asyncio.to_thread(
                        model.generate_content,
                        prompt,
                        generation_config=generation_config,
                    )

                if response and response.text:
                    texto_resposta = response.text.strip()
                    if texto_resposta:
                        return texto_resposta

                print(f"[AVISO] Resposta do Gemini veio vazia ({model.model_name}, tentativa {tentativa}/{tentativas}).")

            except google.api_core.exceptions.ResourceExhausted as re_err:
                err_str = str(re_err)
                print(f"[AVISO] Rate limit/cota (429) em {model.model_name}: {err_str[:180]}")
                modelos_com_falha.add(model.model_name)
                if _modelo_gemini_cache and _modelo_gemini_cache.model_name == model.model_name:
                    _modelo_gemini_cache = None
                await asyncio.sleep(delay)
                delay = min(delay * 2, 6.0)

            except Exception as e:
                error_msg = str(e)
                print(f"[ERRO] Falha ao chamar Gemini ({model.model_name}, tentativa {tentativa}/{tentativas}): {error_msg[:220]}")
                if any(k in error_msg.lower() for k in ("404", "not found", "deprecated", "429", "quota", "resourceexhausted")):
                    modelos_com_falha.add(model.model_name)
                    if _modelo_gemini_cache and _modelo_gemini_cache.model_name == model.model_name:
                        _modelo_gemini_cache = None
                if tentativa == tentativas:
                    break
                await asyncio.sleep(delay)
                delay = min(delay * 2, 6.0)

        return None



async def get_pontuacao_sugestao(text: str):
    """ Usa Google Gemini para sugerir pontuação """
    if not settings.ENABLE_LLM or not settings.GEMINI_API_KEY:
        return None
    
    prompt = f"""Você é um especialista em pontuação em português.
    Analise o texto e sugira onde adicionar vírgulas e pontos para melhorar a clareza.
    Responda APENAS com o texto corrigido, sem explicações ou comentários adicionais.

    Texto: {text}
    Correção:"""

    try: 
        return await executar_chamada_gemini_com_retry(
            prompt,
            temperature=0.3,
            max_tokens=500
        )
    except Exception as e:
        print(f"Erro ao chamar Gemini: {str(e)}")
        return None


async def enriquecer_match_com_ia(texto: str, match: Dict) -> Dict:
    """Enriquece cada erro encontrado pelo LanguageTool com explicações didáticas da IA"""
    if not settings.ENABLE_LLM or not settings.GEMINI_API_KEY:
        return match
    
    try:
        erro_texto = texto[match["offset"]:match["offset"] + match["length"]]
        contexto_antes = texto[max(0, match["offset"]-30):match["offset"]]
        contexto_depois = texto[match["offset"] + match["length"]:match["offset"] + match["length"] + 30]
        
        sugestoes = match.get("replacements", [])
        sugestoes_texto = ", ".join([s.get("value", s) if isinstance(s, dict) else str(s) for s in sugestoes[:3]])
        
        prompt = f"""Você é um professor de português especializado em redação.

        Erro encontrado: "{erro_texto}"
        Contexto: "{contexto_antes}[ERRO]{contexto_depois}"
        Mensagem do LanguageTool: {match["message"]}
        Sugestões de correção: {sugestoes_texto}

        Forneça uma explicação didática e curta (máximo 2 linhas) sobre este erro, explicando por que está errado e como corrigir.
        Responda APENAS com a explicação, sem formatação ou prefixos."""
        
        response_text = await executar_chamada_gemini_com_retry(
            prompt,
            temperature=0.3,
            max_tokens=150
        )
        
        if response_text:
            match["ai_explanation"] = response_text
            
    except Exception as e:
        print(f"Erro ao enriquecer match com IA: {e}")
    
    return match


async def melhorar_sugestoes_com_ia(texto: str, match: Dict) -> Dict:
    """Usa IA para melhorar ou gerar sugestões quando LanguageTool tem poucas opções"""
    if not settings.ENABLE_LLM or not settings.GEMINI_API_KEY:
        return match
    
    sugestoes_existentes = match.get("replacements", [])
    if len(sugestoes_existentes) >= 3:
        return match
    
    try:
        erro_texto = texto[match["offset"]:match["offset"] + match["length"]]
        contexto_antes = texto[max(0, match["offset"]-30):match["offset"]]
        contexto_depois = texto[match["offset"] + match["length"]:match["offset"] + match["length"] + 30]
        
        prompt = f"""O texto contém um erro neste trecho:
        "{erro_texto}" no contexto: "{contexto_antes}[ERRO]{contexto_depois}"

        Erro detectado: {match["message"]}

        Sugira 3 alternativas de correção adequadas ao contexto de uma redação formal.
        Responda APENAS com uma lista JSON no formato: ["sugestão1", "sugestão2", "sugestão3"]"""

        response_text = await executar_chamada_gemini_com_retry(
            prompt,
            temperature=0.4,
            max_tokens=200,
            response_mime_type="application/json"
        )
        
        if response_text:
            resposta_texto = response_text.strip()
            
            if "```json" in resposta_texto:
                resposta_texto = resposta_texto.split("```json")[1].split("```")[0].strip()
            elif "```" in resposta_texto:
                resposta_texto = resposta_texto.split("```")[1].split("```")[0].strip()
            
            try:
                sugestoes_ia = json.loads(resposta_texto)
                if isinstance(sugestoes_ia, list):
                    sugestoes_existentes_valores = [
                        s.get("value", s) if isinstance(s, dict) else str(s) 
                        for s in sugestoes_existentes
                    ]
                    todas_sugestoes = list(set(sugestoes_existentes_valores + sugestoes_ia))
                    match["replacements"] = [{"value": s} for s in todas_sugestoes[:5]]
            except json.JSONDecodeError:
                pass
            
    except Exception as e:
        print(f"Erro ao melhorar sugestões com IA: {e}")
    
    return match


async def detectar_erros_acentuacao_com_ia(texto: str, matches_languagetool: List[Dict]) -> List[Dict]:
    """Usa IA para detectar erros de acentuação que o LanguageTool pode ter perdido"""
    if not settings.ENABLE_LLM or not settings.GEMINI_API_KEY:
        return []
    
    if len(matches_languagetool) > 5:
        return []
    
    try:
        prompt = f"""Você é um especialista em gramática portuguesa do Brasil.
        Analise este texto e identifique SOMENTE erros REAIS de acentuação (palavras que deveriam ter acento mas NÃO têm):

        Texto: "{texto}"

        IMPORTANTE:
        - NÃO marque palavras que já estão corretamente acentuadas
        - NÃO marque palavras que não precisam de acento
        - Identifique APENAS palavras sem acento que DEVERIAM ter acento
        - Exemplos CORRETOS: "porem" (deveria ser "porém"), "tambem" (deveria ser "também")
        - Exemplos INCORRETOS: "regiões" (já está correto), "nação" (já está correto)

        Responda APENAS com um JSON array válido (sem texto adicional, sem markdown, sem explicações):
        [
        {{
            "palavra": "palavra sem acento encontrada",
            "correcao": "palavra corrigida com acento",
            "mensagem": "explicação curta do erro"
        }}
        ]

        Se não houver erros REAIS de acentuação, retorne: []"""

        response_text = await executar_chamada_gemini_com_retry(
            prompt,
            temperature=0.1,
            max_tokens=400,
            response_mime_type="application/json"
        )
        
        if response_text:
            resposta_texto = response_text.strip()
            
            if "```json" in resposta_texto:
                resposta_texto = resposta_texto.split("```json")[1].split("```")[0].strip()
            elif "```" in resposta_texto:
                resposta_texto = resposta_texto.split("```")[1].split("```")[0].strip()
            
            import re
            json_match = re.search(r'\[[^\]]*(?:\{[^\}]*\}[^\]]*)*\]', resposta_texto, re.DOTALL)
            if json_match:
                resposta_texto = json_match.group(0)
            
            try:
                erros_ia = json.loads(resposta_texto)
                if isinstance(erros_ia, list) and len(erros_ia) > 0:
                    erros_formatados = []
                    for erro in erros_ia:
                        palavra_erro = erro.get("palavra", "").strip()
                        correcao = erro.get("correcao", "").strip()
                        
                        if not palavra_erro or not correcao:
                            continue
                        
                        if palavra_erro.lower() == correcao.lower():
                            continue
                        
                        offset = texto.lower().find(palavra_erro.lower())
                        
                        if offset != -1:
                            ja_detectado = any(
                                m.get("offset") == offset and m.get("length") == len(palavra_erro)
                                for m in matches_languagetool
                            )
                            
                            if not ja_detectado:
                                erros_formatados.append({
                                    "message": erro.get("mensagem", f"Erro de acentuação: '{palavra_erro}' deveria ser '{correcao}'"),
                                    "replacements": [{"value": correcao}],
                                    "offset": offset,
                                    "length": len(palavra_erro),
                                    "ruleId": "AI_ACCENT_CHECK",
                                    "context": {},
                                    "source": "IA"
                                })
                    return erros_formatados
            except json.JSONDecodeError:
                pass
        
        return []
    except Exception as e:
        print(f"Erro ao detectar erros de acentuação com IA: {e}")
        return []


async def analisar_redacao_completa(texto: str, matches: List[Dict], tema: Optional[str] = None) -> Optional[Dict]:
    """Análise geral da redação usando IA - usado quando não há erros básicos"""
    if not settings.ENABLE_LLM or not settings.GEMINI_API_KEY:
        return None
    
    try:
        num_erros = len(matches)
        contexto_tema = f"\nTema da Proposta de Redação: \"{tema}\"" if tema else ""
        
        if num_erros == 0:
            prompt = f"""Analise esta redação{contexto_tema} e responda SOMENTE com JSON válido (sem texto adicional, sem markdown):

Texto: "{texto}"

Responda APENAS com este JSON (sem explicações, sem markdown, sem texto antes ou depois):
{{
    "nivel_estimado": "básico" ou "intermediário" ou "avançado",
    "coesao": "análise descritiva sobre a coesão textual",
    "coerencia": "análise descritiva sobre a coerência textual",
    "sugestoes_gerais": ["sugestão específica 1", "sugestão específica 2", "sugestão específica 3"],
    "pontos_fortes": ["ponto forte 1", "ponto forte 2"],
    "pontos_melhoria": ["melhoria 1", "melhoria 2"],
    "exemplos_melhoria": [
        {{
            "problema": "frase ou trecho problemático identificado",
            "sugestao": "versão melhorada da frase",
            "explicacao": "breve explicação do porquê da melhoria"
        }}
    ]
}}

IMPORTANTE: 
- "sugestoes_gerais" deve ser um ARRAY de strings, não texto livre
- "exemplos_melhoria" deve conter exemplos PRÁTICOS de como melhorar frases específicas do texto
- Para cada exemplo, inclua: a frase problemática original, a versão melhorada e uma explicação breve
- Responda APENAS o JSON, sem texto adicional"""
        else:
            erros_resumo = "\n".join([f"- {m['message']}" for m in matches[:3]])
            prompt = f"""Analise esta redação{contexto_tema} e responda SOMENTE com JSON válido (sem texto adicional, sem markdown):

Texto: "{texto}"
Erros encontrados: {num_erros}
Principais erros: {erros_resumo}

Responda APENAS com este JSON (sem explicações, sem markdown):
{{
    "nivel_estimado": "básico" ou "intermediário" ou "avançado",
    "coesao": "análise breve sobre coesão",
    "coerencia": "análise breve sobre coerência",
    "sugestoes_gerais": ["sugestão específica 1", "sugestão específica 2"],
    "mensagem": "Corrija os erros básicos para obter análise completa"
}}

IMPORTANTE: 
- "sugestoes_gerais" deve ser um ARRAY de strings, não texto livre
- Responda APENAS o JSON, sem texto adicional"""

        response_text = await executar_chamada_gemini_com_retry(
            prompt,
            temperature=0.3,
            max_tokens=800,
            response_mime_type="application/json"
        )
        
        if response_text:
            resposta_texto = response_text.strip()
            
            if "```json" in resposta_texto:
                resposta_texto = resposta_texto.split("```json")[1].split("```")[0].strip()
            elif "```" in resposta_texto:
                resposta_texto = resposta_texto.split("```")[1].split("```")[0].strip()
            
            import re
            json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', resposta_texto, re.DOTALL)
            if json_match:
                resposta_texto = json_match.group(0)
            else:
                json_match = re.search(r'\[[^\[]*(?:\{[^\}]*\}[^\[]*)*\]', resposta_texto, re.DOTALL)
                if json_match:
                    resposta_texto = json_match.group(0)
            
            try:
                resultado = json.loads(resposta_texto)
                if isinstance(resultado, dict):
                    if "sugestoes_gerais" in resultado:
                        if isinstance(resultado["sugestoes_gerais"], str):
                            sugestoes = resultado["sugestoes_gerais"]
                            if "\n" in sugestoes:
                                resultado["sugestoes_gerais"] = [s.strip() for s in sugestoes.split("\n") if s.strip()]
                            elif ". " in sugestoes:
                                resultado["sugestoes_gerais"] = [s.strip() + "." for s in sugestoes.split(". ") if s.strip()]
                            else:
                                resultado["sugestoes_gerais"] = [sugestoes]
                        elif not isinstance(resultado["sugestoes_gerais"], list):
                            resultado["sugestoes_gerais"] = []
                    
                    if "pontos_fortes" in resultado and not isinstance(resultado["pontos_fortes"], list):
                        if isinstance(resultado["pontos_fortes"], str):
                            resultado["pontos_fortes"] = [resultado["pontos_fortes"]]
                        else:
                            resultado["pontos_fortes"] = []
                    
                    if "pontos_melhoria" in resultado and not isinstance(resultado["pontos_melhoria"], list):
                        if isinstance(resultado["pontos_melhoria"], str):
                            resultado["pontos_melhoria"] = [resultado["pontos_melhoria"]]
                        else:
                            resultado["pontos_melhoria"] = []
                    
                    if "exemplos_melhoria" in resultado and not isinstance(resultado["exemplos_melhoria"], list):
                        resultado["exemplos_melhoria"] = []
                    
                    return resultado
                return None
            except json.JSONDecodeError as e:
                return {
                    "análise_texto": resposta_texto[:500],
                    "erro_parse": True,
                    "mensagem": "Erro ao processar resposta da IA. A IA retornou texto em vez de JSON."
                }
        
        return None
            
    except Exception as e:
        print(f"Erro na análise completa: {e}")
        return None


async def analisar_imagem_redacao(image_bytes: bytes, mime_type: str, tema: Optional[str] = None) -> Optional[Dict]:
    """Analisa a imagem manuscrita diretamente por visão computacional usando IA"""
    if not settings.ENABLE_LLM or not settings.GEMINI_API_KEY:
        return None
    
    contexto_tema = f"\nTema da Proposta de Redação: \"{tema}\"" if tema else ""
    
    prompt = f"""Você é um corretor especialista do ENEM e tutor de redação em português do Brasil.
    Analise a imagem da redação manuscrita fornecida{contexto_tema}.
    
    Você deve realizar as seguintes etapas:
    1. Transcrever todo o texto legível da redação.
    2. Avaliar a redação com base nas 5 competências do ENEM (C1, C2, C3, C4, C5), dando uma nota de 0 a 200 para cada uma (múltiplos de 40).
    3. Fazer uma análise descritiva de Coesão e Coerência.
    4. Listar pontos fortes, pontos de melhoria e sugestões gerais.
    5. Identificar trechos específicos com problemas (erros gramaticais, ortografia, concordância, estrutura) e propor a correção com explicação didática.
    
    Responda APENAS com um objeto JSON válido no seguinte formato:
    {{
        "texto_transcrito": "O texto completo que foi transcrito do manuscrito da imagem",
        "nivel_estimado": "básico" ou "intermediário" ou "avançado",
        "pontuacao_estimada": {{
            "c1": 120,
            "c2": 160,
            "c3": 120,
            "c4": 120,
            "c5": 80,
            "total": 600
        }},
        "coesao": "análise descritiva sobre a coesão textual",
        "coerencia": "análise descritiva sobre a coerência textual",
        "sugestoes_gerais": ["sugestão 1", "sugestão 2"],
        "pontos_fortes": ["ponto forte 1", "ponto forte 2"],
        "pontos_melhoria": ["ponto de melhoria 1", "ponto de melhoria 2"],
        "exemplos_melhoria": [
            {{
                "problema": "trecho problemático identificado no manuscrito",
                "sugestao": "versão corrigida e melhorada do trecho",
                "explicacao": "explicação didática do erro e da correção"
            }}
        ]
    }}
    
    IMPORTANTE: 
    - Retorne APENAS o JSON. Não use blocos de código com markdown (```json).
    - Se a imagem não contiver uma redação legível, retorne um erro amigável no campo "erro".
    """
    
    try:
        response_text = await executar_chamada_gemini_com_retry(
            prompt,
            temperature=0.3,
            max_tokens=1500,
            response_mime_type="application/json",
            image_bytes=image_bytes,
            mime_type=mime_type
        )
        
        if response_text:
            parsed = _extrair_json_seguro(response_text)
            if parsed is not None:
                return parsed
            print(f"Falha ao fazer parse do JSON da análise de imagem: {response_text[:300]}")
            return None
            
    except Exception as e:
        print(f"Erro na análise de imagem com IA: {e}")
        return None


async def analisar_redacao_completa_por_competencias(texto: str, tema: Optional[str], erros_languagetool: List[Dict]) -> Dict:
    """Orquestra a análise das 5 competências do ENEM de forma individualizada de maneira concorrente."""
    from services.competencies_service import (
        analisar_competencia_1,
        analisar_competencia_2,
        analisar_competencia_3,
        analisar_competencia_4,
        analisar_competencia_5
    )
    from services.validation_service import verificar_anulacao_total
    import asyncio

    try:
        # Validação prévia de anulação total (nota zero)
        validacao = await verificar_anulacao_total(texto, tema)
        if validacao.get("anulado"):
            motivo = validacao.get("motivo")
            justificativa = validacao.get("justificativa")
            return {
                "pontuacao_estimada": {
                    "c1": 0, "c2": 0, "c3": 0, "c4": 0, "c5": 0, "total": 0
                },
                "detalhes_competencias": {
                    "c1": {"nota": 0, "justificativa": f"Redação anulada por {motivo}: {justificativa}", "detalhes": {}},
                    "c2": {"nota": 0, "justificativa": f"Redação anulada por {motivo}: {justificativa}", "detalhes": {}},
                    "c3": {"nota": 0, "justificativa": f"Redação anulada por {motivo}: {justificativa}", "detalhes": {}},
                    "c4": {"nota": 0, "justificativa": f"Redação anulada por {motivo}: {justificativa}", "detalhes": {}},
                    "c5": {"nota": 0, "justificativa": f"Redação anulada por {motivo}: {justificativa}", "detalhes": {}}
                },
                "anulado": True,
                "motivo_anulacao": motivo,
                "justificativa_anulacao": justificativa
            }

        c1_task = analisar_competencia_1(texto, erros_languagetool)
        c2_task = analisar_competencia_2(texto, tema)
        c3_task = analisar_competencia_3(texto, tema)
        c4_task = analisar_competencia_4(texto)
        c5_task = analisar_competencia_5(texto)

        c1, c2, c3, c4, c5 = await asyncio.gather(c1_task, c2_task, c3_task, c4_task, c5_task)

        total = c1.get("nota", 0) + c2.get("nota", 0) + c3.get("nota", 0) + c4.get("nota", 0) + c5.get("nota", 0)

        return {
            "pontuacao_estimada": {
                "c1": c1.get("nota", 0),
                "c2": c2.get("nota", 0),
                "c3": c3.get("nota", 0),
                "c4": c4.get("nota", 0),
                "c5": c5.get("nota", 0),
                "total": total
            },
            "detalhes_competencias": {
                "c1": c1,
                "c2": c2,
                "c3": c3,
                "c4": c4,
                "c5": c5
            },
            "anulado": False
        }
    except Exception as e:
        print(f"Erro na análise completa por competências: {e}")
        raise e


