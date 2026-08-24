from neo4j import GraphDatabase
from .config import NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE

driver = GraphDatabase.driver(
    NEO4J_URI,
    auth=(NEO4J_USERNAME, NEO4J_PASSWORD),
)

def verify():
    driver.verify_connectivity()

def execute(query: str, **params):
    records, summary, keys = driver.execute_query(
        query,
        parameters_=params,
        database_=NEO4J_DATABASE,
    )
    return [r.data() for r in records]

def close():
    driver.close()
