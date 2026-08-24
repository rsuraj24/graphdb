from sentence_transformers import SentenceTransformer
from .config import EMBEDDING_MODEL, TOP_K
from .neo4j_client import execute

_model = SentenceTransformer(EMBEDDING_MODEL)

def create_skill_embeddings():
    skills = execute("MATCH (s:Skill) RETURN s.name AS name")
    for item in skills:
        vector = _model.encode(
            item["name"],
            normalize_embeddings=True
        ).tolist()
        execute(
            "MATCH (s:Skill {name:$name}) SET s.embedding=$embedding",
            name=item["name"],
            embedding=vector,
        )

def vector_search(query: str, k: int = TOP_K):
    vector = _model.encode(query, normalize_embeddings=True).tolist()
    q = """
    CALL db.index.vector.queryNodes(
        'employee_skill_vector', $k, $embedding
    )
    YIELD node, score
    OPTIONAL MATCH (e:Employee)-[r:HAS_SKILL]->(node)
    RETURN node.name AS skill,
           score,
           collect({employee:e.name, level:r.level}) AS people
    ORDER BY score DESC
    """
    return execute(q, k=k, embedding=vector)
