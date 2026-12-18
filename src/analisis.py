"""Reproduce todas las cifras del README y de la página.

Uso: python src/analisis.py
Lee los cuatro CSV de datos/ y escribe resultados/ (solo agregados). Tarda cerca de un minuto.
"""
import json
import sys
from math import comb

import numpy as np
import pandas as pd

import registro
from alerta import revisar
from comun import PESO_MINIMO, RAIZ, SUBCARGA, cargar_ciclos, spearman
from fr01 import cota_destino, misma_hora, ultima_parada

sys.stdout.reconfigure(encoding="utf-8")
rng = np.random.default_rng(2026)
R = {}        # cifras sueltas -> resultados/resumen.json
TABLAS = {}   # tablas        -> resultados/<nombre>.csv


def centrar(M, grupo):
    M = pd.DataFrame(M)
    return (M - M.groupby(grupo).transform("mean")).to_numpy()


def efecto(g, y, carga="toneladas_reales", n_perm=0, recorte=(0.5, 2), log=False,
           controles=True, min_registros=15, fijo=None):
    """Cambio de `y` (en % de su media) por cada 10 t más de carga.

    Compara viajes del mismo camión, frente y descarga (la "ruta"). Controla distancia y
    desnivel. El error estándar agrupa los viajes por camión y día.
    """
    suf = y[-1]  # c = tramo cargado, v = regreso vacío
    ctrl = [f"dist_{suf}", f"sube_{suf}", f"baja_{suf}"]
    g = g[(g[y] > 0) & (g[f"n_{suf}"] >= min_registros) & (g[f"dist_{suf}"] > 500)].dropna(subset=ctrl + [carga])
    g = g[g.groupby("ruta")["ruta"].transform("size") >= 8]
    if recorte:  # fuera los saltos del contador: menos de la mitad o más del doble de lo usual en la ruta
        g = g[(g[y] / g.groupby("ruta")[y].transform("median")).round(9).between(*recorte)]
    g = g.copy()
    ruta = g["ruta"].to_numpy()
    yy = np.log(g[y]) * 100 if log else g[y] / g.groupby("ruta")[y].transform("mean") * 100
    M = np.column_stack([yy, g[carga]] + ([g[c] for c in ctrl] if controles else [])).astype(float)
    if fijo:  # segundo efecto fijo por proyecciones alternadas
        for _ in range(30):
            M = centrar(centrar(M, ruta), g[fijo].to_numpy())
    M = centrar(M, ruta)
    Y, X = M[:, 0], M[:, 1:]
    X = X[:, X.std(0) > 1e-9]
    inv = np.linalg.pinv(X.T @ X)
    b = inv @ X.T @ Y
    puntaje = pd.DataFrame(X * (Y - X @ b)[:, None]).groupby(g["camion_dia"].to_numpy()).sum().to_numpy()
    G = len(puntaje)
    ee = np.sqrt(np.diag(inv @ (puntaje.T @ puntaje) @ inv) * G / (G - 1))[0]
    out = dict(n=len(g), efecto=b[0] * 10, bajo=(b[0] - 1.96 * ee) * 10, alto=(b[0] + 1.96 * ee) * 10)
    if n_perm:  # barajar la carga dentro de cada ruta: ¿qué tan seguido el azar iguala esto?
        C = X[:, 1:]
        quitar = lambda v: v - C @ (np.linalg.pinv(C) @ v)
        yr, valores = quitar(Y), g[carga].to_numpy(float)
        grupos = list(g.reset_index(drop=True).groupby("ruta").indices.values())
        mayores = 0
        for _ in range(n_perm):
            p = np.empty_like(valores)
            for i in grupos:
                p[i] = rng.permutation(valores[i]) - valores[i].mean()
            pr = quitar(p)
            mayores += abs(pr @ yr / (pr @ pr)) >= abs(b[0])
        out["p_permutacion"] = (mayores + 1) / (n_perm + 1)
    return out


for archivo in ("ciclos.csv", "viajes.csv", "fr01.csv", "telemetria.csv"):
    if not (RAIZ / "datos" / archivo).exists():
        sys.exit(f"Falta datos/{archivo}. Se genera con sql/01_extraer.sql.")

d = cargar_ciclos(RAIZ / "datos/ciclos.csv")
d["dia"] = d["llega_carguio"].dt.date
d["camion_dia"] = d["camion"] + d["dia"].astype(str)
d["ruta"] = d["camion"] + "|" + d["frente"].fillna("") + "|" + d["descarga"]
v = d.dropna(subset=["toneladas", "toneladas_reales"])
b = v[(v["toneladas_reales"] > 100) & (v["peso_despejado"] > 100)]

# ---------------------------------------------------------------- 1. ¿Cómo se relacionan las dos columnas?
R["viajes"], R["con_ambos_pesos"], R["lecturas_validas"] = len(d), len(v), len(b)
R["spearman"] = spearman(b)
R["dias"] = b["dia"].nunique()
R["dias_invertidos"] = int((b.groupby("dia").apply(spearman, include_groups=False) < 0).sum())
for k in ["camion", "pala", "turno"]:
    s = b.groupby(k).apply(spearman, include_groups=False)
    R[f"{k}_invertidos"] = f"{int((s < 0).sum())} de {len(s)}"
R["variacion_toneladas"], R["variacion_real"] = b["toneladas"].std(), b["toneladas_reales"].std()
cortes = [150, 170, 190, 200, 210, 220, 230, 240, 250, 260, 275]
bandas = b.assign(banda=pd.cut(b["toneladas_reales"], cortes, right=False)).groupby("banda", observed=True).agg(
    viajes=("ciclo_id", "size"), real=("toneladas_reales", "mean"), reportado=("toneladas", "mean")).reset_index()
bandas["banda"] = bandas["banda"].map(lambda i: f"{i.left:.0f} a {i.right:.0f}").astype(str)
TABLAS["bandas"] = bandas

# ---------------------------------------------------------------- 2. La huella de la fórmula
mil = (d["toneladas"].dropna() * 1000).round().astype(int)
R["tercer_decimal_4"], R["valores_de_toneladas"] = int((mil % 10 == 4).sum()), len(mil)
t_mil = (v["toneladas"] * 1000).round().astype(int).to_numpy()
r_dec = (v["toneladas_reales"] * 10).round().astype(int).to_numpy()
barrido = pd.DataFrame([(234.954 + k / 100, (np.round((234954 + k * 10 - t_mil) / 10) == r_dec).mean())
                        for k in range(-600, 601)], columns=["constante", "coincidencia"])
TABLAS["barrido_constante"] = barrido
orden = barrido.sort_values("coincidencia", ascending=False)
R["constantes_probadas"] = len(barrido)
R["mejor_constante"], R["coincidencia_exacta"] = orden.iloc[0]
R["segunda_mejor_coincidencia"] = orden.iloc[1]["coincidencia"]
dif = (v["peso_despejado"] - v["toneladas_reales"]).abs()[b.index]
R["diferencia_mediana_t"], R["dentro_de_10t"] = dif.median(), (dif <= 10).mean()

# ---------------------------------------------------------------- 3. Consecuencias
R["total_reportado"], R["total_real"] = v["toneladas"].sum(), v["toneladas_reales"].sum()
R["diferencia_t"] = R["total_real"] - R["total_reportado"]
R["diferencia_pct"] = R["diferencia_t"] / R["total_reportado"] * 100
ch = v[v["descarga"].str.startswith("CHANCADORA")]
R["chancadora_viajes"], R["chancadora_dif_t"] = len(ch), (ch["toneladas_reales"] - ch["toneladas"]).sum()
k = int(len(b) * 0.05)
R["fondo5_n"], R["fondo5_reportado"] = k, b.nsmallest(k, "toneladas")["toneladas"].mean()
R["fondo5_real"] = b.nsmallest(k, "toneladas")["toneladas_reales"].mean()
TABLAS["palas"] = b.groupby("pala").agg(viajes=("ciclo_id", "size"), reportado=("toneladas", "mean"),
                                        real=("toneladas_reales", "mean")).reset_index()
es_fr = b["pala"] == "FR01"
R["fr01_viajes"], R["fr01_reportado"], R["fr01_real"] = int(es_fr.sum()), b.loc[es_fr, "toneladas"].mean(), b.loc[es_fr, "toneladas_reales"].mean()
R["otras_real"] = b.loc[~es_fr, "toneladas_reales"].mean()
R["otras_prop_sub"] = (b.loc[~es_fr, "toneladas_reales"] < SUBCARGA).mean()

# ---------------------------------------------------------------- 3b. FR01 carga el ripio de dos formas
ALTO, BAJO = "cota 745 o más", "cota menor a 745"
f = d[(d["pala"] == "FR01") & (d["toneladas_reales"] >= PESO_MINIMO) & d["descarga"].str.contains("RIP")].copy()
f["destino"] = np.where(cota_destino(f["descarga"]) >= 745, ALTO, BAJO)
f["liviano"] = f["toneladas_reales"] < SUBCARGA
fr01, peso = f.groupby("destino"), f["toneladas_reales"]

# ¿Hay dos grupos? Picos y valle de la distribución suavizada
malla = np.arange(100, 280, 0.5)
curva = np.exp(-0.5 * ((malla[:, None] - peso.to_numpy()[None]) / 8) ** 2).sum(1)
medio = curva[1:-1]
R["fr01_picos_t"] = malla[1:-1][(medio > curva[:-2]) & (medio > curva[2:])].tolist()
R["fr01_valle_t"] = malla[1:-1][(medio < curva[:-2]) & (medio < curva[2:])].tolist()
bordes = [50, *range(120, 261, 10)]
TABLAS["fr01_histograma"] = pd.crosstab(pd.cut(peso, bordes, right=False).map(lambda i: i.left).astype(int), f["destino"]).rename_axis("desde_t").reset_index()
liv, lle = peso[f["liviano"]], peso[~f["liviano"]]
R["fr01_livianos"], R["fr01_liviano_t"], R["fr01_llenos"], R["fr01_lleno_t"] = len(liv), liv.mean(), len(lle), lle.mean()
resto = d[(d["pala"] != "FR01") & (d["toneladas_reales"] >= PESO_MINIMO)]
R["otras_viajes"], R["otras_bajo_umbral"] = len(resto), int((resto["toneladas_reales"] < SUBCARGA).sum())

# ¿De qué depende? Del destino y de la tanda (mismo camión, mismo botadero, viajes seguidos)
TABLAS["fr01_por_destino"] = fr01.agg(viajes=("ciclo_id", "size"), carga_media=("toneladas_reales", "mean"),
                                      livianos=("liviano", "sum"), proporcion=("liviano", "mean"), frentes=("frente", "nunique")).reset_index()
f = f.sort_values(["camion", "llega_carguio"])
espera_h = (f["llega_carguio"] - f["fin"].shift()).dt.total_seconds() / 3600
f["tanda"] = ((f["camion"] != f["camion"].shift()) | (f["descarga"] != f["descarga"].shift()) | (espera_h > 3)).cumsum()
tn = f[f.groupby("tanda")["liviano"].transform("size") >= 3]
pura = lambda x: int(((x <= 0.2) | (x >= 0.8)).sum())
por_tanda = tn.groupby("tanda").agg(destino=("destino", "first"), livianos=("liviano", "mean"))
R["fr01_tandas"], R["fr01_tandas_puras"] = len(por_tanda), pura(por_tanda["livianos"])
al_azar = []
for _ in range(2000):  # repartir los livianos al azar entre los viajes del mismo tipo de destino
    al_azar.append(pura(tn.groupby("destino")["liviano"].transform(lambda x: rng.permutation(x.to_numpy())).groupby(tn["tanda"]).mean()))
R["fr01_tandas_puras_azar"], R["fr01_tandas_p"] = float(np.mean(al_azar)), (sum(x >= R["fr01_tandas_puras"] for x in al_azar) + 1) / 2001
TABLAS["fr01_tandas"] = por_tanda.assign(tipo=pd.cut(por_tanda["livianos"], [-1, 0.2, 0.7999, 1], labels=["llena", "mezclada", "liviana"])).pipe(
    lambda x: pd.crosstab(x["destino"], x["tipo"])).reset_index()
un_dia = f[(f["camion"] == "CA13") & (f["dia"].astype(str) == "2026-09-10")]
TABLAS["fr01_un_dia"] = un_dia.groupby("tanda", sort=False).agg(destino=("destino", "first"), viajes=("ciclo_id", "size"),
                                                              carga_media=("toneladas_reales", "mean")).reset_index(drop=True)

# ¿Es la balanza? Mismo camión y mismo día con otras palas, y las dos tomas de peso
con_otras = d[(d["pala"] != "FR01") & (d["toneladas_reales"] >= 100)].groupby("camion_dia")["toneladas_reales"].agg(["mean", "size"])
control = f[f["liviano"]].groupby("camion_dia")["toneladas_reales"].agg(["mean", "size"]).join(con_otras.add_suffix("_otras"), how="inner")
control = control[control["size_otras"] >= 5]
R["fr01_control_dias"], R["fr01_control_fr01"] = len(control), control["mean"].mean()
R["fr01_control_otras"], R["fr01_control_otras_min"] = control["mean_otras"].mean(), control["mean_otras"].min()
R["fr01_dos_tomas_livianas"] = int((f.loc[f["liviano"], "peso_despejado"] < SUBCARGA).sum())

# ¿Es otra zona del frente o un carguío más corto? Última parada de cada viaje antes de salir cargado
puntos = pd.read_csv(RAIZ / "datos/fr01.csv")
puntos["fecha_hora"] = pd.to_datetime(puntos["fecha_hora"], format="ISO8601")
puntos = dict(list(puntos.sort_values(["ciclo_id", "fecha_hora"]).groupby("ciclo_id")))
paradas = {c: ultima_parada(puntos[c], s) for c, s in zip(f["ciclo_id"], f["sale_cargado"]) if c in puntos}
paradas = pd.DataFrame([(c, *p) for c, p in paradas.items() if p], columns=["ciclo_id", "minutos", "x", "y"])
pa = f.merge(paradas, on="ciclo_id")
R["fr01_parada_viajes"] = len(pa)
R["fr01_parada_liviano_min"], R["fr01_parada_lleno_min"] = pa[pa["liviano"]]["minutos"].median(), pa[~pa["liviano"]]["minutos"].median()
sitio = pa.groupby(["dia", "liviano"])[["x", "y"]].median().unstack().dropna()
R["fr01_sitio_dias"] = len(sitio)
R["fr01_sitio_m"] = float(np.hypot(sitio[("x", True)] - sitio[("x", False)], sitio[("y", True)] - sitio[("y", False)]).median())
centro = pa.groupby(["dia", "liviano"])[["x", "y"]].transform("median")
varios = pa.groupby(["dia", "liviano"])["x"].transform("size") >= 2
R["fr01_sitio_normal_m"] = float(np.hypot(pa["x"] - centro["x"], pa["y"] - centro["y"])[varios].median())
# diferencia de minutos dentro de cada camión, con error agrupado por camión y día
M = centrar(np.column_stack([pa["minutos"].clip(upper=25), pa["liviano"].astype(float)]), pa["camion"].to_numpy())
dif_min = (M[:, 1] @ M[:, 0]) / (M[:, 1] @ M[:, 1])
g_ = pd.Series(M[:, 1] * (M[:, 0] - dif_min * M[:, 1])).groupby(pa["camion_dia"].to_numpy()).sum()
ee_ = np.sqrt((g_ ** 2).sum() * len(g_) / (len(g_) - 1)) / (M[:, 1] @ M[:, 1])
R["fr01_parada_dif_min"], R["fr01_parada_dif_bajo"], R["fr01_parada_dif_alto"] = dif_min, dif_min - 1.96 * ee_, dif_min + 1.96 * ee_

# ¿Se decide según el destino? Misma pala y misma hora hacia los dos tipos de botadero
con_cota = d[(d["toneladas_reales"] >= 100) & cota_destino(d["descarga"]).notna()].copy()
con_cota["alto"] = cota_destino(con_cota["descarga"]) >= 745
con_cota = con_cota[(con_cota["pala"] != "FR01") | con_cota["descarga"].str.contains("RIP")]
hora = []
for pala, h in con_cota.groupby("pala"):
    e = misma_hora(h)
    if len(e):
        hora.append(dict(pala=pala, casos=len(e), alto_mas_liviano=int((e["a_alto"] < e["a_bajo"]).sum()), diferencia_t=(e["a_alto"] - e["a_bajo"]).mean()))
TABLAS["misma_hora_por_pala"] = hora = pd.DataFrame(hora)
fr_h, ot_h = hora[hora["pala"] == "FR01"].iloc[0], hora[hora["pala"] != "FR01"]
n_, k_ = int(fr_h["casos"]), int(fr_h["alto_mas_liviano"])
R["fr01_hora_casos"], R["fr01_hora_alto_liviano"], R["fr01_hora_dif_t"] = n_, k_, fr_h["diferencia_t"]
R["fr01_hora_p_signo"] = min(1.0, 2 * sum(comb(n_, i) for i in range(max(k_, n_ - k_), n_ + 1)) / 2 ** n_)
R["otras_hora_casos"] = int(ot_h["casos"].sum())
R["otras_hora_dif_t"] = float((ot_h["casos"] * ot_h["diferencia_t"]).sum() / ot_h["casos"].sum())

# ¿Cuánto cuesta y cómo los ve quien ordena por `toneladas`?
R["fr01_viajes_evitables"] = len(liv) * (1 - liv.mean() / lle.mean())
R["fr01_livianos_en_10pct_mayor"] = int((f.loc[f["liviano"], "toneladas"] >= b["toneladas"].quantile(0.9)).sum())

# ---------------------------------------------------------------- 4. Prueba independiente con telemetría
t = d.merge(pd.read_csv(RAIZ / "datos/viajes.csv"), on="ciclo_id")
m = t[(t["toneladas_reales"] > 100) & (t["peso_despejado"] > 100)]
MEDIDAS = [("combustible", "cargado", "comb_c"), ("combustible", "vacío", "comb_v"),
           ("velocidad", "cargado", "vel_c"), ("velocidad", "vacío", "vel_v")]
filas = []
for medida, tramo, col in MEDIDAS:
    base = dict(peso_usado="toneladas_reales", medida=medida, tramo=tramo)
    filas.append(dict(base, camion="Todos", **efecto(m, col, n_perm=2000)))
    filas += [dict(base, camion=c, **efecto(h, col)) for c, h in m.groupby("camion")]
    filas.append(dict(base, peso_usado="despejado de toneladas", camion="Todos", **efecto(m, col, carga="peso_despejado")))
TABLAS["prueba_telemetria"] = pd.DataFrame(filas)

sin = lambda c: m[m["camion"] != c]
variantes = [("base", m, {}), ("sin recortar extremos", m, dict(recorte=None)), ("recorte más fuerte", m, dict(recorte=(0.7, 1.4))),
             ("en logaritmo", m, dict(log=True)), ("sin controlar distancia ni desnivel", m, dict(controles=False)),
             ("30 registros o más por tramo", m, dict(min_registros=30)), ("comparando dentro del mismo día", m, dict(fijo="dia")),
             ("comparando dentro del mismo operador", m[m["operador"].notna()], dict(fijo="operador")),
             ("solo cargas de 200 t o más", m[m["toneladas_reales"] >= 200], {}),
             ("solo CA01 y CA24 (contador sin saltos)", m[m["camion"].isin(["CA01", "CA24"])], {}),
             ("sin FR01", m[m["pala"] != "FR01"], {}), ("solo FR01", m[m["pala"] == "FR01"], {})]
variantes += [(f"sin {c}", sin(c), {}) for c in sorted(m["camion"].unique())]
TABLAS["sensibilidad"] = sens = pd.DataFrame(
    [dict(variante=n, medida=medida, tramo=tramo, **efecto(g, col, **op)) for n, g, op in variantes for medida, tramo, col in MEDIDAS])
R["variantes"] = len(variantes)
for medida, tramo, _ in MEDIDAS:
    s = sens[(sens["medida"] == medida) & (sens["tramo"] == tramo)]
    signo = 1 if medida == "combustible" else -1
    R[f"variantes_{medida}_{tramo}"] = dict(mismo_signo=int((s["efecto"] * signo > 0).sum()),
                                            sin_tocar_cero=int(((s["bajo"] > 0) | (s["alto"] < 0)).sum()))

# ---------------------------------------------------------------- 5. Viajes con lectura casi cero: ¿iban vacíos?
usual = t[t["toneladas_reales"] > 200].groupby("ruta")[["vel_c", "caudal_c"]].median()
z = t[(t["toneladas_reales"] < PESO_MINIMO) & (t["n_c"] >= 15)].join(usual.add_suffix("_usual"), on="ruta").dropna(subset=["vel_c_usual"])
R["cero_n"] = len(z)
R["cero_vel_relativa"], R["cero_caudal_relativo"] = (z["vel_c"] / z["vel_c_usual"]).median(), (z["caudal_c"] / z["caudal_c_usual"]).median()

# ---------------------------------------------------------------- 6. Salud de los sensores
# En CA13 y CA23 la cota viene vacía: la suma de subidas y bajadas da cero en todos sus viajes.
t["horas"] = (t["llega_descarga"] - t["sale_cargado"]).dt.total_seconds() / 3600
util = (t["comb_c"] > 0) & (t["caudal_c"] > 0) & (t["n_c"] >= 20) & (t["horas"] > 0.05)
t["contador_vs_caudal"] = (t["comb_c"] / t["horas"] / t["caudal_c"]).where(util)
con = t["n_c"] > 1
TABLAS["salud_sensores"] = t.assign(
    sin_registros=(t["n_c"] == 0) & (t["n_v"] == 0), sin_registros_cargado=t["n_c"] == 0,
    sin_altura=((t["sube_c"] == 0) & (t["baja_c"] == 0)).where(con).astype(float),
    caudal_en_cero=(t["caudal_c"] == 0).where(con).astype(float),
    contador_sin_avance=(t["comb_c"] == 0).where(con).astype(float),
).groupby("camion").agg(viajes=("ciclo_id", "size"), sin_registros=("sin_registros", "mean"),
                        sin_registros_cargado=("sin_registros_cargado", "mean"), sin_altura=("sin_altura", "mean"),
                        caudal_en_cero=("caudal_en_cero", "mean"), contador_sin_avance=("contador_sin_avance", "mean"),
                        contador_vs_caudal=("contador_vs_caudal", "median")).reset_index()

# En las demás palas, ¿la carga medida depende del recorrido?
q = t[(t["toneladas_reales"] > 100) & (t["pala"] != "FR01") & (t["n_c"] >= 15)]
TABLAS["otras_palas_por_distancia"] = dist = q.assign(
    distancia_m=pd.cut(q["dist_c"], [0, 1300, 2000, 3000, 4000, 6000, 10000]).astype(str)).groupby("distancia_m").agg(
    viajes=("ciclo_id", "size"), carga_media=("toneladas_reales", "mean")).reset_index().sort_values(
    "distancia_m", key=lambda s: s.str.extract(r"(\d+)", expand=False).astype(int))
R["otras_palas_carga_min"], R["otras_palas_carga_max"] = dist["carga_media"].min(), dist["carga_media"].max()

# ---------------------------------------------------------------- 7. Alertas del mes
al = revisar(d)
R["contador_maximo_gal"], R["contador_viajes_sobre_100_gal"] = t["comb_c"].max(), int((t["comb_c"] > 100).sum())
R["alertas"] = al["alerta"].value_counts().to_dict()
R["subcarga_en_fr01"] = int(((al["alerta"] == "SUBCARGA") & (al["pala"] == "FR01")).sum())
R["fuente_peso"] = d["fuente_peso"].value_counts().to_dict()
R["total_confiable"] = d["peso_confiable"].sum()

# ---------------------------------------------------------------- 8. Viajes que se hicieron y no están anotados
telemetria = dict(list(pd.read_csv(RAIZ / "datos/telemetria.csv").groupby("camion")))
cifras, tablas, detenciones, _ = registro.analizar(d, telemetria)
R.update(cifras)
TABLAS.update(tablas)

# ---------------------------------------------------------------- 9. Otras pistas que no llevaron a nada nuevo
o = d[d["operador"].notna()].sort_values(["operador", "llega_carguio"])
nueva = (o["operador"] != o["operador"].shift()) | (o["llega_carguio"] - o["fin"].shift() > pd.Timedelta(hours=2))
j = o.groupby(nueva.cumsum()).agg(ini=("llega_carguio", "min"), fin=("fin", "max"))
R["jornada_mas_larga_h"] = (j["fin"] - j["ini"]).dt.total_seconds().max() / 3600
tipo_ = lambda s: np.select([s.str.contains("OXI"), s.str.contains("SUL")], ["óxido", "sulfuro"], default="")
de, a_ = tipo_(d["carguio"].fillna("")), tipo_(d["descarga"])
R["stock_a_destino_del_otro_mineral"] = int(((de != "") & (a_ != "") & (de != a_)).sum())
R["stock_a_destino_comparables"] = int(((de != "") & (a_ != "")).sum())
# Regresos que tardan 10 minutos más que lo usual en su ruta sin cambio de operador: ¿dónde paran?
o = d.sort_values(["camion", "llega_carguio"])
sig = o.groupby("camion")[["operador", "frente"]].shift(-1)
o["min"] = (o["fin"] - o["sale_vacio"]).dt.total_seconds() / 60
largo = o["min"] - o.groupby([o["descarga"], sig["frente"]])["min"].transform("median") > 10
o = o[largo & (o["operador"] == sig["operador"])]
R["regresos_largos_sin_relevo"] = len(o)
mayor = []
for c_, a, b_ in zip(o["camion"], registro.segundos(o["sale_vacio"]), registro.segundos(o["fin"])):
    g = detenciones[(detenciones["camion"] == c_) & (detenciones["desde"] >= a) & (detenciones["desde"] < b_)]
    if len(g) and (g["hasta"] - g["desde"]).max() >= 300:
        mayor.append(g.loc[(g["hasta"] - g["desde"]).idxmax(), ["x", "y"]].to_numpy(float))
mayor = np.array(mayor)
cerca, sitios = np.hypot(*(mayor[:, None] - mayor[None]).transpose(2, 0, 1)) < 120, []
libre = np.ones(len(mayor), bool)
while len(sitios) < 7:  # los siete lugares con más paradas
    k = (cerca & libre).sum(1).argmax()
    sitios.append(int((cerca[k] & libre).sum()))
    libre &= ~cerca[k]
R["regresos_largos_con_parada"], R["regresos_largos_en_7_sitios"] = len(mayor), sum(sitios)


def limpiar(x):
    if isinstance(x, dict):
        return {k: limpiar(v) for k, v in x.items()}
    return round(float(x), 4) if isinstance(x, (float, np.floating)) else x.item() if isinstance(x, np.generic) else x


out = RAIZ / "resultados"
out.mkdir(exist_ok=True)
for nombre, tabla in TABLAS.items():
    tabla.round(4).to_csv(out / f"{nombre}.csv", index=False)
texto = json.dumps(limpiar(R), indent=2, ensure_ascii=False)
(out / "resumen.json").write_text(texto + "\n", encoding="utf-8")
print(texto)
for nombre, tabla in TABLAS.items():
    if nombre != "barrido_constante":
        print(f"\n{nombre}\n{tabla.round(3).to_string(index=False)}")
