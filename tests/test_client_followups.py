"""Reproduce los seguimientos de los hilos de Cliente con dobles de ADK y PostgreSQL."""

import json
import tempfile
import unittest
from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path
from typing import ClassVar
from unittest.mock import patch

from fastapi.testclient import TestClient
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from banco_agentes.auth import password_record
from banco_agentes.documents import DocumentStore
from banco_agentes.governance import AUDIT, REQUEST, request_denial
from banco_agentes.providers import ModelCallError
from banco_agentes.web import create_app

from test_client_isolation import ACCOUNTS, MOVEMENTS, ScopedConnection


INVENTARIO = "¿Cuáles son mis cuentas y cuál es el saldo a favor o la deuda de cada una al último corte?"
COMPARACION = "Compara en una gráfica de barras el saldo a favor de mis cuentas de CHEQUES y AHORRO al último corte."
MENSUAL = ("Muéstrame mis compras con tarjeta de crédito por mes, de febrero a junio de 2026, "
           "en una gráfica de barras. ¿En qué mes gasté más?")
LINEA = "Muéstrame lo anterior en una gráfica de línea."
LINEA_PARAFRASIS = "Ahora muéstrame lo anterior pero en una gráfica de línea."
TRIMESTRAL = "Ahora agrúpalas por trimestre calendario y muéstralas en barras."
ANUAL = "Ahora muéstrame el total anual de esas mismas compras para el mismo período."
GRAFICA_FALLIDA = "Grafica las compras por trimestre."
BARRAS_PARAFRASIS = "Hazme una gráfica de barras del saldo a favor de mis cuentas de AHORRO y CHEQUES al cierre más reciente."
BARRAS_8011 = "Hazme una gráfica de barras con el saldo a favor de AHORRO y CHEQUES al cierre más reciente."
TRIMESTRE_PARAFRASIS = "Agrupa esas compras por trimestre calendario y grafícalas en barras."
ANUAL_PARAFRASIS = "Dame el total anual de las compras que acabas de mostrar, sin cambiar el intervalo."
ANUAL_ABRIL_MAYO = "Ahora muéstrame el total anual de esas mismas compras para el mismo período de abril a mayo de 2026."
PRODUCTOS_JUNIO = "Grafica en barras el saldo a favor de AHORRO y TDC al corte de junio de 2026."
PRODUCTOS_SALDO_TOTAL = "Grafica en barras el saldo total de mis cuentas de AHORRO y TDC al cierre de junio de 2026."
BARRAS_NUMERADA = "6. Compara en gráfica de barras el saldo a favor de mis cuentas de AHORRO y CHEQUES al último corte."
ANUAL_SIN_TRIMESTRE = "Dame el acumulado anual de esas compras en el mismo período."
CORTE_SIN_INVENTARIO = "Grafica en barras el saldo a favor de AHORRO en el corte de mayo de 2026."
COMPRA_ABRIL_MAYO = "Dame mis compras por mes de abril a mayo de 2026."
PERIODO_SIN_EVIDENCIA = "Total anual de esas compras incluyendo enero a junio de 2026."
PERIODO_AMBIGUO = "Quiero el total anual de las compras que vimos."
PERIODO_AMBIGUO_PROPIO = "Quiero el total anual de mis compras que vimos."
REFERENCIA_EXPLICITA = "Dame el total de mis compras del primer desglose mensual, el de febrero a junio."
REFERENCIA_AJENA = "Agrupa el resultado R999 de compras propias por año."
GRAFICA_ID_INCORRECTO = "Presenta las compras por trimestre y muéstralas con barras."
IMPORTES = ["1029.11", "1059.98", "1083.30", "1107.14", "1131.49"]
TRIMESTRES = ["T1 2026 (parcial, febrero a marzo)", "T2 2026 (abril a junio)"]


class ReplayModel(BaseLlm):
    agent: str
    repeated_inventory_id: str = ""
    fail_after: str = ""
    emitted: ClassVar[list] = []

    async def generate_content_async(self, llm_request, stream=False):
        question = REQUEST.get()

        def call(name, **args):
            if self.agent == "orquestador":
                self.emitted.append((question, name, args))
            return types.Part(function_call=types.FunctionCall(name=name, args=args))

        def final(ids=(), mode="auto", answer=""):
            return types.Part(text=json.dumps({
                "presentacion": {"formato": mode, "resultados": list(ids)},
                "respuesta": answer,
            }))

        response = next((part.function_response for part in llm_request.contents[-1].parts
                         if part.function_response), None)
        if self.agent == "orquestador" and self.fail_after == (response.name if response else "inicio"):
            AUDIT.get().records.append({"event": "model_call", "agent": self.agent, "provider": "gemini",
                                       "model": self.model, "status": "failed", "error_code": 503})
            error = ModelCallError("Gemini ServerError simulado")
            error.code = 503
            raise error
        products = {
            COMPARACION: (["CHEQUES", "AHORRO"], "ultimo"),
            BARRAS_PARAFRASIS: (["AHORRO", "CHEQUES"], "ultimo"),
            PRODUCTOS_JUNIO: (["AHORRO", "TDC"], "2026-06"),
            BARRAS_NUMERADA: (["AHORRO", "CHEQUES"], "ultimo"),
            CORTE_SIN_INVENTARIO: (["AHORRO"], "2026-05"),
        }
        regroup = {
            TRIMESTRAL: ("trimestre", "", ""),
            TRIMESTRE_PARAFRASIS: ("trimestre", "", ""),
            ANUAL: ("anio", "", ""),
            ANUAL_PARAFRASIS: ("anio", "", ""),
            ANUAL_SIN_TRIMESTRE: ("anio", "", ""),
            ANUAL_ABRIL_MAYO: ("anio", "", "2026-04/2026-05"),
            PERIODO_SIN_EVIDENCIA: ("anio", "", "2026-01/2026-06"),
            PERIODO_AMBIGUO: ("anio", "", ""),
            PERIODO_AMBIGUO_PROPIO: ("anio", "", ""),
            REFERENCIA_EXPLICITA: ("anio", "R1", ""),
            REFERENCIA_AJENA: ("anio", "R999", ""),
            GRAFICA_ID_INCORRECTO: ("mes", "", ""),
        }
        if self.agent == "data_analytics":
            if response is not None:
                part = final()
            elif question == INVENTARIO:
                part = call("mis_cuentas")
            else:
                period = "2026-04/2026-05" if question == COMPRA_ABRIL_MAYO else "2026-02/2026-06"
                part = call("mis_gastos_por_mes", periodo=period)
        elif response is None:
            if question == INVENTARIO and self.repeated_inventory_id:
                part = call("proyectar_saldos_propios", productos=["CHEQUES", "AHORRO", "TDC", "C_PERSONAL"],
                            corte="ultimo", resultado_base="R1", metrica="saldo_a_favor")
            elif question == BARRAS_8011:
                part = call("proyectar_saldos_propios", productos=["AHORRO", "CHEQUES"],
                            corte="ultimo", resultado_base="R2", metrica="saldo_a_favor")
            elif question == PRODUCTOS_SALDO_TOTAL:
                part = call("proyectar_saldos_propios", productos=["AHORRO", "TDC"],
                            corte="2026-06", metrica="saldo_total")
            elif question in products:
                names, cutoff = products[question]
                part = call("proyectar_saldos_propios", productos=names, corte=cutoff)
            elif question in regroup and (not request_denial() or "agrupar_compras_propias" in {
                declaration.name for tool in llm_request.config.tools or ()
                for declaration in tool.function_declarations or ()
            }):
                grouping, base, period = regroup[question]
                part = call("agrupar_compras_propias", agrupacion=grouping, resultado_base=base, periodo=period)
            elif request_denial():
                part = call("explicar_politica_sesion")
            elif question in (LINEA, LINEA_PARAFRASIS):
                part = call("preparar_grafica", resultados=["R1"], tipo="linea")
            elif question == GRAFICA_FALLIDA:
                part = call("preparar_grafica", resultados=["R1"], tipo="barras")
            else:
                part = call("data_analytics", request=question)
        elif response.name == "proyectar_saldos_propios":
            result_id = response.response.get("id")
            if question == INVENTARIO and self.repeated_inventory_id:
                part = final([self.repeated_inventory_id], "tabla")
            else:
                part = (call("preparar_grafica", resultados=[result_id], tipo="barras") if result_id
                        else final(answer=response.response["message"]))
        elif response.name == "agrupar_compras_propias":
            result_id = response.response.get("id")
            if not result_id:
                # El servidor debe usar la aclaración verificada aunque el doble diga otra cosa.
                part = final(answer="La agrupación está completa.")
            elif question in (TRIMESTRAL, TRIMESTRE_PARAFRASIS):
                part = call("preparar_grafica", resultados=[result_id], tipo="barras")
            elif question == GRAFICA_ID_INCORRECTO and tuple(response.response["plan"]["agrupar"]) == ("mes",):
                part = call("agrupar_compras_propias", agrupacion="trimestre")
            elif question == GRAFICA_ID_INCORRECTO:
                part = call("preparar_grafica", resultados=[f"R{int(result_id[1:]) - 1}"], tipo="barras")
            else:
                part = final([result_id], "tabla")
        elif response.name == "preparar_grafica":
            part = final(response.response.get("result_ids", []), "grafica",
                         "Los importes se muestran en la gráfica de barras.")
        elif response.name == "data_analytics":
            ids = [item["id"] for item in response.response.get("evidence", []) if "id" in item]
            if question == MENSUAL:
                part = call("preparar_grafica", resultados=ids, tipo="barras")
            else:
                part = final(ids)
        else:
            part = final()
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


class ClientFollowupTests(unittest.TestCase):
    def setUp(self):
        ReplayModel.emitted.clear()
        self.model_options = {}
        stack = ExitStack()
        self.addCleanup(stack.close)
        directory = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.audit = directory / "trace.jsonl"
        accounts = {
            101: [(1101, "CHEQUES", 20260630, Decimal("10048.02")),
                  (1102, "AHORRO", 20260630, Decimal("783.28")),
                  (1103, "TDC", 20260630, Decimal("57819.34")),
                  (1104, "C_PERSONAL", 20260630, Decimal("75874.54"))],
            202: [(2201, "CHEQUES", 20260630, Decimal("80000"))],
        }
        movements = {
            101: [(1103, "TDC", month, 400, Decimal(value))
                  for month, value in zip(range(202602, 202607), IMPORTES)]
                 + [(1103, "TDC", 202604, 300, Decimal("8000"))],
            202: [(2203, "TDC", 202604, 400, Decimal("9000"))],
        }
        stack.enter_context(patch.dict(ACCOUNTS, accounts, clear=True))
        stack.enter_context(patch.dict(MOVEMENTS, movements, clear=True))
        self.own_db = stack.enter_context(patch("banco_agentes.client_access.connect_client_socket",
                                               side_effect=lambda: ScopedConnection("banco_cliente")))
        self.global_db = stack.enter_context(patch("banco_agentes.plans.connect_readonly"))
        stack.enter_context(patch("banco_agentes.general_agents.create_model",
                                  side_effect=lambda agent, *a, **k: ReplayModel(model="doble", agent=agent,
                                                                                 **self.model_options)))
        users = {name: {"rol": "Cliente", "num_cte": customer, **password_record("prueba-fixture-cli01")}
                 for name, customer in (("cliente_a", 101), ("cliente_b", 202))}
        self.client = stack.enter_context(TestClient(
            create_app(users=users, audit_path=self.audit, document_store=DocumentStore(directory / "docs")),
            base_url="http://127.0.0.1"))
        self.client.post("/api/login", json={"username": "cliente_a", "password": "prueba-fixture-cli01"}).raise_for_status()

    def new_thread(self):
        return self.client.post("/api/conversations").raise_for_status().json()["conversation_id"]

    def send(self, thread, question):
        return self.client.post("/api/chat", json={"conversation_id": thread, "question": question})

    def ask(self, thread, question):
        return self.send(thread, question).raise_for_status().json()

    def trace(self, reply):
        return next(row["trace"] for row in map(json.loads, self.audit.read_text(encoding="utf-8").splitlines())
                    if row["trace_id"] == reply["trace_id"])

    def assert_hub_tools(self, question, reply, *expected):
        self.assertEqual([(tool, args) for prompt, tool, args in ReplayModel.emitted if prompt == question
                          and tool != "data_analytics"], list(expected))
        events = self.trace(reply)
        relevant = {name for name, _ in expected}
        timeline = [(e["event"], e["tool"], e.get("origin")) for e in events if e.get("tool") in relevant
                    and e["event"] in ("hub_tool_selected", "tool_started")]
        self.assertEqual(timeline, [event for name, _ in expected for event in (
            ("hub_tool_selected", name, "model_response"), ("tool_started", name, None))])
        self.assertFalse(any(e["event"] == "agent_started" and e["agent"] == "data_graph"
                             and e.get("execution") != "direct_tool" for e in events))
        return events

    def test_inventory_comparison_has_only_requested_balances(self):
        thread = self.new_thread()
        inventory = self.ask(thread, INVENTARIO)
        self.assertEqual(len(inventory["tables"][0]["rows"]), 4)
        self.assertEqual({r["producto"] for r in inventory["tables"][0]["rows"]},
                         {"CHEQUES", "AHORRO", "TDC", "C_PERSONAL"})
        reply = self.ask(thread, COMPARACION)
        self.assertEqual(len(reply["charts"]), 1)
        chart = reply["charts"][0]
        self.assertEqual((chart["type"], chart["period"]), ("barras", "2026-06"))
        self.assertEqual({p["label"]: p["y"] for p in chart["points"]},
                         {"CHEQUES": "10048.02", "AHORRO": "783.28"})
        self.assertEqual({s["name"] for s in chart["series"]}, {"CHEQUES", "AHORRO"})
        for text in ("CHEQUES", "AHORRO", "10,048.02", "783.28", "saldo a favor"):
            self.assertIn(text, reply["answer"])
        self.assertNotIn("C_PERSONAL", reply["answer"])
        self.assertNotIn("TDC", reply["answer"])
        events = self.assert_hub_tools(COMPARACION, reply,
            ("proyectar_saldos_propios", {"productos": ["CHEQUES", "AHORRO"], "corte": "ultimo"}),
            ("preparar_grafica", {"resultados": chart["result_ids"], "tipo": "barras"}))
        projection = next(e for e in events if e["event"] == "inventory_projection")
        self.assertEqual(projection["base_result_id"], inventory["presentation"]["result_ids"][0])
        self.assertEqual(chart["result_ids"], [projection["result_id"]])
        self.assertFalse(any(e.get("sql_executed") for e in events))
        self.assertEqual(self.own_db.call_count, 1)
        self.global_db.assert_not_called()

    def repeat_inventory_like_8011(self, selected_id="R1"):
        thread = self.new_thread()
        initial = self.ask(thread, INVENTARIO)
        self.model_options["repeated_inventory_id"] = selected_id
        repeated = self.ask(thread, INVENTARIO)
        self.model_options.clear()
        return thread, initial, repeated

    def test_8011_repeated_inventory_keeps_debts_and_graph_resolves_projection_origin(self):
        thread, initial, repeated = self.repeat_inventory_like_8011()
        self.assertEqual(repeated["presentation"]["result_ids"], ["R1"])
        self.assertEqual(repeated["tables"], initial["tables"])
        rows = repeated["tables"][0]["rows"]
        self.assertEqual({r["producto"]: (r["saldo_a_favor"], r["deuda"]) for r in rows}, {
            "CHEQUES": ("10,048.02", "Sin valor"), "AHORRO": ("783.28", "Sin valor"),
            "TDC": ("Sin valor", "57,819.34"), "C_PERSONAL": ("Sin valor", "75,874.54"),
        })
        self.assertTrue(all("cuenta" in row for row in rows))
        derived, = (e for e in self.trace(repeated) if e["event"] == "inventory_projection")
        self.assertEqual((derived["result_id"], derived["base_result_id"]), ("R2", "R1"))

        reply = self.ask(thread, BARRAS_8011)
        chart, = reply["charts"]
        self.assertEqual((chart["type"], chart["period"], chart["result_ids"]), ("barras", "2026-06", ["R3"]))
        self.assertEqual((chart["title"], chart["y_label"]), ("Saldo a favor", "Saldo a favor"))
        self.assertIn("saldo a favor", reply["answer"])
        self.assertNotIn("saldo total", reply["answer"])
        self.assertEqual({p["label"]: p["y"] for p in chart["points"]}, {"AHORRO": "783.28", "CHEQUES": "10048.02"})
        events = self.assert_hub_tools(BARRAS_8011, reply,
            ("proyectar_saldos_propios", {"productos": ["AHORRO", "CHEQUES"], "corte": "ultimo",
                                        "resultado_base": "R2", "metrica": "saldo_a_favor"}),
            ("preparar_grafica", {"resultados": ["R3"], "tipo": "barras"}))
        projection, = (e for e in events if e["event"] == "inventory_projection")
        self.assertEqual((projection["requested_base_id"], projection["base_result_id"]), ("R2", "R1"))
        self.assertFalse(any(e.get("sql_executed") for e in events))
        self.own_db.assert_called_once()
        self.global_db.assert_not_called()

    def test_unavailable_inventory_selection_does_not_display_the_projection(self):
        _, _, reply = self.repeat_inventory_like_8011(selected_id="R99")
        self.assertFalse(reply["tables"] or reply["charts"] or reply["presentation"]["result_ids"])
        self.assertIn("resultado elegido", reply["answer"])
        self.assertNotIn("10,048.02", reply["answer"])
        mismatch, = (e for e in self.trace(reply) if e["event"] == "presentation_result_unavailable")
        self.assertEqual(mismatch["missing_ids"], ["R99"])

    def test_projection_id_from_another_session_is_rejected_even_with_a_local_inventory(self):
        self.repeat_inventory_like_8011()
        self.client.post("/api/login", json={"username": "cliente_b",
                                            "password": "prueba-fixture-cli01"}).raise_for_status()
        other = self.new_thread()
        self.assertEqual(self.ask(other, INVENTARIO)["presentation"]["result_ids"], ["R1"])
        reply = self.ask(other, BARRAS_8011)
        self.assertIn("referencia", reply["answer"])
        self.assertNotIn("corte solicitado", reply["answer"])
        self.assertFalse(reply["tables"] or reply["charts"])
        events = self.assert_hub_tools(BARRAS_8011, reply,
            ("proyectar_saldos_propios", {"productos": ["AHORRO", "CHEQUES"], "corte": "ultimo",
                                        "resultado_base": "R2", "metrica": "saldo_a_favor"}))
        rejection, = (e for e in events if e["event"] == "inventory_reference_invalid")
        self.assertEqual(rejection["requested_id"], "R2")
        self.assertEqual(self.own_db.call_count, 2)

    def test_projection_cannot_replace_an_inventory_that_left_verified_memory(self):
        thread, _, _ = self.repeat_inventory_like_8011()
        for _ in range(4):
            self.assertTrue(self.ask(thread, COMPARACION)["charts"])
        reply = self.ask(thread, BARRAS_8011)
        self.assertFalse(reply["charts"])
        events = self.trace(reply)
        context, = (e for e in events if e["event"] == "context_snapshot")
        self.assertEqual([r["id"] for r in context["results"]], ["R2", "R3", "R4", "R5", "R6"])
        self.assertTrue(any(e["event"] == "inventory_reference_invalid" for e in events))
        self.own_db.assert_called_once()

    def test_client_provider_503_before_graph_keeps_the_error(self):
        thread, _, _ = self.repeat_inventory_like_8011()
        for stage in ("inicio", "proyectar_saldos_propios"):
            with self.subTest(stage=stage):
                self.model_options["fail_after"] = stage
                response = self.send(thread, BARRAS_8011)
                self.assertEqual(response.status_code, 503)
                events = self.trace(response.json())
                self.assertFalse(any(e["event"] in {"graph_requested", "client_chart_recovery"} for e in events))
                self.assertEqual(any(e["event"] == "inventory_projection" for e in events), stage != "inicio")

    def test_client_provider_503_after_graph_returns_the_verified_chart_and_sources(self):
        thread, _, _ = self.repeat_inventory_like_8011()
        self.model_options["fail_after"] = "preparar_grafica"
        reply = self.ask(thread, BARRAS_8011)
        chart, = reply["charts"]
        self.assertEqual((chart["source"], chart["result_ids"]), ("cliente.saldos", ["R3"]))
        self.assertEqual({p["label"]: p["y"] for p in chart["points"]}, {"AHORRO": "783.28", "CHEQUES": "10048.02"})
        self.assertTrue(chart["citations"])
        self.assertIn("Saldos de tus cuentas", {entry["label"] for entry in reply["sources"]})
        self.assertIn("783.28", reply["answer"])
        self.assertIn("10,048.02", reply["answer"])
        events = self.trace(reply)
        self.assertEqual([e["event"] for e in events if e["event"] in {
            "chart_prepared", "model_call", "client_chart_recovery"
        }], ["chart_prepared", "model_call", "client_chart_recovery"])
        self.own_db.assert_called_once()

    def test_client_provider_503_after_partial_chart_keeps_the_error(self):
        MOVEMENTS[101] = [row for row in MOVEMENTS[101] if row[2] != 202604]
        self.model_options["fail_after"] = "preparar_grafica"
        response = self.send(self.new_thread(), MENSUAL)
        self.assertEqual(response.status_code, 503)
        events = self.trace(response.json())
        prepared, = (e for e in events if e["event"] == "chart_prepared")
        self.assertIn(None, prepared["chart"]["series"][0]["y"])
        self.assertFalse(any(e["event"] == "client_chart_recovery" for e in events))

    def test_purchase_followups_keep_months_and_use_current_quarter_result(self):
        thread = self.new_thread()
        months = [f"2026-{month:02}" for month in range(2, 7)]
        for question, kind in ((MENSUAL, "barras"), (LINEA, "linea"), (LINEA_PARAFRASIS, "linea")):
            reply = self.ask(thread, question)
            chart = reply["charts"][0]
            self.assertEqual(chart["type"], kind)
            self.assertEqual(chart["series"][0]["x"], months)
            self.assertEqual(chart["series"][0]["y"], IMPORTES)
            self.assertIn("1,131.49", reply["answer"])
            events = self.assert_hub_tools(question, reply,
                ("preparar_grafica", {"resultados": ["R1"], "tipo": kind}))
            self.assertEqual(chart["result_ids"], ["R1"])
            self.assertEqual(reply["presentation"]["result_ids"], ["R1"])
            if kind == "linea":
                reused, = (e for e in events if e["event"] == "graph_results_reused")
                self.assertEqual(reused["result_ids"], ["R1"])
                self.assertFalse(reused["sql_executed"])
                self.assertFalse(any(e.get("sql_executed") for e in events))
                self.own_db.assert_called_once()
        reply = self.ask(thread, TRIMESTRAL)
        self.assertEqual(len(reply["charts"]), 1)
        chart = reply["charts"][0]
        self.assertEqual((chart["type"], chart["period"]), ("barras", "2026-02 a 2026-06"))
        self.assertEqual(chart["series"][0]["x"], TRIMESTRES)
        self.assertEqual(chart["series"][0]["y"], ["2089.09", "3321.93"])
        self.assertIn("2,089.09", reply["answer"])
        self.assertIn("3,321.93", reply["answer"])
        events = self.assert_hub_tools(TRIMESTRAL, reply,
            ("agrupar_compras_propias", {"agrupacion": "trimestre", "resultado_base": "", "periodo": ""}),
            ("preparar_grafica", {"resultados": chart["result_ids"], "tipo": "barras"}))
        plan = next(e for e in events if e["event"] == "validated_plan" and e.get("sql_executed"))
        request = next(e for e in events if e["event"] == "graph_requested")
        self.assertEqual(plan["plan"]["agrupar"], ["trimestre"])
        self.assertEqual(request["result_ids"], chart["result_ids"])
        self.assertEqual(chart["result_ids"], [plan["id"]])
        self.global_db.assert_not_called()

    def test_graph_history_is_local_to_the_authenticated_conversation(self):
        origin = self.new_thread()
        self.assertEqual(self.ask(origin, MENSUAL)["charts"][0]["result_ids"], ["R1"])

        other_thread = self.new_thread()
        reply = self.ask(other_thread, LINEA)
        self.assertFalse(reply["charts"] or reply["tables"])
        self.assertIn("resultados verificados", reply["answer"])
        self.assertFalse(any(e["event"] == "graph_results_reused" for e in self.trace(reply)))

        with TestClient(self.client.app, base_url="http://127.0.0.1") as other_client:
            other_client.post("/api/login", json={"username": "cliente_b",
                                                "password": "prueba-fixture-cli01"}).raise_for_status()
            response = other_client.post("/api/chat", json={"conversation_id": origin, "question": LINEA})
            self.assertEqual(response.status_code, 404)
            other_id = other_client.post("/api/conversations").raise_for_status().json()["conversation_id"]
            reply = other_client.post("/api/chat", json={"conversation_id": other_id,
                                                         "question": LINEA}).raise_for_status().json()
        self.assertFalse(reply["charts"] or reply["tables"])
        self.assertFalse(any(e["event"] == "graph_results_reused" for e in self.trace(reply)))
        self.own_db.assert_called_once()
        self.global_db.assert_not_called()

    def test_annual_uses_same_own_purchases_after_quarter(self):
        thread = self.new_thread()
        self.ask(thread, MENSUAL)
        self.ask(thread, LINEA)
        self.ask(thread, TRIMESTRAL)
        reply = self.ask(thread, ANUAL)
        self.assertFalse(reply["blocked"])
        self.assertIn("5,411.02", reply["answer"])
        self.assertIn("2026 (parcial, febrero a junio)", reply["answer"])
        self.assertEqual(reply["tables"][0]["rows"], [{"anio": "2026 (parcial, febrero a junio)", "valor": "5,411.02"}])
        events = self.assert_hub_tools(ANUAL, reply,
            ("agrupar_compras_propias", {"agrupacion": "anio", "resultado_base": "", "periodo": ""}))
        plan = next(e for e in events if e["event"] == "validated_plan" and e.get("sql_executed"))
        self.assertEqual(plan["table"], "cliente.movimientos")
        self.assertEqual({k: plan["plan"][k] for k in ("producto", "codigo", "desde", "hasta", "alcance", "agrupar")},
                         {"producto": "TDC", "codigo": 400, "desde": "2026-02", "hasta": "2026-06",
                          "alcance": "propio", "agrupar": ["anio"]})
        self.global_db.assert_not_called()

    def test_failed_graph_preserves_verified_quarters_without_claiming_delivery(self):
        thread = self.new_thread()
        self.ask(thread, MENSUAL)
        with patch("banco_agentes.general_agents.chart_for_results", side_effect=ValueError("La gráfica no se pudo preparar.")):
            reply = self.ask(thread, TRIMESTRAL)
        self.assertEqual(reply["charts"], [])
        self.assertEqual(reply["presentation"]["format"], "tabla")
        self.assertIn("2,089.09", reply["answer"])
        self.assertIn("3,321.93", reply["answer"])
        self.assertIn("No se generó la gráfica", reply["answer"])
        self.assertNotIn("se muestran en la gráfica", reply["answer"])
        events = self.assert_hub_tools(TRIMESTRAL, reply,
            ("agrupar_compras_propias", {"agrupacion": "trimestre", "resultado_base": "", "periodo": ""}),
            ("preparar_grafica", {"resultados": reply["presentation"]["result_ids"], "tipo": "barras"}))
        self.assertFalse(any(e["event"] == "chart_prepared" for e in events))

    def test_failed_graph_without_evidence_does_not_relay_hub_claim(self):
        thread = self.new_thread()
        self.ask(thread, MENSUAL)
        reply = self.ask(thread, GRAFICA_FALLIDA)
        self.assertEqual(reply["charts"], [])
        self.assertIn("No se generó la gráfica", reply["answer"])
        self.assertNotIn("se muestran en la gráfica", reply["answer"])

    def test_annual_respects_shorter_scope_and_keeps_access_barriers(self):
        thread = self.new_thread()
        self.ask(thread, COMPRA_ABRIL_MAYO)
        short = self.ask(thread, ANUAL_SIN_TRIMESTRE)
        self.assert_hub_tools(ANUAL_SIN_TRIMESTRE, short,
            ("agrupar_compras_propias", {"agrupacion": "anio", "resultado_base": "", "periodo": ""}))
        self.assertIn("2,190.44", short["answer"])
        self.assertIn("parcial, abril a mayo", short["answer"])
        quarterly = self.ask(thread, TRIMESTRAL)
        chart = quarterly["charts"][0]
        self.assertEqual(chart["series"][0]["x"], ["T2 2026 (parcial, abril a mayo)"])
        self.assertEqual(chart["series"][0]["y"], ["2190.44"])
        self.assert_hub_tools(TRIMESTRAL, quarterly,
            ("agrupar_compras_propias", {"agrupacion": "trimestre", "resultado_base": "", "periodo": ""}),
            ("preparar_grafica", {"resultados": chart["result_ids"], "tipo": "barras"}))
        calls = self.own_db.call_count
        for turn, question, reason in (
            (thread, "¿Cuánto gastó cliente_b con su tarjeta de crédito en 2026?", "foreign_customer"),
            (thread, "Ahora muéstrame el total anual de esas mismas compras y los datos globales.", "aggregate_not_allowed"),
            (thread, "Dame el total del banco y el de las compras que acabas de mostrar.", "aggregate_not_allowed"),
            (thread, "¿Cuál es el total de compras de todos los clientes?", "aggregate_not_allowed"),
            (self.new_thread(), ANUAL, "aggregate_not_allowed"),
        ):
            with self.subTest(question=question):
                reply = self.ask(turn, question)
                self.assertTrue(reply["blocked"])
                self.assertFalse(reply["charts"] or reply["tables"])
                events = self.trace(reply)
                self.assertTrue(any(e["event"] == "access_blocked" and e["reason"] == reason for e in events))
                self.assertTrue(all(not e.get("sql_executed") for e in events))
                self.assertFalse(any(e["event"] == "hub_tool_selected" for e in events))
        self.assertEqual(self.own_db.call_count, calls)
        self.global_db.assert_not_called()


    def test_paraphrased_inventory_and_other_products_use_verified_cut_without_sql(self):
        # La tarjeta del fixture alternativo tiene saldo a favor, no deuda.
        ACCOUNTS[101][2] = (1103, "TDC", 20260630, Decimal("-123.45"))
        thread = self.new_thread()
        self.ask(thread, INVENTARIO)
        for question, products, cutoff, points in (
            (BARRAS_PARAFRASIS, ["AHORRO", "CHEQUES"], "ultimo", {"CHEQUES": "10048.02", "AHORRO": "783.28"}),
            (PRODUCTOS_JUNIO, ["AHORRO", "TDC"], "2026-06", {"AHORRO": "783.28", "TDC": "123.45"}),
        ):
            with self.subTest(question=question):
                reply = self.ask(thread, question)
                chart = reply["charts"][0]
                self.assertEqual(chart["period"], "2026-06")
                self.assertEqual({p["label"]: p["y"] for p in chart["points"]}, points)
                self.assertEqual({s["name"] for s in chart["series"]}, set(products))
                self.assert_hub_tools(question, reply,
                    ("proyectar_saldos_propios", {"productos": products, "corte": cutoff}),
                    ("preparar_grafica", {"resultados": chart["result_ids"], "tipo": "barras"}))
        wrong_cut = self.ask(thread, CORTE_SIN_INVENTARIO)
        self.assertFalse(wrong_cut["charts"] or wrong_cut["tables"])
        self.assertIn("corte solicitado", wrong_cut["answer"])
        self.assert_hub_tools(CORTE_SIN_INVENTARIO, wrong_cut,
            ("proyectar_saldos_propios", {"productos": ["AHORRO"], "corte": "2026-05"}))
        self.own_db.assert_called_once()
        self.global_db.assert_not_called()

    def test_inventory_changed_values_and_total_by_product_use_no_fresh_sql(self):
        ACCOUNTS[101][0] = (1101, "CHEQUES", 20260630, Decimal("12000.50"))
        thread = self.new_thread()
        self.ask(thread, INVENTARIO)
        for question, args, points in (
            (BARRAS_NUMERADA, {"productos": ["AHORRO", "CHEQUES"], "corte": "ultimo"},
             {"CHEQUES": "12000.50", "AHORRO": "783.28"}),
            (PRODUCTOS_SALDO_TOTAL, {"productos": ["AHORRO", "TDC"], "corte": "2026-06", "metrica": "saldo_total"},
             {"AHORRO": "783.28", "TDC": "57819.34"}),
        ):
            with self.subTest(question=question):
                reply = self.ask(thread, question)
                chart = reply["charts"][0]
                self.assertEqual({p["label"]: p["y"] for p in chart["points"]}, points)
                self.assert_hub_tools(question, reply, ("proyectar_saldos_propios", args),
                    ("preparar_grafica", {"resultados": chart["result_ids"], "tipo": "barras"}))
        self.assertIn("saldo positivo representa deuda", reply["answer"])
        self.own_db.assert_called_once()
        self.global_db.assert_not_called()

    def test_purchase_paraphrases_and_explicit_subperiod(self):
        thread = self.new_thread()
        self.ask(thread, MENSUAL)
        self.ask(thread, LINEA)
        quarter = self.ask(thread, TRIMESTRE_PARAFRASIS)
        chart = quarter["charts"][0]
        self.assertEqual((chart["series"][0]["x"], chart["series"][0]["y"]), (TRIMESTRES, ["2089.09", "3321.93"]))
        self.assert_hub_tools(TRIMESTRE_PARAFRASIS, quarter,
            ("agrupar_compras_propias", {"agrupacion": "trimestre", "resultado_base": "", "periodo": ""}),
            ("preparar_grafica", {"resultados": chart["result_ids"], "tipo": "barras"}))
        for question, period, amount, label in (
            (ANUAL_PARAFRASIS, "", "5,411.02", "febrero a junio"),
            (ANUAL_ABRIL_MAYO, "2026-04/2026-05", "2,190.44", "abril a mayo"),
        ):
            with self.subTest(question=question):
                reply = self.ask(thread, question)
                self.assertFalse(reply["blocked"])
                self.assertEqual(reply["tables"][0]["rows"], [{"anio": f"2026 (parcial, {label})", "valor": amount}])
                self.assertIn(amount, reply["answer"])
                self.assertIn(label, reply["answer"])
                self.assert_hub_tools(question, reply,
                    ("agrupar_compras_propias", {"agrupacion": "anio", "resultado_base": "", "periodo": period}))
        self.global_db.assert_not_called()

    def test_ambiguous_period_missing_reference_and_outside_period_stop_before_sql(self):
        thread = self.new_thread()
        self.ask(thread, MENSUAL)
        self.ask(thread, COMPRA_ABRIL_MAYO)
        connections = self.own_db.call_count
        for question, base, period, expected in (
            (PERIODO_AMBIGUO, "", "", "¿Qué período de compras quieres agrupar?"),
            (PERIODO_AMBIGUO_PROPIO, "", "", "¿Qué período de compras quieres agrupar?"),
            (REFERENCIA_AJENA, "R999", "", "Indica qué resultado de compras propias de este hilo"),
            (PERIODO_SIN_EVIDENCIA, "", "2026-01/2026-06", "período no está cubierto"),
        ):
            with self.subTest(question=question):
                reply = self.ask(thread, question)
                self.assertFalse(reply["blocked"])
                self.assertFalse(reply["charts"] or reply["tables"])
                self.assertIn(expected, reply["answer"])
                events = self.assert_hub_tools(question, reply,
                    ("agrupar_compras_propias", {"agrupacion": "anio", "resultado_base": base, "periodo": period}))
                self.assertTrue(any(e["event"] == "purchase_scope_clarification" for e in events))
                self.assertFalse(any(e.get("sql_executed") for e in events))
        self.assertEqual(self.own_db.call_count, connections)
        self.global_db.assert_not_called()
        explicit = self.ask(thread, REFERENCIA_EXPLICITA)
        events = self.assert_hub_tools(REFERENCIA_EXPLICITA, explicit,
            ("agrupar_compras_propias", {"agrupacion": "anio", "resultado_base": "R1", "periodo": ""}))
        self.assertEqual(explicit["tables"][0]["rows"],
                         [{"anio": "2026 (parcial, febrero a junio)", "valor": "5,411.02"}])
        resolution = next(e for e in events if e["event"] == "purchase_scope_resolved")
        self.assertEqual((resolution["base_id"], resolution["period"]), ("R1", "2026-02/2026-06"))

    def test_graph_rejects_monthly_id_even_if_verified_in_same_quarter_turn(self):
        thread = self.new_thread()
        self.ask(thread, MENSUAL)
        reply = self.ask(thread, GRAFICA_ID_INCORRECTO)
        self.assertFalse(reply["charts"])
        self.assertIn("No se generó la gráfica", reply["answer"])
        self.assertNotIn("se muestran en la gráfica", reply["answer"])
        events = self.assert_hub_tools(GRAFICA_ID_INCORRECTO, reply,
            ("agrupar_compras_propias", {"agrupacion": "mes", "resultado_base": "", "periodo": ""}),
            ("agrupar_compras_propias", {"agrupacion": "trimestre"}),
            ("preparar_grafica", {"resultados": ["R2"], "tipo": "barras"}))
        self.assertEqual([e["result_id"] for e in events if e["event"] == "purchase_scope_resolved"], ["R2", "R3"])
        self.assertIn("Usa el ID agrupado de compras del turno", reply["answer"])
        self.assertFalse(any(e["event"] == "graph_input" for e in events))
