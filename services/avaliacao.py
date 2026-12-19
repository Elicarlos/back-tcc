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
