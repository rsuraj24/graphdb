from .neo4j_client import execute
from .vector_search import vector_search

def graph_retrieval(employee_name: str):
    q = """
    MATCH (e:Employee {name:$employee_name})
    OPTIONAL MATCH (e)-[:BELONGS_TO]->(d:Department)
    OPTIONAL MATCH (e)-[:WORKS_ON]->(p:Project)
    OPTIONAL MATCH (e)-[hs:HAS_SKILL]->(s:Skill)
    RETURN e.name AS employee,
           d.name AS department,
           collect(DISTINCT p.name) AS projects,
           collect(DISTINCT {name:s.name, level:hs.level}) AS skills
    """
    return execute(q, employee_name=employee_name)

def hybrid_retrieval(query: str, employee_name: str | None = None):
    return {
        "semantic_results": vector_search(query),
        "graph_context": graph_retrieval(employee_name) if employee_name else []
    }
