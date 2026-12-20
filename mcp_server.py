
import os
import hmac

from fastmcp import FastMCP
from sqlglot import parse, exp

import database as db


# --------------------------------------------------
# 1. Initialize MCP Server
# --------------------------------------------------

mcp = FastMCP("Databricks-MCP-Server")


# --------------------------------------------------
# 2. TOOL A - List Catalogs
# --------------------------------------------------

@mcp.tool
def list_catalogs() -> list[dict]:

    """
    List all catalogs available in the Databricks workspace.
    """

    return db.list_catalogs()


# --------------------------------------------------
# 3. TOOL B - List Tables
# --------------------------------------------------

@mcp.tool
def list_tables(catalog: str, schema: str) -> list[dict]:

    """
    List all tables available in a given catalog and schema.

    Args:
        catalog: Databricks catalog name.
        schema: Databricks schema name.
    """

    if not catalog.strip() or not schema.strip():
        raise ValueError("Catalog and schema cannot be empty")

    return db.list_tables(catalog, schema)


# --------------------------------------------------
# 4. SQL Validation
# --------------------------------------------------

def validate_select_query(query: str):

    """
    Allow only a single SELECT or WITH ... SELECT query.
    Reject DML and DDL statements.
    """

    if not query or not query.strip():
        raise ValueError("Query cannot be empty")

    try:
        statements = parse(query, read="databricks")
    except Exception as exc:
        raise ValueError(f"Invalid SQL query: {exc}")

    if len(statements) != 1:
        raise ValueError("Only one SQL statement is allowed")

    statement = statements[0]

    # SELECT, UNION and other read-only query expressions
    # are represented by Query expressions in SQLGlot.
    if not isinstance(statement, exp.Query):
        raise ValueError("Only SELECT queries are allowed")

    # Prevent SELECT INTO operations.
    if statement.find(exp.Into):
        raise ValueError("SELECT INTO is not allowed")


# --------------------------------------------------
# 5. TOOL C - Execute SELECT Query
# --------------------------------------------------

@mcp.tool
def execute_select_query(
    query: str,
    max_rows: int = 100
) -> list[dict]:

    """
    Execute a SELECT query against Databricks.

    Only SELECT queries are allowed.
    Maximum result size is 500 rows.

    Args:
        query: SQL SELECT query.
        max_rows: Maximum number of rows to return.
    """

    validate_select_query(query)

    if not 1 <= max_rows <= 500:
        raise ValueError("max_rows must be between 1 and 500")

    return db.execute_query(query, max_rows)


# --------------------------------------------------
# 6. Authentication Middleware
# --------------------------------------------------

class ApiKeyMiddleware:

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        # Protect only the MCP endpoint.
        if scope.get("path", "").rstrip("/") != "/api/mcp":
            return await self.app(scope, receive, send)

        expected_key = os.environ.get("MCP_API_KEY")

        # Fail closed on Vercel if the secret is missing.
        if not expected_key and os.environ.get("VERCEL"):
            status = 500
            body = b'{"error":"Server authentication is not configured"}'

        else:
            headers = dict(scope.get("headers", []))

            supplied_key = headers.get(
                b"x-mcp-api-key", b""
            ).decode()

            # No local key means local development is unauthenticated.
            if not expected_key:
                return await self.app(scope, receive, send)

            if not hmac.compare_digest(supplied_key, expected_key):
                status = 403
                body = b'{"error":"Invalid API key"}'
            else:
                return await self.app(scope, receive, send)

        await send({
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json")
            ]
        })

        await send({
            "type": "http.response.body",
            "body": body
        })





# --------------------------------------------------
# 7. HTTP Transport for Vercel
# --------------------------------------------------

mcp_app = mcp.http_app(
    path="/api/mcp",
    stateless_http=True,
    json_response=True
)

# Final ASGI application for Vercel
app = mcp_app
