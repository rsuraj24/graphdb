import unittest
from unittest.mock import patch

from neo4j_graph_rag_poc.app.matching_agent import (
    _deep_analysis_node,
    _parse_request,
    _rank_candidates,
    _report_node,
    build_agent,
    extract_requirements,
    respond,
)


class MatchingAgentTests(unittest.TestCase):
    def test_extracts_must_have_nice_to_have_and_years(self):
        with patch("neo4j_graph_rag_poc.app.matching_agent._known_skills", return_value={"Python", "React"}):
            requirements = extract_requirements(
                "Must have Python. React is nice to have. 3+ years experience."
            )
        self.assertEqual(requirements["must_have"], ["Python"])
        self.assertEqual(requirements["nice_to_have"], ["React"])
        self.assertEqual(requirements["min_years_experience"], 3)

    def test_natural_language_search_is_parsed(self):
        parsed = _parse_request({"conversation_history": ["Find me candidates with React and 3+ years experience"]})
        self.assertEqual(parsed["intent"], "search")
        self.assertIn("React", parsed["job_description"])

    def test_compare_top_three_intent(self):
        parsed = _parse_request({"conversation_history": ["Compare the top 3 matches side by side"]})
        self.assertEqual(parsed["intent"], "compare")

    def test_why_ranked_higher_intent(self):
        parsed = _parse_request({"conversation_history": ["Why did John rank higher than Jane?"]})
        self.assertEqual(parsed["intent"], "why")

    def test_iterative_refinement_preserves_and_extends_jd(self):
        parsed = _parse_request({
            "conversation_history": ["Add AWS as a nice-to-have"],
            "job_description": "Find candidates with Python",
        })
        self.assertIn("Python", parsed["job_description"])
        self.assertIn("AWS", parsed["job_description"])

    def test_rank_explains_skill_match_and_unknown_experience(self):
        ranked = _rank_candidates(
            [{"name": "A", "candidate_id": "E1", "skills": [{"name": "React", "level": "Advanced"}]}],
            {"must_have": ["React"], "nice_to_have": [], "min_years_experience": 3},
        )
        self.assertEqual(ranked[0]["score"], 100)
        self.assertTrue(any("not recorded" in gap for gap in ranked[0]["gaps"]))
        analyzed = _deep_analysis_node({"shortlist": ranked, "requirements": {}})
        self.assertEqual(analyzed["shortlist"][0]["recommendation"], "Needs more data")

    def test_borderline_candidate_receives_improvement_suggestion(self):
        ranked = _rank_candidates(
            [{"name": "A", "candidate_id": "E1", "skills": [{"name": "React", "level": "Intermediate"}]}],
            {"must_have": ["React", "Python"], "nice_to_have": [], "min_years_experience": None},
        )
        analyzed = _deep_analysis_node({"shortlist": ranked, "requirements": {}})
        self.assertEqual(analyzed["shortlist"][0]["score"], 50)
        self.assertIn("python", analyzed["shortlist"][0]["improvement_suggestion"].casefold())

    def test_checkpointed_conversation_refines_existing_criteria(self):
        profiles = [{
            "candidate_id": "E1",
            "name": "Rahul",
            "skills": [{"name": "Python", "level": "Advanced"}],
            "projects": ["GraphRAG"],
        }]
        with patch("neo4j_graph_rag_poc.app.matching_agent.search_resumes", return_value=(profiles, "")):
            agent = build_agent()
            first = respond(agent, "Find candidates with Python", "test-thread")
            second = respond(agent, "Add AWS as a nice-to-have", "test-thread")

        self.assertIn("Rahul", first["response"])
        self.assertEqual(second["requirements"]["must_have"], ["Python"])
        self.assertEqual(second["requirements"]["nice_to_have"], ["AWS"])
        self.assertEqual(len(second["conversation_history"]), 2)
        self.assertTrue(second["awaiting_feedback"])
        self.assertIn("GraphRAG", first["response"])

    def test_why_report_cites_differentiating_skill(self):
        shortlist = [
            {
                "candidate_id": "E1", "name": "John", "score": 100,
                "matched_must_have": ["python"], "matched_nice_to_have": [],
                "strengths": ["Python (Advanced)"], "gaps": [], "project_evidence": ["GraphRAG"],
            },
            {
                "candidate_id": "E2", "name": "Jane", "score": 0,
                "matched_must_have": [], "matched_nice_to_have": [],
                "strengths": [], "gaps": ["python"], "project_evidence": [],
            },
        ]
        with patch("neo4j_graph_rag_poc.app.matching_agent.compare_candidates", return_value=[]):
            report = _report_node({
                "current_query": "Why did John rank higher than Jane?",
                "intent": "why",
                "shortlist": shortlist,
                "requirements": {},
            })
        self.assertIn("must-have skills (python)", report["response"])
        self.assertIn("GraphRAG", report["response"])


if __name__ == "__main__":
    unittest.main()