from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from typing import List
import database
import models
import schemas
from core.sessao import exigir_usuario

router = APIRouter(prefix="/schools", tags=["schools"])

@router.post("", response_model=schemas.SchoolResponse)
def create_school(
    school_in: schemas.SchoolCreate,
    db: Session = Depends(database.get_db),
    usuario: models.User = Depends(exigir_usuario),
):
    """Quem cria a escola vira o primeiro professor dela (é assim que uma escola 'contrata' o serviço)."""
    nova_escola = models.School(name=school_in.name)
    db.add(nova_escola)
    db.flush()

    usuario.role = "teacher"
    usuario.school_id = nova_escola.id
    db.commit()
    db.refresh(nova_escola)
    return nova_escola

@router.get("", response_model=List[schemas.SchoolResponse])
def list_schools(db: Session = Depends(database.get_db), usuario: models.User = Depends(exigir_usuario)):
    return db.query(models.School).all()
