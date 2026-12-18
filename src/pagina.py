"""Genera docs/index.html con los agregados de resultados/.

Uso: python src/pagina.py   (después de analisis.py)
"""
import json
import re
import sys

import pandas as pd

from comun import RAIZ

if not (RAIZ / "resultados/resumen.json").exists():
    sys.exit("Falta resultados/resumen.json. Corre antes python src/analisis.py.")

r = json.loads((RAIZ / "resultados/resumen.json").read_text(encoding="utf-8"))
tabla = lambda n: pd.read_csv(RAIZ / f"resultados/{n}.csv")
prueba = tabla("prueba_telemetria")
prueba = prueba[prueba["peso_usado"] == "toneladas_reales"].drop(columns=["peso_usado", "p_permutacion"])
barrido = tabla("barrido_constante")
palas = tabla("palas")
noche = tabla("noche_sin_viajes")
datos = dict(
    bandas=tabla("bandas").to_dict("records"), palas=palas.to_dict("records"), prueba=prueba.to_dict("records"),
    barrido=dict(desde=float(barrido["constante"].iloc[0]), y=(barrido["coincidencia"] * 100).round(2).tolist(),
                 segunda=round(r["segunda_mejor_coincidencia"] * 100, 1)),
    histo=[dict(desde=int(h["desde_t"]), alto=int(h["cota 745 o más"]), bajo=int(h["cota menor a 745"])) for h in tabla("fr01_histograma").to_dict("records")],
    undia=[dict(nombre=f"{cuando}: {int(h['viajes'])} viajes a un botadero {'alto' if 'más' in h['destino'] else 'bajo'}", carga=h["carga_media"], alto="más" in h["destino"])
           for cuando, h in zip(["Primero", "Luego", "Al final"], tabla("fr01_un_dia").to_dict("records"))],
    noche=[dict(d=f"{h.day} sep", h=h.hour, v=int(v), km=round(k, 1)) for h, v, k in zip(pd.to_datetime(noche["hora"]), noche["viajes_anotados"], noche["km"])],
    nochekm=round(r["noche_km"]), liv=r["fr01_livianos"], lle=r["fr01_llenos"])
destino = tabla("fr01_por_destino").set_index("destino")["proporcion"]
falta = tabla("viajes_sin_anotar").set_index("motivo")["viajes"]
tandas = tabla("fr01_tandas").set_index("destino").loc["cota 745 o más"]
textos = {
    "TALT": str(int(tandas.sum())), "TALTL": str(int(tandas["liviana"])), "TALTF": str(int(tandas["llena"])),
    "EXACTA": f"{r['coincidencia_exacta']*100:.1f}%", "SEGUNDA": f"{r['segunda_mejor_coincidencia']*100:.1f}%",
    "NCONST": f"{r['constantes_probadas']:,}", "NVAL": f"{r['tercer_decimal_4']:,}", "MED": f"{r['diferencia_mediana_t']:.1f}",
    "FR": f"{r['fr01_real']:.1f}", "FRN": str(r["fr01_livianos"] + r["fr01_llenos"]), "LIV": str(r["fr01_livianos"]), "LIVT": f"{r['fr01_liviano_t']:.0f}",
    "LLE": str(r["fr01_llenos"]), "LLET": f"{r['fr01_lleno_t']:.0f}", "OTRB": str(r["otras_bajo_umbral"]), "OTRN": f"{r['otras_viajes']:,}",
    "PALTO": f"{destino['cota 745 o más']*100:.0f}%", "PBAJO": f"{destino['cota menor a 745']*100:.0f}%",
    "TAN": str(r["fr01_tandas"]), "TANP": str(r["fr01_tandas_puras"]), "TANA": f"{r['fr01_tandas_puras_azar']:.0f}",
    "CTRL": str(r["fr01_control_dias"]), "CTRLO": f"{r['fr01_control_otras']:.0f}", "EVI": f"{r['fr01_viajes_evitables']:.0f}",
    "SITIO": f"{r['fr01_sitio_m']:.0f}", "SITION": f"{r['fr01_sitio_normal_m']:.0f}", "MINL": f"{r['fr01_parada_liviano_min']:.1f}", "MINF": f"{r['fr01_parada_lleno_min']:.1f}",
    "HORA": str(r["fr01_hora_casos"]), "HORAL": str(r["fr01_hora_alto_liviano"]), "HORAT": f"{-r['fr01_hora_dif_t']:.0f}", "HORAO": str(r["otras_hora_casos"]), "HORAOT": f"{r['otras_hora_dif_t']:.0f}", "VAR": str(r["variantes"]),
    "DIF": f"{r['diferencia_t']:,.0f}", "PCT": f"{r['diferencia_pct']:.1f}%", "CHA": f"{r['chancadora_dif_t']:,.0f}",
    "SIN": str(r["alertas"]["SIN_PESO"]), "CORTES": str(r["cortes"]), "FALTAN": str(r["sin_anotar_viajes"]), "FALTAT": f"{round(r['sin_anotar_t'], -3):,.0f}",
    "FNOCHE": str(falta["la noche sin registro"]), "FPARADA": str(falta["antes de una parada larga"]), "FALTAP": f"{r['sin_anotar_pct']:.1f}%", "NHORAS": str(r["noche_horas_sin_viajes"]), "CMAX": f"{r['ciclo_mas_largo_min']:.2f}", "CMIN": f"{r['corte_mas_corto_min']:.2f}",
    "RECP": f"{r['reconstruccion_recuperados'] / r['reconstruccion_anotados'] * 100:.0f}%", "RECN": f"{r['reconstruccion_anotados']:,}", "RECX": str(r["reconstruccion_de_mas"]),
    "NUMN": f"{r['numeros_noche']:,}", "NUMU": f"{round(r['numeros_noche_normal'], -2):.0f}",
}
html = (RAIZ / "src/plantilla.html").read_text(encoding="utf-8")
for k, v in textos.items():
    html = html.replace(f"%{k}%", v)
html = html.replace("/*DATOS*/", json.dumps(datos, ensure_ascii=False))
pendientes = re.findall(r"%[A-Z]+%", html)
if pendientes:
    sys.exit(f"Quedaron textos sin llenar: {pendientes}")
(RAIZ / "docs").mkdir(exist_ok=True)
(RAIZ / "docs/index.html").write_text(html, encoding="utf-8")
print("docs/index.html listo")
