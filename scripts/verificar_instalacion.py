"""Comprueba la base iniciada desde Compose con las dos conexiones de aplicación."""
import argparse
import json
import sys
from pathlib import Path

from psycopg.errors import InsufficientPrivilege, UndefinedObject

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from banco_agentes.analytics import connect_readonly
from banco_agentes.catalog import load_catalog
from banco_agentes.client_access import connect_client_socket
from banco_agentes.knowledge import search_documents
from banco_agentes.rag import Retriever


def check(condition, message):
    if not condition:
        raise RuntimeError(message)


def denied(db, sql, expected):
    try:
        with db.transaction():
            db.execute(sql).fetchone()
    except expected:
        return
    raise RuntimeError("El rol pudo ejecutar una consulta restringida.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rag", action="store_true", help="Verifica también la ingesta y la recuperación vectorial.")
    args = parser.parse_args()
    load_catalog()
    term = search_documents("¿Cómo se calcula la pérdida después de las recuperaciones?")
    check(term["hits"] and term["hits"][0]["name"] == "NCLAMTS", "Falló el glosario de tarjetas.")

    with connect_readonly() as analyst:
        count = analyst.execute("SELECT count(*) FROM dim.dim_cliente").fetchone()[0]
        check(count == 5000, "El catálogo sintético de clientes no tiene 5000 filas.")
        check(analyst.execute("SHOW transaction_read_only").fetchone()[0] == "on", "Analista admite escritura.")
        holders = analyst.execute("SELECT num_cte FROM dim.dim_cliente ORDER BY num_cte LIMIT 2").fetchall()
        docs, fragments = analyst.execute(
            "SELECT count(DISTINCT file), count(*) FROM docs.fragments WHERE corpus = %s",
            ("bank_documents",),
        ).fetchone()

    with connect_client_socket() as client:
        check(client.execute("SELECT current_user, current_setting('transaction_read_only')").fetchone()
              == ("banco_cliente", "on"), "El rol de Cliente es incorrecto.")
        denied(client, "SELECT saldo_mes FROM cliente.saldos LIMIT 1", UndefinedObject)
        denied(client, "SELECT saldo_mes FROM cfg.fact_sdos_captacoloca_m LIMIT 1", InsufficientPrivilege)
        denied(client, "SELECT id FROM docs.fragments LIMIT 1", InsufficientPrivilege)
        for (own,), (other,) in (holders, holders[::-1]):
            client.execute("SELECT set_config('app.num_cte', %s, true)", (str(own),))
            check(client.execute("SELECT count(*) FROM cliente.saldos WHERE num_cte = %s", (own,)).fetchone()[0] == 24,
                  "El titular no tiene los seis meses por cuatro productos.")
            check(client.execute("SELECT count(*) FROM cliente.saldos WHERE num_cte = %s", (other,)).fetchone()[0] == 0,
                  "La vista de saldos expuso otro titular.")
            check(client.execute("SELECT count(*) FROM cliente.movimientos WHERE num_cte = %s", (other,)).fetchone()[0] == 0,
                  "La vista de movimientos expuso otro titular.")

    if args.rag:
        check((docs, fragments) == (12, 111), "El corpus de referencia no tiene 12 documentos y 111 fragmentos.")
        result = Retriever().search("Requisitos para solicitar Tarjeta de Crédito Clásica e ingreso mensual mínimo")
        check(result["pgvector_used"] and any("DOC-11" in hit["source"]["file"] for hit in result["hits"]),
              "La recuperación vectorial no encontró la fuente DOC-11.")
    print(json.dumps({"clientes": count, "documentos": docs, "fragmentos": fragments,
                      "roles_y_aislamiento": "ok", "glosario": "ok", "recuperacion_rag": "ok" if args.rag else "omitida"},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
