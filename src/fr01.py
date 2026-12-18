"""FR01: ¿por qué unos viajes salen livianos? Funciones que usa analisis.py."""
import numpy as np
import pandas as pd


def cota_destino(descarga):
    """El número en el nombre del botadero es su cota (se comprobó con la altura de la telemetría)."""
    return descarga.str.extract(r"(\d{3})", expand=False).astype(float)


def ultima_parada(puntos, sale_cargado, quieto=1.0, minimo_s=20):
    """Cuánto tiempo y dónde estuvo quieto el camión justo antes de salir cargado.

    puntos: telemetría de un viaje en orden (fecha_hora, x, y, velocidad).
    Devuelve (minutos, x, y) o None si no hay una parada clara.
    """
    p = puntos[puntos["fecha_hora"] <= sale_cargado + pd.Timedelta(seconds=45)]
    if len(p) < 3:
        return None
    t = p["fecha_hora"].to_numpy()
    parado = (p["velocidad"] <= quieto).to_numpy()
    tramo = np.cumsum(np.r_[True, parado[1:] != parado[:-1]])
    for k in np.unique(tramo[parado])[::-1]:
        i = np.flatnonzero(tramo == k)
        segundos = (t[min(i[-1] + 1, len(t) - 1)] - t[i[0]]) / np.timedelta64(1, "s")
        if segundos >= minimo_s:
            return segundos / 60, float(p["x"].iloc[i].median()), float(p["y"].iloc[i].median())
    return None


def misma_hora(g, ventana_min=60):
    """Casos en que una pala cargó hacia ambos tipos de botadero con pocos minutos de diferencia.

    g necesita sale_cargado, toneladas_reales y alto (True si el destino es de cota 745 o más).
    Junta en un caso los viajes enlazados y devuelve la carga media hacia cada tipo.
    """
    g = g.sort_values("sale_cargado")
    t, w, alto = g["sale_cargado"].to_numpy(), g["toneladas_reales"].to_numpy(), g["alto"].to_numpy()
    jefe = {}

    def raiz(a):
        while jefe[a] != a:
            a = jefe[a]
        return a

    v = np.timedelta64(int(ventana_min * 60), "s")
    for i in np.flatnonzero(alto):
        for j in range(np.searchsorted(t, t[i] - v, "left"), np.searchsorted(t, t[i] + v, "right")):
            if not alto[j]:
                jefe.setdefault(i, i)
                jefe.setdefault(j, j)
                jefe[raiz(i)] = raiz(j)
    casos = {}
    for k in jefe:
        casos.setdefault(raiz(k), []).append(k)
    filas = [(w[k][alto[k]].mean(), w[k][~alto[k]].mean()) for k in map(np.array, casos.values())]
    return pd.DataFrame(filas, columns=["a_alto", "a_bajo"])
