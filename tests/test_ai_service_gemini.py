"""Rodízio de modelo e de chave do Gemini, sem rede: o SDK é substituído por um dublê."""
import unittest
from unittest.mock import MagicMock, patch

from core.config import settings
from services import ai_service, chave_pool


def roda(coro):
    import asyncio
    return asyncio.run(coro)


class RodizioGemini(unittest.TestCase):
    def setUp(self):
        chave_pool._CHAVES_MORTAS.clear()
        chave_pool._cursor.clear()
        ai_service._MODELOS_MORTOS.clear()
        ai_service._modelo_gemini_cache = None
        ai_service._modelos_candidatos_cache = ["models/gemini-x"]

    def test_troca_de_chave_antes_de_trocar_de_modelo_em_cota_estourada(self):
        import google.api_core.exceptions as gexc

        chamadas = []

        def fake_generate_content(*a, **k):
            chamadas.append(1)
            if len(chamadas) == 1:
                raise gexc.ResourceExhausted("429 cota estourada")
            resp = MagicMock()
            resp.text = '{"ok": true}'
            resp.usage_metadata = None
            return resp

        modelo_fake = MagicMock()
        modelo_fake.model_name = "models/gemini-x"
        modelo_fake.generate_content = fake_generate_content

        chaves_configuradas = []

        with patch.multiple(settings, AI_PROVIDER="gemini", GEMINI_API_KEY="chave1", GEMINI_API_KEYS_EXTRA="chave2"), \
             patch("services.ai_service.genai.GenerativeModel", return_value=modelo_fake), \
             patch("services.ai_service.genai.configure", side_effect=lambda api_key: chaves_configuradas.append(api_key)), \
             patch("services.ai_service.genai.types.GenerationConfig", return_value=MagicMock()):
            resultado = roda(ai_service.executar_chamada_gemini_com_retry("prompt", response_mime_type="application/json"))

        self.assertEqual(resultado, '{"ok": true}')
        self.assertEqual(chaves_configuradas, ["chave1", "chave2"])
        self.assertEqual(len(chamadas), 2)  # 1 falha + 1 sucesso: não precisou trocar de modelo
        self.assertEqual(ai_service._MODELOS_MORTOS, set())

    def test_modelo_morto_fica_bloqueado_entre_chamadas_diferentes(self):
        modelo_morto = MagicMock()
        modelo_morto.model_name = "models/gemini-x"

        def generate_content_404(*a, **k):
            raise Exception("404 This model models/gemini-x is no longer available to new users.")

        modelo_morto.generate_content = generate_content_404

        with patch.multiple(settings, AI_PROVIDER="gemini", GEMINI_API_KEY="chave1", GEMINI_API_KEYS_EXTRA=""), \
             patch("services.ai_service.genai.GenerativeModel", return_value=modelo_morto), \
             patch("services.ai_service.genai.configure"), \
             patch("services.ai_service.genai.types.GenerationConfig", return_value=MagicMock()):
            resultado = roda(ai_service.executar_chamada_gemini_com_retry("prompt"))

        self.assertIsNone(resultado)
        self.assertIn("models/gemini-x", ai_service._MODELOS_MORTOS)

        # Numa chamada nova (novo set de exclusão local), o modelo morto não deve nem ser tentado.
        chamado_de_novo = []
        with patch.multiple(settings, AI_PROVIDER="gemini", GEMINI_API_KEY="chave1", GEMINI_API_KEYS_EXTRA=""), \
             patch("services.ai_service.genai.GenerativeModel") as fabrica_de_modelo, \
             patch("services.ai_service.genai.configure"):
            ai_service._modelo_gemini_cache = None
            resultado2 = roda(ai_service.executar_chamada_gemini_com_retry("prompt"))
            self.assertIsNone(resultado2)
            fabrica_de_modelo.assert_not_called()  # único candidato está morto: nem tenta instanciar


if __name__ == "__main__":
    unittest.main()
