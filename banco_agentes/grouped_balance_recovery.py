"""Recupera la comparación mensual autorizada cuando Gemini devuelve 503."""

import math
import re

from .catalog import normalize
from .charts import chart_for_results
from .governance import SESSION, authorize, request_denial
from .presentation import month_text
from .response_layout import PresentationChoice, explicit_format


PRODUCTS = ("CHEQUES", "TDC", "AHORRO")
MONTHS = tuple(f"2026-{month:02d}" for month in range(1, 7))


def matching_results(turn):
    for result in turn.results:
        if (result.get("agent") != "data_analytics" or result.get("status") not in {"ok", "partial"}
                or result.get("sql_executed") is not True or result.get("scope") != "global"):
            continue
        plan = result["plan"]
        rows = result.get("series_rows", [])
        if (plan["conjunto"] == "saldos" and plan["metrica"] == "total" and plan["campo"] == "saldo_mes"
                and plan["desde"] == MONTHS[0] and plan["hasta"] == MONTHS[-1]
                and not any(plan.get(key) for key in ("persona", "segmento", "codigo"))
                and rows and all(row["producto"] in PRODUCTS for row in rows)):
            yield result


def missing_balances(results):
    covered = {
        (row["producto"], row["mes"])
        for result in results
        for row, original in zip(result["series_rows"], result["rows"], strict=True)
        if row["valor"] is not None and math.isfinite(float(row["valor"]))
        and original.get("observados") == original.get("filas")
    }
    return {product: months for product in PRODUCTS
            if (months := [month for month in MONTHS if (product, month) not in covered])}


def recover_grouped_balances(turn, question, error):
    if getattr(error, "code", None) != 503 or turn.variation or SESSION.get().profile != "Analista":
        return False
    text = normalize(question)
    if (explicit_format(question) != "grafica" or not re.search(r"\bbarras agrupadas\b", text)
            or not all(re.search(rf"\b{product.lower()}\b", text) for product in PRODUCTS)
            or not re.search(r"\b(?:enero|2026-01)\b.*\b(?:junio de 2026|2026-06)\b", text)):
        return False
    failure = next((entry for entry in reversed(turn.trace.records)
                    if entry["event"] == "model_call" and entry.get("status") == "failed"), {})
    agent = failure.get("agent")
    if (failure.get("provider") != "gemini" or failure.get("error_code") != 503
            or (agent != "data_analytics" and not (agent == "orquestador" and turn.charts))):
        return False
    if turn.catalog_denial or request_denial() or authorize("aggregate_balance"):
        return False

    candidates = list(matching_results(turn))
    saved = next((chart for chart in turn.charts if chart["type"] == "barras"), None)
    if saved and set(saved["result_ids"]) == {r["id"] for r in candidates}:
        by_id = {r["id"]: r for r in candidates}
        candidates = [by_id[key] for key in saved["result_ids"]]
    missing = missing_balances(candidates)
    strategy = "evidencia_incompleta"
    if missing:
        turn.charts.clear()
        turn.chart_issues[:] = ["Faltan saldos verificados para la gráfica. " + ". ".join(
            f"{product}: {', '.join(map(month_text, months))}" for product, months in missing.items()) + "."]
    else:
        try:
            keep_saved = saved is not None and chart_for_results(candidates, "barras") == saved
        except ValueError:
            keep_saved = False
        if keep_saved:
            turn.charts[:] = [saved]
            turn.chart_issues.clear()
            strategy = "grafica_guardada"
        else:
            turn.charts.clear()
            turn.chart_issues.clear()
            prepared = turn.prepare_chart(candidates, "barras")
            strategy = "grafica_desde_sql" if prepared["status"] == "chart" else "evidencia_incompatible"

    result_ids = [r["id"] for r in candidates] if turn.charts else []
    turn.selected_presentation_results = candidates if turn.charts else []
    turn.presentation_choice = PresentationChoice(formato="grafica", resultados=result_ids, tipo_grafica="barras")
    turn.trace.records.append({"event": "grouped_chart_recovery", "agent": agent, "error_code": 503,
                               "strategy": strategy, "result_ids": result_ids, "missing": missing,
                               "sql_executed": False})
    return True
