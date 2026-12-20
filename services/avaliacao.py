"""Pede uma avaliação à IA e só aceita resposta completa e dentro das regras.

Regra: sem avaliação válida não existe nota. Nunca preencher com valor padrão.
"""
from typing import Callable, Dict, Optional

from services.ai_service import _extrair_json_seguro, executar_chamada_ia

NOTAS_ENEM = (0, 40, 80, 120, 160, 200)
TENTATIVAS = 2
MAX_TRECHOS_MARCADOS = 5


class AnaliseIndisponivel(Exception):
    """A IA não devolveu uma avaliação em que se possa confiar."""


def _trechos_marcados_validos(detalhes: Dict) -> list:
    """Mantém só trechos bem formados: a IA às vezes inventa o formato errado, e um trecho
    sem texto não serve pra sublinhar nada no front."""
    bruto = detalhes.get("trechos_marcados")
    if not isinstance(bruto, list):
        return []
    validos = []
    for item in bruto:
        if not isinstance(item, dict):
            continue
        trecho = item.get("trecho")
        comentario = item.get("comentario")
        if isinstance(trecho, str) and trecho.strip() and isinstance(comentario, str) and comentario.strip():
            validos.append({"trecho": trecho, "comentario": comentario})
        if len(validos) >= MAX_TRECHOS_MARCADOS:
            break
    return validos


def competencia_valida(resposta: Dict) -> Optional[Dict]:
    nota = resposta.get("nota")
    justificativa = resposta.get("justificativa")
    if type(nota) is not int or nota not in NOTAS_ENEM:
        return None
    if not isinstance(justificativa, str) or not justificativa.strip():
        return None
    detalhes = resposta.get("detalhes")
    detalhes = detalhes if isinstance(detalhes, dict) else {}
    detalhes["trechos_marcados"] = _trechos_marcados_validos(detalhes)
    return {"nota": nota, "justificativa": justificativa, "detalhes": detalhes}


ELEMENTOS_COMPETENCIA_V = ("acao", "agente", "modo_meio", "efeito", "detalhamento")


def competencia_v_valida(resposta: Dict) -> Optional[Dict]:
    """Validação da Competência V: além das regras genéricas, recalcula a nota a partir da
    contagem em elementos_presentes. A IA às vezes erra a contagem na prosa da justificativa
    (ou se contradiz com o que ela mesma marcou como presente/ausente); a lista estruturada é
    o que o front usa pra destacar o texto, então é ela que deve mandar na nota, não a prosa."""
    valida = competencia_valida(resposta)
    if not valida:
        return None
    elementos = valida["detalhes"].get("elementos_presentes")
    if isinstance(elementos, dict):
        presentes = sum(
            1
            for chave in ELEMENTOS_COMPETENCIA_V
            if isinstance(elementos.get(chave), dict) and elementos[chave].get("presente") is True
        )
        nota_calculada = min(presentes * 40, 200)
        if nota_calculada in NOTAS_ENEM:
            valida["nota"] = nota_calculada
    return valida


async def pedir_avaliacao(rotulo: str, prompt: str, validar: Callable[[Dict], Optional[Dict]], temperature: float = 0.2) -> Dict:
    for _ in range(TENTATIVAS):
        try:
            texto = await executar_chamada_ia(prompt, temperature=temperature, response_mime_type="application/json")
        except Exception as erro:
            print(f"[AVISO] {rotulo}: falha na chamada ({type(erro).__name__}).")
            continue
        resposta = _extrair_json_seguro(texto or "")
        valida = validar(resposta) if resposta else None
        if valida:
            return valida
        print(f"[AVISO] {rotulo}: resposta ausente ou fora do formato.")
    raise AnaliseIndisponivel(rotulo)
