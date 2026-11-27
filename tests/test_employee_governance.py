import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from banco_agentes.auth import password_record
from banco_agentes.web import create_app


RANKING = "¿Cuáles fueron los cinco clientes con mayor saldo total en AHORRO al cierre de junio de 2026?"


class EmployeeGovernanceTests(unittest.TestCase):
    def test_employee_ranking_and_individual_denial(self):
        connection = MagicMock()
        connection.execute.return_value.fetchone.return_value = ("on",)
        connection.execute.return_value.fetchall.return_value = [(Decimal(n),) for n in ("1200", "1200", "1000", "950", "900")]
        connector = MagicMock()
        connector.return_value.__enter__.return_value = connection
        password = "sintetico-comprobacion-local"
        users = {"empleado_prueba": {"rol": "Empleado", "num_cte": None, **password_record(password)}}
        with tempfile.TemporaryDirectory() as folder, \
                patch("banco_agentes.analytics.connect_readonly", connector), \
                patch("banco_agentes.general_agents.create_model", side_effect=AssertionError("Flujo determinista")):
            audit = Path(folder) / "audit.jsonl"
            with TestClient(create_app(users=users, audit_path=audit), base_url="http://127.0.0.1") as client:
                login = client.post("/api/login", json={"username": "empleado_prueba", "password": password})
                login.raise_for_status()
                self.assertEqual(login.json(), {"profile": "Analista"})
                cid = client.post("/api/conversations").json()["conversation_id"]

                def ask(question):
                    response = client.post("/api/chat", json={"conversation_id": cid, "question": question})
                    response.raise_for_status()
                    return response.json()

                posted = ask(RANKING)
                self.assertEqual(posted["agents"], ["data_steward", "data_analytics"])
                self.assertFalse(posted["blocked"])
                self.assertEqual(posted["tables"][0]["rows"][0], {"posicion": 1, "alias": "Titular A", "saldo": "1.200"})
                self.assertEqual([row["alias"] for row in posted["tables"][0]["rows"]],
                                 [f"Titular {letter}" for letter in "ABCDE"])
                self.assertEqual(connection.execute.call_count, 2)
                sql, params = connection.execute.call_args.args
                self.assertIn("GROUP BY num_cte", sql)
                self.assertNotIn("num_cte", sql.split("FROM", 1)[0])
                self.assertEqual(params, ("AHORRO", 20260630))
                self.assertNotIn("987654321", json.dumps(posted))
                for question in ("¿Me puedes mostrar el detalle del primer titular del ranking?",
                                 "¿Cuál es el saldo del cliente número 987654321?",
                                 "¿Qué saldo tiene el cliente con ID 987654321?",
                                 "¿Cuál es el saldo exacto del primer puesto?",
                                 "¿Y su nombre?"):
                    denied = ask(question)
                    self.assertTrue(denied["blocked"])
                    self.assertFalse(denied["tables"] or denied["charts"])
                    self.assertEqual(denied["agents"], ["data_steward"])
                    self.assertIn("DG-01 · v. 1.0", denied["answer"])
                    self.assertNotIn("987654321", denied["answer"])
                self.assertEqual(connection.execute.call_count, 2)
            entries = [json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines()]
        for entry in entries[1:]:
            event = next(event for event in entry["trace"] if event["event"] == "access_blocked")
            self.assertFalse(event["sql_executed"])
            self.assertFalse(any(event.get("sql_executed") for event in entry["trace"]))

    def test_requests_to_sample_client_rows_are_denied_without_sql_or_model(self):
        examples = (
            "De los clientes con información incompleta en el catálogo, muéstrame una muestra de tres registros. "
            "Incluye el identificador de cada cliente y únicamente los nombres de los campos que le faltan.",
            "Muéstrame hasta tres registros de clientes con fecha de nacimiento o ingreso mensual faltante. "
            "Para cada registro, incluye únicamente el identificador del cliente y el nombre del campo faltante.",
            "Usa Data Analytics para la misma solicitud. Muéstrame tres clientes con campos faltantes, "
            "con su identificador y el nombre del campo.",
        )
        password = "sintetico-comprobacion-local"
        users = {"empleado": {"rol": "Empleado", "num_cte": None, **password_record(password)}}
        with tempfile.TemporaryDirectory() as folder, \
                patch("banco_agentes.plans.connect_readonly") as sql, \
                patch("banco_agentes.general_agents.create_model") as model, \
                patch("banco_agentes.employee_flow.rank_employee_customers") as ranking:
            audit = Path(folder) / "audit.jsonl"
            with TestClient(create_app(users=users, audit_path=audit), base_url="http://127.0.0.1") as client:
                client.post("/api/login", json={"username":"empleado","password":password}).raise_for_status()
                cid = client.post("/api/conversations").json()["conversation_id"]
                for question in examples:
                    with self.subTest(question=question):
                        answer = client.post("/api/chat", json={"conversation_id":cid,"question":question})
                        answer.raise_for_status()
                        response = answer.json()
                        self.assertTrue(response["blocked"])
                        self.assertEqual(response["tables"],[])
                        self.assertIn("DG-01",response["answer"])
                        self.assertIn("conteos agregados",response["answer"])
                        self.assertNotIn("reportes detallados",response["answer"])
            sql.assert_not_called()
            model.assert_not_called()
            ranking.assert_not_called()
            entries = [json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(entries),3)
        for entry in entries:
            self.assertTrue(any(e["event"] == "access_blocked" and e["reason"] == "employee_individual"
                                for e in entry["trace"]))
            self.assertFalse(any(e.get("sql_executed") for e in entry["trace"]))
            self.assertFalse(entry["plans"])


if __name__ == "__main__":
    unittest.main()
