"""Rodízio de chaves de um provedor: round-robin, banimento permanente e mascaramento no log."""
import unittest

from services import chave_pool


class PoolDeChaves(unittest.TestCase):
    def setUp(self):
        chave_pool._CHAVES_MORTAS.clear()
        chave_pool._cursor.clear()

    def test_proxima_roda_entre_as_chaves_em_vez_de_insistir_na_primeira(self):
        chaves = ("a", "b", "c")
        vistas = [chave_pool.proxima("p", chaves) for _ in range(3)]
        self.assertEqual(vistas, ["a", "b", "c"])
        self.assertEqual(chave_pool.proxima("p", chaves), "a")  # dá a volta

    def test_excluir_tira_a_chave_so_desta_chamada(self):
        chaves = ("a", "b")
        self.assertEqual(chave_pool.proxima("p", chaves, excluir={"a"}), "b")
        # sem excluir, "a" continua valendo normalmente
        self.assertIn(chave_pool.proxima("p", chaves), chaves)

    def test_sem_chave_disponivel_devolve_none(self):
        self.assertIsNone(chave_pool.proxima("p", ("a",), excluir={"a"}))
        self.assertIsNone(chave_pool.proxima("p", ()))

    def test_chave_morta_nunca_mais_e_devolvida_mesmo_sem_excluir(self):
        chave_pool.marcar_morta("a")
        chaves = ("a", "b")
        for _ in range(3):
            self.assertEqual(chave_pool.proxima("p", chaves), "b")

    def test_cada_provider_tem_seu_proprio_cursor(self):
        chaves = ("a", "b")
        self.assertEqual(chave_pool.proxima("gemini", chaves), "a")
        self.assertEqual(chave_pool.proxima("openai", chaves), "a")  # não herda o cursor do gemini

    def test_erro_de_chave_guarda_se_e_permanente(self):
        self.assertTrue(chave_pool.ErroDeChave(permanente=True).permanente)
        self.assertFalse(chave_pool.ErroDeChave(permanente=False).permanente)

    def test_mascarar_nunca_devolve_a_chave_inteira(self):
        self.assertEqual(chave_pool.mascarar("sk-ant-1234567890abcdef"), "...cdef")
        self.assertNotIn("1234567890abcdef", chave_pool.mascarar("sk-ant-1234567890abcdef"))
        self.assertEqual(chave_pool.mascarar(""), "?")
        self.assertEqual(chave_pool.mascarar("ab"), "...*")


if __name__ == "__main__":
    unittest.main()
