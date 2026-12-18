"""Acumula, por dia, quantos tokens de entrada/saída cada modelo de IA gastou.

Abre sua própria sessão: quem loga tokens roda dentro de uma chamada de IA que não tem
(e não deve depender de) a sessão de banco da rota que a originou. Uma falha aqui nunca
deve derrubar a correção em andamento, por isso tudo fica dentro de um try/except.
"""
from datetime import date

from sqlalchemy.exc import IntegrityError

import database
import models


def registrar(provider: str, model: str, tokens_entrada: int, tokens_saida: int) -> None:
    db = None
    try:
        db = database.SessionLocal()
        hoje = date.today()
        linha = db.query(models.UsoTokensIA).filter_by(provider=provider, model=model, dia=hoje)
        somar = {
            models.UsoTokensIA.tokens_entrada: models.UsoTokensIA.tokens_entrada + tokens_entrada,
            models.UsoTokensIA.tokens_saida: models.UsoTokensIA.tokens_saida + tokens_saida,
            models.UsoTokensIA.chamadas: models.UsoTokensIA.chamadas + 1,
        }
        # O incremento é feito no banco, para duas chamadas simultâneas não se perderem uma à outra.
        contou = linha.update(somar, synchronize_session=False)
        if not contou:
            try:
                db.add(models.UsoTokensIA(
                    provider=provider, model=model, dia=hoje,
                    tokens_entrada=tokens_entrada, tokens_saida=tokens_saida, chamadas=1,
                ))
                db.commit()
                return
            except IntegrityError:
                db.rollback()
                linha.update(somar, synchronize_session=False)
        db.commit()
    except Exception as erro:
        print(f"[AVISO] Não consegui gravar uso de tokens: {erro}")
        if db is not None:
            db.rollback()
    finally:
        if db is not None:
            db.close()
