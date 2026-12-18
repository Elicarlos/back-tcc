"""Acumulado de tokens por provedor/modelo/dia. Usa banco em memória, nunca o tcc.db."""
import unittest
from datetime import date
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import models
from services.uso_tokens import registrar


class UsoDeTokens(unittest.TestCase):
    def setUp(self):
        motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        models.Base.metadata.create_all(motor)
        self.Banco = sessionmaker(bind=motor)
        self.addCleanup(motor.dispose)
        self._patch = patch("services.uso_tokens.database.SessionLocal", self.Banco)
        self._patch.start()
        self.addCleanup(self._patch.stop)

    def linha(self, provider="gemini", model="gemini-3.5-flash-lite"):
        with self.Banco() as db:
            return db.query(models.UsoTokensIA).filter_by(provider=provider, model=model).first()

    def test_primeira_chamada_cria_a_linha_do_dia(self):
        registrar("gemini", "gemini-3.5-flash-lite", 100, 20)
        linha = self.linha()
        self.assertEqual(linha.tokens_entrada, 100)
        self.assertEqual(linha.tokens_saida, 20)
        self.assertEqual(linha.chamadas, 1)
        self.assertEqual(linha.dia, date.today())

    def test_chamadas_seguintes_somam_no_mesmo_dia(self):
        registrar("gemini", "gemini-3.5-flash-lite", 100, 20)
        registrar("gemini", "gemini-3.5-flash-lite", 50, 10)
        linha = self.linha()
        self.assertEqual(linha.tokens_entrada, 150)
        self.assertEqual(linha.tokens_saida, 30)
        self.assertEqual(linha.chamadas, 2)

    def test_provedores_e_modelos_diferentes_ficam_em_linhas_separadas(self):
        registrar("gemini", "gemini-3.5-flash-lite", 100, 20)
        registrar("anthropic", "claude-haiku-5-5", 10, 5)
        registrar("gemini", "gemini-2.5-pro", 1, 1)
        with self.Banco() as db:
            self.assertEqual(db.query(models.UsoTokensIA).count(), 3)
        self.assertEqual(self.linha("gemini", "gemini-3.5-flash-lite").tokens_entrada, 100)
        self.assertEqual(self.linha("anthropic", "claude-haiku-5-5").tokens_entrada, 10)

    def test_falha_ao_gravar_nao_derruba_quem_chamou(self):
        with patch("services.uso_tokens.database.SessionLocal", side_effect=Exception("banco fora")):
            registrar("gemini", "gemini-3.5-flash-lite", 100, 20)  # não deve levantar


if __name__ == "__main__":
    unittest.main()
