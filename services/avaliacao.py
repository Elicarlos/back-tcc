"""Pede uma avaliação à IA e só aceita resposta completa e dentro das regras.

Regra: sem avaliação válida não existe nota. Nunca preencher com valor padrão.
"""
from typing import Callable, Dict, Optional

from services.ai_service import _extrair_json_seguro, executar_chamada_ia

NOTAS_ENEM = (0, 40, 80, 120, 160, 200)
TENTATIVAS = 2


class AnaliseIndisponivel(Exception):
    """A IA não devolveu uma avaliação em que se possa confiar."""


def competencia_valida(resposta: Dict) -> Optional[Dict]:
    nota = resposta.get("nota")
    justificativa = resposta.get("justificativa")
    if type(nota) is not int or nota not in NOTAS_ENEM:
        return None
    if not isinstance(justificativa, str) or not justificativa.strip():
        return None
    detalhes = resposta.get("detalhes")
    return {"nota": nota, "justificativa": justificativa, "detalhes": detalhes if isinstance(detalhes, dict) else {}}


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
