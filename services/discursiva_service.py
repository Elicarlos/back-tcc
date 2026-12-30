"""Avaliação de questão discursiva de concurso: resposta técnica contra um gabarito (do usuário
ou, na falta dele, um de referência montado pela própria IA — nunca o gabarito oficial da banca).
Nota pondera cobertura do conteúdo (85%) e forma/norma culta (15%), como as bancas costumam fazer.
"""
from typing import Dict, List, Optional
from core.config import settings
from services.avaliacao import AnaliseIndisponivel, pedir_avaliacao

PESO_CONTEUDO = 0.85
PESO_FORMA = 0.15
PONTOS_POR_STATUS = {"presente_correto": 1.0, "presente_incompleto": 0.5, "ausente_errado": 0.0}


def _nota_forma(erros_languagetool: List[Dict]) -> float:
    """Heurística determinística (não pede isso à IA): 10 pontos a menos por erro de norma
    culta encontrado pelo LanguageTool, com piso em 0 — mesma fonte de erros que já alimenta
    a aba "Erros" do resultado, então os dois números nunca se contradizem."""
    return max(0.0, 100.0 - 10.0 * len(erros_languagetool))


def _checklist_valido(resposta: Dict) -> Optional[Dict]:
    pontos_brutos = resposta.get("pontos")
    estudar = resposta.get("estudar")
    if not isinstance(pontos_brutos, list) or not pontos_brutos:
        return None
    if not isinstance(estudar, str) or not estudar.strip():
        return None

    pontos = []
    for item in pontos_brutos:
        if not isinstance(item, dict):
            continue
        ponto = item.get("ponto")
        status = item.get("status")
        if not isinstance(ponto, str) or not ponto.strip() or status not in PONTOS_POR_STATUS:
            continue
        trecho = item.get("trecho")
        explicacao = item.get("explicacao")
        pontos.append({
            "ponto": ponto,
            "status": status,
            "trecho": trecho if isinstance(trecho, str) and trecho.strip() else None,
            "explicacao": explicacao if isinstance(explicacao, str) else "",
        })
    if not pontos:
        return None

    return {"pontos": pontos, "estudar": estudar, "gabarito_gerado_pela_ia": bool(resposta.get("gabarito_gerado_pela_ia"))}


async def analisar_questao_discursiva(
    texto: str, pergunta: Optional[str], gabarito_usuario: Optional[str], erros_languagetool: List[Dict]
) -> Dict:
    palavras = [p for p in texto.split() if p.strip()]
    if len(palavras) <= 10:
        return {
            "formato": "concurso_discursiva",
            "anulado": True,
            "explicacao_anulacao": f"Resposta insuficiente: texto muito curto ({len(palavras)} palavras) para cobrir qualquer ponto do gabarito.",
            "pontos": [],
            "gabarito_gerado_pela_ia": False,
            "cobertura_percentual": 0,
            "nota_forma": 0,
            "nota_total": 0,
            "estudar": "",
        }

    if not settings.IA_DISPONIVEL:
        raise AnaliseIndisponivel("Questão discursiva")

    contexto_pergunta = f'Pergunta da prova: "{pergunta}"' if pergunta else "Pergunta não especificada."
    tem_gabarito = bool(gabarito_usuario and gabarito_usuario.strip())
    contexto_gabarito = (
        f'Gabarito/pontos esperados informados pelo usuário (use EXATAMENTE estes pontos, não invente outros):\n"{gabarito_usuario}"'
        if tem_gabarito
        else "O usuário não informou gabarito: monte você mesmo a lista dos pontos tecnicamente esperados numa resposta completa a essa pergunta, com seu conhecimento da área. Deixe claro que é uma referência, não o gabarito oficial da banca."
    )
    resumo_erros = "\n".join(
        f"- {err.get('message')} (Contexto: '{texto[err.get('offset'):err.get('offset') + err.get('length')]}')"
        for err in erros_languagetool[:15]
    )
    contexto_erros = f"\nErros gramaticais preliminares detectados:\n{resumo_erros}" if resumo_erros else ""

    prompt = f"""Você é um avaliador de bancas de concurso público, corrigindo uma questão discursiva de conteúdo
(resposta técnica a uma pergunta da área, não uma redação).

{contexto_pergunta}

{contexto_gabarito}

Resposta do candidato:
"{texto}"
{contexto_erros}

Para cada ponto do gabarito, avalie a resposta e classifique:
- "presente_correto": o ponto aparece na resposta e está correto.
- "presente_incompleto": o ponto aparece mas de forma parcial, vaga ou com pequeno erro.
- "ausente_errado": o ponto não aparece ou está conceitualmente errado.

Para cada ponto, cite o trecho EXATO da resposta (cópia caractere por caractere) que cobre aquele ponto
(null se ausente), e uma explicação curta de uma frase.

Ao final, escreva "estudar": um parágrafo curto (2 a 3 frases) dizendo o que o candidato deveria estudar
pra fechar as lacunas que você encontrou.

Responda APENAS com um objeto JSON no formato:
{{
    "pontos": [
        {{"ponto": "descrição do ponto esperado do gabarito", "status": "presente_correto", "trecho": "cópia exata ou null", "explicacao": "frase curta"}}
    ],
    "gabarito_gerado_pela_ia": {"true" if not tem_gabarito else "false"},
    "estudar": "parágrafo curto sobre o que estudar"
}}
"""

    resultado = await pedir_avaliacao("Questão discursiva", prompt, _checklist_valido)

    total_pontos = len(resultado["pontos"])
    soma = sum(PONTOS_POR_STATUS[p["status"]] for p in resultado["pontos"])
    cobertura_percentual = round(100 * soma / total_pontos, 1) if total_pontos else 0.0
    nota_forma = round(_nota_forma(erros_languagetool), 1)
    nota_total = round(PESO_CONTEUDO * cobertura_percentual + PESO_FORMA * nota_forma, 1)

    return {
        "formato": "concurso_discursiva",
        "anulado": False,
        "explicacao_anulacao": None,
        "pontos": resultado["pontos"],
        "gabarito_gerado_pela_ia": resultado["gabarito_gerado_pela_ia"],
        "cobertura_percentual": cobertura_percentual,
        "nota_forma": nota_forma,
        "nota_total": nota_total,
        "estudar": resultado["estudar"],
    }
