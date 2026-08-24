import pandas as pd
from pathlib import Path
from .neo4j_client import execute

QUERY = '''
UNWIND $rows AS row
MERGE (e:Employee {employee_id: row.employee_id})
SET e.name = trim(row.employee_name)
MERGE (d:Department {name: trim(row.department)})
MERGE (p:Project {name: trim(row.project)})
MERGE (s:Skill {name: trim(row.skill)})
MERGE (e)-[:BELONGS_TO]->(d)
MERGE (e)-[:WORKS_ON]->(p)
MERGE (e)-[r:HAS_SKILL]->(s)
SET r.level = trim(row.skill_level)
RETURN count(*) AS processed
'''

def ingest(csv_path: str):
    df = pd.read_csv(csv_path).fillna("")
    return execute(QUERY, rows=df.to_dict(orient="records"))

if __name__ == "__main__":
    result = ingest(str(Path(__file__).resolve().parents[1] / "data" / "sample_dataset.csv"))
    print(result)
