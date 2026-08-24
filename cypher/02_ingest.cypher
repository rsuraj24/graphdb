// Reference Cypher for direct LOAD CSV ingestion.
// Place sample_dataset.csv in Neo4j's configured import directory.
//
// LOAD CSV WITH HEADERS FROM 'file:///sample_dataset.csv' AS row
// MERGE (e:Employee {employee_id: row.employee_id})
// SET e.name = trim(row.employee_name)
// MERGE (d:Department {name: trim(row.department)})
// MERGE (p:Project {name: trim(row.project)})
// MERGE (s:Skill {name: trim(row.skill)})
// MERGE (e)-[:BELONGS_TO]->(d)
// MERGE (e)-[:WORKS_ON]->(p)
// MERGE (e)-[r:HAS_SKILL]->(s)
// SET r.level = trim(row.skill_level);
