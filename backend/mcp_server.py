"""Ferramentas MCP de leitura para o mesmo SQLite usado na central."""
import json
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from .consulta import DEFAULT_DB, consult, read_database

server = FastMCP("Novo Ambiente — Consulta de preços")
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)


@server.tool(annotations=READ_ONLY)
def listar_lotes() -> list[dict[str, str]]:
    """Lista os lotes importados e seus identificadores para consulta."""
    with read_database(DEFAULT_DB) as db:
        rows = db.execute("SELECT id, payload FROM batches ORDER BY created DESC").fetchall()
    return [dict(id=row["id"], tabela=batch["table"], fornecedor=batch["supplier"],
                 vigencia=batch["start"]) for row in rows for batch in [json.loads(row["payload"])]]


@server.tool(annotations=READ_ONLY)
def consultar_variacoes(lote_id: str, pergunta: str, data: str | None = None) -> dict[str, Any]:
    """Consulta preço, vigência e referências ao PDF de um lote. Data em AAAA-MM-DD."""
    try:
        return consult(DEFAULT_DB, lote_id, pergunta, data)
    except (ValueError, LookupError) as error:
        return {"erro": str(error), "items": []}


if __name__ == "__main__":
    server.run(transport="stdio")
