import json
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

import fitz
from fastapi.testclient import TestClient
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from banco_agentes.auth import password_record
from banco_agentes.executive_reports import (Analysis, ReportDecision, compact_report, evidence_paragraphs, report_catalog,
                                            requested, verify_decision)
from banco_agentes.plans import normalized_plan
from banco_agentes.presentation import decimal_text
from banco_agentes.semantics import CUSTOMER_BASIC_FIELDS
from banco_agentes import report_pdf
from banco_agentes.report_pdf import report_charts
from banco_agentes.web import create_app
from test_catalog_quality_permission import DETAIL_WITH_CITATION
from test_graph import GROUPED_BALANCES_QUESTION, WorkflowModel, simulated_query
from test_variation import SHOWN_GROWTH


REQUEST = "Genera un reporte ejecutivo en PDF con estos análisis"
COUNT = Analysis(("R1",), "clientes", "Clientes del catálogo", (), frozenset(),
                 "El catálogo contiene 5.000 clientes.", (), (), ())
BALANCES = Analysis(("R2",), "saldos", "Saldos por producto", ("2026-06",), frozenset({"AHORRO", "TDC"}),
                    "El saldo de AHORRO fue 125,00.", (), (), ())
GROWTH = Analysis(("R2", "R3"), "evolucion", "Crecimiento", ("2026-01", "2026-06"),
                  frozenset({"AHORRO", "TDC"}), "El crecimiento fue 25 %.", (), (), ())


def report_part(*, vista="analisis", tema="", usar=(), **scope):
    return {"vista": vista, "tema": tema, "usar": list(usar), "productos": [], "cortes": [], "resultados": [],
            "estilo": "", "calculo": False, "mensual": False, "agrupada": False,
            "referencia": "seleccion", "detalle": "", **scope}


def report_decision(*parts):
    return {"partes": list(parts), "pregunta": ""}


def select_from(analyses, *parts, focus=None):
    return verify_decision(ReportDecision.model_validate(report_decision(*parts)), report_catalog(analyses), focus)


class ExecutiveReportTests(unittest.TestCase):
    def test_direct_report_requests_and_singular_focus(self):
        earlier = replace(GROWTH, ids=("R0",), periods=("2026-02", "2026-03"), turn=1)
        latest = replace(GROWTH, turn=2)
        analyses = (earlier, latest)
        selected, _ = select_from(analyses, report_part(referencia="foco"), focus=2)
        self.assertEqual(selected, (latest,))
        _, message = select_from(analyses, report_part(referencia="foco"))
        for month in ("febrero", "junio"):
            self.assertIn(month, message)
        for question in ("hazme un pdf de esta informacion", "Exporta este análisis",
                         "Por favor, dame un archivo PDF de este resultado"):
            self.assertTrue(requested(question))
        for question in ("¿Qué es un PDF?", "Lee este PDF", "¿Cómo genero un PDF?"):
            self.assertFalse(requested(question))
        self.assertTrue(requested("Incluye el crecimiento y la revisión de calidad", has_analyses=True))
        self.assertFalse(requested("Incluye el crecimiento y la revisión de calidad"))
        self.assertFalse(requested("Haz el informe de mis movimientos", implicit=False))
        self.assertTrue(requested("Genera un informe en PDF", implicit=False))

    def test_explicit_scope_and_missing_evidence(self):
        analyses = (replace(COUNT, turn=1), replace(BALANCES, turn=2), replace(GROWTH, turn=3))
        pieces = (report_part(vista="hecho", tema="clientes", usar=["H1.1"]),
                  report_part(tema="saldos", cortes=["2026-06"], usar=["A2.1"]))
        selected, _ = select_from(analyses, *pieces)
        self.assertEqual([a.ids for a in selected], [("R1",), ("R2",)])
        for part in (report_part(tema="movimientos", detalle="los movimientos"),
                     report_part(tema="saldos", cortes=["2025-06"], detalle="saldos de junio de 2025"),
                     report_part(tema="saldos", cortes=["2026-05", "2026-06"], detalle="saldos de mayo"),
                     report_part(resultados=["R1", "R99"], detalle="el resultado R99")):
            with self.subTest(part=part):
                items, message = select_from(analyses, *pieces, part)
                self.assertFalse(items)
                self.assertIn("Falta evidencia verificada para " + part["detalle"], message)

    def test_model_cannot_select_an_id_from_another_conversation_or_incompatible_piece(self):
        analyses = (replace(BALANCES, products=frozenset({"TDC"})), COUNT)
        part = report_part(tema="saldos", productos=["TDC"], usar=["A1.1"])
        for keys in (["A9.1"], ["A2.1"], ["A1.1", "A1.1"]):
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                select_from(analyses, dict(part, usar=keys))
        chosen, _ = select_from(analyses, part)
        self.assertEqual(chosen[0].products, frozenset({"TDC"}))

    def test_only_verified_values_and_order_enter_narrative(self):
        summary, count, balance, _ = evidence_paragraphs((COUNT, BALANCES))
        self.assertNotIn(COUNT.fact, summary)
        self.assertIn("catálogo", summary)
        self.assertEqual(count, COUNT.fact)
        self.assertEqual(balance, BALANCES.fact)

    def test_equivalent_facts_with_different_ids_and_wording_keep_the_first_appearance(self):
        first = replace(COUNT, turn=1, fact_data=("total", 5000))
        repeated = replace(first, ids=("R8",), turn=3, fact="El catálogo comprende cinco mil registros.")
        new = replace(repeated, ids=("R9",), turn=4, fact_data=("total", 6000))
        result = compact_report((first, repeated, new))
        self.assertEqual([item.ids for item in result], [first.ids, new.ids])

    def test_saved_chart_requires_every_result_in_its_scope(self):
        grouped = {"result_ids": ["R2", "R3"]}
        chart_a = {"result_ids": ["R2"]}
        chart_b = {"result_ids": ["R3"]}
        first = replace(BALANCES, charts=(chart_a,), shared_charts=(grouped,))
        second = replace(first, ids=("R3",), charts=(chart_b,))
        self.assertEqual(report_charts([first, second]), [(), (grouped,)])
        self.assertEqual(report_charts([second]), [(chart_b,)])

    def test_masked_ranking_and_download_bound_to_login_and_conversation(self):
        users = {username: {"rol": role, "num_cte": customer, **password_record("clave-sintetica")}
                 for username, role, customer in (("empleado_prueba", "Empleado", None), ("cliente_prueba", "Cliente", 1))}
        rows = [{"posicion": i, "alias": f"Titular {letter}", "saldo": 1000 - i,
                 "num_cte": "IDENTIFICADOR-PRIVADO"} for i, letter in enumerate("ABCDE", 1)]
        with TemporaryDirectory() as folder, \
                patch("banco_agentes.employee_flow.rank_employee_customers",
                      return_value={"status": "ok", "sql_executed": True, "rows": rows}), \
                patch("banco_agentes.general_agents.create_model") as intermediate, \
                patch("banco_agentes.web.executive_reports.compose", new_callable=AsyncMock) as compose:
            compose.side_effect = lambda _, catalog, focus, trace: (
                tuple(entry.analysis for entry in catalog.values() if entry.view == "analisis"), "")
            app = create_app(users=users, audit_path=Path(folder) / "audit.jsonl")
            with TestClient(app, base_url="http://127.0.0.1") as author, \
                    TestClient(app, base_url="http://127.0.0.1") as second, \
                    TestClient(app, base_url="http://127.0.0.1") as client, \
                    TestClient(app, base_url="http://127.0.0.1") as anonymous:
                for browser, username in ((author, "empleado_prueba"), (second, "empleado_prueba"),
                                          (client, "cliente_prueba")):
                    browser.post("/api/login", json={"username": username, "password": "clave-sintetica"}).raise_for_status()
                cid, other = (author.post("/api/conversations").json()["conversation_id"] for _ in range(2))
                rank = author.post("/api/chat", json={"conversation_id": cid,
                    "question": "¿Cuáles fueron los cinco clientes con mayor saldo total en AHORRO al cierre de junio de 2026?"})
                rank.raise_for_status()
                self.assertNotIn("IDENTIFICADOR-PRIVADO", rank.text)
                self.assertNotIn("report_id", author.post("/api/chat", json={
                    "conversation_id": other, "question": REQUEST}).json())
                report = author.post("/api/chat", json={"conversation_id": cid, "question": "hazme un pdf de esta informacion"})
                report.raise_for_status()
                rid = report.json()["report_id"]
                self.assertEqual(report.json()["tools"], ["generar_reporte_pdf"])
                records = (Path(folder) / "audit.jsonl").read_text(encoding="utf-8").splitlines()
                self.assertNotIn("IDENTIFICADOR-PRIVADO", "\n".join(records))
                entry = next(json.loads(line) for line in records if json.loads(line)["trace_id"] == report.json()["trace_id"])
                selection = next(event for event in entry["trace"] if event["event"] == "report_selection")
                self.assertEqual(selection["evidencia"], [
                    {"ids": ["R1"], "tema": "ranking", "periodo": ["2026-06"], "productos": ["AHORRO"]}
                ])
                self.assertFalse(selection["sql_executed"])
                self.assertFalse(entry["plans"])
                path = f"/api/conversations/{cid}/reports/{rid}"
                download = author.get(path)
                self.assertEqual(download.status_code, 200)
                self.assertEqual(download.headers["content-type"], "application/pdf")
                self.assertEqual(download.headers["cache-control"], "no-store")
                with fitz.open(stream=download.content, filetype="pdf") as doc:
                    content = "".join(page.get_text() for page in doc)
                self.assertTrue(all(f"Titular {letter}" in content for letter in "ABCDE"))
                self.assertNotIn("IDENTIFICADOR-PRIVADO", content)
                self.assertNotIn("num_cte", content)
                self.assertEqual(author.get(f"/api/conversations/{other}/reports/{rid}").status_code, 404)
                self.assertEqual(second.get(path).status_code, 404)
                self.assertEqual(anonymous.get(path).status_code, 401)
                self.assertEqual(client.get(path).status_code, 403)
                self.assertTrue(client.post("/api/chat", json={"question": REQUEST}).json()["blocked"])
                author.post("/api/logout").raise_for_status()
                self.assertEqual(author.get(path).status_code, 401)
                intermediate.assert_not_called()
                self.assertEqual(compose.await_count, 2)
                self.assertNotIn("IDENTIFICADOR-PRIVADO", str(compose.await_args))


class ExecutiveReportFlowTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.audit = Path(folder.name) / "audit.jsonl"
        self.password = "clave-sintetica-8005"
        app = create_app(users={"empleado": {"rol": "Empleado", "num_cte": None,
                                             **password_record(self.password)}}, audit_path=self.audit)
        self.author = self.enterContext(TestClient(app, base_url="http://127.0.0.1"))
        self.other = self.enterContext(TestClient(app, base_url="http://127.0.0.1"))
        for browser in (self.author, self.other):
            browser.post("/api/login", json={"username":"empleado", "password":self.password}).raise_for_status()
        self.cid = self.author.post("/api/conversations").json()["conversation_id"]
        self.catalogues = []
        self.overrides = {}
        self.hub = self.enterContext(patch("banco_agentes.general_agents.create_model",
                                           side_effect=lambda name, *a, **kw: WorkflowModel(model="doble", agent=name)))
        self.sql = self.enterContext(patch("banco_agentes.general_agents.execute_plan", side_effect=self.query))
        self.enterContext(patch("banco_agentes.executive_reports.model_settings", return_value=("gemini", "doble", 120)))
        self.writer = self.enterContext(patch("banco_agentes.executive_reports.create_model",
                                    return_value=SimpleNamespace(model="doble-redactor", generate_content_async=self.draft)))
        self.renderer = self.enterContext(patch("banco_agentes.executive_reports.report_pdf.render", wraps=report_pdf.render))

    @staticmethod
    def query(plan, *, quality=False):
        if not quality:
            return simulated_query(plan, quality=False)
        row = {"filas":5000,"incompletos":1,"faltantes_por_campo":[
            {"campo":field,"nulos":int(field=="fec_nac")} for field in CUSTOMER_BASIC_FIELDS]}
        return {"status":"ok","sql_executed":True,"rows":[row],"columns":list(row),
                "plan":normalized_plan(plan,quality=True),"table":"dim.dim_cliente",
                "sources":[],"seconds":0.1,"scope":"global","rule":"","units":"registros","notes":[]}

    async def draft(self, request, stream=False):
        self.assertEqual(request.config.tools, [])
        self.assertTrue(request.config.automatic_function_calling.disable)
        payload = json.loads(request.contents[0].parts[0].text)
        self.catalogues.append(payload)
        question = payload["solicitud"]
        rows = list(reversed(payload["catalogo"]))
        analyses = [row for row in rows if row["vista"] == "analisis"]
        if question == "Exporta este análisis":
            use = [row["clave"] for row in analyses if row["turno"] == payload["turno_en_foco"]]
            use = self.overrides.get(question, lambda keys: keys)(use)
            parts = [report_part(referencia="foco", usar=use)]
        elif question == "hazme un PDF de esta gráfica":
            parts = [report_part(vista="grafica", referencia="foco")]
        elif question == "Incluye el crecimiento y la revisión de calidad":
            parts = [report_part(tema=topic, usar=[r["clave"] for r in analyses if r["tema"] == topic and r["clave"].endswith(".1")],
                                 detalle="completitud de los registros" if topic == "calidad" else "")
                     for topic in ("calidad", "evolucion")]
        elif question == "Haz el informe solo de TDC y excluye la revisión de calidad":
            parts = [report_part(productos=["TDC"], usar=[r["clave"] for r in analyses if r["productos"] == ["TDC"]])]
        else:
            raise AssertionError(question)
        body = report_decision(*parts)
        yield LlmResponse(content=types.Content(role="model",parts=[types.Part(text=json.dumps(body))]))

    def chat(self, question, cid=None):
        response = self.author.post("/api/chat", json={"question":question,"conversation_id":cid or self.cid})
        response.raise_for_status()
        return response.json()

    def download(self, report):
        route = f"/api/conversations/{self.cid}/reports/{report['report_id']}"
        response = self.author.get(route)
        response.raise_for_status()
        self.assertEqual(response.headers["content-type"],"application/pdf")
        self.assertEqual(self.other.get(route).status_code,404)
        return response.content

    def trace(self, response):
        return next(line["trace"] for raw in self.audit.read_text(encoding="utf-8").splitlines()
                    if (line := json.loads(raw))["trace_id"] == response["trace_id"])

    def export_once(self, question):
        old_sql, old_hub, old_writer = self.sql.call_count, self.hub.call_count, self.writer.call_count
        report = self.chat(question)
        self.assertEqual(self.sql.call_count,old_sql)
        self.assertEqual(self.hub.call_count,old_hub)
        self.assertEqual(self.writer.call_count,old_writer+1)
        self.assertFalse(any(e.get("sql_executed") for e in self.trace(report)))
        return report

    def test_export_this_analysis_keeps_grouped_bars_all_eighteen_values_and_references(self):
        graph = self.chat(GROUPED_BALANCES_QUESTION)["charts"][0]
        self.assertEqual(graph["type"],"barras")
        self.assertEqual({s["name"] for s in graph["series"]},{"AHORRO","CHEQUES","TDC"})
        report = self.export_once("Exporta este análisis")
        self.assertEqual(len(self.catalogues),1)
        self.assertEqual(self.catalogues[0]["turno_en_foco"], 1)
        analyses, _ = self.renderer.call_args.args
        self.assertEqual({id for a in analyses for id in a.ids},set(graph["result_ids"]))
        selection = next(e for e in self.trace(report) if e["event"] == "report_selection")
        self.assertEqual({id for item in selection["evidencia"] for id in item["ids"]}, set(graph["result_ids"]))
        self.assertEqual(sum(len(t["rows"]) for a in analyses for t in a.tables),18)
        figures = [chart for group in report_pdf.report_charts(analyses) for chart in group]
        self.assertEqual(len(figures),1)
        self.assertEqual(figures[0]["series"],graph["series"])
        with fitz.open(stream=self.download(report),filetype="pdf") as pdf:
            text = "\n".join(page.get_text() for page in pdf)
            values = {decimal_text(v) for series in graph["series"] for v in series["y"]}
            self.assertEqual(len(values),18)
            self.assertTrue(all(value in text for value in values))
            self.assertTrue(all(product in text for product in ("CHEQUES","TDC","AHORRO")))
            self.assertIn("Referencias",text)
            self.assertIn("cfg.fact_sdos_captacoloca_m",text)
            self.assertTrue(any(page.get_images() for page in pdf))

    def test_a_single_grouped_chart_exports_without_tables_and_with_its_sources(self):
        chart = self.chat(GROUPED_BALANCES_QUESTION)["charts"][0]
        report = self.export_once("hazme un PDF de esta gráfica")
        analyses, _ = self.renderer.call_args.args
        analysis, = analyses
        self.assertFalse(analysis.tables)
        self.assertEqual(analysis.charts, (chart,))
        self.assertEqual(analysis.ids, tuple(chart["result_ids"]))
        with fitz.open(stream=self.download(report), filetype="pdf") as document:
            self.assertEqual(sum(len(p.get_image_info()) for p in document), 1)
            text = "\n".join(p.get_text() for p in document)
            self.assertIn("Referencias", text)
            self.assertIn("cfg.fact_sdos_captacoloca_m", text)

    def test_include_growth_and_quality_in_the_original_turn_order(self):
        self.chat(GROUPED_BALANCES_QUESTION)
        self.chat(SHOWN_GROWTH)
        quality = self.chat(DETAIL_WITH_CITATION)
        self.assertTrue(any("DQ-01" in source["location"] for source in quality["sources"]))
        report = self.export_once("Incluye el crecimiento y la revisión de calidad")
        analyses, _ = self.renderer.call_args.args
        self.assertEqual([a.topic for a in analyses],["evolucion","calidad"])
        with fitz.open(stream=self.download(report),filetype="pdf") as pdf:
            text = "\n".join(page.get_text() for page in pdf)
            for expected in ("Crecimiento del periodo","Referencias","DQ-01","cfg.fact_sdos_captacoloca_m"):
                self.assertIn(expected,text)

    def test_tdc_only_projections_exclude_quality_relationships_and_sources(self):
        self.chat(GROUPED_BALANCES_QUESTION)
        self.chat(SHOWN_GROWTH)
        self.chat(DETAIL_WITH_CITATION)
        report = self.export_once("Haz el informe solo de TDC y excluye la revisión de calidad")
        analyses, _ = self.renderer.call_args.args
        self.assertEqual({a.topic for a in analyses},{"saldos","evolucion"})
        self.assertTrue(all(a.products == frozenset({"TDC"}) for a in analyses))
        figures = [chart for group in report_pdf.report_charts(analyses) for chart in group]
        self.assertTrue(figures)
        for chart in figures:
            self.assertEqual({s["name"] for s in chart["series"]},{"TDC"})
        with fitz.open(stream=self.download(report),filetype="pdf") as pdf:
            text = "\n".join(page.get_text() for page in pdf)
            for excluded in ("AHORRO","CHEQUES","DQ-01","Completitud","dim.dim_cliente"):
                self.assertNotIn(excluded,text)
            self.assertIn("TDC",text)

    def test_missing_evidence_and_unfocused_reference_do_not_generate_a_partial_pdf(self):
        self.chat(GROUPED_BALANCES_QUESTION)
        self.chat(SHOWN_GROWTH)
        missing = self.chat("Incluye el crecimiento y la revisión de calidad")
        self.assertNotIn("report_id",missing)
        self.assertIn("Falta evidencia verificada para completitud",missing["answer"])
        self.assertIn("consultas autorizadas",missing["answer"])
        self.chat("Muéstrame tres clientes con campos faltantes y su identificador")
        clarify = self.chat("Exporta este análisis")
        self.assertNotIn("report_id",clarify)
        self.assertIn("¿Quieres exportar",clarify["answer"])
        self.assertEqual(self.writer.call_count, 2)
        self.renderer.assert_not_called()

    def test_report_denies_foreign_conversation_and_rejects_omitted_chart_members(self):
        self.chat(GROUPED_BALANCES_QUESTION)
        own_request = "Exporta este análisis"
        denied = self.other.post("/api/chat",json={"question":own_request,"conversation_id":self.cid})
        self.assertEqual(denied.status_code,404)
        self.overrides[own_request] = lambda pieces: pieces[:1]
        incomplete = self.chat(own_request)
        self.assertNotIn("report_id",incomplete)
        self.assertIn("no pudo verificarse",incomplete["answer"])
        self.assertEqual(len(self.catalogues),1)
        self.renderer.assert_not_called()
