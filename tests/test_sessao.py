"""Login obrigatório e limite diário. Usa banco em memória, nunca o tcc.db."""
import unittest
from unittest.mock import patch

from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database
import models
from api.routers import analysis, auth, themes, transcribe
from core.config import settings
from core.sessao import Reserva, criar_token, usar_correcao, usar_ia


class Sessao(unittest.TestCase):
    def setUp(self):
        motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(motor)
        Banco = sessionmaker(bind=motor)
        self.addCleanup(motor.dispose)

        def banco():
            db = Banco()
            try:
                yield db
            finally:
                db.close()

        app = FastAPI()
        for rotas in (analysis, auth, themes, transcribe):
            app.include_router(rotas.router)

        @app.post("/uso", dependencies=[Depends(usar_ia)])
        def uso():
            return {}

        @app.post("/nota")
        def nota(falhar: bool = False, sem_nota: bool = False, reserva: Reserva = Depends(usar_correcao)):
            if falhar:
                raise HTTPException(status_code=503)
            if sem_nota:
                reserva.devolver()
            return {}

        app.dependency_overrides[database.get_db] = banco
        self.cliente = TestClient(app)

        with Banco() as db:
            aluno = models.User(name="Aluno", email="aluno@exemplo.test", password_hash="x")
            db.add(aluno)
            db.commit()
            self.cabecalho = {"Authorization": f"Bearer {criar_token(aluno.id)}"}

    def test_rotas_da_ia_recusam_quem_nao_entrou(self):
        for rota in ("/v2/check", "/v2/analyze"):
            self.assertEqual(self.cliente.post(rota, json={"text": "oi"}).status_code, 401, rota)
        arquivo = {"image": ("f.jpg", b"x", "image/jpeg")}
        for rota in ("/v2/transcribe", "/v2/analyze-image"):
            self.assertEqual(self.cliente.post(rota, files=arquivo).status_code, 401, rota)

    def test_token_falso_e_recusado(self):
        falso = {"Authorization": "Bearer abc.def.ghi"}
        self.assertEqual(self.cliente.post("/uso", headers=falso).status_code, 401)

    def test_limite_diario_e_administrador_sem_limite(self):
        with patch.object(settings, "LIMITE_DIARIO_IA", 2):
            codigos = [self.cliente.post("/uso", headers=self.cabecalho).status_code for _ in range(3)]
            self.assertEqual(codigos, [200, 200, 429])
            with patch.object(settings, "ADMIN_EMAILS", ("aluno@exemplo.test",)):
                self.assertEqual(self.cliente.post("/uso", headers=self.cabecalho).status_code, 200)

    def nota(self, caminho="/nota"):
        return self.cliente.post(caminho, headers=self.cabecalho).status_code

    def test_uma_correcao_gratis_por_conta(self):
        with patch.object(settings, "CORRECOES_GRATIS", 1), patch.object(settings, "ADMIN_EMAILS", ()):
            self.assertEqual([self.nota(), self.nota()], [200, 429])
            resposta = self.cliente.post("/v2/check", json={"text": "oi"}, headers=self.cabecalho)
            self.assertEqual(resposta.status_code, 429)
            with patch.object(settings, "ADMIN_EMAILS", ("aluno@exemplo.test",)):
                self.assertEqual([self.nota(), self.nota()], [200, 200])

    def test_correcao_sem_nota_nao_gasta_a_cota(self):
        with patch.object(settings, "CORRECOES_GRATIS", 1), patch.object(settings, "ADMIN_EMAILS", ()):
            self.assertEqual(self.nota("/nota?falhar=true"), 503)
            self.assertEqual(self.nota("/nota?sem_nota=true"), 200)
            self.assertEqual([self.nota(), self.nota()], [200, 429])

    def test_so_administrador_altera_temas(self):
        novo = {"title": "Tema de teste"}
        self.assertEqual(self.cliente.post("/themes", json=novo).status_code, 401)
        self.assertEqual(self.cliente.delete("/themes/1").status_code, 401)
        with patch.object(settings, "ADMIN_EMAILS", ()):
            self.assertEqual(self.cliente.post("/themes", json=novo, headers=self.cabecalho).status_code, 403)
        with patch.object(settings, "ADMIN_EMAILS", ("aluno@exemplo.test",)):
            criado = self.cliente.post("/themes", json=novo, headers=self.cabecalho)
            self.assertEqual(criado.status_code, 200)
            self.assertEqual(self.cliente.delete(f"/themes/{criado.json()['id']}", headers=self.cabecalho).status_code, 200)
        self.assertEqual(self.cliente.get("/themes").status_code, 200)

    def test_cadastro_por_senha_fica_fechado(self):
        with patch.object(settings, "ENABLE_ACCOUNT_API", False):
            dados = {"name": "Robo", "email": "robo@exemplo.test", "password": "12345678"}
            self.assertEqual(self.cliente.post("/auth/register", json=dados).status_code, 404)


if __name__ == "__main__":
    unittest.main()
