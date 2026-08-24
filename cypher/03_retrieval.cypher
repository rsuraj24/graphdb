// Single-hop
MATCH (e:Employee {name: $employee_name})-[r:HAS_SKILL]->(s:Skill)
RETURN e.name AS employee, s.name AS skill, r.level AS level;

// Multi-hop
MATCH (e1:Employee {name: $employee_name})-[:WORKS_ON]->(p:Project)<-[:WORKS_ON]-(e2:Employee)
MATCH (e1)-[:HAS_SKILL]->(s:Skill)<-[:HAS_SKILL]-(e2)
WHERE e1 <> e2
RETURN p.name AS project, e2.name AS colleague, s.name AS shared_skill;

// Graph context
MATCH (e:Employee {name: $employee_name})
OPTIONAL MATCH (e)-[:BELONGS_TO]->(d:Department)
OPTIONAL MATCH (e)-[:WORKS_ON]->(p:Project)
OPTIONAL MATCH (e)-[hs:HAS_SKILL]->(s:Skill)
RETURN e.name AS employee,
       d.name AS department,
       collect(DISTINCT p.name) AS projects,
       collect(DISTINCT {name:s.name, level:hs.level}) AS skills;
