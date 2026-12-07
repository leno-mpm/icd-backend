"""Port de `Notebook/ICD_v1/5.TOPSIS_Ranking.ipynb` — mismo metodo
(Hwang & Yoon, 1981), misma formula de ICD, mismo criterio de "un solo
TOPSIS sobre todas las filas a la vez" (ver docstring de ese notebook para
el porque). Reutiliza los pesos AHP YA calculados en ICD_v1
(`pesos_ahp.csv` / `pesos_ahp_escenarios.csv`, basados en literatura — ver
`Notebook/ICD_v1/4.AHP_Pesos.ipynb`), porque los pesos de los criterios no
dependen de si los datos de entrada son reales o sinteticos.
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from preguntas import CRITERIOS_LIKERT

logger = logging.getLogger(__name__)

# Mismo orden/criterios que ICD_v1 notebook 5
CRITERIO_ICU = "Indice_Cualitativo_ICU"
CRITERIOS = [CRITERIO_ICU] + CRITERIOS_LIKERT
TIPO_CRITERIO = {c: "beneficio" for c in CRITERIOS}  # todos son "mas alto = mejor"


def ejecutar_topsis(df: pd.DataFrame, criterios: list[str], pesos: dict[str, float],
                     tipo_criterio: dict[str, str] = TIPO_CRITERIO) -> pd.DataFrame:
    """Identico al `ejecutar_topsis` de ICD_v1 notebook 5."""
    suma_pesos = sum(pesos[c] for c in criterios)
    if abs(suma_pesos - 1) > 1e-6:
        logger.warning("Los pesos no suman 1 (suma=%.4f). Se usan tal cual, sin renormalizar.",
                       suma_pesos)

    X = df[criterios].to_numpy(dtype=float)

    normas = np.sqrt((X ** 2).sum(axis=0))
    normas[normas == 0] = 1.0
    R = X / normas

    w = np.array([pesos[c] for c in criterios])
    V = R * w

    ideal_pos = np.empty(len(criterios))
    ideal_neg = np.empty(len(criterios))
    for j, c in enumerate(criterios):
        if tipo_criterio[c] == "beneficio":
            ideal_pos[j], ideal_neg[j] = V[:, j].max(), V[:, j].min()
        else:
            ideal_pos[j], ideal_neg[j] = V[:, j].min(), V[:, j].max()

    dist_pos = np.sqrt(((V - ideal_pos) ** 2).sum(axis=1))
    dist_neg = np.sqrt(((V - ideal_neg) ** 2).sum(axis=1))

    resultado = df.copy()
    resultado["dist_ideal_positivo"] = dist_pos
    resultado["dist_ideal_negativo"] = dist_neg
    resultado["ICD"] = dist_neg / (dist_pos + dist_neg)

    resultado = resultado.sort_values("ICD", ascending=False).reset_index(drop=True)
    resultado["ranking"] = resultado.index + 1
    return resultado


def cargar_pesos_ahp(archivo_pesos_base: str, archivo_pesos_escenarios: str | None = None):
    df_pesos_base = pd.read_csv(archivo_pesos_base, encoding="utf-8")
    pesos_base = df_pesos_base.set_index("criterio")["peso"].to_dict()
    faltan = [c for c in CRITERIOS if c not in pesos_base]
    if faltan:
        raise KeyError(f"Faltan pesos AHP para: {faltan}")

    df_pesos_escenarios = None
    if archivo_pesos_escenarios:
        df_pesos_escenarios = pd.read_csv(archivo_pesos_escenarios, encoding="utf-8")
    return pesos_base, df_pesos_escenarios


def calcular_ranking(matriz_decision: list[dict], archivo_pesos_base: str,
                      archivo_pesos_escenarios: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame | None]:
    """`matriz_decision` = salida de
    `icu_topsis.construir_matriz.construir_matriz_decision` (lista de dicts
    con 'docente', 'materia', 'periodo' + los 6 criterios). Devuelve
    (ranking_df, sensibilidad_df | None)."""
    df_matriz = pd.DataFrame(matriz_decision)
    faltan = [c for c in CRITERIOS if c not in df_matriz.columns]
    if faltan:
        raise KeyError(f"Faltan columnas en la matriz de decision: {faltan}")

    pesos_base, df_pesos_escenarios = cargar_pesos_ahp(archivo_pesos_base, archivo_pesos_escenarios)

    df_ranking = ejecutar_topsis(df_matriz, CRITERIOS, pesos_base)
    columnas_salida = ["ranking", "docente", "materia", "periodo", "ICD"] + CRITERIOS + \
        ["dist_ideal_positivo", "dist_ideal_negativo"]
    df_ranking = df_ranking[columnas_salida]

    if df_pesos_escenarios is None:
        return df_ranking, None

    columnas_escenario = [c for c in df_pesos_escenarios.columns if c != "criterio"]
    tabla_comparativa = df_matriz[["docente", "materia", "periodo"]].copy()
    for escenario in columnas_escenario:
        pesos_escenario = df_pesos_escenarios.set_index("criterio")[escenario].to_dict()
        resultado_escenario = ejecutar_topsis(df_matriz, CRITERIOS, pesos_escenario)
        resultado_escenario = resultado_escenario.set_index(["docente", "materia", "periodo"])
        tabla_comparativa = tabla_comparativa.merge(
            resultado_escenario[["ICD", "ranking"]].rename(
                columns={"ICD": f"ICD_{escenario}", "ranking": f"ranking_{escenario}"}),
            on=["docente", "materia", "periodo"], how="left",
        )
    if "ranking_base_ahp" in tabla_comparativa.columns:
        tabla_comparativa = tabla_comparativa.sort_values("ranking_base_ahp").reset_index(drop=True)

    return df_ranking, tabla_comparativa
