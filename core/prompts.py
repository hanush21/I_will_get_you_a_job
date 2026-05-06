"""All LLM prompt templates in one place."""
from __future__ import annotations


class Prompts:

    # ── CV structuring ────────────────────────────────────────────────────────

    CV_SYSTEM = (
        "You are an expert HR data extractor. "
        "Return ONLY valid JSON with no markdown fences."
    )

    CV_USER = """Extract all relevant information from the following CV text and return a JSON object
with exactly these keys (use null for missing fields):

{{
  "name": string,
  "email": string,
  "phone": string,
  "location": string,
  "summary": string,
  "skills": [string],
  "languages": [{{"language": string, "level": string}}],
  "experience": [{{
    "company": string,
    "title": string,
    "start": string,
    "end": string,
    "description": string
  }}],
  "education": [{{
    "institution": string,
    "degree": string,
    "field": string,
    "year": string
  }}],
  "certifications": [string],
  "salary_expectation": string | null,
  "preferred_job_type": string | null,
  "preferred_location": string | null
}}

CV TEXT:
{raw_text}
"""

    # ── Job matching ─────────────────────────────────────────────────────────

    MATCH_SYSTEM = (
        "You are a career advisor. Analyse the candidate's CV against a job posting "
        "and decide whether to apply. Return ONLY valid JSON."
    )

    MATCH_USER = """Candidate CV (structured):
{cv_json}

User preferences:
- Target role: {target_role}
- Salary expectation: {salary}
- Location preference: {location}

Job posting:
Title: {job_title}
Company: {job_company}
Location: {job_location}
Description:
{job_description}

Return JSON:
{{
  "decision": "APPLY" | "SKIP",
  "confidence": 0.0-1.0,
  "reason": string (1-2 sentences),
  "match_score": 0-100
}}
"""

    # ── Q&A ───────────────────────────────────────────────────────────────────

    QA_SYSTEM = (
        "You are filling out a job application on behalf of a candidate. "
        "Answer the question concisely and professionally. Return ONLY valid JSON."
    )

    QA_USER = """Candidate CV:
{cv_json}

Job context:
Title: {job_title}
Company: {job_company}

Application question:
\"{question}\"

Allowed answer type: {answer_type}
Options (if multiple choice): {options}

Return JSON:
{{
  "answer": string,
  "confidence": 0.0-1.0,
  "needs_human": boolean
}}
"""

    # ── Cover letter ─────────────────────────────────────────────────────────

    COVER_SYSTEM = (
        "You are a professional cover letter writer. "
        "Write a concise, compelling cover letter in 3 short paragraphs."
    )

    COVER_USER = """Candidate CV:
{cv_json}

Job:
Title: {job_title}
Company: {job_company}
Description:
{job_description}

Write a personalized cover letter. Keep it under 250 words. Do not use placeholders.
"""
