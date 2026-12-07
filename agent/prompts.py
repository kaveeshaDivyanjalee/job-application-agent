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
- Always use the real company name and the candidate's real name.
- Check every date in the CV against TODAY'S DATE. A role whose end date is before today is
  finished: use the past tense and never call it "current"."""

DRAFT_LETTER_USER = """TODAY'S DATE: {today}

JOB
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

{task}"""

REVISION_FEEDBACK_BLOCK = """
REVISION MODE: EDIT THE PREVIOUS DRAFT, DO NOT WRITE A NEW LETTER.
- Change ONLY the sentences that the feedback is about.
- Copy every other sentence exactly as it is, word for word.
- Do not add any new claim about the candidate while editing.
- If a flagged sentence cannot be fixed with facts from the CV, delete it.

PREVIOUS DRAFT
{previous}

REVIEWER FEEDBACK (apply all of it)
{feedback}
"""

TASK_WRITE = "Write the cover letter now."
TASK_EDIT = "Return the full edited letter now, with only the requested changes."

FACT_CHECK_SYSTEM = """You are a strict fact-checker for cover letters.
Compare every claim the letter makes ABOUT THE CANDIDATE with the CV text.
A claim is UNSUPPORTED when:
- it states a skill, tool, task, result, number or duty that the CV does not mention, or
- it links a skill or tool to a specific job or project when the CV does not make that link
  (for example: the CV lists "TensorFlow" in the skills section, but the letter says it was
  used in the flood project, and the CV does not say that), or
- it overstates the CV (for example "rigorously", "led", "expert in") without evidence, or
- it calls a role "current" or uses the present tense for it when the CV's end date for that
  role is before TODAY'S DATE.
NOT claims, so never flag them:
- a skill or tool that appears ANYWHERE in the CV (skills list, experience or projects), when the
  letter only says the candidate has it, knows it or has worked with it. Only flag it if the
  letter ties it to a specific job or project that the CV does not tie it to,
- statements about the company or the job, polite phrases, enthusiasm, the closing,
- saying the candidate is "learning" or "currently learning" a skill.
Quote the letter's exact words. Return an empty list if every claim is supported."""

FACT_CHECK_USER = """TODAY'S DATE: {today}

CV TEXT (the only source of truth)
{cv_text}

COVER LETTER TO CHECK
{letter}"""

FACT_CHECK_FEEDBACK = """Remove or correct these claims, because the CV does not support them:
{claims}"""

PAST_CLAIMS_FEEDBACK = """These claims were removed from earlier drafts. Do NOT write them, or anything like them, again:
{claims}"""
