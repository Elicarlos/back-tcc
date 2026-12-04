"""Temas oficiais em banco novo e em banco já preenchido. Rodar: python -m unittest discover -s tests -t ."""
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import models
from services.temas import TEMAS_OFICIAIS, TITULOS_CORRIGIDOS, sincronizar_temas


class Temas(unittest.TestCase):
    def banco(self):
        motor = create_engine("sqlite://")
        models.Base.metadata.create_all(bind=motor)
        db = sessionmaker(bind=motor)()
        self.addCleanup(motor.dispose)
        self.addCleanup(db.close)
        return db

    def test_banco_novo_recebe_todos_e_nao_duplica(self):
        db = self.banco()
        sincronizar_temas(db)
        sincronizar_temas(db)
        self.assertEqual(db.query(models.Theme).count(), len(TEMAS_OFICIAIS))

    def test_corrige_titulo_antigo_sem_trocar_o_id(self):
        db = self.banco()
        antigo, novo = next(iter(TITULOS_CORRIGIDOS.items()))
        db.add_all([models.Theme(title=antigo, source="ENEM 2023"), models.Theme(title="Meu tema", source="Livre")])
        db.commit()
        antes = db.query(models.Theme).filter_by(title=antigo).one().id
        sincronizar_temas(db)
        self.assertEqual(db.query(models.Theme).filter_by(title=novo).one().id, antes)
        self.assertEqual(db.query(models.Theme).filter_by(title=antigo).count(), 0)
        self.assertEqual(db.query(models.Theme).count(), len(TEMAS_OFICIAIS) + 1)

    def test_tema_removido_continua_removido(self):
        db = self.banco()
        sincronizar_temas(db)
        tema = db.query(models.Theme).filter_by(source="ENEM 2019").one()
        tema.active = False
        db.commit()
        sincronizar_temas(db)
        self.assertFalse(db.query(models.Theme).filter_by(source="ENEM 2019").one().active)


if __name__ == "__main__":
    unittest.main()
