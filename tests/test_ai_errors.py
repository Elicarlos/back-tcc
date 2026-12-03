"""Testa a validação das respostas da IA, sem chamar a IA. Rodar: python -m unittest discover tests"""
import asyncio
import json
import unittest
from unittest.mock import patch

from core.config import settings
from services import ai_errors


def fatia_utf16(texto, erro):
    bruto = texto.encode("utf-16-le")
    return bruto[erro["offset"] * 2 : (erro["offset"] + erro["length"]) * 2].decode("utf-16-le")


def item(trecho, correcao, categoria="concordancia", antes="", mensagem="Revise."):
    return {"trecho": trecho, "antes": antes, "correcao": correcao, "categoria": categoria, "mensagem": mensagem}


def montar(texto, itens, existentes=()):
    return ai_errors.montar_erros(texto, json.dumps(itens, ensure_ascii=False), list(existentes))


class ValidacaoDaIA(unittest.TestCase):
    def test_aceita_erro_real_e_posiciona(self):
        texto = "Os aluno foi na escola ontem."
        erros = montar(texto, [item("Os aluno foi", "Os alunos foram")])
        self.assertEqual([fatia_utf16(texto, e) for e in erros], ["Os aluno foi"])
        self.assertEqual(erros[0]["ruleId"], "IA_CONCORDANCIA")
        self.assertTrue(erros[0]["message"].startswith("Concordância:"))

    def test_descarta_trecho_inventado_e_pedaco_de_palavra(self):
        texto = "As casas são bonitas."
        self.assertEqual(montar(texto, [item("os alunos", "o aluno"), item("asa", "asas")]), [])

    def test_descarta_sem_mudanca_categoria_desconhecida_e_reescrita(self):
        texto = "A escola é boa."
        itens = [
            item("boa", "boa"),
            item("boa", "ótima", categoria="estilo"),
            item("boa", "uma instituição de ensino realmente excelente", categoria="ortografia"),
        ]
        self.assertEqual(montar(texto, itens), [])

    def test_nao_duplica_o_que_ja_foi_encontrado(self):
        texto = "Estudou muinto."
        existente = {"offset": texto.index("muinto"), "length": 6}
        self.assertEqual(montar(texto, [item("muinto", "muito", "ortografia")], [existente]), [])

    def test_usa_o_contexto_para_achar_a_ocorrencia_certa(self):
        texto = "Quero mais pão. Saí cedo, mais ninguém viu."
        erros = montar(texto, [item("mais", "mas", "palavra_trocada", antes="cedo,")])
        self.assertEqual(len(erros), 1)
        self.assertEqual(erros[0]["offset"], texto.rindex("mais"))

    def test_trecho_ambiguo_sem_contexto_valido_e_descartado(self):
        texto = "Quero mais pão. Saí cedo, mais ninguém viu."
        self.assertEqual(montar(texto, [item("mais", "mas", "palavra_trocada", antes="nunca")]), [])

    def test_posicao_com_emoji(self):
        texto = "Oi 😀 nos vamos."
        erros = montar(texto, [item("nos", "nós", "acentuacao")])
        self.assertEqual(fatia_utf16(texto, erros[0]), "nos")

    def test_resposta_quebrada_ou_cercada(self):
        texto = "A escola publica."
        self.assertEqual(ai_errors.montar_erros(texto, "não sei", []), [])
        cercada = "```json\n" + json.dumps([item("publica", "pública", "acentuacao")]) + "\n```"
        self.assertEqual(len(ai_errors.montar_erros(texto, cercada, [])), 1)

    def test_falha_da_ia_nao_derruba(self):
        async def explode(*args, **kwargs):
            raise RuntimeError("fora do ar")

        with patch.object(settings, "GEMINI_API_KEY", "x"), patch.object(settings, "ENABLE_LLM", True), patch.object(
            ai_errors, "executar_chamada_gemini_com_retry", explode
        ):
            self.assertEqual(asyncio.run(ai_errors.detectar_erros_com_ia("Texto.", [])), [])


if __name__ == "__main__":
    unittest.main()
