"""
main.py — FastAPI application exposing the BI dashboard pipeline.

Endpoints:
  POST /connect            -> validate + store the user's database connection details
  GET  /schema             -> return the schema of the connected database
  POST /reports            -> report suggestions for a table (or overview), cached
  POST /reports/regenerate -> force a fresh set of report suggestions
  POST /pipeline           -> run the full pipeline: reports -> SQL -> execute -> results + charts

PLACE THIS FILE INSIDE app/backend/ (alongside db.py, schema.py, etc.) and run from there:
    uvicorn main:app --reload
Interactive docs at:  http://localhost:8000/docs

Note (prototype): the connection details are held in a single server-side store,
and the username is supplied by the frontend login. Production would use proper
per-user sessions and an authentication layer.
"""

from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from db import get_user_db, set_user_details
from schema import build_schema, get_table_labels
from report_store import get_or_create_reports, regenerate_reports
from pipeline import pipeline
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # for dev; restrict in production
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prototype server-side store for the current connection (production: per-user sessions).
current_connection = {}


# ---------- request models ----------

class ConnectionDetails(BaseModel):
    host: str
    dbname: str
    user: str
    password: str
    port: int = 5432


class ReportRequest(BaseModel):
    username: str
    table: Optional[str] = None      # None (or omitted) = overview


class PipelineRequest(BaseModel):
    username: str
    table: Optional[str] = None


# ---------- helpers ----------

def _require_connection():
    """Ensure a database has been connected; otherwise 400."""
    if "details" not in current_connection:
        raise HTTPException(status_code=400,
                            detail="No database connected. Please connect first.")
    return current_connection["details"]


def _load_schema():
    """Open the connected database (using stored details), build its schema, close."""
    _require_connection()
    conn = get_user_db()          # no args -> uses the stored details
    schema = build_schema(conn)
    conn.close()
    return schema


# ---------- endpoints ----------

@app.post("/connect")
def connect(details: ConnectionDetails):
    """Validate the database details by attempting a connection, and store them."""
    try:
        conn = get_user_db(
            dbname=details.dbname,
            user=details.user,
            password=details.password,
            host=details.host,
            port=details.port,
        )
        conn.close()
    except Exception:
        raise HTTPException(status_code=400,
                            detail="Could not connect. Please check your database details.")

    # Store the details both for the API's own guard and for the shared db store
    # (so run_readonly / pipeline can connect via get_user_db() with no args).
    current_connection["details"] = details.dict()
    set_user_details(details.dict())
    return {"message": "Connected successfully"}


@app.get("/schema")
def get_schema():
    """Return the schema (DDL) of the connected database, plus friendly table labels.

    `labels` maps each table name to a human-readable label (from the database's own
    table COMMENT when set, otherwise a prettified table name). The frontend uses these
    for plain-language display; reading them is a fast catalog lookup, no LLM."""
    _require_connection()
    conn = get_user_db()
    schema = build_schema(conn)
    labels = get_table_labels(conn)
    conn.close()
    return {"schema": schema, "labels": labels}


@app.post("/reports")
def get_reports(request: ReportRequest):
    """Return the report suggestions for a table (or overview). Cached per user+table."""
    schema = _load_schema()
    reports = get_or_create_reports(request.username, request.table, schema)
    return {"reports": reports}


@app.post("/reports/regenerate")
def regenerate(request: ReportRequest):
    """Force a fresh set of report suggestions, replacing the cached one."""
    schema = _load_schema()
    reports = regenerate_reports(request.username, request.table, schema)
    return {"reports": reports}


@app.post("/pipeline")
def run_pipeline(request: PipelineRequest):
    """Run the full pipeline: get reports, generate + run SQL for each with
    self-correction, and attach chart suggestions to each result."""
    results = pipeline(request.username, request.table)

    return {"results": results}