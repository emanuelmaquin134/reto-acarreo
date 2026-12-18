"""Pruebas con viajes inventados: no necesitan los datos de la mina.

Uso: python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from alerta import correlacion, revisar  # noqa: E402
from comun import CONSTANTE, agregar_pesos, horas_sin_registro  # noqa: E402
from fr01 import misma_hora, ultima_parada  # noqa: E402
from registro import ORIGEN, comparar, lugares, nombrar, paradas, reconstruir  # noqa: E402


def viajes(filas):
    d = pd.DataFrame(filas, columns=["toneladas", "toneladas_reales"])
    d["ciclo_id"] = range(len(d))
    d["llega_carguio"] = d["fin"] = pd.Timestamp("2026-01-01")
    d["sin_registro_h"] = 0.0
    d["turno"], d["camion"], d["pala"], d["descarga"] = "A", "X1", "P1", "D1"
    return agregar_pesos(d)


class Alerta(unittest.TestCase):
    def test_despeja_el_peso(self):
        d = viajes([(CONSTANTE - 24.0, None)])
        self.assertEqual(d.loc[0, "peso_confiable"], 240.0)
        self.assertEqual(d.loc[0, "fuente_peso"], "despejado de toneladas")

    def test_sin_ningun_peso(self):
        d = viajes([(CONSTANTE, 0.0)])
        self.assertTrue(pd.isna(d.loc[0, "peso_confiable"]))
        self.assertEqual(set(revisar(d)["alerta"]), {"SIN_PESO", "TONELADAS_EN_MAXIMO"})

    def test_subcarga_y_viaje_normal(self):
        d = viajes([(216.0, 170.0), (211.0, 236.0)])
        a = revisar(d)
        self.assertEqual(a["ciclo_id"].tolist(), [0])
        self.assertEqual(a["alerta"].tolist(), ["SUBCARGA"])

    def test_detecta_columna_invertida_y_corregida(self):
        real = [200.0 + i for i in range(40)]
        self.assertLess(correlacion(viajes([(CONSTANTE - r / 10, r) for r in real])), 0)
        self.assertGreater(correlacion(viajes([(r, r) for r in real])), 0)


class FR01(unittest.TestCase):
    def test_ultima_parada(self):
        t0 = pd.Timestamp("2026-01-01")
        # llega, se detiene en la cola, avanza, se detiene 3 min bajo la pala y sale
        p = pd.DataFrame({"min": [0, 1, 2, 3, 4, 5, 6, 7], "velocidad": [10, 0, 0, 8, 0, 0, 0, 12],
                          "x": [0, 5, 5, 20, 30, 30, 30, 60], "y": [0] * 8})
        p["fecha_hora"] = t0 + pd.to_timedelta(p["min"], unit="min")
        self.assertEqual(ultima_parada(p, t0 + pd.Timedelta(minutes=7)), (3.0, 30.0, 0.0))

    def test_misma_hora(self):
        t0 = pd.Timestamp("2026-01-01")
        g = pd.DataFrame([(0, 170.0, True), (30, 220.0, False), (400, 165.0, True), (900, 215.0, False)],
                         columns=["min", "toneladas_reales", "alto"])
        g["sale_cargado"] = t0 + pd.to_timedelta(g["min"], unit="min")
        e = misma_hora(g)
        self.assertEqual(e.values.tolist(), [[170.0, 220.0]])  # los otros dos no comparten hora


class Registro(unittest.TestCase):
    def test_horas_sin_registro(self):
        hora = lambda h: pd.Timestamp("2026-01-01") + pd.Timedelta(hours=h)
        d = pd.DataFrame([("X1", hora(8), hora(9)), ("X1", hora(9), hora(10)), ("X1", hora(12.5), hora(13)), ("X2", hora(9.5), hora(10))],
                         columns=["camion", "llega_carguio", "fin"])
        h = horas_sin_registro(d)
        self.assertEqual(h[:2].tolist(), [0.0, 2.5])
        self.assertTrue(h[2:].isna().all())  # el último viaje de cada camión no tiene siguiente

    def test_reconstruye_un_viaje_sin_anotar(self):
        def recorrido(inicio):  # 2 min bajo la pala, viaja 1 km, 1 min descargando y regresa
            t = range(0, 600, 10)
            x = [0 if s < 120 else min(1000, (s - 120) * 5) if s < 380 else max(0, 1000 - (s - 380) * 5) for s in t]
            v = [0 if s < 120 or 320 <= s < 380 else 18 for s in t]
            return pd.DataFrame({"t": [inicio + s for s in t], "x": x, "y": 0, "v": v})

        inicios = [0, 1000, 2000]
        puntos = {"X2": pd.concat(map(recorrido, inicios), ignore_index=True), "X1": recorrido(5000)}
        hora = lambda s: ORIGEN + pd.Timedelta(seconds=s)
        d = pd.DataFrame([dict(ciclo_id=k, camion="X2", pala="P1", descarga="D1", llega_carguio=hora(i), sale_cargado=hora(i + 120),
                               llega_descarga=hora(i + 320), sale_vacio=hora(i + 380), fin=hora(i + 600), sin_registro_h=0.0)
                          for k, i in enumerate(inicios)])
        d = d.join(lugares(d, puntos["X2"]))
        s = nombrar(pd.concat([paradas(p).assign(camion=c) for c, p in puntos.items()], ignore_index=True), d)
        rec, _ = comparar(reconstruir(s, puntos), d)
        self.assertEqual(rec[["camion", "sale", "llega", "pala", "destino", "anotado"]].values.tolist(),
                         [["X1", 5120, 5320, "P1", "D1", False]])


if __name__ == "__main__":
    unittest.main()
