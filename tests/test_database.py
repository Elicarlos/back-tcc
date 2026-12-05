"""Endereço do banco como os painéis de hospedagem o entregam."""
import unittest

from sqlalchemy.engine import make_url

from database import normalizar_url


class EnderecoDoBanco(unittest.TestCase):
    def test_postgres_curto_vira_um_endereco_que_o_sqlalchemy_entende(self):
        url = normalizar_url(" postgres://usuario:senha@servidor:5432/escreva\n")
        self.assertEqual(make_url(url).get_dialect().name, "postgresql")

    def test_outros_enderecos_ficam_como_estao(self):
        for url in ("postgresql://u:s@h/db", "sqlite:///./tcc.db"):
            self.assertEqual(normalizar_url(url), url)


if __name__ == "__main__":
    unittest.main()
