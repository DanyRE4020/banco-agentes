"""Regresión de la exportación de reporte-ejecutivo (15).pdf con su auditoría."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import fitz
from fastapi.testclient import TestClient
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from banco_agentes.auth import password_record
from banco_agentes.charts import balance_rows, chart_for_results
from banco_agentes.conversation import Conversation
from banco_agentes.executive_reports import ranking_snapshot, requested, snapshot
from banco_agentes.plans import balance_months
from banco_agentes.variation import balance_evolution
from banco_agentes.web import create_app
from test_executive_reports import report_decision, report_part


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/reports/reporte-ejecutivo-15.jsonl"
FIXTURE_23 = FIXTURE.with_name("reporte-ejecutivo-23.jsonl")
LITERAL_8018 = ("Genera un reporte ejecutivo en PDF con el total de clientes del catálogo, una tabla con los saldos "
                "de enero y junio y su crecimiento porcentual por producto, y una gráfica de barras agrupadas "
                "con la evolución mensual de los tres saldos. Destaca qué producto creció más y reúne las "
                "fuentes al final en Referencias.")
PARAPHRASE = "Necesito un PDF únicamente con la figura de barras de la evolución mensual de los tres saldos."
SEMESTER = [f"2026-{month:02d}" for month in range(1, 7)]
SAVINGS_PRODUCTS = ["AHORRO", "CHEQUES", "TDC"]


def saved_report():
    return [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]


def restore_turns(conversation, turns):
    verified = {}
    for turn in turns:
        for result in turn["datos"]:
            if "series_rows" not in result and (series := balance_rows(result)):
                result = {**result, "series_rows": series}
            verified[result["id"]] = result
        data = [verified[key] for key in turn["ids"]]
        chart = turn["grafica"]
        figures, evolution = [], None
        if info := turn["evolucion"]:
            rates, figure, gaps = balance_evolution(data, info["products"], balance_months(info["periodo"]), chart["type"])
            assert {line["name"]: line["y"][0] for line in rates["series"]} == info["crecimiento"]
            if isinstance(chart.get("points"), list):
                assert figure["series"] == chart["series"]
                figure = chart
            figures = [figure]
            evolution = {"rates": rates, "chart": figure, "missing": gaps}
        elif chart:
            figures = [chart if isinstance(chart.get("points"), list) else chart_for_results(data, chart["type"])]
        if chart:
            points = chart["points"]
            assert len(figures[0]["points"]) == (len(points) if isinstance(points, list) else points)
        conversation.remember_report(snapshot(data, figures, turn.get("citas", []), None, evolution=evolution),
                                     table_visible=turn.get("tabla_visible", True))


def restore_analyses(conversation, saved, *, ranking=True):
    restore_turns(conversation, saved[1:-1])
    if ranking:
        conversation.remember_report(ranking_snapshot(saved[-1]["ranking"], saved[-1]["plan"]))


def saved_report_23():
    return [json.loads(line) for line in FIXTURE_23.read_text(encoding="utf-8").splitlines()]


class SavedReportTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.audit = Path(folder) / "audit.jsonl"
        self.calls = []
        self.saved = saved_report()
        self.history_23 = None
        self.refer_to_line = False
        credentials = password_record("clave-sintetica")
        app = create_app(users={"empleado": {"rol": "Empleado", **credentials},
                                "cliente": {"rol": "Cliente", "num_cte": 1, **credentials}},
                         audit_path=self.audit)
        self.owner, self.other, self.customer = [self.enterContext(TestClient(app, base_url="http://127.0.0.1"))
                                                  for _ in range(3)]
        for browser, user in ((self.owner, "empleado"), (self.other, "empleado"), (self.customer, "cliente")):
            browser.post("/api/login", json={"username": user, "password": "clave-sintetica"}).raise_for_status()
        self.cid = self.owner.post("/api/conversations").raise_for_status().json()["conversation_id"]
        self.customer_cid = self.customer.post("/api/conversations").raise_for_status().json()["conversation_id"]
        self.enterContext(patch("banco_agentes.conversation.Conversation", side_effect=self.seed))
        for target in ("banco_agentes.plans.connect_readonly", "banco_agentes.general_agents.create_model"):
            self.enterContext(patch(target, side_effect=AssertionError(f"Acceso externo inesperado: {target}")))
        self.enterContext(patch("banco_agentes.executive_reports.model_settings", return_value=("gemini", "doble", 30)))
        self.enterContext(patch("banco_agentes.executive_reports.create_model",
                                return_value=SimpleNamespace(model="doble", generate_content_async=self.draft)))

    def seed(self, *args, **kwargs):
        conversation = Conversation(*args, **kwargs)
        if conversation.identity.profile == "Analista":
            if self.history_23:
                restore_turns(conversation, self.history_23[1:])
            else:
                restore_analyses(conversation, self.saved)
        return conversation

    async def draft(self, request, stream=False):
        payload = json.loads(request.contents[0].parts[0].text)
        self.calls.append(payload)
        question = payload["solicitud"]
        items = payload["catalogo"]

        def first(*, vista, **matches):
            return next(row["clave"] for row in items if row["vista"] == vista and
                        all(row[key] == value for key, value in matches.items()))

        if self.history_23:
            original = self.history_23[0]
            if question == original["abierta"]:
                draft = {"alcance":"conversacion","partes":[],"pregunta":""}
            elif question == original["delimitada"]:
                parts = [{**part,"detalle":""} for part in original["seleccion_original"]]
                if self.refer_to_line:
                    # El redactor puede referirse a la serie desde la vista de línea.
                    graph = next(part for part in parts if part["vista"] == "grafica")
                    graph.update(tema="evolucion", usar=["G4.1.1"])
                    table = next(part for part in parts if part["vista"] == "tabla")
                    table["usar"] = ["T3.1"]
                draft = report_decision(*parts)
            else:
                self.assertEqual(question, "Hazme un PDF de esta gráfica")
                draft = report_decision(report_part(vista="grafica", referencia="foco"))
            yield LlmResponse(content=types.Content(role="model",parts=[types.Part(text=json.dumps(draft))]))
            return

        if question in (LITERAL_8018, PARAPHRASE):
            bars = first(vista="grafica", tema="evolucion", graficas=["barras"],
                         cortes=SEMESTER, productos=SAVINGS_PRODUCTS)
            parts = [report_part(vista="grafica", tema="evolucion", estilo="barras", agrupada=True,
                                 mensual=True, cortes=SEMESTER, productos=SAVINGS_PRODUCTS, usar=[bars],
                                 referencia="foco" if question == PARAPHRASE else "seleccion")]
            if question == LITERAL_8018:
                # La opción de cierres sin cálculo no satisface la petición. El catálogo conserva la equivalente con cálculo.
                table = first(vista="tabla", tema="saldos", cortes=[SEMESTER[0], SEMESTER[-1]],
                              productos=SAVINGS_PRODUCTS, calculo=False)
                count = first(vista="hecho", tema="clientes")
                parts[:0] = [report_part(vista="hecho", tema="clientes", usar=[count]),
                             report_part(vista="tabla", tema="saldos", cortes=[SEMESTER[0], SEMESTER[-1]],
                                         calculo=True, productos=SAVINGS_PRODUCTS, usar=[table], referencia="foco")]
        elif question == self.saved[0]["solicitud"]:
            pieces = [first(vista="analisis", tema="clientes"),
                      first(vista="analisis", tema="saldos", cortes=[SEMESTER[0], SEMESTER[-1]],
                            productos=SAVINGS_PRODUCTS),
                      first(vista="analisis", tema="evolucion", productos=SAVINGS_PRODUCTS),
                      next(row["clave"] for row in items if row["vista"] == "analisis"
                           and row["tema"] == "evolucion" and row["graficas"] == ["barras"]
                           and row["productos"] == SAVINGS_PRODUCTS)]
            parts = [report_part(usar=pieces)]
        else:
            topics = [topic for topic in ("calidad", "ranking") if topic in question]
            parts = [report_part(tema=topic, usar=[first(vista="analisis", tema=topic)]) for topic in topics]
        draft = report_decision(*parts)
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=json.dumps(draft))]))

    def export(self, question, *, browser=None, conversation=None):
        return (browser or self.owner).post("/api/chat", json={"question": question,
            "conversation_id": conversation or self.cid})

    def download(self, report):
        route = f"/api/conversations/{self.cid}/reports/{report['report_id']}"
        response = self.owner.get(route).raise_for_status()
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertEqual(self.other.get(route).status_code, 404)
        self.assertEqual(self.customer.get(route).status_code, 403)
        return response.content

    def records(self, report):
        return next(row["trace"] for line in self.audit.read_text(encoding="utf-8").splitlines()
                    if (row := json.loads(line))["trace_id"] == report["trace_id"])

    def test_original_has_one_growth_section_one_table_and_eighteen_point_chart(self):
        report = self.export(self.saved[0]["solicitud"]).raise_for_status().json()
        self.assertEqual(len(self.calls), 1)
        catalogue = self.calls[0]["catalogo"]
        self.assertTrue(any(a["titulo"] == "Crecimiento del periodo" for a in catalogue))
        events = self.records(report)
        self.assertFalse(any(record.get("sql_executed") for record in events))
        created = next(e for e in events if e["event"] == "report_created")
        self.assertEqual(created["secciones"].count("evolucion"), 1)
        self.assertEqual(created["tablas"], 1)
        self.assertEqual(created["puntos_graficas"], [18])
        with fitz.open(stream=self.download(report), filetype="pdf") as pdf:
            text = "\n".join(page.get_text().replace("ﬁ", "fi").replace("ﬂ", "fl") for page in pdf)
            self.assertEqual(sum(len(page.get_image_info()) for page in pdf), 1)
            self.assertEqual(text.splitlines().count("Crecimiento del periodo"), 1)
            summary = text.split("Resumen ejecutivo", 1)[1].split("Hallazgos", 1)[0]
            for fact in ("5.000", "TDC", "12,37 %"):
                self.assertIn(fact, summary)
            for fact in ("Cierre de enero de 2026", "Cierre de junio de 2026", "Referencias",
                         "dim.dim_cliente", "cfg.fact_sdos_captacoloca_m"):
                self.assertIn(fact, text)
            self.assertNotIn("estacional", text.lower())

    def test_quality_and_masked_ranking_use_dynamic_scope_and_own_download(self):
        self.export("Genera un informe solo de calidad.").raise_for_status()
        requests = (
            ("solo calidad", {"calidad"}),
            ("solo el ranking con alias", {"ranking"}),
            ("ranking con alias más calidad", {"ranking", "calidad"}),
        )
        for index, (question, topics) in enumerate(requests, 2):
            with self.subTest(question=question):
                report = self.export(question).raise_for_status().json()
                events = self.records(report)
                self.assertEqual(len(self.calls), index)
                self.assertFalse(any(e.get("sql_executed") for e in events))
                created = next(e for e in events if e["event"] == "report_created")
                self.assertEqual(set(created["secciones"]), topics)
                self.assertEqual(len(created["secciones"]), len(topics))
                with fitz.open(stream=self.download(report), filetype="pdf") as pdf:
                    text = "\n".join(page.get_text() for page in pdf)
                    self.assertIn("Referencias", text)
                    self.assertNotIn("num_cte", text)
                    for fact in ("Titular A", "Titular E", "DG-01"):
                        self.assertEqual(fact in text, "ranking" in topics)
                    self.assertEqual("DQ-01" in text, "calidad" in topics)
        denied = self.export("Genera un informe en PDF de calidad.", browser=self.customer,
                             conversation=self.customer_cid).raise_for_status().json()
        self.assertNotIn("report_id", denied)
        self.assertEqual(len(self.calls), len(requests) + 1)

    def test_literal_request_and_paraphrase_reuse_only_the_requested_views(self):
        for question, tables, sections in (
            (LITERAL_8018, 1, ["evolucion", "evolucion", "clientes"]),
            (PARAPHRASE, 0, ["evolucion"]),
        ):
            with self.subTest(question=question):
                report = self.export(question).raise_for_status().json()
                events = self.records(report)
                self.assertFalse(any(e.get("sql_executed") for e in events))
                created = next(e for e in events if e["event"] == "report_created")
                self.assertEqual(created["secciones"], sections)
                self.assertEqual(created["tablas"], tables)
                self.assertEqual(created["puntos_graficas"], [18])
                with fitz.open(stream=self.download(report), filetype="pdf") as pdf:
                    text = "\n".join(page.get_text() for page in pdf)
                    self.assertEqual(sum(len(p.get_image_info()) for p in pdf), 1)
                    self.assertIn("Referencias", text)
                    for fact in ("5.000", "Cierre de enero de 2026", "Cierre de junio de 2026", "12,37"):
                        self.assertEqual(fact in text, bool(tables))

    def test_pdf23_real_chat_is_chronological_in_open_and_delimited_exports(self):
        self.history_23 = saved_report_23()
        for scope, refer_to_line in (("abierta",False),("delimitada",False),("delimitada",True)):
            with self.subTest(scope=scope, line_reference=refer_to_line):
                self.refer_to_line = refer_to_line
                report = self.export(self.history_23[0][scope]).raise_for_status().json()
                events = self.records(report)
                self.assertFalse(any(e.get("sql_executed") for e in events))
                created = next(e for e in events if e["event"]=="report_created")
                self.assertEqual(created["secciones"],["saldos","clientes","evolucion"])
                self.assertEqual(created["turnos"],[1,2,4])
                self.assertEqual(created["puntos_graficas"],[18])
                self.assertEqual(created["tipos_graficas"],["barras"])
                self.assertEqual(created["tablas"],1)
                with fitz.open(stream=self.download(report),filetype="pdf") as pdf:
                    text = " ".join(" ".join(p.get_text().split()) for p in pdf)
                    text = text.replace("ﬁ","fi").replace("ﬂ","fl")
                    self.assertEqual(text.count("Crecimiento del periodo entre enero"),1)
                    self.assertEqual(text.count("Se registran 5.000 clientes"),1)
                    self.assertIn("Cierre de enero de 2026 Cierre de junio de 2026",text)
                    self.assertIn("12,37 %",text)
                    for source in ("dim.dim_cliente","cfg.fact_sdos_captacoloca_m"):
                        self.assertIn(source,text)
                    fragments = ("Se registran 5.000 clientes","Crecimiento del periodo entre enero",
                                 "Cierre de enero de 2026","Conclusión","Referencias")
                    self.assertEqual(sorted(text.index(piece) for piece in fragments),
                                     [text.index(piece) for piece in fragments])
                    images = [(page.number,i["bbox"][1]) for page in pdf for i in page.get_image_info()]
                    first_count = next((page.number,rect.y0) for page in pdf
                                       for rect in page.search_for("Se registran 5.000 clientes"))
                    self.assertEqual(len(images),1)
                    self.assertLess(images[0],first_count)
                    table_page = next(page for page in pdf if page.search_for("Cierre de enero de 2026"))
                    for close in ("53.242.238,44","360.820.445,53","26.396.792,87"):
                        self.assertTrue(table_page.search_for(close))

    def test_pdf23_chart_only_keeps_the_focused_figure(self):
        self.history_23 = saved_report_23()
        report = self.export("Hazme un PDF de esta gráfica").raise_for_status().json()
        events = self.records(report)
        self.assertFalse(any(e.get("sql_executed") for e in events))
        created = next(e for e in events if e["event"]=="report_created")
        self.assertEqual(created["turnos"],[9])
        self.assertEqual(created["tipos_graficas"],["linea"])
        self.assertEqual(created["puntos_graficas"],[18])
        self.assertEqual(created["tablas"],0)
        with fitz.open(stream=self.download(report),filetype="pdf") as pdf:
            self.assertEqual(sum(len(p.get_image_info()) for p in pdf),1)
            text = " ".join(p.get_text() for p in pdf)
            self.assertNotIn("5.000 clientes",text)
            self.assertNotIn("Cierre de enero de 2026",text)
            self.assertNotIn("dim.dim_cliente",text)
            self.assertIn("cfg.fact_sdos_captacoloca_m",text)

    def test_executive_summary_phrasing_still_enters_export_route(self):
        self.assertTrue(requested("Resume estos análisis para dirección.", has_analyses=True))
