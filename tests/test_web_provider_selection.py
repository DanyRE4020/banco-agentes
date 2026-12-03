import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from google.genai import types

from banco_agentes.auth import password_record
from banco_agentes.document_content import Fragment
from banco_agentes.documents import OllamaDocumentReader
from banco_agentes.providers import ModelCallError, TURN_PROVIDER, model_settings
from banco_agentes.web import create_app


class WebProviderSelectionTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        async def run(question, *, session, timeout):
            self.calls.append((session.profile, TURN_PROVIDER.get(), model_settings()[0]))
            if question == "Fallo de proveedor":
                raise ModelCallError("Proveedor no disponible")
            return {"answer": "Turno verificado."}

        self.password = "sintetica-selector-local"
        users = {"cliente": {"rol": "Cliente", "num_cte": 7, **password_record(self.password)},
                 "empleado": {"rol": "Empleado", "num_cte": None, **password_record(self.password)}}
        self.app = create_app(run, audit_path=None, users=users, model_info={"provider": "gemini"})
        self.http = self.enterContext(TestClient(self.app, base_url="http://127.0.0.1"))
        self.login(self.http, "cliente")

    def login(self, http, user):
        http.post("/api/login", json={"username": user, "password": self.password}).raise_for_status()

    def conversation(self):
        return self.http.post("/api/conversations").json()["conversation_id"]

    def turn(self, conversation_id, question="Turno de prueba", **extra):
        return self.http.post("/api/chat", json={"conversation_id": conversation_id, "question": question, **extra})

    def test_portal_only_offers_gemini_and_rejects_other_providers(self):
        catalog = self.http.get("/api/providers").json()
        self.assertEqual(catalog["default"], "gemini")
        self.assertEqual([item["provider"] for item in catalog["providers"]], ["gemini"])
        cid = self.conversation()
        route = f"/api/conversations/{cid}/provider"
        self.assertEqual(self.http.post(route, json={"provider": "ollama"}).status_code, 422)
        self.assertEqual(self.turn(cid, provider="ollama").status_code, 422)
        self.assertEqual(self.calls, [])
        draft = self.http.get(route).json()
        self.assertEqual(draft["provider"], "gemini")
        self.assertFalse(draft["locked"])

    def test_conversations_use_gemini_and_lock_after_first_turn(self):
        first, second = self.conversation(), self.conversation()
        route = f"/api/conversations/{first}/provider"
        for cid in (first, second, first):
            response = self.turn(cid)
            response.raise_for_status()
            self.assertEqual(response.json()["conversation_model"]["provider"], "gemini")
            self.assertTrue(response.json()["conversation_model"]["locked"])
        self.assertEqual(self.calls, [("Cliente", "gemini", "gemini")] * 3)
        self.assertEqual(self.http.get(route).json()["locked"], True)
        self.assertEqual(TURN_PROVIDER.get(), None)
        with TestClient(self.app, base_url="http://127.0.0.1") as other:
            self.login(other, "empleado")
            self.assertEqual(other.get(route).status_code, 404)
            self.assertEqual(other.post(route, json={"provider": "gemini"}).status_code, 404)

    def test_provider_failure_keeps_gemini_for_retry(self):
        cid = self.conversation()
        failure = self.turn(cid, "Fallo de proveedor", provider="gemini")
        self.assertEqual(failure.status_code, 503)
        self.assertTrue(failure.json()["conversation_model"]["locked"])
        retry = self.turn(cid)
        retry.raise_for_status()
        self.assertEqual(retry.json()["conversation_model"]["provider"], "gemini")
        self.assertEqual(self.calls, [("Cliente", "gemini", "gemini"), ("Cliente", "gemini", "gemini")])


class LocalVisionTransportTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_reader_uses_vision_transport_with_image(self):
        local = AsyncMock(return_value=('{"estado":"ausente","citas":[]}', {"eval_count": 12}))
        reader = OllamaDocumentReader()
        with patch("banco_agentes.documents.local_structured", local):
            result, metrics = await reader._generate(
                [types.Part.from_bytes(data=b"imagen-de-prueba", mime_type="image/png")], "Lee.", Fragment)
        self.assertEqual(result["estado"], "ausente")
        self.assertTrue(local.call_args.kwargs["images"])
        self.assertEqual(local.call_args.kwargs["model"], "qwen2.5vl:3b")
        self.assertEqual(metrics["reader_diagnostics"]["provider"], "ollama")
