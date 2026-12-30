from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime

class TextRequest(BaseModel):
    text: str
    theme: Optional[str] = None
    # "enem" (padrão), "concurso_dissertativa" ou "concurso_discursiva": qual régua a IA usa.
    format: str = "enem"
    # Só pra "concurso_discursiva": gabarito/pontos esperados que o usuário colou (opcional — sem
    # ele, a IA monta uma lista de referência própria).
    gabarito: Optional[str] = None

# Autenticação e Usuário
class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str = "student" # "admin", "teacher", "student"
    school_id: Optional[int] = None
    classroom_id: Optional[int] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserGoogleLogin(BaseModel):
    credential: str

class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str
    quota_limit: int
    quota_used: int
    school_id: Optional[int] = None
    classroom_id: Optional[int] = None
    created_at: datetime
    picture: Optional[str] = None  # foto do Google (não é gravada no banco)
    token: Optional[str] = None  # sessão, só no login (não é gravada no banco)

    class Config:
        from_attributes = True

# Escola
class SchoolCreate(BaseModel):
    name: str

class SchoolResponse(BaseModel):
    id: int
    name: str
    created_at: datetime

    class Config:
        from_attributes = True

# Turma
class ClassroomCreate(BaseModel):
    name: str
    school_id: int

class ClassroomResponse(BaseModel):
    id: int
    name: str
    school_id: int
    invite_code: str
    created_at: datetime

    class Config:
        from_attributes = True

class ClassroomJoin(BaseModel):
    invite_code: str

# Atividade
class ActivityCreate(BaseModel):
    theme: str
    description: Optional[str] = None
    due_date: Optional[datetime] = None
    classroom_id: int
    # created_by não vem do cliente: é sempre o professor da sessão (ver api/routers/activities.py).

class ActivityResponse(BaseModel):
    id: int
    theme: str
    description: Optional[str] = None
    due_date: Optional[datetime] = None
    classroom_id: int
    classroom_name: Optional[str] = None
    school_name: Optional[str] = None
    created_by: int
    created_at: datetime

    class Config:
        from_attributes = True

# Redação
class EssayCreate(BaseModel):
    # student_id não vem do cliente: é sempre o dono da sessão (ver api/routers/essays.py).
    activity_id: Optional[int] = None
    # Escola/turma/turno do link da atividade, só pra exibição (ainda sem tabela própria).
    activity_context: Optional[str] = None
    theme: str
    format: str = "enem"
    gabarito: Optional[str] = None
    text: str
    score_c1: int = 0
    score_c2: int = 0
    score_c3: int = 0
    score_c4: int = 0
    score_c5: int = 0
    score_total: int = 0
    correction_json: Optional[str] = None
    teacher_notes: Optional[str] = None

class EssayResponse(BaseModel):
    id: int
    student_id: int
    student_name: Optional[str] = None
    activity_id: Optional[int] = None
    theme: str
    format: str = "enem"
    text: str
    score_c1: int
    score_c2: int
    score_c3: int
    score_c4: int
    score_c5: int
    score_total: int
    teacher_notes: Optional[str] = None
    teacher_marks: Optional[str] = None
    teacher_feedback_unread: bool = False
    photo_url: Optional[str] = None
    ai_pendente: bool = False
    created_at: datetime

    class Config:
        from_attributes = True

class EssayUpdate(BaseModel):
    text: Optional[str] = None
    score_c1: Optional[int] = None
    score_c2: Optional[int] = None
    score_c3: Optional[int] = None
    score_c4: Optional[int] = None
    score_c5: Optional[int] = None
    correction_json: Optional[str] = None

class EssayDetailResponse(BaseModel):
    id: int
    student_id: int
    student_name: Optional[str] = None
    activity_id: Optional[int] = None
    activity_context: Optional[str] = None
    theme: str
    format: str = "enem"
    text: str
    score_c1: int
    score_c2: int
    score_c3: int
    score_c4: int
    score_c5: int
    score_total: int
    correction_json: Optional[str] = None
    teacher_notes: Optional[str] = None
    teacher_marks: Optional[str] = None
    teacher_feedback_unread: bool = False
    photo_url: Optional[str] = None
    ai_pendente: bool = False
    created_at: datetime

    class Config:
        from_attributes = True


class EssayNotesUpdate(BaseModel):
    teacher_notes: Optional[str] = None
    # JSON de [{id, trecho, comentario}], serializado pelo cliente.
    teacher_marks: Optional[str] = None


# Temas
class ThemeCreate(BaseModel):
    title: str
    source: Optional[str] = None

class ThemeResponse(BaseModel):
    id: int
    title: str
    source: Optional[str] = None
    active: bool
    created_at: datetime

    class Config:
        from_attributes = True