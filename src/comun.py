"""Carga de datos y reglas que comparten el análisis y la alerta."""
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
TIEMPOS = ["llega_carguio", "sale_cargado", "llega_descarga", "sale_vacio", "fin"]

CONSTANTE = 234.954      # valor de `toneladas` cuando el peso despejado es 0
PESO_MINIMO = 50.0       # por debajo de esto la lectura no es creíble en un viaje
SUBCARGA = 190.0         # valle entre los dos grupos de carga de FR01 (80 % de la carga mediana del mes)


def cargar_ciclos(ruta):
    d = pd.read_csv(ruta)
    for t in TIEMPOS:
        d[t] = pd.to_datetime(d[t], format="ISO8601")
    d["sin_registro_h"] = horas_sin_registro(d)
    return agregar_pesos(d)


def horas_sin_registro(d):
    """Horas entre el `fin` de un viaje y el inicio del siguiente del mismo camión.

    En la tabla los viajes van encadenados: el `fin` de uno es la `llega_carguio` del siguiente.
    Si queda tiempo en medio falta al menos un viaje. El último de cada camión queda sin dato.
    """
    orden = d.sort_values(["camion", "llega_carguio"])
    siguiente = orden.groupby("camion")["llega_carguio"].shift(-1)
    return ((siguiente - orden["fin"]).dt.total_seconds() / 3600).reindex(d.index)


def spearman(d):
    """Correlación por rangos entre las dos columnas de peso (sin depender de scipy)."""
    return d["toneladas"].rank().corr(d["toneladas_reales"].rank())


def agregar_pesos(d):
    """Despeja el peso escondido en `toneladas` y elige el peso confiable."""
    d = d.copy()
    d["peso_despejado"] = ((CONSTANTE - d["toneladas"]) * 10).round(1)
    real_ok = d["toneladas_reales"] >= PESO_MINIMO
    desp_ok = d["peso_despejado"].between(100, 300)
    d["peso_confiable"] = np.select(
        [real_ok, desp_ok], [d["toneladas_reales"], d["peso_despejado"]], default=np.nan)
    d["fuente_peso"] = np.select(
        [real_ok, desp_ok], ["toneladas_reales", "despejado de toneladas"], default="sin peso")
    return d
