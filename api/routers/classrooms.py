import secrets
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
import database
import models
import schemas
from core.config import settings
from core.sessao import exigir_admin, exigir_professor, exigir_usuario

router = APIRouter(prefix="/classrooms", tags=["classrooms"])


def _gerar_invite_code(db: Session) -> str:
    for _ in range(5):
        codigo = secrets.token_hex(4).upper()
        if not db.query(models.Classroom).filter_by(invite_code=codigo).first():
            return codigo
    raise HTTPException(status_code=500, detail="Não foi possível gerar um código de convite. Tente de novo.")


@router.post("", response_model=schemas.ClassroomResponse)
def create_classroom(
    classroom_in: schemas.ClassroomCreate,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_professor),
):
    if classroom_in.school_id != usuario.school_id:
        raise HTTPException(status_code=403, detail="Você só pode criar turmas na sua própria escola.")

    nova_turma = models.Classroom(
        name=classroom_in.name,
        school_id=classroom_in.school_id,
        invite_code=_gerar_invite_code(db),
        created_by=usuario.id,
    )
    db.add(nova_turma)
    db.commit()
    db.refresh(nova_turma)
    return nova_turma

@router.get("", response_model=List[schemas.ClassroomResponse])
def list_classrooms(db: Session = Depends(database.get_db), usuario: models.User = Depends(exigir_admin)):
    return db.query(models.Classroom).all()

@router.get("/school/{school_id}", response_model=List[schemas.ClassroomResponse])
def list_classrooms_by_school(
    school_id: int,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    eh_admin = usuario.email.lower() in settings.ADMIN_EMAILS
    if not eh_admin and usuario.school_id != school_id:
        raise HTTPException(status_code=403, detail="Você só pode ver as turmas da sua própria escola.")
    query = db.query(models.Classroom).filter(models.Classroom.school_id == school_id)
    if not eh_admin:
        # Turma sem dono registrado (dado antigo) ainda aparece pro professor da escola, pra não sumir do nada.
        query = query.filter((models.Classroom.created_by == usuario.id) | (models.Classroom.created_by.is_(None)))
    return query.all()

@router.post("/join", response_model=schemas.ClassroomResponse)
def join_classroom(
    join_in: schemas.ClassroomJoin,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    """Aluno entra numa turma de verdade com o código que o professor compartilhou."""
    turma = db.query(models.Classroom).filter_by(invite_code=join_in.invite_code.strip().upper()).first()
    if not turma:
        raise HTTPException(status_code=404, detail="Código de turma inválido.")

    usuario.classroom_id = turma.id
    usuario.school_id = turma.school_id
    db.commit()
    db.refresh(turma)
    return turma
