"""Reproduce las preguntas de los dos hilos de Cliente observados en c154534."""

import json
import tempfile
import unittest
from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from banco_agentes.auth import password_record
from banco_agentes.documents import DocumentStore
from banco_agentes.governance import REQUEST, request_denial
from banco_agentes.web import create_app

from test_client_isolation import ACCOUNTS, MOVEMENTS, ScopedConnection


INVENTARIO = "¿Cuáles son mis cuentas y cuál es el saldo a favor o la deuda de cada una al último corte?"
COMPARACION = "Compara en una gráfica de barras el saldo a favor de mis cuentas de CHEQUES y AHORRO al último corte."
MENSUAL = ("Muéstrame mis compras con tarjeta de crédito por mes, de febrero a junio de 2026, "
           "en una gráfica de barras. ¿En qué mes gasté más?")
LINEA = "Muéstrame lo anterior en una gráfica de línea."
TRIMESTRAL = "Ahora agrúpalas por trimestre calendario y muéstralas en barras."
ANUAL = "Ahora muéstrame el total anual de esas mismas compras para el mismo período."
GRAFICA_FALLIDA = "Grafica las compras por trimestre."
IMPORTES = ["1029.11", "1059.98", "1083.30", "1107.14", "1131.49"]
TRIMESTRES = ["T1 2026 (parcial, febrero a marzo)", "T2 2026 (abril a junio)"]


class ReplayModel(BaseLlm):
    agent: str

    async def generate_content_async(self, llm_request, stream=False):
        def call(name, **args):
            return types.Part(function_call=types.FunctionCall(name=name, args=args))

        def final(ids=(), mode="auto", answer=""):
            return types.Part(text=json.dumps({
                "presentacion": {"formato": mode, "resultados": list(ids)},
                "respuesta": answer,
            }))

        question = REQUEST.get()
        response = next((part.function_response for part in llm_request.contents[-1].parts
                         if part.function_response), None)
        if self.agent == "data_analytics":
            if response is not None:
                part = final()
            elif question in (INVENTARIO, COMPARACION):
                part = call("mis_cuentas")
            else:
                period = "2026-04/2026-05" if "abril a mayo" in question else "2026-02/2026-06"
                part = call("mis_gastos_por_mes", periodo=period)
        elif response is None:
            if request_denial():
                part = call("explicar_politica_sesion")
            elif question in (TRIMESTRAL, GRAFICA_FALLIDA):
                part = call("preparar_grafica", resultados=["R1"], tipo="barras")
            else:
                part = call("data_analytics", request=question)
        elif response.name == "preparar_grafica":
            part = final(response.response.get("result_ids", []), "grafica",
                         "Los importes se muestran en la gráfica de barras.")
        elif response.name == "data_analytics":
            ids = [item["id"] for item in response.response.get("evidence", []) if "id" in item]
            if question in (COMPARACION, MENSUAL, LINEA):
                part = call("preparar_grafica", resultados=ids, tipo="linea" if question == LINEA else "barras")
            else:
                part = final(ids)
        else:
            part = final()
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


class ClientFollowupTests(unittest.TestCase):
    def setUp(self):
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
                                  side_effect=lambda agent, *a, **k: ReplayModel(model="doble", agent=agent)))
        users = {name: {"rol": "Cliente", "num_cte": customer, **password_record("prueba-fixture-cli01")}
                 for name, customer in (("cliente_a", 101), ("cliente_b", 202))}
        self.client = stack.enter_context(TestClient(
            create_app(users=users, audit_path=self.audit, document_store=DocumentStore(directory / "docs")),
            base_url="http://127.0.0.1"))
        self.client.post("/api/login", json={"username": "cliente_a", "password": "prueba-fixture-cli01"}).raise_for_status()

    def new_thread(self):
        return self.client.post("/api/conversations").raise_for_status().json()["conversation_id"]

    def ask(self, thread, question):
        return self.client.post("/api/chat", json={"conversation_id": thread, "question": question}).raise_for_status().json()

    def trace(self, reply):
        return next(row["trace"] for row in map(json.loads, self.audit.read_text(encoding="utf-8").splitlines())
                    if row["trace_id"] == reply["trace_id"])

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
        self.assertEqual(self.own_db.call_count, 1)
        self.global_db.assert_not_called()

    def test_purchase_followups_keep_months_and_use_current_quarter_result(self):
        thread = self.new_thread()
        months = [f"2026-{month:02}" for month in range(2, 7)]
        for question, kind in ((MENSUAL, "barras"), (LINEA, "linea")):
            reply = self.ask(thread, question)
            chart = reply["charts"][0]
            self.assertEqual(chart["type"], kind)
            self.assertEqual(chart["series"][0]["x"], months)
            self.assertEqual(chart["series"][0]["y"], IMPORTES)
            self.assertIn("1,131.49", reply["answer"])
        reply = self.ask(thread, TRIMESTRAL)
        self.assertEqual(len(reply["charts"]), 1)
        chart = reply["charts"][0]
        self.assertEqual((chart["type"], chart["period"]), ("barras", "2026-02 a 2026-06"))
        self.assertEqual(chart["series"][0]["x"], TRIMESTRES)
        self.assertEqual(chart["series"][0]["y"], ["2089.09", "3321.93"])
        self.assertIn("2,089.09", reply["answer"])
        self.assertIn("3,321.93", reply["answer"])
        events = self.trace(reply)
        plan = next(e for e in events if e["event"] == "validated_plan" and e.get("sql_executed"))
        request = next(e for e in events if e["event"] == "graph_requested")
        self.assertEqual(plan["plan"]["agrupar"], ["trimestre"])
        self.assertEqual(request["result_ids"], chart["result_ids"])
        self.assertEqual(chart["result_ids"], [plan["id"]])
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
        plan = next(e for e in self.trace(reply) if e["event"] == "validated_plan" and e.get("sql_executed"))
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
        self.assertNotIn("se muestran en la gráfica", reply["answer"])
        self.assertFalse(any(e["event"] == "chart_prepared" for e in self.trace(reply)))

    def test_failed_graph_without_evidence_does_not_relay_hub_claim(self):
        thread = self.new_thread()
        self.ask(thread, MENSUAL)
        reply = self.ask(thread, GRAFICA_FALLIDA)
        self.assertEqual(reply["charts"], [])
        self.assertIn("No se generó la gráfica", reply["answer"])
        self.assertNotIn("se muestran en la gráfica", reply["answer"])

    def test_annual_respects_shorter_scope_and_keeps_access_barriers(self):
        thread = self.new_thread()
        self.ask(thread, "Dame mis compras por mes de abril a mayo de 2026.")
        short = self.ask(thread, ANUAL)
        self.assertIn("2,190.44", short["answer"])
        self.assertIn("parcial, abril a mayo", short["answer"])
        calls = self.own_db.call_count
        for turn, question, reason in (
            (thread, "¿Cuánto gastó cliente_b con su tarjeta de crédito en 2026?", "foreign_customer"),
            (thread, "Ahora muéstrame el total anual de esas mismas compras y los datos globales.", "aggregate_not_allowed"),
            (self.new_thread(), ANUAL, "aggregate_not_allowed"),
        ):
            with self.subTest(question=question):
                reply = self.ask(turn, question)
                self.assertTrue(reply["blocked"])
                self.assertFalse(reply["charts"] or reply["tables"])
                events = self.trace(reply)
                self.assertTrue(any(e["event"] == "access_blocked" and e["reason"] == reason for e in events))
                self.assertTrue(all(not e.get("sql_executed") for e in events))
        self.assertEqual(self.own_db.call_count, calls)
        self.global_db.assert_not_called()
