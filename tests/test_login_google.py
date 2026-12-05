"""Primeiro acesso com Google. Banco em memória e Google simulado: nada sai da máquina."""
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database
import models
from api.routers import auth
from core.config import settings
from core.security import verificar_senha


class RespostaDoGoogle:
    status_code = 200

    def json(self):
        return {"aud": "cliente-teste", "iss": "accounts.google.com", "email": "novo@example.com",
                "email_verified": "true", "name": "Conta Nova"}


class GoogleSimulado:
    def __init__(self, **_):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def get(self, *_, **__):
        return RespostaDoGoogle()


class LoginGoogle(unittest.TestCase):
    def setUp(self):
        motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(motor)
        self.Banco = sessionmaker(bind=motor)
        self.addCleanup(motor.dispose)

        def banco():
            db = self.Banco()
            try:
                yield db
            finally:
                db.close()

        app = FastAPI()
        app.include_router(auth.router)
        app.dependency_overrides[database.get_db] = banco
        self.cliente = TestClient(app, raise_server_exceptions=False)

    def test_primeiro_acesso_nao_depende_da_biblioteca_de_senhas(self):
        # Em produção a biblioteca de senhas quebra com versões novas do bcrypt.
        quebrada = ValueError("password cannot be longer than 72 bytes")
        with patch.object(settings, "GOOGLE_CLIENT_ID", "cliente-teste"), \
                patch("httpx.AsyncClient", GoogleSimulado), \
                patch("core.security.pwd_context.hash", side_effect=quebrada):
            resposta = self.cliente.post("/auth/google", json={"credential": "x"})
        self.assertEqual(resposta.status_code, 200)
        self.assertTrue(resposta.json()["token"])
        with self.Banco() as db:
            self.assertFalse(verificar_senha("qualquer", db.query(models.User).one().password_hash))


if __name__ == "__main__":
    unittest.main()
