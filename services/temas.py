"""Temas oficiais da redação do ENEM (aplicação regular, prova impressa).

Para uma nova edição, acrescente uma linha no topo de TEMAS_OFICIAIS (e em TEMAS_FALLBACK no front).
"""
from sqlalchemy.orm import Session

import models

TEMAS_OFICIAIS = (
    ("ENEM 2026", "A valorização do Sistema Único de Saúde (SUS) como direito universal"),
    ("ENEM 2025", "Perspectivas acerca do envelhecimento na sociedade brasileira"),
    ("ENEM 2024", "Desafios para a valorização da herança africana no Brasil"),
    ("ENEM 2023", "Desafios para o enfrentamento da invisibilidade do trabalho de cuidado realizado pela mulher no Brasil"),
    ("ENEM 2022", "Desafios para a valorização de comunidades e povos tradicionais no Brasil"),
    ("ENEM 2021", "Invisibilidade e registro civil: garantia de acesso à cidadania no Brasil"),
    ("ENEM 2020", "O estigma associado às doenças mentais na sociedade brasileira"),
    ("ENEM 2019", "Democratização do acesso ao cinema no Brasil"),
    ("ENEM 2018", "Manipulação do comportamento do usuário pelo controle de dados na internet"),
    ("ENEM 2017", "Desafios para a formação educacional de surdos no Brasil"),
    ("ENEM 2016", "Caminhos para combater a intolerância religiosa no Brasil"),
)

# Títulos que foram gravados encurtados: título antigo -> título completo.
TITULOS_CORRIGIDOS = {
    "Desafios para o enfrentamento da invisibilidade do trabalho de cuidado realizado pela mulher":
        "Desafios para o enfrentamento da invisibilidade do trabalho de cuidado realizado pela mulher no Brasil",
    "Valorização de comunidades e povos tradicionais":
        "Desafios para a valorização de comunidades e povos tradicionais no Brasil",
}


def eh_tema_oficial(source: str | None) -> bool:
    """Tema da biblioteca oficial do ENEM: categoria protegida, ninguém exclui (nem admin)."""
    return bool(source) and source.strip().upper().startswith("ENEM ")


def sincronizar_temas(db: Session) -> None:
    """Corrige títulos antigos e cadastra o que falta, sem mexer nos temas criados ou removidos por alguém."""
    por_titulo = {tema.title: tema for tema in db.query(models.Theme).all()}
    for antigo, novo in TITULOS_CORRIGIDOS.items():
        if antigo in por_titulo and novo not in por_titulo:
            tema = por_titulo.pop(antigo)
            tema.title = novo
            por_titulo[novo] = tema
    for origem, titulo in TEMAS_OFICIAIS:
        if titulo not in por_titulo:
            db.add(models.Theme(title=titulo, source=origem))
    db.commit()
