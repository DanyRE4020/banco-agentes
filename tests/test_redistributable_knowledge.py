import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from banco_agentes import knowledge


class RedistributableKnowledgeTests(unittest.TestCase):
    def test_glossary_without_excel_preserves_exact_and_paraphrase_search(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(knowledge, "DICTIONARY", Path(folder) / "absent.json"):
            glossary = knowledge.load_dictionary()
            terms = {entry["name"] for entry in glossary["entries"]}
            self.assertEqual(len(terms), 22)
            for term in sorted(terms):
                with self.subTest(term=term):
                    hits = knowledge.search_documents(f"¿Qué significa {term}?")["hits"]
                    self.assertEqual([entry["name"] for entry in hits], [term])
            for question in ("¿Qué significa NCLAMTS?", "¿Cómo se calcula la pérdida después de las recuperaciones?"):
                with self.subTest(question=question):
                    result = knowledge.search_documents(question)
                    self.assertEqual([entry["name"] for entry in result["hits"]], ["NCLAMTS"])
                    self.assertIn("GCLAMTS-RECOVERYAMTS", knowledge.format_documents(result))
                    self.assertIn("glosario_tarjetas.json · Entrada NCLAMTS", knowledge.format_documents(result))
            result = knowledge.search_documents("¿Qué documentos necesito para solicitar Crédito Nómina?")
            products = {entry.get("product") for entry in result["hits"]}
            self.assertIn("Crédito Nómina", products)
            self.assertNotIn("Crédito Personal", products)
            self.assertTrue(all("url" in entry["source"] for entry in result["hits"]))

    def test_authorized_import_keeps_integrity_and_source_location(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            excel = root / "autorizado.xlsx"
            excel.write_bytes(b"original")
            dictionary = root / "importado.json"
            dataset = {
                "source_sha256": hashlib.sha256(excel.read_bytes()).hexdigest(),
                "entries": [{"source": {"file": excel.name, "sheet": "Hoja1", "row": 2}}],
            }
            dictionary.write_text(json.dumps(dataset), encoding="utf-8")
            with patch.object(knowledge, "DICTIONARY", dictionary), patch.object(knowledge, "ROOT", root):
                source = knowledge.load_dictionary()["entries"][0]["source"]
                self.assertEqual(knowledge.dictionary_location(source), "Hoja Hoja1 · fila 2")
                excel.write_bytes(b"alterado")
                with self.assertRaisesRegex(ValueError, "desactualizado"):
                    knowledge.load_dictionary()
