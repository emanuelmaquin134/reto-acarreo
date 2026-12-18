"""Alerta de pesos sospechosos y de viajes sin anotar.

Uso:
    python src/alerta.py datos/ciclos.csv                     # todo el archivo
    python src/alerta.py datos/ciclos.csv --dia 2026-08-30    # un solo día

Deja en salida/ la lista de viajes por revisar (alertas.csv) y un resumen (resumen.md).

Código de salida, para usarlo en una tarea programada:
    0  la columna `toneladas` sube con la carga
    1  la columna `toneladas` sigue invertida
    2  no se pudo revisar (no hay archivo o no hay viajes ese día)
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

from comun import CONSTANTE, PESO_MINIMO, SUBCARGA, cargar_ciclos, spearman

ACCION = {
    "SUBCARGA": "Jefe de guardia: revisar el llenado con el operador de la pala",
    "SIN_PESO": "Instrumentación: revisar el sistema de pesaje del camión",
    "TONELADAS_EN_MAXIMO": "Sistemas: `toneladas` marcó 234.954 porque la fórmula recibió un peso de cero",
    "FALTA_UN_VIAJE": "Sistemas: después de este viaje el registro se corta. Buscar en el origen lo que sigue",
}


def revisar(d):
    """Devuelve una fila por cada viaje que alguien debe mirar."""
    real = d["toneladas_reales"]
    reglas = {
        "SUBCARGA": real.between(PESO_MINIMO, SUBCARGA, inclusive="left"),
        "SIN_PESO": real.isna() | (real < PESO_MINIMO),
        "TONELADAS_EN_MAXIMO": (d["toneladas"] - CONSTANTE).abs() < 0.005,
        "FALTA_UN_VIAJE": d["sin_registro_h"] > 0,
    }
    cols = ["ciclo_id", "llega_carguio", "turno", "camion", "pala", "descarga", "toneladas",
            "toneladas_reales", "peso_confiable", "fuente_peso", "fin", "sin_registro_h"]
    partes = [d.loc[m, cols].assign(alerta=k, accion=ACCION[k]) for k, m in reglas.items()]
    return pd.concat(partes).sort_values(["llega_carguio", "alerta"])


def correlacion(d):
    """Spearman entre las dos columnas. Debería ser positiva."""
    v = d[(d["toneladas_reales"] > 100) & d["toneladas"].notna()]
    return spearman(v) if len(v) >= 20 else float("nan")


def resumir(d, al, rho, periodo):
    estado = "sin datos suficientes" if pd.isna(rho) else (
        "**INVERTIDA**: debería ser positiva" if rho < 0 else "normal")
    lineas = [f"# Viajes por revisar: {periodo}", "",
              f"- Viajes revisados: {len(d):,}",
              f"- Producción según `toneladas`: {d['toneladas'].sum():,.0f} t",
              f"- Producción con peso confiable: {d['peso_confiable'].sum():,.0f} t",
              f"- Correlación entre las dos columnas: {rho:.2f} ({estado})", "",
              "| Alerta | Viajes | Quién actúa |", "|---|---|---|"]
    lineas += [f"| {k} | {(al['alerta'] == k).sum()} | {v} |" for k, v in ACCION.items()]
    sub = al[al["alerta"] == "SUBCARGA"]
    if len(sub):
        donde = (sub.groupby(["pala", "descarga"])["toneladas_reales"].agg(["size", "mean"])
                 .sort_values("size", ascending=False).head(5))
        lineas += ["", "Dónde se concentra la subcarga:", "",
                   "| Pala | Destino | Viajes | Carga media |", "|---|---|---|---|"]
        lineas += [f"| {p} | {q} | {f['size']:.0f} | {f['mean']:.0f} t |" for (p, q), f in donde.iterrows()]
    cortes = al[al["alerta"] == "FALTA_UN_VIAJE"].nlargest(6, "sin_registro_h")
    if len(cortes):
        lineas += ["", "Los cortes más largos del registro:", "",
                   "| Camión | Desde | Horas sin viajes |", "|---|---|---|"]
        lineas += [f"| {c} | {f:%Y-%m-%d %H:%M} | {h:.1f} |" for c, f, h in zip(cortes["camion"], cortes["fin"], cortes["sin_registro_h"])]
    return "\n".join(lineas) + "\n"


def salir(mensaje):
    print(mensaje, file=sys.stderr)
    sys.exit(2)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("ciclos", help="ruta de ciclos.csv")
    p.add_argument("--dia", help="AAAA-MM-DD")
    p.add_argument("--salida", default="salida")
    a = p.parse_args()

    if not Path(a.ciclos).exists():
        salir(f"No encuentro {a.ciclos}. Genera los datos con sql/01_extraer.sql.")
    d = cargar_ciclos(a.ciclos)
    if a.dia:
        d = d[d["llega_carguio"].dt.date == pd.Timestamp(a.dia).date()]
    if d.empty:
        salir(f"No hay viajes el {a.dia}.")

    al, rho = revisar(d), correlacion(d)
    salida = Path(a.salida)
    salida.mkdir(parents=True, exist_ok=True)
    al.to_csv(salida / "alertas.csv", index=False, encoding="utf-8-sig")  # utf-8-sig: Excel lee bien las tildes
    texto = resumir(d, al, rho, a.dia or "todo el periodo")
    (salida / "resumen.md").write_text(texto, encoding="utf-8")
    print(texto)
    sys.exit(1 if rho < 0 else 0)


if __name__ == "__main__":
    main()
