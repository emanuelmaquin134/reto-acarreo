"""Viajes que se hicieron y no están en la tabla.

Un viaje reconstruido es una parada donde cargaron otros camiones seguida de una parada donde
otros camiones descargaron, con al menos 500 m de recorrido entre las dos. Nunca se mira el
registro del propio camión: así la misma regla se puede medir contra los viajes que sí están
anotados.

Uso:
    python src/registro.py                   # escribe salida/viajes_por_recuperar.csv
    python src/registro.py --sensibilidad    # cambia un parámetro por vez (unos 3 minutos)
"""
import sys

import numpy as np
import pandas as pd

from comun import PESO_MINIMO, RAIZ, cargar_ciclos

ORIGEN = pd.Timestamp("2026-08-15")  # segundo 0 de telemetria.csv (ver sql/01_extraer.sql)
QUIETO = 1.5       # km/h
PARADA_S = 20      # duración mínima de una parada
CERCA_M = 70       # radio para decir que dos paradas son el mismo lugar
DIAS = 3           # los frentes se mueven: solo valen los viajes de los 3 días cercanos
TESTIGOS = 3       # viajes de otros camiones que deben haber parado ahí
RECORRIDO_M = 500  # menos que esto entre las dos paradas es una maniobra y no un viaje
HUECO_S = 120      # sin datos por más tiempo se considera que no hay telemetría


def segundos(fecha):
    return (fecha - ORIGEN).dt.total_seconds()


def paradas(p):
    """Paradas de un camión. Une las que están a menos de 60 s y 40 m."""
    t, x, y, quieto = p["t"].to_numpy(), p["x"].to_numpy(float), p["y"].to_numpy(float), p["v"].to_numpy() <= QUIETO
    inicio = np.flatnonzero(np.r_[True, quieto[1:] != quieto[:-1]])
    filas = []
    for a, b in zip(inicio, np.r_[inicio[1:], len(t)]):
        hasta = t[min(b, len(t) - 1)]
        if quieto[a] and hasta - t[a] >= PARADA_S:
            filas.append((t[a], hasta, np.median(x[a:b]), np.median(y[a:b])))
    s = pd.DataFrame(filas, columns=["desde", "hasta", "x", "y"])
    otra = (s["desde"] - s["hasta"].shift() > 60) | (np.hypot(s["x"].diff(), s["y"].diff()) > 40)
    return s.groupby(otra.cumsum()).agg(desde=("desde", "first"), hasta=("hasta", "last"), x=("x", "median"), y=("y", "median"))


def lugares(v, p):
    """Dónde cargó y dónde descargó cada viaje anotado de un camión, y si hubo telemetría en todo el viaje."""
    t, xy, quieto = p["t"].to_numpy(), p[["x", "y"]].to_numpy(float), p["v"].to_numpy() <= QUIETO
    centro = lambda puntos: np.median(puntos, axis=0) if len(puntos) else (np.nan, np.nan)
    filas = []
    for llega, sale, descarga, vacio in zip(*(segundos(v[c]) for c in ["llega_carguio", "sale_cargado", "llega_descarga", "sale_vacio"])):
        a, b, c, e = np.searchsorted(t, [max(llega, sale - 150), sale, descarga, vacio])
        hueco = np.diff(np.r_[sale - 150, t[np.searchsorted(t, sale - 150):e], vacio]).max()
        filas.append((*centro(xy[a:b][quieto[a:b]]), *centro(xy[c:e]), hueco <= HUECO_S))
    return pd.DataFrame(filas, index=v.index, columns=["xc", "yc", "xd", "yd", "con_telemetria"])


def nombrar(s, v):
    """Pone a cada parada el nombre de la pala o del destino donde otros camiones cargaron o descargaron."""
    v = v.assign(t=segundos(v["sale_cargado"])).sort_values("t")
    t, camion, pala, destino = (v[c].to_numpy() for c in ["t", "camion", "pala", "descarga"])
    carga, descarga = v[["xc", "yc"]].to_numpy(), v[["xd", "yd"]].to_numpy()

    def nombre(p):
        k = slice(*np.searchsorted(t, [p.desde - DIAS * 86400, p.desde + DIAS * 86400]))
        cerca = lambda sitio: (camion[k] != p.camion) & (np.hypot(sitio[k, 0] - p.x, sitio[k, 1] - p.y) < CERCA_M)
        c, e = cerca(carga), cerca(descarga)
        if max(c.sum(), e.sum()) < TESTIGOS:
            return "", ""
        if c.sum() >= e.sum():
            return "carga", pd.Series(pala[k][c]).mode()[0]
        return "descarga", pd.Series(destino[k][e]).mode()[0]

    return s.assign(**pd.DataFrame(map(nombre, s.itertuples()), columns=["tipo", "lugar"], index=s.index))


def recorrido(p, desde, hasta):
    """Metros que recorrió un camión entre dos momentos."""
    xy = p[["x", "y"]].to_numpy(float)[slice(*np.searchsorted(p["t"].to_numpy(), [desde, hasta + 1]))]
    return np.hypot(*np.diff(xy, axis=0).T).sum()


def reconstruir(s, puntos):
    """Une cada descarga con la última carga anterior del mismo camión."""
    viajes = []
    for camion, g in s[s["tipo"] != ""].sort_values("desde").groupby("camion"):
        carga = None
        for p in g.itertuples():
            if p.tipo == "carga":
                carga = p
            elif carga is not None:
                metros = recorrido(puntos[camion], carga.hasta, p.desde)
                if metros >= RECORRIDO_M:
                    viajes.append((camion, carga.hasta, p.desde, carga.lugar, p.lugar, metros))
                carga = None
    return pd.DataFrame(viajes, columns=["camion", "sale", "llega", "pala", "destino", "metros"])


def comparar(rec, v):
    """Compara los viajes reconstruidos con los anotados.

    Agrega a `rec` la columna `anotado` (se cruza en el tiempo con un viaje del mismo camión) y
    `corte` (el viaje anotado después del cual se cortó el registro). Devuelve además qué viajes
    anotados se recuperaron.
    """
    rec = rec.assign(anotado=False, corte=-1)
    recuperado = pd.Series(False, index=v.index)
    for camion, g in v.groupby("camion"):
        sale, llega, fin = (segundos(g[c]).to_numpy() for c in ["sale_cargado", "llega_descarga", "fin"])
        reabre = fin + g["sin_registro_h"].to_numpy() * 3600
        for r in rec[rec["camion"] == camion].itertuples():
            cruza = (sale < r.llega) & (llega > r.sale)
            dentro = (g["sin_registro_h"].to_numpy() > 0) & (fin - 60 <= r.sale) & (r.llega <= reabre + 60)
            if cruza.any():
                rec.loc[r.Index, "anotado"] = True
                recuperado[g.index[cruza]] = True
            elif dentro.any():
                rec.loc[r.Index, "corte"] = g["ciclo_id"].to_numpy()[dentro][0]
    return rec, recuperado


def km_por_hora(p):
    """Kilómetros que recorrió un camión en cada hora desde ORIGEN."""
    m = np.hypot(p["x"].diff(), p["y"].diff())
    vale = (p["t"].diff() <= HUECO_S) & (m <= 600) & (p["v"] > QUIETO)
    return (m.where(vale, 0) / 1000).groupby(p["t"] // 3600).sum()


def velocidad(p, desde, hasta):
    """Velocidad media de un camión en movimiento entre dos momentos."""
    v = p["v"].to_numpy()[slice(*np.searchsorted(p["t"].to_numpy(), [desde, hasta]))]
    v = v[v > 3]
    return v.mean() if len(v) >= 8 else np.nan


def buscar(d, puntos):
    """Reconstruye los viajes del mes. Devuelve los anotados con su lugar, las paradas, los reconstruidos y los recuperados."""
    d = d.join(pd.concat([lugares(g, puntos[c]) for c, g in d.groupby("camion")]))
    s = nombrar(pd.concat([paradas(p).assign(camion=c) for c, p in puntos.items()], ignore_index=True), d)
    return (d, s, *comparar(reconstruir(s, puntos), d))


def analizar(d, puntos):
    """Todo el hallazgo. `d` son los viajes anotados y `puntos` la telemetría de cada camión."""
    R, TABLAS = {}, {}
    d = d.sort_values("llega_carguio")
    cortes = d[d["sin_registro_h"] > 0]
    reabre = cortes["fin"] + pd.to_timedelta(cortes["sin_registro_h"], unit="h")
    R["enlaces"], R["cortes"] = int(d["sin_registro_h"].count()), len(cortes)
    R["ciclo_mas_largo_min"] = (d["fin"] - d["llega_carguio"]).dt.total_seconds().max() / 60
    R["corte_mas_corto_min"] = cortes["sin_registro_h"].min() * 60

    # El tramo más largo sin ningún viaje de los 6 camiones
    ultimo, siguiente = d["fin"].cummax(), d["llega_carguio"].shift(-1)
    i = (siguiente - ultimo).idxmax()
    desde, hasta = ultimo[i], siguiente[i]
    R["noche_desde"], R["noche_hasta"], R["noche_horas"] = str(desde)[:16], str(hasta)[:16], (hasta - desde).total_seconds() / 3600
    segundo = pd.Timedelta(seconds=1)
    noche = (cortes["fin"] <= desde) & (reabre >= hasta - segundo)
    R["cortes_noche"], R["cortes_otros"] = int(noche.sum()), int((~noche).sum())

    # ¿Los camiones trabajaron? Kilómetros en las horas sin ningún viaje anotado
    horas = np.arange(segundos(d["fin"]).max() // 3600)
    km = sum(km_por_hora(p).reindex(horas, fill_value=0) for p in puntos.values())
    viajes = (segundos(d["sale_cargado"]) // 3600).value_counts().reindex(horas, fill_value=0)
    h = (desde - ORIGEN).total_seconds() / 3600, (hasta - ORIGEN).total_seconds() / 3600
    de_noche = (horas > h[0] - 1) & (horas < h[1])
    R["telemetria_filas"] = sum(map(len, puntos.values()))
    for nombre_, m in [("noche", (viajes == 0) & de_noche), ("otras", (viajes == 0) & ~de_noche)]:
        R[f"{nombre_}_horas_sin_viajes"], R[f"{nombre_}_km"] = int(m.sum()), km[m].sum()
    ver = (horas >= h[0] - 12) & (horas < h[1] + 11)
    TABLAS["noche_sin_viajes"] = pd.DataFrame({"hora": (ORIGEN + pd.to_timedelta(horas[ver], unit="h")).strftime("%Y-%m-%d %H:%M"), "viajes_anotados": viajes[ver], "km": km[ver]})

    # La numeración de los ciclos siguió corriendo
    normales, ventana = [], pd.Timedelta(hours=3)
    for dia in pd.date_range(ORIGEN, d["fin"].max().normalize()):
        a, b = dia + (desde - desde.normalize()), dia + (hasta - desde.normalize())
        antes = d.loc[d["fin"].between(a - ventana, a), "ciclo_id"]
        luego = d.loc[d["llega_carguio"].between(b, b + ventana), "ciclo_id"]
        if len(antes) and len(luego) and dia != desde.normalize():
            normales.append(luego.min() - antes.max())
    saltos = np.sort(np.diff(np.sort(d["ciclo_id"])))
    R["numeros_noche"], R["segundo_salto"], R["numeros_noche_normal"] = int(saltos[-1]), int(saltos[-2]), float(np.median(normales))

    # Reconstruir los viajes y medir la regla contra los que sí están anotados
    d, s, rec, recuperado = buscar(d, puntos)
    util = d["con_telemetria"]
    R["reconstruccion_anotados"], R["reconstruccion_recuperados"] = int(util.sum()), int((util & recuperado).sum())
    R["reconstruccion_de_mas"] = int((~rec["anotado"] & (rec["corte"] < 0)).sum())
    falta = rec[rec["corte"] >= 0].copy()
    falta["toneladas"] = falta["pala"].map(d[d["toneladas_reales"] >= PESO_MINIMO].groupby("pala")["toneladas_reales"].mean())
    en_la_noche = falta["sale"].between((desde.floor("h") - ORIGEN).total_seconds(), (hasta - ORIGEN).total_seconds())
    falta["motivo"] = np.where(en_la_noche, "la noche sin registro", "antes de una parada larga")
    falta["a_chancadora"] = falta["destino"].str.startswith("CHANCADORA")
    TABLAS["viajes_sin_anotar"] = falta.groupby("motivo").agg(
        viajes=("sale", "size"), toneladas=("toneladas", "sum"), a_chancadora=("a_chancadora", "sum")).reset_index()
    R["sin_anotar_viajes"], R["sin_anotar_t"] = len(falta), falta["toneladas"].sum()
    R["sin_anotar_pct"] = R["sin_anotar_t"] / d["toneladas_reales"].sum() * 100
    TABLAS["reconstruccion_por_camion"] = pd.DataFrame(dict(
        anotados_con_telemetria=util.groupby(d["camion"]).sum(), recuperados=(util & recuperado).groupby(d["camion"]).sum(),
        sin_anotar=falta.groupby("camion").size())).rename_axis("camion").reset_index()

    # En los demás cortes, ¿el camión hizo un viaje antes de parar? Valen los que tienen telemetría en los primeros 45 min
    con_viaje = []
    for c in cortes[~noche].itertuples():
        a = (c.fin - ORIGEN).total_seconds()
        b = a + min(45 * 60, c.sin_registro_h * 3600)
        t = puntos[c.camion]["t"].to_numpy()
        if np.diff(np.r_[a, t[(t >= a) & (t < b)], b]).max() <= HUECO_S:
            con_viaje.append((falta["corte"] == c.ciclo_id).any())
    R["cortes_con_telemetria"], R["cortes_con_viaje"] = len(con_viaje), int(sum(con_viaje))

    # ¿Recorrieron la distancia usual entre esa pala y ese destino?
    usual = rec[rec["anotado"]].groupby(["pala", "destino"])["metros"].median()
    razon = falta["metros"] / usual.reindex(pd.MultiIndex.from_frame(falta[["pala", "destino"]])).to_numpy()
    R["sin_anotar_distancia_vs_usual"], R["sin_anotar_distancia_p05"], R["sin_anotar_distancia_p95"] = razon.quantile([0.5, 0.05, 0.95])

    # ¿Iban cargados? Velocidad contra la usual entre la misma pala y el mismo destino, de ida cargado y de regreso vacío
    rec["vel"] = [velocidad(puntos[v.camion], v.sale, v.llega) for v in rec.itertuples()]
    reg = d.sort_values(["camion", "llega_carguio"])
    reg["pala_siguiente"] = reg.groupby("camion")["pala"].shift(-1)
    reg = reg[(reg["sin_registro_h"] == 0) & (reg["fin"] - reg["sale_vacio"] < pd.Timedelta(minutes=30))]
    reg["vel"] = [velocidad(puntos[c], a, b) for c, a, b in zip(reg["camion"], segundos(reg["sale_vacio"]), segundos(reg["fin"]))]
    ruta = pd.MultiIndex.from_frame(falta[["pala", "destino"]])
    for nombre_, g in [("cargado", rec[rec["anotado"]].groupby(["pala", "destino"])), ("vacio", reg.groupby(["pala_siguiente", "descarga"]))]:
        usual = g["vel"].median().where(g["vel"].count() >= 5).reindex(ruta).to_numpy()
        R[f"sin_anotar_vel_vs_{nombre_}"] = np.nanmedian(rec.loc[falta.index, "vel"].to_numpy() / usual)
    return R, TABLAS, s, falta


def lista(d, puntos):
    """Los viajes que faltan uno por uno. Es para la operación y no se publica."""
    falta = analizar(d, puntos)[3].sort_values("sale")
    hora = lambda s: (ORIGEN + pd.to_timedelta(s, unit="s")).dt.strftime("%Y-%m-%d %H:%M")
    (RAIZ / "salida").mkdir(exist_ok=True)
    ruta = RAIZ / "salida/viajes_por_recuperar.csv"
    pd.DataFrame(dict(camion=falta["camion"], ultimo_ciclo_anotado=falta["corte"], salio_cargado=hora(falta["sale"]),
                      llego_a_descargar=hora(falta["llega"]), pala=falta["pala"], destino=falta["destino"],
                      toneladas_estimadas=falta["toneladas"].round(0), motivo=falta["motivo"])).to_csv(ruta, index=False, encoding="utf-8-sig")
    print(f"{len(falta)} viajes por recuperar en {ruta.relative_to(RAIZ)}")


def sensibilidad(d, puntos):
    """¿Cuánto cambia el resultado si se mueve un parámetro por vez?"""
    base = {k: globals()[k] for k in ["QUIETO", "PARADA_S", "CERCA_M", "DIAS", "TESTIGOS", "RECORRIDO_M"]}
    filas = []
    for cambio in [{}, dict(CERCA_M=50), dict(CERCA_M=100), dict(DIAS=2), dict(DIAS=5), dict(TESTIGOS=2), dict(TESTIGOS=5),
                   dict(PARADA_S=15), dict(PARADA_S=30), dict(QUIETO=3),
                   dict(RECORRIDO_M=300), dict(RECORRIDO_M=700)]:
        globals().update({**base, **cambio})
        v, _, rec, recuperado = buscar(d, puntos)
        util = v["con_telemetria"]
        filas.append({**base, **cambio, "recuperados_pct": round(float((util & recuperado).sum() / util.sum() * 100), 1),
                      "de_mas": int((~rec["anotado"] & (rec["corte"] < 0)).sum()), "sin_anotar": int((rec["corte"] >= 0).sum())})
        print(filas[-1], flush=True)
    pd.DataFrame(filas).to_csv(RAIZ / "resultados/sensibilidad_reconstruccion.csv", index=False)


if __name__ == "__main__":
    for archivo in ("ciclos.csv", "telemetria.csv"):
        if not (RAIZ / "datos" / archivo).exists():
            sys.exit(f"Falta datos/{archivo}. Se genera con sql/01_extraer.sql.")
    viajes = cargar_ciclos(RAIZ / "datos/ciclos.csv")
    telemetria = dict(list(pd.read_csv(RAIZ / "datos/telemetria.csv").groupby("camion")))
    (sensibilidad if "--sensibilidad" in sys.argv else lista)(viajes, telemetria)
