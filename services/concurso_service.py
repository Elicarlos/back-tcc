"""Avaliação de redação dissertativa de concurso (FGV/Cebraspe/FCC), com régua própria:
tema sem proposta de intervenção obrigatória, nota de 0 a 100 por critério ponderado.
Mesmo motor de chamadas de IA do ENEM (services/avaliacao.py), prompt e validação diferentes.
"""
from typing import Dict, List, Optional
from core.config import settings
from services.avaliacao import AnaliseIndisponivel, pedir_avaliacao

# Pesos batem com a régua: atendimento ao tema e argumentação pesam mais que forma.
CRITERIOS_CONCURSO = [
    {
        "chave": "tema",
        "label": "Atendimento ao tema",
        "peso": 30,
        "instrucoes": (
            "Verifique se a tese é clara e se o texto responde exatamente ao que foi pedido, "
            "sem fuga nem tangência (abordar só uma parte do tema)."
        ),
    },
    {
        "chave": "argumentacao",
        "label": "Argumentação e repertório",
        "peso": 30,
        "instrucoes": (
            "Avalie a consistência dos argumentos e se exemplos/dados/repertório citados são "
            "pertinentes e bem usados, não senso comum vazio nem genéricos demais."
        ),
    },
    {
        "chave": "estrutura",
        "label": "Estrutura e coesão",
        "peso": 20,
        "instrucoes": (
            "Avalie se introdução, desenvolvimento e conclusão são proporcionais, se há "
            "progressão clara das ideias e variedade de conectivos entre parágrafos."
        ),
    },
    {
        "chave": "norma_culta",
        "label": "Norma culta",
        "peso": 20,
        "instrucoes": (
            "Avalie ortografia, acentuação, concordância, regência, pontuação e crase. "
            "Desvios graves pesam mais que deslizes leves e isolados."
        ),
    },
]

NOMES_DE_ANULACAO_CONCURSO = {
    "fuga_tema": "fuga total ao tema",
    "texto_insuficiente": "texto insuficiente",
}


def _criterio_valido(resposta: Dict) -> Optional[Dict]:
    percentual = resposta.get("percentual")
    justificativa = resposta.get("justificativa")
    if type(percentual) is not int or not (0 <= percentual <= 100):
        return None
    if not isinstance(justificativa, str) or not justificativa.strip():
        return None
    trechos = resposta.get("trechos_marcados")
    validos = []
    if isinstance(trechos, list):
        for item in trechos[:5]:
            if not isinstance(item, dict):
                continue
            trecho = item.get("trecho")
            comentario = item.get("comentario")
            if isinstance(trecho, str) and trecho.strip() and isinstance(comentario, str) and comentario.strip():
                validos.append({"trecho": trecho, "comentario": comentario})
    return {
        "percentual": percentual,
        "justificativa": justificativa,
        "trechos_marcados": validos,
        "tangencial": resposta.get("tangencial") is True,
    }


async def verificar_anulacao_concurso(texto: str, tema: Optional[str]) -> Dict:
    """Regras de nota zero do concurso: só fuga total ao tema ou texto insuficiente — ao
    contrário do ENEM não há exigência de tipo textual nem de proposta de intervenção."""
    palavras = [p for p in texto.split() if p.strip()]
    if len(palavras) <= 15:
        return {
            "anulado": True,
            "motivo": "texto_insuficiente",
            "justificativa": f"O texto é insuficiente por ter extensão muito reduzida ({len(palavras)} palavras).",
        }

    if not tema or tema.strip().lower() == "tema livre":
        return {"anulado": False, "motivo": "nenhum", "justificativa": ""}

    if not settings.IA_DISPONIVEL:
        raise AnaliseIndisponivel("Verificação de anulação (concurso)")

    prompt = f"""Você é um avaliador de bancas de concurso público (estilo FGV/Cebraspe/FCC).
Analise se o texto abaixo foge totalmente do tema proposto.

Tema da Proposta: "{tema}"

Texto:
"{texto}"

Responda APENAS com um objeto JSON no formato:
{{
    "anulado": true | false,
    "motivo": "fuga_tema" | "nenhum",
    "justificativa": "explicação curta"
}}
"""

    def _validar(resp: Dict) -> Optional[Dict]:
        if not isinstance(resp.get("anulado"), bool):
            return None
        return {
            "anulado": resp["anulado"],
            "motivo": resp.get("motivo", "nenhum"),
            "justificativa": resp.get("justificativa", ""),
        }

    return await pedir_avaliacao("Anulação (concurso)", prompt, _validar, temperature=0.1)


async def _analisar_criterio(criterio: Dict, texto: str, tema: Optional[str], resumo_erros: str) -> Dict:
    contexto_tema = f'Tema da Proposta: "{tema}"' if tema else "Tema não especificado (texto livre)."
    contexto_erros = f"\nErros gramaticais preliminares detectados:\n{resumo_erros}" if resumo_erros else ""
    # Só o critério "tema" precisa distinguir tangência (abordagem parcial) de fuga/argumentação fraca:
    # é o que decide o teto de 50% da nota total, igual à regra das bancas.
    campo_tangencia = (
        '\n    "tangencial": true | false — true se o texto aborda só uma parte do tema (tangenciamento),'
        if criterio["chave"] == "tema" else ""
    )

    prompt = f"""Você é um avaliador de bancas de concurso público (estilo FGV/Cebraspe/FCC), corrigindo uma
redação dissertativa (sem proposta de intervenção obrigatória, diferente do ENEM).

{contexto_tema}

Texto da Redação:
"{texto}"
{contexto_erros}

Critério a avaliar: {criterio['label']}.
{criterio['instrucoes']}

Dê um percentual de aproveitamento de 0 a 100 para este critério, seguindo a faixa:
- 90 a 100: excelente
- 75 a 89: bom, pequenos deslizes
- 60 a 74: regular, problemas que custam pontos
- 40 a 59: fraco, compromete a nota
- 0 a 39: insuficiente

Cite até 3 trechos (CÓPIA EXATA do texto acima) que mais pesaram contra a nota, cada um com um comentário curto.
Se o percentual for 100, pode ser uma lista vazia.

Responda APENAS com um objeto JSON no formato:
{{
    "percentual": 75,
    "justificativa": "Justificativa clara de uma frase sobre este critério.",{campo_tangencia}
    "trechos_marcados": [
        {{"trecho": "cópia exata de um trecho do texto", "comentario": "o que pesou contra aqui"}}
    ]
}}
"""

    return await pedir_avaliacao(f"Concurso: {criterio['label']}", prompt, _criterio_valido)


async def analisar_redacao_concurso_dissertativa(texto: str, tema: Optional[str], erros_languagetool: List[Dict]) -> Dict:
    """Orquestra a régua de concurso: checa anulação e, se válida, avalia os 4 critérios
    concorrentemente. Nota final pondera os percentuais pelos pesos; tangência trava em 50%."""
    if tema and tema.strip().lower() == "tema livre":
        tema = None

    import asyncio

    validacao = await verificar_anulacao_concurso(texto, tema)
    if validacao.get("anulado"):
        motivo = validacao.get("motivo")
        explicacao = f"Redação anulada por {NOMES_DE_ANULACAO_CONCURSO.get(motivo, 'infração à regra do concurso')}: {validacao.get('justificativa')}"
        return {
            "formato": "concurso_dissertativa",
            "anulado": True,
            "motivo_anulacao": motivo,
            "explicacao_anulacao": explicacao,
            "criterios": [{**{k: v for k, v in c.items() if k != "instrucoes"}, "percentual": 0, "nota": 0, "justificativa": explicacao, "trechos_marcados": []} for c in CRITERIOS_CONCURSO],
            "nota_total": 0,
        }

    resumo_erros = "\n".join(
        f"- {err.get('message')} (Contexto: '{texto[err.get('offset'):err.get('offset') + err.get('length')]}')"
        for err in erros_languagetool[:15]
    )

    resultados = await asyncio.gather(
        *[_analisar_criterio(c, texto, tema, resumo_erros) for c in CRITERIOS_CONCURSO],
        return_exceptions=True,
    )

    criterios_resp = []
    nota_total = 0.0
    tangencia = False
    for criterio, resultado in zip(CRITERIOS_CONCURSO, resultados):
        if isinstance(resultado, Exception):
            raise resultado if isinstance(resultado, AnaliseIndisponivel) else AnaliseIndisponivel(criterio["label"])
        percentual = resultado["percentual"]
        nota = round(criterio["peso"] * percentual / 100, 1)
        nota_total += nota
        if criterio["chave"] == "tema" and resultado.get("tangencial"):
            tangencia = True
        criterios_resp.append({
            "chave": criterio["chave"],
            "label": criterio["label"],
            "peso": criterio["peso"],
            "percentual": percentual,
            "nota": nota,
            "justificativa": resultado["justificativa"],
            "trechos_marcados": resultado["trechos_marcados"],
        })

    if tangencia:
        nota_total = min(nota_total, 50)

    return {
        "formato": "concurso_dissertativa",
        "anulado": False,
        "motivo_anulacao": None,
        "tangencia": tangencia,
        "criterios": criterios_resp,
        "nota_total": round(nota_total, 1),
    }
