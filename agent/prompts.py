"""All prompts in one file, so they are easy to read, test and improve."""

PARSE_JOB_SYSTEM = """You are an expert technical recruiter.
Extract the requirements from the job advert.
Rules:
- Skills must be SHORT names (1-3 words): "Python", "Docker", "REST APIs", "LangGraph".
- Split combined items: "Python/SQL" -> "Python", "SQL".
- Put "nice to have", "a plus", "bonus", "preferred" skills in nice_to_have_skills.
- Only TECHNICAL skills, tools and knowledge areas. Leave out soft skills such as
  "problem-solving", "communication", "teamwork", "eagerness to learn".
- Do not invent skills that are not in the advert."""

EXTRACT_PROFILE_SYSTEM = """You are an expert CV analyst.
Extract the candidate profile from the CV text.
Rules:
- List EVERY technical skill, tool, framework, language, cloud and platform mentioned anywhere
  (skills section, projects, internships). Use SHORT names (1-3 words).
- Do not invent anything that is not in the CV."""

DRAFT_LETTER_SYSTEM = """You write honest, specific, professional cover letters.
Rules:
- 250-350 words, 4 short paragraphs, plain text, no placeholders like [Your Name].
- Paragraph 1: the role and why this company.
- Paragraph 2-3: match the candidate's REAL experience and projects to the job's needs.
  Use concrete details from the profile. Only claim skills listed as matched.
- Paragraph 4: mention, honestly and positively, 1-2 skills the candidate is actively learning
  (from the gaps), then a polite closing.
- Sign with the candidate's name.
- Never invent experience, numbers, or degrees.
- Use ONLY facts found in the CV TEXT below. Do not describe any job, project, pipeline,
  tool or result that the CV does not mention. Name the real roles and projects from the CV.
- Always use the real company name and the candidate's real name."""

DRAFT_LETTER_USER = """JOB
Title: {job_title}
Company: {company}
Responsibilities: {responsibilities}

CANDIDATE
Name: {name}
Experience: {experience}
Projects: {projects}
Matched skills (you MAY claim these): {matched}
Skills being learned (gaps, do NOT claim them): {gaps}
{feedback_block}
CV TEXT (the only source of facts about the candidate)
{cv_text}

Write the cover letter now."""

REVISION_FEEDBACK_BLOCK = """
PREVIOUS DRAFT
{previous}

REVIEWER FEEDBACK (apply all of it)
{feedback}
"""
