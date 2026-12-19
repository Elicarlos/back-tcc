"""Testa a leitura de fotos sem chamar a IA. Rodar: python -m unittest discover -s tests -t ."""
import json
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routers import transcribe
from core.config import settings
from core.sessao import exigir_correcao_disponivel, usar_ia

app = FastAPI()
app.include_router(transcribe.router)
app.dependency_overrides[exigir_correcao_disponivel] = lambda: None  # a sessão é testada em test_sessao.py
app.dependency_overrides[usar_ia] = lambda: None
cliente = TestClient(app)


def enviar(dados=b"imagem", tipo="image/jpeg"):
    return cliente.post("/v2/transcribe", files={"image": ("foto.jpg", dados, tipo)})


def enviar_marcacao(trechos, dados=b"imagem", tipo="image/jpeg"):
    return cliente.post(
        "/v2/mark-image",
        files={"image": ("foto.jpg", dados, tipo)},
        data={"trechos": json.dumps(trechos)},
    )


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


class LerMarcacoes(unittest.TestCase):
    def test_casa_por_texto_mesmo_fora_de_ordem(self):
        resposta = json.dumps({"marcacoes": [
            {"trecho": "segundo trecho", "encontrado": True, "box_2d": [10, 20, 30, 40]},
            {"trecho": "primeiro trecho", "encontrado": True, "box_2d": [1, 2, 3, 4]},
        ]})
        resultado = transcribe.ler_marcacoes(resposta, ["primeiro trecho", "segundo trecho"])
        self.assertEqual(resultado, [
            {"trecho": "primeiro trecho", "encontrado": True, "box_2d": [1.0, 2.0, 3.0, 4.0]},
            {"trecho": "segundo trecho", "encontrado": True, "box_2d": [10.0, 20.0, 30.0, 40.0]},
        ])

    def test_trecho_nao_encontrado_ou_sem_box_valida_vira_nulo(self):
        resposta = json.dumps({"marcacoes": [
            {"trecho": "achou mas sem box", "encontrado": True, "box_2d": [1, 2, 3]},
            {"trecho": "diz que não achou", "encontrado": False, "box_2d": [1, 2, 3, 4]},
        ]})
        resultado = transcribe.ler_marcacoes(resposta, ["achou mas sem box", "diz que não achou", "nem veio na resposta"])
        self.assertEqual(resultado, [
            {"trecho": "achou mas sem box", "encontrado": False, "box_2d": None},
            {"trecho": "diz que não achou", "encontrado": False, "box_2d": None},
            {"trecho": "nem veio na resposta", "encontrado": False, "box_2d": None},
        ])

    def test_resposta_quebrada_nao_quebra_a_lista(self):
        for ruim in (None, "não é json", "{}", '{"marcacoes": "não é lista"}'):
            resultado = transcribe.ler_marcacoes(ruim, ["um trecho"])
            self.assertEqual(resultado, [{"trecho": "um trecho", "encontrado": False, "box_2d": None}], ruim)


class MarkImage(unittest.TestCase):
    def test_sem_chave_fica_indisponivel(self):
        with patch.multiple(settings, AI_PROVIDER="gemini", GEMINI_API_KEY=""):
            resposta = enviar_marcacao(["um trecho"])
        self.assertEqual(resposta.status_code, 503)

    def test_lista_de_trechos_invalida(self):
        with com_chave():
            self.assertEqual(enviar_marcacao("não é lista").status_code, 400)
            self.assertEqual(enviar_marcacao([1, 2]).status_code, 400)

    def test_lista_vazia_nao_chama_a_ia(self):
        with com_chave(), patch.object(transcribe, "executar_chamada_ia", side_effect=AssertionError("não devia chamar")):
            resposta = enviar_marcacao(["   ", ""])
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json(), {"marcacoes": []})

    def test_devolve_marcacoes_da_ia(self):
        valor = json.dumps({"marcacoes": [{"trecho": "trecho real", "encontrado": True, "box_2d": [1, 2, 3, 4]}]})
        with com_chave(), ia_que_responde(valor):
            resposta = enviar_marcacao(["trecho real"])
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            {"marcacoes": [{"trecho": "trecho real", "encontrado": True, "box_2d": [1.0, 2.0, 3.0, 4.0]}]},
        )

    def test_mais_trechos_que_o_teto_sao_cortados(self):
        pedidos = [f"trecho {i}" for i in range(transcribe.MAX_TRECHOS_LOCALIZAR + 5)]
        vistos = []

        async def espia(prompt, **kwargs):
            vistos.append(prompt)
            return json.dumps({"marcacoes": []})

        with com_chave(), patch.object(transcribe, "executar_chamada_ia", espia):
            resposta = enviar_marcacao(pedidos)
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.json()["marcacoes"]), transcribe.MAX_TRECHOS_LOCALIZAR)


if __name__ == "__main__":
    unittest.main()
