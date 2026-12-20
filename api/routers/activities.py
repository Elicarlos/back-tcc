from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
import database
import models
import schemas
from core.config import settings
from core.sessao import exigir_professor, exigir_usuario

router = APIRouter(prefix="/activities", tags=["activities"])

@router.post("", response_model=schemas.ActivityResponse)
def create_activity(
    activity_in: schemas.ActivityCreate,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_professor),
):
    turma = db.query(models.Classroom).filter_by(id=activity_in.classroom_id).first()
    if not turma:
        raise HTTPException(status_code=404, detail="Turma não encontrada.")
    eh_admin = usuario.email.lower() in settings.ADMIN_EMAILS
    eh_dono = turma.created_by is None or turma.created_by == usuario.id
    if not eh_admin and (turma.school_id != usuario.school_id or not eh_dono):
        raise HTTPException(status_code=403, detail="Essa turma não é sua.")

    nova_atividade = models.Activity(
        theme=activity_in.theme,
        description=activity_in.description,
        due_date=activity_in.due_date,
        classroom_id=activity_in.classroom_id,
        created_by=usuario.id,
    )
    db.add(nova_atividade)
    db.commit()
    db.refresh(nova_atividade)
    return nova_atividade

def _pode_ver_turma(db: Session, usuario: models.User, classroom_id: int) -> bool:
    if usuario.email.lower() in settings.ADMIN_EMAILS:
        return True
    if usuario.role == "teacher":
        turma = db.query(models.Classroom).filter_by(id=classroom_id, school_id=usuario.school_id).first()
        if not turma:
            return False
        return turma.created_by is None or turma.created_by == usuario.id
    return usuario.classroom_id == classroom_id

@router.get("/classroom/{classroom_id}", response_model=List[schemas.ActivityResponse])
def list_activities_by_classroom(
    classroom_id: int,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    if not _pode_ver_turma(db, usuario, classroom_id):
        raise HTTPException(status_code=403, detail="Você não faz parte dessa turma.")
    return db.query(models.Activity).filter(models.Activity.classroom_id == classroom_id).all()

@router.get("/{activity_id}", response_model=schemas.ActivityResponse)
def get_activity(
    activity_id: int,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    atividade = db.query(models.Activity).filter_by(id=activity_id).first()
    if not atividade:
        raise HTTPException(status_code=404, detail="Atividade não encontrada.")
    if not _pode_ver_turma(db, usuario, atividade.classroom_id):
        raise HTTPException(status_code=403, detail="Você não faz parte dessa turma.")
    return atividade
