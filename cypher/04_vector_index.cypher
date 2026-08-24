// all-MiniLM-L6-v2 produces 384-dimensional embeddings.
CREATE VECTOR INDEX employee_skill_vector IF NOT EXISTS
FOR (n:Skill)
ON n.embedding
OPTIONS {
  indexConfig: {
    `vector.dimensions`: 384,
    `vector.similarity_function`: 'cosine'
  }
};
