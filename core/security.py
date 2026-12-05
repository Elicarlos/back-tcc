from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Marca de conta que só entra com Google: não existe senha que confira.
SEM_SENHA = "!google"


def obter_hash_senha(password: str) -> str:
    return pwd_context.hash(password)

def verificar_senha(plain_password: str, hashed_password: str) -> bool:
    if hashed_password == SEM_SENHA:
        return False
    return pwd_context.verify(plain_password, hashed_password)
