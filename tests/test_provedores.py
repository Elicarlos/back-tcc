"""Testa a escolha do provedor de IA sem rede e sem chave real: os SDKs são substituídos por dublês.

Rodar: python -m unittest discover -s tests -t .
"""
import asyncio
import sys
import types
import unittest
from unittest.mock import patch

from core.config import settings
from services import ai_service

RECEBIDO = {}


def sdk_falso(nome, resposta):
    """Módulo com o mínimo da interface usada: cliente assíncrono, create() e classes de erro."""

    class APIStatusError(Exception):
        status_code = 401

    class APIConnectionError(Exception):
        pass

    class Cliente:
        def __init__(self, **kwargs):
            RECEBIDO["cliente"] = kwargs
            self.messages = self.responses = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def create(self, **kwargs):
            RECEBIDO["pedido"] = kwargs
            if resposta == "erro":
                raise APIStatusError()
            return resposta

    modulo = types.ModuleType(nome)
    modulo.AsyncAnthropic = modulo.AsyncOpenAI = Cliente
    modulo.APIStatusError, modulo.APIConnectionError = APIStatusError, APIConnectionError
    return patch.dict(sys.modules, {nome: modulo})


def da_claude(texto, stop="end_turn"):
    blocos = [types.SimpleNamespace(type="thinking"), types.SimpleNamespace(type="text", text=texto)]
    return types.SimpleNamespace(content=blocos, stop_reason=stop)


def da_openai(texto, status="completed"):
    return types.SimpleNamespace(output_text=texto, status=status)


def config(provedor):
    return patch.multiple(
        settings, AI_PROVIDER=provedor, ENABLE_LLM=True, AI_EFFORT="medium",
        ANTHROPIC_API_KEY="chave-a", ANTHROPIC_MODEL="claude-haiku-5-5",
        OPENAI_API_KEY="chave-o", OPENAI_MODEL="gpt-6-luna",
    )


def chamar(**kwargs):
    return asyncio.run(ai_service.executar_chamada_ia("Responda em JSON.", **kwargs))


class Provedores(unittest.TestCase):
    def setUp(self):
        RECEBIDO.clear()

    def test_claude_usa_chave_e_modelo_proprios_sem_temperature(self):
        with config("anthropic"), sdk_falso("anthropic", da_claude('```json\n{"nota": 160}\n```')):
            self.assertEqual(chamar(temperature=0.2, response_mime_type="application/json"), '{"nota": 160}')
        self.assertEqual(RECEBIDO["cliente"]["api_key"], "chave-a")
        self.assertEqual(RECEBIDO["pedido"]["model"], "claude-haiku-5-5")
        self.assertNotIn("temperature", RECEBIDO["pedido"])

    def test_openai_nao_guarda_a_resposta(self):
        with config("openai"), sdk_falso("openai", da_openai('Segue: [{"a": 1}] fim')):
            self.assertEqual(chamar(response_mime_type="application/json"), '[{"a": 1}]')
        self.assertEqual(RECEBIDO["cliente"]["api_key"], "chave-o")
        self.assertIs(RECEBIDO["pedido"]["store"], False)
        self.assertNotIn("temperature", RECEBIDO["pedido"])

    def test_recusa_corte_e_erro_da_api_devolvem_nada(self):
        casos = (
            ("anthropic", da_claude("parcial", "refusal")),
            ("anthropic", da_claude("parcial", "max_tokens")),
            ("anthropic", "erro"),
            ("openai", da_openai("parcial", "incomplete")),
            ("openai", "erro"),
        )
        for provedor, resposta in casos:
            with config(provedor), sdk_falso(provedor, resposta):
                self.assertIsNone(chamar(), (provedor, resposta))

    def test_foto_vai_junto_e_formato_nao_aceito_nem_sai(self):
        with config("anthropic"), sdk_falso("anthropic", da_claude("texto")):
            chamar(image_bytes=b"abc", mime_type="image/jpeg")
            self.assertEqual(RECEBIDO["pedido"]["messages"][0]["content"][0]["type"], "image")
            RECEBIDO.clear()
            self.assertIsNone(chamar(image_bytes=b"abc", mime_type="image/heic"))
            self.assertNotIn("pedido", RECEBIDO)

    def test_disponibilidade_segue_o_provedor_escolhido(self):
        with config("anthropic"), patch.object(settings, "ANTHROPIC_API_KEY", ""):
            self.assertFalse(settings.IA_DISPONIVEL)
        with config("outro"):
            self.assertFalse(settings.IA_DISPONIVEL)
        with config("openai"):
            self.assertTrue(settings.IA_DISPONIVEL)


if __name__ == "__main__":
    unittest.main()
