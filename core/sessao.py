"""Sessão de quem entrou com e-mail verificado e limite diário de uso da IA.

Sem sessão não há correção: cada chamada à IA custa dinheiro e a rota aberta seria usada por robôs.
"""
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import database
import models
from core.config import settings

ALGORITMO = "HS256"

if not settings.SESSION_SECRET:
    print("[AVISO] SESSION_SECRET não definido: as sessões caem a cada reinício do servidor.")
_CHAVE = settings.SESSION_SECRET or secrets.token_urlsafe(48)

_portador = HTTPBearer(auto_error=False)


def criar_token(user_id: int) -> str:
    validade = datetime.now(timezone.utc) + timedelta(days=settings.SESSAO_DIAS)
    return jwt.encode({"sub": str(user_id), "exp": validade}, _CHAVE, algorithm=ALGORITMO)


def exigir_usuario(
    credencial: HTTPAuthorizationCredentials = Depends(_portador),
    db: Session = Depends(database.get_db),
) -> models.User:
    recusa = HTTPException(status_code=401, detail="Entre com seu e-mail para corrigir a redação.")
    if credencial is None:
        raise recusa
    try:
        user_id = int(jwt.decode(credencial.credentials, _CHAVE, algorithms=[ALGORITMO])["sub"])
    except (JWTError, KeyError, ValueError):
        raise recusa
    usuario = db.get(models.User, user_id)
    if usuario is None:
        raise recusa
    return usuario


def exigir_admin(usuario: models.User = Depends(exigir_usuario)) -> models.User:
    """Só os e-mails de ADMIN_EMAILS. Sem a lista configurada, ninguém passa."""
    if usuario.email.lower() not in settings.ADMIN_EMAILS:
        raise HTTPException(status_code=403, detail="Apenas administradores podem alterar os temas.")
    return usuario


def exigir_professor(usuario: models.User = Depends(exigir_usuario)) -> models.User:
    """Professor é quem criou uma escola: role vira "teacher" nesse momento (ver schools.create_school)."""
    if usuario.role != "teacher" and usuario.email.lower() not in settings.ADMIN_EMAILS:
        raise HTTPException(status_code=403, detail="Essa ação é só para professores.")
    return usuario


def usar_ia(
    usuario: models.User = Depends(exigir_usuario),
    db: Session = Depends(database.get_db),
) -> models.User:
    """Conta um pedido de IA no dia da pessoa. Administradores não têm limite."""
    if usuario.email.lower() in settings.ADMIN_EMAILS:
        return usuario

    hoje = date.today()
    do_dia = db.query(models.UsoDiario).filter_by(user_id=usuario.id, dia=hoje)
    abaixo = do_dia.filter(models.UsoDiario.pedidos < settings.LIMITE_DIARIO_IA)
    somar = {models.UsoDiario.pedidos: models.UsoDiario.pedidos + 1}

    # O incremento é feito no banco, para dois pedidos simultâneos não passarem do limite.
    contou = abaixo.update(somar, synchronize_session=False)
    if not contou and do_dia.first() is None and settings.LIMITE_DIARIO_IA > 0:
        try:
            db.add(models.UsoDiario(user_id=usuario.id, dia=hoje, pedidos=1))
            db.commit()
            return usuario
        except IntegrityError:
            db.rollback()
            contou = abaixo.update(somar, synchronize_session=False)
    if not contou:
        raise HTTPException(status_code=429, detail="Você atingiu o limite de correções de hoje. Volte amanhã.")
    db.commit()
    return usuario


SEM_COTA = "Você já usou sua correção grátis."


def _eh_admin(usuario: models.User) -> bool:
    return usuario.email.lower() in settings.ADMIN_EMAILS


def exigir_correcao_disponivel(
    usuario: models.User = Depends(usar_ia),
    db: Session = Depends(database.get_db),
) -> models.User:
    """Para os passos que antecedem a nota (português e foto): não gastam a cota, mas exigem saldo."""
    if _eh_admin(usuario):
        return usuario
    uso = db.get(models.CorrecaoUsada, usuario.id)
    if (uso.usadas if uso else 0) >= settings.CORRECOES_GRATIS:
        raise HTTPException(status_code=429, detail=SEM_COTA)
    return usuario


class Reserva:
    """Uma correção separada da cota. Quem não entrega a nota devolve."""

    def __init__(self, db: Session, user_id: int | None):
        self._db, self._user_id = db, user_id

    def devolver(self) -> None:
        if self._user_id is None:
            return
        self._db.rollback()
        self._db.query(models.CorrecaoUsada).filter_by(user_id=self._user_id).update(
            {models.CorrecaoUsada.usadas: models.CorrecaoUsada.usadas - 1}, synchronize_session=False
        )
        self._db.commit()
        self._user_id = None


def _reservar(db: Session, user_id: int) -> None:
    da_conta = db.query(models.CorrecaoUsada).filter_by(user_id=user_id)
    com_saldo = da_conta.filter(models.CorrecaoUsada.usadas < settings.CORRECOES_GRATIS)
    somar = {models.CorrecaoUsada.usadas: models.CorrecaoUsada.usadas + 1}

    contou = com_saldo.update(somar, synchronize_session=False)
    if not contou and da_conta.first() is None and settings.CORRECOES_GRATIS > 0:
        try:
            db.add(models.CorrecaoUsada(user_id=user_id, usadas=1))
            db.commit()
            return
        except IntegrityError:
            db.rollback()
            contou = com_saldo.update(somar, synchronize_session=False)
    if not contou:
        raise HTTPException(status_code=429, detail=SEM_COTA)
    db.commit()


def usar_correcao(
    usuario: models.User = Depends(usar_ia),
    db: Session = Depends(database.get_db),
):
    """Gasta uma correção da cota. Se o pedido falhar, ela volta para a conta."""
    if _eh_admin(usuario):
        yield Reserva(db, None)
        return
    user_id = usuario.id
    _reservar(db, user_id)
    reserva = Reserva(db, user_id)
    try:
        yield reserva
    except Exception:
        reserva.devolver()
        raise
