"""Pool de chaves de um provedor: roda entre várias se uma estourar a cota ou for inválida.

Mesma ideia do bloqueio de modelos do Gemini em ai_service.py (_MODELOS_MORTOS): chave inválida
(401/403, "api key not valid") fica banida pro processo inteiro; chave com cota estourada (429)
só é pulada nesta chamada, porque a cota costuma voltar (geralmente no dia seguinte).
"""
from typing import Dict, Optional, Tuple

_CHAVES_MORTAS: set = set()
_cursor: Dict[str, int] = {}


class ErroDeChave(Exception):
    """A chave usada na chamada falhou por causa dela mesma (cota ou autenticação), não do pedido."""

    def __init__(self, permanente: bool):
        self.permanente = permanente


def disponiveis(chaves: Tuple[str, ...], excluir: Optional[set] = None) -> list:
    excluir = (excluir or set()) | _CHAVES_MORTAS
    return [c for c in chaves if c not in excluir]


def proxima(provider: str, chaves: Tuple[str, ...], excluir: Optional[set] = None) -> Optional[str]:
    """Round-robin entre as chaves disponíveis: não insiste sempre na primeira da lista."""
    candidatas = disponiveis(chaves, excluir)
    if not candidatas:
        return None
    indice = _cursor.get(provider, 0) % len(candidatas)
    _cursor[provider] = indice + 1
    return candidatas[indice]


def marcar_morta(chave: str) -> None:
    _CHAVES_MORTAS.add(chave)


def mascarar(chave: str) -> str:
    """Nunca logar a chave inteira: só o bastante pra diferenciar uma da outra."""
    if not chave:
        return "?"
    return f"...{chave[-4:]}" if len(chave) > 4 else "...*"
