"""Nota só existe quando a IA avalia de verdade. Rodar: python -m unittest discover -s tests -t ."""
import asyncio
import json
import unittest
from unittest.mock import patch

from core.config import settings
from services import avaliacao
from services.ai_service import analisar_redacao_completa_por_competencias

TEMA = "Tema de teste sobre cuidado"
TEXTO = "palavra " * 60
VALIDO = {"anulado": False, "motivo": "nenhum", "justificativa": "ok", "nota": 160, "detalhes": {}}


def rodar(responder):
    pedidos = []

    async def falsa(prompt, **kwargs):
        pedidos.append(prompt)
        return responder(prompt)

    with patch.multiple(settings, AI_PROVIDER="gemini", GEMINI_API_KEY="x", ENABLE_LLM=True), patch.object(
        avaliacao, "executar_chamada_ia", falsa
    ):
        return asyncio.run(analisar_redacao_completa_por_competencias(TEXTO, TEMA, [])), pedidos


class Competencias(unittest.TestCase):
    def test_soma_as_cinco_e_a_c5_recebe_o_tema(self):
        resultado, pedidos = rodar(lambda p: json.dumps(VALIDO))
        self.assertEqual(resultado["pontuacao_estimada"]["total"], 800)
        c5 = next(p for p in pedidos if "Analise a Competência V " in p)
        self.assertIn(TEMA, c5)

    def test_tema_livre_nao_e_tratado_como_proposta(self):
        pedidos = []

        async def falsa(prompt, **kwargs):
            pedidos.append(prompt)
            return json.dumps(VALIDO)

        with patch.multiple(settings, AI_PROVIDER="gemini", GEMINI_API_KEY="x", ENABLE_LLM=True), patch.object(
            avaliacao, "executar_chamada_ia", falsa
        ):
            asyncio.run(analisar_redacao_completa_por_competencias(TEXTO, "Tema Livre", []))
        anulacao = next(p for p in pedidos if "anulação total" in p)
        self.assertIn("NÃO anule por fuga ao tema", anulacao)
        self.assertNotIn("Tema da Proposta", anulacao)

    def test_falha_em_uma_competencia_nao_vira_120(self):
        for ruim in (None, "não sei", '{"nota": 150, "justificativa": "x"}', '{"nota": "160", "justificativa": "x"}', '{"nota": 160}'):
            with self.assertRaises(avaliacao.AnaliseIndisponivel, msg=ruim):
                rodar(lambda p, r=ruim: r if "Competência III" in p else json.dumps(VALIDO))

    def test_sem_verificacao_de_anulacao_nao_ha_nota(self):
        with self.assertRaises(avaliacao.AnaliseIndisponivel):
            rodar(lambda p: None if "anulação total" in p else json.dumps(VALIDO))

    def test_trechos_marcados_mal_formados_sao_descartados(self):
        resposta = {
            "nota": 160,
            "justificativa": "ok",
            "detalhes": {
                "trechos_marcados": [
                    {"trecho": "um trecho real", "comentario": "comentário real"},
                    {"trecho": "", "comentario": "sem trecho não serve"},
                    {"trecho": "trecho sem comentário"},
                    "nem é um dict",
                    None,
                ]
            },
        }
        valido = avaliacao.competencia_valida(resposta)
        self.assertEqual(
            valido["detalhes"]["trechos_marcados"],
            [{"trecho": "um trecho real", "comentario": "comentário real"}],
        )

    def test_trechos_marcados_tem_teto(self):
        muitos = [{"trecho": f"trecho {i}", "comentario": f"c{i}"} for i in range(20)]
        resposta = {"nota": 160, "justificativa": "ok", "detalhes": {"trechos_marcados": muitos}}
        valido = avaliacao.competencia_valida(resposta)
        self.assertEqual(len(valido["detalhes"]["trechos_marcados"]), avaliacao.MAX_TRECHOS_MARCADOS)

    def test_competencia_v_corrige_nota_pela_contagem_estruturada(self):
        # Caso real (R13 do tcc-validacao): a IA relatou nota 160, mas marcou os 5
        # elementos como presentes na lista estruturada — a nota deve seguir a lista.
        resposta = {
            "nota": 160,
            "justificativa": "Foram contemplados 4 elementos válidos.",
            "detalhes": {
                "elementos_presentes": {
                    "acao": {"presente": True, "trecho": "A criação de cotas"},
                    "agente": {"presente": True, "trecho": "o Brasil"},
                    "modo_meio": {"presente": True, "trecho": "por meio da criação de cotas"},
                    "efeito": {"presente": True, "trecho": "para que..."},
                    "detalhamento": {"presente": True, "trecho": "tendo mais representatividade"},
                }
            },
        }
        valido = avaliacao.competencia_v_valida(resposta)
        self.assertEqual(valido["nota"], 200)

    def test_competencia_v_conta_so_elementos_presentes(self):
        resposta = {
            "nota": 40,
            "justificativa": "ok",
            "detalhes": {
                "elementos_presentes": {
                    "acao": {"presente": True},
                    "agente": {"presente": True},
                    "modo_meio": {"presente": False},
                    "efeito": {"presente": True},
                    "detalhamento": {"presente": False},
                }
            },
        }
        valido = avaliacao.competencia_v_valida(resposta)
        self.assertEqual(valido["nota"], 120)

    def test_competencia_v_sem_elementos_presentes_mantem_nota_da_ia(self):
        resposta = {"nota": 80, "justificativa": "ok", "detalhes": {}}
        valido = avaliacao.competencia_v_valida(resposta)
        self.assertEqual(valido["nota"], 80)

    def test_competencia_v_respostas_invalidas_continuam_rejeitadas(self):
        self.assertIsNone(avaliacao.competencia_v_valida({"nota": 150, "justificativa": "x"}))

    def test_tenta_de_novo_antes_de_desistir(self):
        vistas = []

        def instavel(prompt):
            vistas.append(prompt)
            return "quebrado" if vistas.count(prompt) == 1 else "```json\n" + json.dumps(VALIDO) + "\n```"

        resultado, _ = rodar(instavel)
        self.assertEqual(resultado["pontuacao_estimada"]["total"], 800)


if __name__ == "__main__":
    unittest.main()
