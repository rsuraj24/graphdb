import operator
import re
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph


class MatchingState(TypedDict, total=False):
    conversation_history: Annotated[list[str], operator.add]
    current_query: str
    job_description: str
    intent: str
    requirements: dict[str, Any]
    candidates: list[dict[str, Any]]
    shortlist: list[dict[str, Any]]
    response: str
    awaiting_feedback: bool
    comparison_ids: list[str]
    retrieval_note: str


_COMMON_SKILLS = {
    "AWS", "Azure", "C++", "CSS", "Django", "Docker", "FastAPI", "GCP",
    "GraphQL", "Java", "JavaScript", "Kubernetes", "LangChain", "LangGraph",
    "MongoDB", "Neo4j", "Node.js", "PostgreSQL", "Python", "React", "Redis",
    "REST", "SQL", "TypeScript",
}
_NICE_TO_HAVE = re.compile(r"nice[\s-]+to[\s-]+have|preferred|bonus|good[\s-]+to[\s-]+have|plus", re.I)
_YEARS = re.compile(r"(?:at least\s+|minimum of\s+)?(\d+)\s*\+?\s*(?:years?|yrs?)", re.I)


def _execute(query: str, **params: Any) -> list[dict[str, Any]]:
    from .neo4j_client import execute

    return execute(query, **params)


def _known_skills() -> set[str]:
    try:
        rows = _execute("MATCH (s:Skill) RETURN s.name AS name")
        return _COMMON_SKILLS | {row["name"] for row in rows if row.get("name")}
    except Exception:
        return _COMMON_SKILLS


def extract_requirements(jd: str) -> dict[str, Any]:
    """Extract skill requirements and an optional minimum experience threshold."""
    must_have: set[str] = set()
    nice_to_have: set[str] = set()
    sentences = re.split(r"[\n;.!]+", jd)

    for sentence in sentences:
        is_nice = bool(_NICE_TO_HAVE.search(sentence))
        for skill in _known_skills():
            if re.search(r"(?<!\w)" + re.escape(skill) + r"(?!\w)", sentence, re.I):
                (nice_to_have if is_nice else must_have).add(skill)

    minimum_years = [int(match.group(1)) for match in _YEARS.finditer(jd)]
    return {
        "must_have": sorted(must_have, key=str.casefold),
        "nice_to_have": sorted(nice_to_have, key=str.casefold),
        "min_years_experience": max(minimum_years) if minimum_years else None,
        "source": jd,
    }


def search_resumes(query: str) -> tuple[list[dict[str, Any]], str]:
    """Search employee profiles and use the existing skill-vector RAG when available."""
    rag_people: set[str] = set()
    note = ""
    try:
        from .vector_search import vector_search

        for row in vector_search(query):
            for person in row.get("people", []):
                if person.get("employee"):
                    rag_people.add(person["employee"])
    except Exception as exc:
        note = f"Semantic search unavailable ({type(exc).__name__}); used graph profiles."

    profiles = _execute(
        """
        MATCH (e:Employee)
        OPTIONAL MATCH (e)-[hs:HAS_SKILL]->(s:Skill)
        OPTIONAL MATCH (e)-[:WORKS_ON]->(p:Project)
        OPTIONAL MATCH (e)-[:BELONGS_TO]->(d:Department)
        RETURN e.employee_id AS candidate_id, e.name AS name,
               collect(DISTINCT {name:s.name, level:hs.level}) AS skills,
               collect(DISTINCT p.name) AS projects,
               head(collect(DISTINCT d.name)) AS department
        ORDER BY e.name
        """
    )
    for profile in profiles:
        profile["rag_match"] = profile.get("name") in rag_people
    return profiles, note


def compare_candidates(candidate_ids: list[str]) -> list[dict[str, Any]]:
    """Return graph-backed profiles for a side-by-side candidate comparison."""
    if not candidate_ids:
        return []
    return _execute(
        """
        MATCH (e:Employee)
        WHERE e.employee_id IN $candidate_ids
        OPTIONAL MATCH (e)-[hs:HAS_SKILL]->(s:Skill)
        OPTIONAL MATCH (e)-[:WORKS_ON]->(p:Project)
        RETURN e.employee_id AS candidate_id, e.name AS name,
               collect(DISTINCT {name:s.name, level:hs.level}) AS skills,
               collect(DISTINCT p.name) AS projects
        ORDER BY e.name
        """,
        candidate_ids=candidate_ids,
    )


def generate_interview_questions(candidate_id: str) -> list[str]:
    """Create screening questions grounded in a candidate's recorded profile."""
    rows = compare_candidates([candidate_id])
    if not rows:
        return [f"Could you walk me through your most relevant experience for candidate {candidate_id}?"]
    candidate = rows[0]
    skills = [item["name"] for item in candidate.get("skills", []) if item.get("name")]
    projects = [name for name in candidate.get("projects", []) if name]
    questions = [
        f"Could you describe a project where you used {skill}, and the decisions you made?"
        for skill in skills[:3]
    ]
    if projects:
        questions.append(f"What was your role and measurable impact on {projects[0]}?")
    questions.append("What technical area relevant to this role would you like to develop further?")
    return questions


def _parse_request(state: MatchingState) -> dict[str, Any]:
    query = state.get("conversation_history", [""])[-1]
    lowered = query.casefold()
    intent = "search"
    if "compare" in lowered:
        intent = "compare"
    elif "why" in lowered and ("rank" in lowered or "higher" in lowered or "than" in lowered):
        intent = "why"
    elif "interview question" in lowered or "screening question" in lowered:
        intent = "questions"

    is_new_search = any(word in lowered for word in ("find", "search", "looking for", "job description", "requirement", "need"))
    previous_jd = state.get("job_description", "")
    job_description = query if is_new_search or not previous_jd else previous_jd
    if intent == "search" and not is_new_search and previous_jd:
        job_description = f"{previous_jd}\n{query}"

    return {"current_query": query, "intent": intent, "job_description": job_description}


def _rank_candidates(candidates: list[dict[str, Any]], requirements: dict[str, Any]) -> list[dict[str, Any]]:
    required = {skill.casefold() for skill in requirements.get("must_have", [])}
    preferred = {skill.casefold() for skill in requirements.get("nice_to_have", [])}
    ranked = []
    for candidate in candidates:
        skills = [skill for skill in candidate.get("skills", []) if skill.get("name")]
        candidate_skills = {skill["name"].casefold() for skill in skills}
        matched_required = required & candidate_skills
        matched_preferred = preferred & candidate_skills
        required_score = len(matched_required) / len(required) if required else None
        preferred_score = len(matched_preferred) / len(preferred) if preferred else None
        if required_score is not None and preferred_score is not None:
            score = 80 * required_score + 20 * preferred_score
        elif required_score is not None:
            score = 100 * required_score
        elif preferred_score is not None:
            score = 100 * preferred_score
        else:
            score = 0

        strengths = [f"{item['name']} ({item.get('level') or 'level not recorded'})"
                     for item in skills if item["name"].casefold() in matched_required | matched_preferred]
        gaps = sorted(required - candidate_skills)
        min_years = requirements.get("min_years_experience")
        experience_unknown = min_years is not None
        if experience_unknown:
            gaps.append(f"{min_years}+ years experience (not recorded in this dataset)")
        if not required and not preferred:
            gaps.append("No recognized skill requirements were extracted")

        candidate.update({
            "score": round(score, 1),
            "matched_must_have": sorted(matched_required),
            "matched_nice_to_have": sorted(matched_preferred),
            "strengths": strengths,
            "gaps": gaps,
            "experience_unknown": experience_unknown,
        })
        ranked.append(candidate)
    return sorted(ranked, key=lambda item: (-item["score"], item.get("name", "")))


def _candidate_ids_from_query(query: str, candidates: list[dict[str, Any]]) -> list[str]:
    lowered = query.casefold()
    named = [item["candidate_id"] for item in candidates
             if item.get("name") and item["name"].casefold() in lowered]
    if named:
        return named
    return [item["candidate_id"] for item in candidates[:3] if item.get("candidate_id")]


def _parse_node(state: MatchingState) -> dict[str, Any]:
    return _parse_request(state)


def _requirements_node(state: MatchingState) -> dict[str, Any]:
    return {"requirements": extract_requirements(state.get("job_description", ""))}


def _search_node(state: MatchingState) -> dict[str, Any]:
    profiles, note = search_resumes(state.get("job_description", ""))
    return {"candidates": profiles, "retrieval_note": note}


def _rank_node(state: MatchingState) -> dict[str, Any]:
    candidates = state.get("candidates") or []
    requirements = state.get("requirements") or {}
    ranked = _rank_candidates(candidates, requirements)
    return {"shortlist": ranked[:10]}


def _deep_analysis_node(state: MatchingState) -> dict[str, Any]:
    analyzed: list[dict[str, Any]] = []
    for candidate in state.get("shortlist") or []:
        candidate["project_evidence"] = [project for project in candidate.get("projects", []) if project]
        required_met = not candidate.get("gaps") or all(
            "years experience" in gap for gap in candidate.get("gaps", [])
        )
        if candidate.get("experience_unknown"):
            candidate["recommendation"] = "Needs more data"
        elif required_met and candidate.get("score", 0) >= 80:
            candidate["recommendation"] = "Hire"
        else:
            candidate["recommendation"] = "No hire"

        borderline = 40 <= candidate.get("score", 0) < 80
        if borderline and candidate.get("gaps"):
            candidate["improvement_suggestion"] = (
                "Validate or build evidence for: " + ", ".join(candidate["gaps"])
            )
        elif borderline:
            candidate["improvement_suggestion"] = "Ask for a project example that demonstrates the required skills."
        else:
            candidate["improvement_suggestion"] = ""
        analyzed.append(candidate)
    return {"shortlist": analyzed}


def _report_node(state: MatchingState) -> dict[str, Any]:
    query = state.get("current_query") or ""
    shortlist = state.get("shortlist") or []
    intent = state.get("intent") or "search"

    if intent == "questions":
        question_candidate = next((item for item in shortlist if item.get("name", "").casefold() in query.casefold()),
                                  shortlist[0] if shortlist else None)
        if not question_candidate:
            response = "No candidate profiles were found."
        else:
            questions = generate_interview_questions(question_candidate["candidate_id"])
            response = f"Screening questions for {question_candidate['name']}:\n" + "\n".join(f"- {q}" for q in questions)
    elif intent in {"compare", "why"} and shortlist:
        selected_ids = _candidate_ids_from_query(query, shortlist)
        compared_candidates = [item for item in shortlist if item.get("candidate_id") in selected_ids]
        if intent == "why" and len(compared_candidates) < 2:
            compared_candidates = shortlist[:2]
        try:
            compare_candidates([item["candidate_id"] for item in compared_candidates])
        except Exception:
            pass
        lines = [f"{item.get('name')} ({item.get('candidate_id')}): {item.get('score')}% | "
                 f"Strengths: {', '.join(item.get('strengths', [])) or 'none recorded'} | "
                 f"Gaps: {', '.join(item.get('gaps', [])) or 'none identified'} | "
                 f"Projects: {', '.join(item.get('project_evidence', [])) or 'none recorded'}"
                 for item in compared_candidates]
        if intent == "why" and len(compared_candidates) >= 2:
            higher, lower = compared_candidates[:2]
            required_advantage = set(higher.get("matched_must_have", [])) - set(lower.get("matched_must_have", []))
            preferred_advantage = set(higher.get("matched_nice_to_have", [])) - set(lower.get("matched_nice_to_have", []))
            reason = (
                f"more matched must-have skills ({', '.join(sorted(required_advantage))})"
                if required_advantage else
                f"more matched preferred skills ({', '.join(sorted(preferred_advantage))})"
                if preferred_advantage else
                "the overall recorded skill-match score"
            )
            lines.insert(
                0,
                f"{higher.get('name')} currently ranks above {lower.get('name')} "
                f"({higher.get('score')}% vs {lower.get('score')}%) due to {reason}.",
            )
        response = "Candidate comparison:\n" + "\n".join(lines)
    elif not shortlist:
        response = "No candidate profiles were found in Neo4j. Check that the dataset has been ingested."
    else:
        lines = []
        for index, candidate in enumerate(shortlist, 1):
            lines.append(
                f"{index}. {candidate.get('name')} ({candidate.get('candidate_id')}) - "
                f"{candidate.get('score')}% match; {candidate.get('recommendation')}\n"
                f"   Strengths: {', '.join(candidate.get('strengths', [])) or 'none recorded'}\n"
                f"   Gaps: {', '.join(candidate.get('gaps', [])) or 'none identified'}\n"
                f"   Projects: {', '.join(candidate.get('project_evidence', [])) or 'none recorded'}"
                     + (f"\n   Next step: {candidate['improvement_suggestion']}"
                         if candidate.get("improvement_suggestion") else "")
            )
        response = "Top candidate matches:\n" + "\n".join(lines)

    requirements = state.get("requirements") or {}
    if requirements.get("min_years_experience") is not None:
        response += "\nExperience was requested, but years are not stored in the current graph; treat this as unverified."
    if not requirements.get("must_have") and not requirements.get("nice_to_have"):
        response += "\nNo recognizable skills were extracted. Try naming the required skills explicitly."
    if state.get("retrieval_note"):
        response += f"\n{state['retrieval_note']}"
    return {"response": response}


def _feedback_node(state: MatchingState) -> dict[str, Any]:
    return {"awaiting_feedback": True}


def build_agent():
    graph = StateGraph(MatchingState)
    graph.add_node("parse_jd", _parse_node)
    graph.add_node("extract_requirements", _requirements_node)
    graph.add_node("search_resumes", _search_node)
    graph.add_node("rank_candidates", _rank_node)
    graph.add_node("deep_analysis", _deep_analysis_node)
    graph.add_node("generate_report", _report_node)
    graph.add_node("human_feedback", _feedback_node)

    graph.add_edge(START, "parse_jd")
    graph.add_edge("parse_jd", "extract_requirements")
    graph.add_edge("extract_requirements", "search_resumes")
    graph.add_edge("search_resumes", "rank_candidates")
    graph.add_edge("rank_candidates", "deep_analysis")
    graph.add_edge("deep_analysis", "generate_report")
    graph.add_edge("generate_report", "human_feedback")
    graph.add_edge("human_feedback", END)
    return graph.compile(checkpointer=MemorySaver())


def respond(agent: Any, message: str, thread_id: str = "default") -> dict[str, Any]:
    return agent.invoke(
        {"conversation_history": [message]},
        config={"configurable": {"thread_id": thread_id}},
    )