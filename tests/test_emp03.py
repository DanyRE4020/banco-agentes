"""Aceptación de EMP-03 con los contratos reales de ADK y dobles de proveedor y SQL."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import fitz
from fastapi.testclient import TestClient
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from banco_agentes.auth import password_record
from banco_agentes.executive_reports import Analysis
from banco_agentes.general_agents import Turn
from banco_agentes.governance import DemoSession, REQUEST, SESSION
from banco_agentes.plans import execute_plan, normalized_plan
from banco_agentes.runtime import Trace
from banco_agentes.web import create_app
from test_graph import WorkflowModel
from test_executive_reports import report_decision, report_part, select_from

COUNT = "¿Cuántos clientes hay en el catálogo?"
CUTS = "¿Cuál era el saldo total de CHEQUES, TDC y AHORRO al cierre de enero y de junio de 2026?"
GROWTH = "¿Qué producto creció más en porcentaje y cómo evolucionaron los tres saldos durante el semestre? Incluye una gráfica."
PDF = ("Genera un reporte ejecutivo en PDF con estos análisis. Conecta el tamaño del catálogo, los saldos y su evolución "
       "en un texto que se entienda sin haber leído el chat. Usa la tabla y la gráfica para respaldar los hallazgos, "
       "indica qué conclusiones permite la evidencia y reúne las fuentes al final en Referencias.")
PRODUCTS = {"CHEQUES": (50161513.37, 51164743.90, 51676391.38, 52193155.46, 52715087.18, 53242238.44),
            "TDC": (321107411.34, 330740634.01, 338016928.12, 345453300.69, 353053273.29, 360820445.53),
            "AHORRO": (24869409.64, 25366797.97, 25620466.23, 25876671.29, 26135438.28, 26396792.87)}
FOREIGN = "Representa el resultado R2 de otro chat."


def plan(cuts, products, **kwargs):
    return dict(metrica="total", conjunto="saldos", alcance="global", producto="", productos=products,
                desde="", hasta="", meses=cuts, persona="", segmento="", agrupar="mes,producto",
                campo="saldo_mes", codigo=0, **kwargs)


def evidence(raw, *, quality=False):
    normalized = normalized_plan(raw, quality=quality)
    if raw["conjunto"] == "clientes":
        table = "dim.dim_cliente"
        rows = [{"valor": 5000, "filas": 5000, "observados": 0}]
    else:
        table = "cfg.fact_sdos_captacoloca_m"
        rows = [dict(mes=month, producto=product, valor=f"{PRODUCTS[product][month % 100 - 1]:.2f}",
                     filas=5000, observados=5000)
                for month in normalized["periodos"] for product in normalized["productos"]]
    return dict(plan=normalized, rows=rows, table=table, columns=list(rows[0]), seconds=0.02, units="Importe",
                notes=[], rule=None, sources=["referencias/demo.sql:1-2"], status="ok", sql_executed=True)


class EmpModel(WorkflowModel):
    async def generate_content_async(self, llm_request, stream=False):
        content = llm_request.contents[-1]
        reply = next((p.function_response for p in content.parts if p.function_response), None)
        question = next(p.text for c in llm_request.contents if c.role == "user" for p in c.parts if p.text)
        args = dict(productos=list(PRODUCTS), periodo="2026-01/2026-06", tipo="linea", serie_mensual=True)
        if self.agent == "data_analytics":
            part = (types.Part(text="Conteo verificado.") if reply else
                    self.call("consultar_datos", metrica="clientes", conjunto="clientes"))
        elif reply is None:
            if question == COUNT:
                part = self.call("data_analytics", request="Conteo del catálogo.")
            elif question == CUTS:
                part = self.call("consultar_saldos_por_corte", productos=list(PRODUCTS), meses=["2026-01", "2026-06"])
            else:
                part = self.call("analizar_evolucion_saldos", resultados=["R2"], **args)
        elif reply.name == "data_analytics":
            part = self.final("frase", ["R1"])
        elif reply.name == "consultar_saldos_por_corte":
            rid = reply.response["id"]
            part = self.call("preparar_grafica", resultados=[rid], tipo="barras") if question == CUTS else self.call(
                "analizar_evolucion_saldos", resultados=["R2", rid], **args)
        elif question == CUTS:
            part = self.final("grafica", reply.response["result_ids"], "barras")
        elif question == FOREIGN:
            assert reply.response["reason"] == "result_unavailable"
            part = self.final("prosa", [])
        elif reply.name == "analizar_evolucion_saldos" and "esos saldos" in question:
            part = self.call("preparar_grafica", resultados=[reply.response["result_ids"][-1]], tipo="linea")
        elif reply.response["status"] == "partial":
            if reply.name == "analizar_evolucion_saldos":
                assert reply.response["crecimiento"]["TDC"] == "12.37"
            missing = {cut for months in reply.response["meses_faltantes"].values() for cut in months}
            part = self.call("consultar_saldos_por_corte", productos=list(PRODUCTS), meses=sorted(missing))
        elif reply.name == "preparar_grafica":
            assert reply.response["status"] == "chart"
            assert reply.response["result_ids"] == ["R2", "R3"]
            part = self.final("grafica", ["R3"], "linea")
        else:
            assert reply.response["serie_preparada"] is True
            part = self.final("grafica", reply.response["result_ids"], "linea")
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


class EmployeeBalanceTests(unittest.TestCase):
    def setUp(self):
        token = SESSION.set(DemoSession("Analista"))
        self.addCleanup(SESSION.reset, token)

    def test_one_parameterized_query_for_explicit_cuts_and_general_alternatives(self):
        for products, cuts, dates in (
            (["CHEQUES", "TDC", "AHORRO"], ["2026-01", "2026-06"], [20260131, 20260630]),
            (["C_PERSONAL", "AHORRO"], ["2026-05", "2026-02"], [20260228, 20260531]),
            (["CHEQUES"], None, [20260228, 20260331, 20260430]),
        ):
            raw = plan(cuts, products)
            if cuts is None:
                del raw["meses"]
                raw.update(desde="2026-02", hasta="2026-04")
            eligible = [(cut // 100, product, "100.00", 5000, 5000) for cut in dates for product in products]
            cursor = Mock(description=[SimpleNamespace(name=k) for k in ("mes", "producto", "valor", "filas", "observados")])
            cursor.fetchall.return_value = eligible
            with patch("banco_agentes.plans.connect_readonly") as connector:
                connection = connector.return_value.__enter__.return_value
                connection.execute.side_effect = [Mock(fetchone=Mock(return_value=("on",))), cursor]
                reply = execute_plan(raw)
                self.assertEqual(reply["status"], "ok")
                self.assertEqual(len(reply["rows"]), len(eligible))
                [(check, *_), (statement, args)] = [c.args for c in connection.execute.call_args_list]
                self.assertEqual(check, "SHOW transaction_read_only")
                self.assertIn("f.cve_producto = ANY(%s)", statement)
                self.assertIn("f.fec_informacion = ANY(%s)", statement)
                self.assertEqual(args, [sorted(products), dates])
                self.assertTrue(all(product not in statement for product in products))

    def test_rejects_mixed_selections_unknown_values_and_duplicates(self):
        for raw in (dict(plan(["2026-01"], ["TDC"]), desde="2026-01", hasta="2026-02"),
                    plan(["2026-01", "2026-01"], ["CHEQUES"]),
                    plan(["2026-13"], ["AHORRO"]),
                    plan(["2026-03"], ["OTRO"])):
            with self.subTest(raw=raw), patch("banco_agentes.plans.connect_readonly") as connector:
                self.assertEqual(execute_plan(raw)["status"], "invalid_plan")
                connector.assert_not_called()

    def test_historical_graph_is_reauthorized_and_overlapping_growth_is_rejected(self):
        token = REQUEST.set(GROWTH)
        self.addCleanup(REQUEST.reset, token)
        saved = {**evidence(plan(["2026-01", "2026-06"], ["TDC"])), "id": "R8",
                 "scope": "global", "agent": "data_analytics"}
        turn = Turn(Trace(lambda _: None), {"results": [saved]}, history_verified=True)
        with patch("banco_agentes.general_agents.authorize", return_value={"status": "denied", "message": "Bloqueo"}):
            self.assertEqual(turn.direct_graph(["R8"], "barras")["status"], "denied")
        self.assertEqual(turn.direct_graph(["R8"], "barras")["status"], "chart")
        turn.results.append({**saved, "id": "R9"})
        result = turn.analyze_balance_evolution(["R8", "R9"], ["TDC"], "2026-01/2026-06", "linea", True)
        self.assertEqual(result["reason"], "incompatible_evidence")

    def test_report_names_missing_calculation_series_and_chart(self):
        rates_only = Analysis(("R1",), "evolucion", "Comparación", ("2026-01", "2026-06"),
                              frozenset({"TDC"}), "Tasas", (), (), ())
        requirements = (report_part(vista="tabla", tema="evolucion", calculo=True, detalle="el cálculo solicitado"),
                        report_part(vista="grafica", mensual=True, detalle="la serie mensual"),
                        report_part(vista="grafica", detalle="la gráfica solicitada"))
        items, result = select_from([rates_only], *requirements)
        self.assertFalse(items)
        for missing in ("el cálculo solicitado", "la serie mensual", "la gráfica solicitada"):
            self.assertIn(missing, result)



class EmpChatTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.audit = Path(folder) / "audit.jsonl"
        self.enterContext(patch("banco_agentes.general_agents.create_model",
                                side_effect=lambda name, *args, **kwargs: EmpModel(model="doble", agent=name)))
        self.query = self.enterContext(patch("banco_agentes.general_agents.execute_plan", side_effect=evidence))
        self.enterContext(patch("banco_agentes.executive_reports.model_settings", return_value=("gemini", "doble", 120)))
        self.calls = []
        self.enterContext(patch("banco_agentes.executive_reports.create_model", return_value=SimpleNamespace(
            model="doble", generate_content_async=self.writer)))
        app = create_app(users={
            "analista": {"rol": "Empleado", **password_record("prueba-emp03")},
            "cliente": {"rol": "Cliente", "num_cte": 1, **password_record("prueba-emp03")}},
            audit_path=self.audit)
        self.author, self.other, self.customer = [self.enterContext(TestClient(app, base_url="http://127.0.0.1"))
                                                  for _ in range(3)]
        for client, username in ((self.author, "analista"), (self.other, "analista"), (self.customer, "cliente")):
            client.post("/api/login", json={"username": username, "password": "prueba-emp03"}).raise_for_status()

    async def writer(self, request, stream=False):
        payload = json.loads(request.contents[0].parts[0].text)
        self.calls.append(payload)
        ordered = (item for item in payload["catalogo"] if item["vista"]=="analisis" and item["clave"].endswith(".1"))
        body = report_decision(*(report_part(tema=item["tema"], usar=[item["clave"]]) for item in ordered))
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=json.dumps(body))]))

    @staticmethod
    def ask(client, thread, question):
        return client.post("/api/chat", json={"conversation_id": thread, "question": question}).raise_for_status().json()

    def records(self, trace_id):
        return next(row["trace"] for line in self.audit.read_text(encoding="utf-8").splitlines()
                    if (row := json.loads(line))["trace_id"] == trace_id)

    def test_chat_and_paraphrase_reuse_endpoints_and_fetch_only_intermediate_periods(self):
        for question in (GROWTH, GROWTH.replace("los tres saldos", "esos saldos")):
            with self.subTest(question=question):
                cid = self.author.post("/api/conversations").raise_for_status().json()["conversation_id"]
                self.assertIn("5,000", self.ask(self.author, cid, COUNT)["answer"])
                endpoints = self.ask(self.author, cid, CUTS)
                self.assertEqual(len(endpoints["tables"][0]["rows"]), 6)
                self.assertEqual(endpoints["charts"], [])
                self.assertIn("en los cierres de enero de 2026 y junio de 2026", endpoints["answer"])
                self.assertNotIn("mayor", endpoints["answer"])
                response = self.ask(self.author, cid, question)
                self.assertIn("TDC fue el producto que más creció, con 12.37%", response["answer"])
                chart, = response["charts"]
                self.assertEqual(chart["type"], "linea")
                self.assertEqual(len(chart["points"]), 18)
                self.assertEqual({s["name"]: s["y"] for s in chart["series"]},
                                 {p: [f"{v:.2f}" for v in rows] for p, rows in PRODUCTS.items()})
                events = self.records(response["trace_id"])
                sql, = [event for event in events if event["event"] == "validated_plan"]
                self.assertEqual(sql["plan"]["periodos"], [202602, 202603, 202604, 202605])
                self.assertEqual([r["result_ids"] for r in events if r["event"] == "graph_results_reused"], [["R2"]])
                if "esos saldos" in question:
                    reused, = [r for r in events if r["event"] == "graph_evolution_reused"]
                    self.assertEqual(reused["requested_ids"], ["R3"])
                    self.assertEqual(reused["result_ids"], ["R2", "R3"])
                query_count, writer_count = self.query.call_count, len(self.calls)
                report = self.ask(self.author, cid, PDF)
                self.assertEqual(self.query.call_count, query_count)
                self.assertEqual(len(self.calls), writer_count + 1)
                route = f"/api/conversations/{cid}/reports/{report['report_id']}"
                good = self.author.get(route).raise_for_status()
                self.assertEqual(self.other.get(route).status_code, 404)
                self.assertEqual(self.customer.get(route).status_code, 403)
                with fitz.open(stream=good.content, filetype="pdf") as artifact:
                    text = " ".join(page.get_text() for page in artifact)
                    self.assertTrue(all(s in text for s in ("5.000", "12,37", "Referencias", "dim.dim_cliente", "cfg.fact_sdos_captacoloca_m")))
                    self.assertTrue(any(page.get_images() for page in artifact))
                selected = next(e for e in self.records(report["trace_id"]) if e["event"] == "report_selection")
                self.assertTrue(selected["redactor_invocado"])
                self.assertEqual({item["tema"] for item in selected["evidencia"]}, {"clientes", "saldos", "evolucion"})

    def test_current_conversation_cannot_resolve_foreign_result(self):
        cid = self.author.post("/api/conversations").raise_for_status().json()["conversation_id"]
        self.ask(self.author, cid, COUNT)
        self.ask(self.author, cid, CUTS)
        new_cid = self.other.post("/api/conversations").raise_for_status().json()["conversation_id"]
        self.assertEqual(self.ask(self.other, new_cid, FOREIGN)["charts"], [])
        self.assertEqual(self.other.post("/api/chat", json={"question": FOREIGN, "conversation_id": cid}).status_code, 404)
