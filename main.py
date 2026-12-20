from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import inspect, text
import uvicorn
import database
import models
from core.config import settings
from core.limiter import limiter
from services.temas import sincronizar_temas
from services.text_service import text_service

from api.routers import (
    auth, schools, classrooms, activities,
    essays, themes, analysis, transcribe
)

app = FastAPI(
    title="Api para o TCC",
    description="API desenvolvida para o Trabalho de Conclusão de Curso (TCC) do curso de Licenciatura em Computação IFPI- Zona Sul.",
    version="1.0.0",
    contact={
        "name": "Elicarlos Ferreira",
        "url": "https://cajuinacode.com.br",
        "email": "elicarlosantos_@hotmail.com"
    }
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Limite de pedidos por IP nas rotas de login (força bruta/flood), à parte da cota diária de IA por conta.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

def _adicionar_colunas_que_faltam():
    """create_all cria tabela que não existe, mas nunca altera uma que já existe: quem ganhou coluna
    nova no models.py (ex.: essays.photo_url) não a recebe num banco onde a tabela já existia."""
    inspetor = inspect(database.engine)
    tabelas_faltando = {
        "essays": {"photo_url": "VARCHAR", "activity_context": "TEXT"},
        "classrooms": {"invite_code": "VARCHAR"},
    }
    with database.engine.begin() as conexao:
        for tabela, faltando in tabelas_faltando.items():
            if not inspetor.has_table(tabela):
                continue
            colunas = {c["name"] for c in inspetor.get_columns(tabela)}
            for nome, tipo in faltando.items():
                if nome not in colunas:
                    conexao.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo}"))
                    print(f"✓ Coluna {tabela}.{nome} criada.")


@app.on_event("startup")
async def startup_event():
    try:
        models.Base.metadata.create_all(bind=database.engine)
        _adicionar_colunas_que_faltam()
        print("✓ Tabelas do banco de dados criadas com sucesso.")

        db_session = database.SessionLocal()
        try:
            sincronizar_temas(db_session)
            print("✓ Temas oficiais do ENEM em dia.")
        except Exception as populate_err:
            print(f"⚠ Erro ao atualizar os temas oficiais: {populate_err}")
            db_session.rollback()
        finally:
            db_session.close()
            
    except Exception as db_err:
        print(f"⚠ Erro ao inicializar banco de dados: {db_err}")
    
    # Initialize the HTTP client
    text_service.get_client()
    print(f"Conectando ao servidor LanguageTool ({settings.LANGUAGETOOL_URL})...")

    try:
        response = await text_service.http_client.get(f"{settings.LANGUAGETOOL_URL}/v2/languages", timeout=5.0)
        if response.status_code == 200:
            print("✓ Conectado ao LanguageTool com sucesso.")
        else:
            print(f"⚠ LanguageTool respondeu com status {response.status_code}")
    except Exception as e:
        print(f"⚠ AVISO: Falha no teste de conexão com o LanguageTool: {e}")

@app.on_event("shutdown")
async def shutdown():
    print("Servidor FastAPI desligando...")
    try:
        await text_service.close_client()
    except Exception as e:
        print(f"Aviso durante shutdown: {e}")

@app.get("/")
async def read_root():
    """ Rota raiz para verificar se a API está funcionando. """
    return {
        "status": "API de verificação de texto online. Use o endpoint POST /v2/check",
        "languagetool_url": settings.LANGUAGETOOL_URL,
        "health": "ok"
    }

@app.get("/health")
async def health_check():
    """ Endpoint de health check para monitoramento. """
    health_status = {
        "status": "healthy",
        "services": {}
    }
    
    try:
        if text_service.http_client is None:
            health_status["services"]["languagetool"] = {"status": "unavailable", "reason": "HTTP client not initialized"}
        else:
            response = await text_service.http_client.get(
                f"{settings.LANGUAGETOOL_URL}/v2/languages",
                timeout=5.0
            )
            if response.status_code == 200:
                health_status["services"]["languagetool"] = {"status": "connected", "url": settings.LANGUAGETOOL_URL}
            else:
                health_status["services"]["languagetool"] = {"status": "degraded", "status_code": response.status_code}
    except Exception as e:
        health_status["services"]["languagetool"] = {"status": "unavailable", "error": str(e)}
        health_status["status"] = "degraded"
    
    # Só informa a configuração: um health check não deve gastar chamadas pagas.
    if not settings.ENABLE_LLM:
        health_status["services"]["ia"] = {"status": "disabled", "reason": "ENABLE_LLM=false"}
    elif not settings.IA_DISPONIVEL:
        health_status["services"]["ia"] = {"status": "unavailable", "provider": settings.AI_PROVIDER}
        health_status["status"] = "degraded"
    else:
        health_status["services"]["ia"] = {
            "status": "configured",
            "provider": settings.AI_PROVIDER,
            "model": settings.AI_MODEL,
        }
    
    return health_status

# Registrando os routers
app.include_router(auth.router)
app.include_router(themes.router)
app.include_router(analysis.router)
app.include_router(transcribe.router)
app.include_router(essays.router)

# Rotas de escolas/turmas/atividades (sem autenticação própria): só com ENABLE_ACCOUNT_API=true.
# "Atividade" hoje só existe como link (sem tabela própria); abertas, qualquer um criaria escola/turma.
if settings.ENABLE_ACCOUNT_API:
    app.include_router(schools.router)
    app.include_router(classrooms.router)
    app.include_router(activities.router)

if __name__ == "__main__":
    print("Iniciando o servidor FastAPI... em http://0.0.0.0:8000")
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)