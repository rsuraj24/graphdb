# Neo4j Graph + Semantic Retrieval POC

This POC implements the five items shown in the provided screenshot:

1. Analyze dataset and design a Neo4j graph model
2. Load data into Neo4j
3. Explore Cypher-based single-hop and multi-hop retrieval
4. Explore semantic/vector retrieval using Neo4j vector index
5. Implement a small FastAPI retrieval component

## Graph model

Nodes:
- Employee(employee_id, name)
- Department(name)
- Project(name)
- Skill(name, embedding)

Relationships:
- Employee -[:BELONGS_TO]-> Department
- Employee -[:WORKS_ON]-> Project
- Employee -[:HAS_SKILL {level}]-> Skill

The ingestion uses MERGE on business keys to avoid duplicate entities.

## Setup

Create a Neo4j AuraDB Free instance and put its URI, username and password in `.env`.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux/macOS
source .venv/bin/activate

pip install -r requirements.txt
```

Copy `.env.example` to `.env`.

Run ingestion:

```bash
python -m app.ingest
```

Create the vector index by running `cypher/04_vector_index.cypher` in Neo4j Browser.

Create embeddings:

```bash
python -c "from app.vector_search import create_skill_embeddings; create_skill_embeddings()"
```

Start API:

```bash
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## POC demonstrations

Traditional graph:
- What skills does Suraj have?
- Who works with Suraj on GraphRAG?
- Which colleagues share a skill with Suraj?

Semantic:
- "people with programming skills"
- "graph database skills"
- "AI workflow/orchestration skills"

Hybrid:
`POST /retrieve` returns semantic results plus structured graph context. An LLM can consume this context later to produce a grounded answer.

## Important note

The screenshot contains the POC requirements but not the actual dataset. Therefore a small sample dataset is included. Replace `data/sample_dataset.csv` and adapt the graph model when the real dataset is available.
