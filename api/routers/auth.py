from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
import database
import models
import schemas
from core.security import SEM_SENHA, obter_hash_senha, verificar_senha
import httpx
from core.config import settings
from core.limiter import limiter
from core.sessao import criar_token

router = APIRouter(prefix="/auth", tags=["auth"])

def exigir_api_de_contas():
    """Cadastro e login por senha não confirmam o e-mail: abertos, robôs criariam contas à vontade."""
    if not settings.ENABLE_ACCOUNT_API:
        raise HTTPException(status_code=404, detail="Entre com sua conta Google.")


@router.post("/register", response_model=schemas.UserResponse, dependencies=[Depends(exigir_api_de_contas)])
@limiter.limit("10/minute")
def register_user(request: Request, user_in: schemas.UserCreate, db: Session = Depends(database.get_db)):
    db_user = db.query(models.User).filter(models.User.email == user_in.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="E-mail já cadastrado.")
    
    novo_usuario = models.User(
        name=user_in.name,
        email=user_in.email,
        password_hash=obter_hash_senha(user_in.password),
        role="student",  # papel nunca vem do cliente
        school_id=user_in.school_id,
        classroom_id=user_in.classroom_id
    )
    db.add(novo_usuario)
    db.commit()
    db.refresh(novo_usuario)
    result = schemas.UserResponse.model_validate(novo_usuario)
    result.token = criar_token(novo_usuario.id)
    return result

@router.post("/login", response_model=schemas.UserResponse, dependencies=[Depends(exigir_api_de_contas)])
@limiter.limit("10/minute")
def login_user(request: Request, login_in: schemas.UserLogin, db: Session = Depends(database.get_db)):
    user = db.query(models.User).filter(models.User.email == login_in.email).first()
    if not user or not verificar_senha(login_in.password, user.password_hash):
        raise HTTPException(status_code=400, detail="E-mail ou senha incorretos.")
    result = schemas.UserResponse.model_validate(user)
    result.token = criar_token(user.id)
    return result

GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


@router.post("/google", response_model=schemas.UserResponse)
@limiter.limit("20/minute")
async def google_login(request: Request, google_in: schemas.UserGoogleLogin, db: Session = Depends(database.get_db)):
    """Valida o ID token do Google Identity Services e cria/recupera o aluno.

    Falha fechada: sem GOOGLE_CLIENT_ID configurado o login fica indisponível
    (senão qualquer token do Google, de qualquer app, seria aceito).
    """
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=503, detail="Login com Google indisponível no momento.")

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                "https://oauth2.googleapis.com/tokeninfo",
                params={"id_token": google_in.credential},
            )
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Não foi possível falar com o Google. Tente novamente.")

    if response.status_code != 200:
        raise HTTPException(status_code=401, detail="Sessão do Google inválida ou expirada. Tente entrar de novo.")

    payload = response.json()
    if payload.get("aud") != settings.GOOGLE_CLIENT_ID or payload.get("iss") not in GOOGLE_ISSUERS:
        raise HTTPException(status_code=401, detail="Token do Google não é válido para este aplicativo.")

    email = (payload.get("email") or "").strip().lower()
    if not email or str(payload.get("email_verified")).lower() != "true":
        raise HTTPException(status_code=401, detail="Sua conta Google precisa ter o e-mail verificado.")

    name = (payload.get("name") or email.split("@")[0]).strip()

    user = db.query(models.User).filter(models.User.email == email).first()
    if not user:
        user = models.User(
            name=name,
            email=email,
            password_hash=SEM_SENHA,
            role="student",
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    result = schemas.UserResponse.model_validate(user)
    result.picture = payload.get("picture")
    result.token = criar_token(user.id)
    return result
