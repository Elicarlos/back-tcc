"""Testa a leitura de fotos sem chamar a IA. Rodar: python -m unittest discover -s tests -t ."""
import json
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routers import transcribe
from core.config import settings
from core.sessao import exigir_correcao_disponivel

app = FastAPI()
app.include_router(transcribe.router)
app.dependency_overrides[exigir_correcao_disponivel] = lambda: None  # a sessão é testada em test_sessao.py
cliente = TestClient(app)


def enviar(dados=b"imagem", tipo="image/jpeg"):
    return cliente.post("/v2/transcribe", files={"image": ("foto.jpg", dados, tipo)})


def ia_que_responde(valor):
    async def falsa(*args, **kwargs):
        return valor

    return patch.object(transcribe, "executar_chamada_ia", falsa)


com_chave = lambda: patch.multiple(settings, AI_PROVIDER="gemini", GEMINI_API_KEY="x", ENABLE_LLM=True)


class Transcricao(unittest.TestCase):
    def test_sem_chave_fica_indisponivel_e_sem_termos_tecnicos(self):
        with patch.multiple(settings, AI_PROVIDER="gemini", GEMINI_API_KEY=""):
            self.assertFalse(cliente.get("/v2/features").json()["photo"])
            resposta = enviar()
        self.assertEqual(resposta.status_code, 503)
        self.assertNotIn("GEMINI", resposta.text)

    def test_devolve_o_texto_com_os_erros_do_aluno(self):
        texto = "\tNos vai estudar muinto.\n\tFim [?] da redação."
        with com_chave(), ia_que_responde(json.dumps({"texto": texto})):
            resposta = enviar()
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"text": texto, "unreadable": 1})

    def test_recusa_arquivo_que_nao_e_foto_e_foto_grande(self):
        with com_chave(), ia_que_responde("{}"):
            self.assertEqual(enviar(tipo="application/pdf").status_code, 400)
            self.assertEqual(enviar(b"x" * (transcribe.TAMANHO_MAXIMO + 1)).status_code, 413)
            self.assertEqual(enviar(b"").status_code, 400)

    def test_foto_sem_texto_ou_resposta_quebrada(self):
        for valor in ('{"texto": ""}', "não consegui", '{"texto": 3}'):
            with com_chave(), ia_que_responde(valor):
                self.assertEqual(enviar().status_code, 422, valor)

    def test_ia_fora_do_ar(self):
        with com_chave(), ia_que_responde(None):
            self.assertEqual(enviar().status_code, 503)


if __name__ == "__main__":
    unittest.main()
