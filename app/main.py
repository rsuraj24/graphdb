from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from .neo4j_client import verify
from .ingest import ingest
from .vector_search import create_skill_embeddings
from .retrieval import hybrid_retrieval

app = FastAPI(title="Neo4j Graph + Semantic Retrieval POC")

class QueryRequest(BaseModel):
    query: str
    employee_name: str | None = None
    top_k: int = 5

@app.get("/health")
def health():
    try:
        verify()
        return {"status": "ok", "neo4j": "connected"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))

@app.post("/ingest")
def ingest_data():
    result = ingest("data/sample_dataset.csv")
    return {"status": "ingested", "result": result}

@app.post("/embeddings")
def embeddings():
    create_skill_embeddings()
    return {"status": "embeddings_created"}

@app.post("/retrieve")
def retrieve(req: QueryRequest):
    return hybrid_retrieval(req.query, req.employee_name)
