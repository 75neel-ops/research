"""Advanced Academic Research Studio for the Streamlit Research Assistant."""
import json
import requests
import streamlit as st
from datetime import datetime, timezone


LENGTHS = {
    "Short paper (1,500–3,000 words)": "Aim for 1,500–3,000 words overall.",
    "Standard paper (4,000–7,000 words)": "Aim for 4,000–7,000 words overall.",
    "Elaborated paper (8,000–15,000 words)": "Aim for 8,000–15,000 words overall.",
    "Comprehensive research / monograph": "No arbitrary word ceiling. Develop the work as fully as the evidence and subject require; produce it chapter by chapter.",
}
DEPTHS = {
    "Focused": "Answer a clearly bounded question with a targeted source base.",
    "Advanced": "Use a broad interdisciplinary source base, compare interpretations, and examine context.",
    "Deep research": "Pursue extensive source discovery, primary and secondary evidence, historiography, competing interpretations, gaps, uncertainty, and limitations.",
}


def _ask_ai(prompt, get_secret):
    openai_key = get_secret("OPENAI_API_KEY")
    gemini_key = get_secret("GEMINI_API_KEY")
    system = (
        "You are an exacting academic research assistant and scholarly writer. "
        "Never invent sources, quotations, authors, page numbers, findings, or facts. "
        "Use only supplied evidence for source-specific claims. Clearly label hypotheses, "
        "uncertainties, and claims needing verification. Never claim to have read a full "
        "text when only metadata or an abstract is supplied."
    )
    if openai_key:
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {openai_key}"},
            json={"model": "gpt-4o-mini", "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ], "temperature": 0.25},
            timeout=180,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    if gemini_key:
        model = get_secret("GEMINI_MODEL") or "gemini-2.5-flash"
        response = requests.post(
            "https://generativelanguage.googleapis.com/v1beta/"
            f"models/{model}:generateContent",
            params={"key": gemini_key},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.25},
            },
            timeout=180,
        )
        response.raise_for_status()
        return response.json()["candidates"][0]["content"]["parts"][0]["text"]
    raise RuntimeError("Add OPENAI_API_KEY or GEMINI_API_KEY in Streamlit Secrets.")


def _source_digest(records, max_records=45):
    blocks = []
    for i, r in enumerate(records[:max_records], 1):
        blocks.append(
            f"[S{i}] {r.get('title','Untitled')}\n"
            f"Authors: {r.get('authors') or 'Not listed'} | Year: {r.get('year') or 'Not listed'}\n"
            f"Venue: {r.get('venue') or 'Not listed'} | Database: {r.get('database') or 'Not listed'}\n"
            f"Abstract/description: {(r.get('abstract') or 'Not supplied')[:1800]}\n"
            f"Record: {r.get('url') or 'Not supplied'}\n"
            f"Access: {r.get('access_status') or 'Not assessed'}"
        )
    return "\n\n".join(blocks) or "No source records were retrieved."


def render_research_studio(searchers, deduplicate, get_secret, save_project):
    st.header("🎓 Advanced Academic Research Studio")
    st.write(
        "Turn a topic into a structured research project. Discover source records, "
        "build a scholarly plan, draft chapter by chapter, and keep the work saved."
    )
    st.info(
        "Length and research depth are separate: a short paper can still use deep research. "
        "The app distinguishes catalogue metadata and abstracts from verified full-text reading."
    )

    with st.form("academic_studio_setup"):
        topic = st.text_area(
            "Research topic or central question",
            placeholder="Example: The evolution, organisation and historical significance of Bengal's armed freedom movement",
            height=90,
        )
        a, b = st.columns(2)
        with a:
            length = st.selectbox("Paper length", list(LENGTHS), index=2)
            depth = st.selectbox("Research depth", list(DEPTHS), index=2)
            language = st.selectbox("Writing language", ["English", "Bengali", "Hindi"])
        with b:
            citation = st.selectbox("Citation style", ["Chicago", "APA 7th", "MLA 9th", "Harvard", "Numbered references"])
            structure = st.selectbox("Structure", ["Let AI recommend the structure", "Traditional academic paper", "Detailed chapter-based research"])
            limit = st.slider("Records per scholarly database", 5, 40, 20)
        period = st.text_input("Time period / geographical scope (optional)", placeholder="e.g. 1890–1947; Bengal and related networks")
        submitted = st.form_submit_button("🔎 Start research and create research plan", type="primary")

    if submitted:
        if not topic.strip():
            st.error("Please enter a research topic.")
            return
        records, outcomes = [], {}
        for name in ("OpenAlex", "Crossref", "DOAJ", "DataCite", "arXiv"):
            try:
                found = searchers[name](topic.strip(), 1800, 2100, int(limit))
                records.extend(found)
                outcomes[name] = len(found)
            except Exception as exc:
                outcomes[name] = "Unavailable: " + str(exc)[:140]
        records = deduplicate(records)
        if not records:
            st.warning("No source records were retrieved. Check the topic or try again; the plan can still be created, but it will be marked as having no retrieved sources.")
        config = {
            "topic": topic.strip(), "length": length, "depth": depth,
            "language": language, "citation": citation, "structure": structure,
            "period": period.strip(), "outcomes": outcomes,
        }
        prompt = f"""
Create a rigorous academic research blueprint for this project.

TOPIC: {topic}
SCOPE / PERIOD: {period or 'Recommend a defensible scope and state assumptions.'}
LENGTH: {LENGTHS[length]}
RESEARCH DEPTH: {DEPTHS[depth]}
LANGUAGE: {language}
CITATION STYLE: {citation}
STRUCTURE: {structure}

Provide:
1. Refined title and scope.
2. Abstract (provisional) and keywords.
3. Background and significance.
4. Main research question and 5–10 subquestions.
5. Objectives and (where appropriate) hypotheses.
6. Methodology and source strategy, distinguishing primary and secondary evidence.
7. Historiographical / literature-review themes and competing interpretations.
8. A detailed chapter plan with subsections and the purpose of each chapter.
9. Evidence gaps, risks, ethical issues and limitations.
10. A staged writing plan appropriate to the requested length.

SOURCE RECORDS (metadata/abstracts only; do not imply full-text reading):
{_source_digest(records)}

Rules: cite supplied records only as [S1], [S2], etc. Do not fabricate references. Distinguish evidence from proposed research. If source coverage is inadequate, state what needs to be found in archives or full texts.
"""
        try:
            with st.spinner("Analysing the topic and preparing the research architecture..."):
                plan = _ask_ai(prompt, get_secret)
            project = {
                "config": config, "records": records, "plan": plan,
                "chapters": {}, "created_at": datetime.now(timezone.utc).isoformat(),
            }
            st.session_state["academic_studio_project"] = project
            st.success(f"Research plan created. Retrieved {len(records)} deduplicated source records.")
        except Exception as exc:
            st.error(f"Could not create the research plan: {exc}")

    project = st.session_state.get("academic_studio_project")
    if not project:
        st.caption("Your research plan and chapter workspace will appear here after you start a project.")
        return

    config = project["config"]
    st.divider()
    st.subheader("Research project workspace")
    st.write(f"**Topic:** {config['topic']}")
    st.write(f"**Length:** {config['length']}  ·  **Depth:** {config['depth']}  ·  **Language:** {config['language']}")
    st.write(f"**Retrieved source records:** {len(project.get('records', []))}")
    with st.expander("Source search results and coverage", expanded=False):
        st.json(config.get("outcomes", {}))
        for i, r in enumerate(project.get("records", []), 1):
            st.markdown(f"**[S{i}] {r.get('title','Untitled')}** — {r.get('authors') or 'Author not listed'} ({r.get('year') or 'date unknown'})")
            if r.get("url"):
                st.markdown(f"[Open source record]({r['url']})")
            st.caption(f"{r.get('database','')} · {r.get('access_status','')}")
    with st.expander("Research blueprint", expanded=True):
        st.markdown(project.get("plan", ""))

    st.subheader("Write and expand chapters")
    chapter_title = st.text_input("Chapter / section title", placeholder="e.g. Historical background and historiography")
    chapter_instruction = st.text_area(
        "Additional instructions (optional)",
        placeholder="Specific arguments, events, regions, people, or sources to examine...",
        height=70,
    )
    if st.button("✍️ Draft this chapter", type="primary", disabled=not chapter_title.strip()):
        prompt = f"""
Write a substantial, academically rigorous chapter for the research project below.

PROJECT: {config['topic']}
SCOPE: {config.get('period') or 'As defined in the research plan'}
OVERALL LENGTH: {LENGTHS[config['length']]}
DEPTH: {DEPTHS[config['depth']]}
LANGUAGE: {config['language']}
CITATION STYLE: {config['citation']}
CHAPTER: {chapter_title}
INSTRUCTIONS: {chapter_instruction or 'Follow the research plan.'}

RESEARCH BLUEPRINT:
{project['plan']}

AVAILABLE SOURCE RECORDS:
{_source_digest(project.get('records', []))}

Writing requirements:
- Write in connected scholarly prose with informative headings and subsections.
- Develop context, evidence, analysis, and competing interpretations; avoid superficial summaries.
- Use [S#] only when the supplied record actually supports the point. Never invent a source, quotation, page number, or specific finding.
- If the metadata/abstract does not establish a claim, qualify it and identify what original text or archival evidence must be checked.
- Clearly separate established evidence, interpretation, and unresolved questions.
- Include a short chapter conclusion and specific research gaps.
- Do not claim that listed links or abstracts have been read as full texts.
- Make this chapter proportionate to the overall requested length; comprehensive projects should be developed in depth, not compressed.
"""
        try:
            with st.spinner("Researching and drafting the chapter..."):
                draft = _ask_ai(prompt, get_secret)
            project.setdefault("chapters", {})[chapter_title.strip()] = draft
            st.session_state["academic_studio_project"] = project
            st.success("Chapter draft added to the project.")
        except Exception as exc:
            st.error(f"Chapter drafting failed: {exc}")

    chapters = project.get("chapters", {})
    if chapters:
        st.markdown("#### Completed chapter drafts")
        for title, draft in chapters.items():
            with st.expander(title, expanded=False):
                st.markdown(draft)
                if st.button("Remove this draft", key="remove_" + str(abs(hash(title)))):
                    del project["chapters"][title]
                    st.session_state["academic_studio_project"] = project
                    st.rerun()

    compiled = [f"# {config['topic']}", project.get("plan", ""), ""]
    for title, draft in chapters.items():
        compiled.extend([f"## {title}", draft, ""])
    if project.get("records"):
        compiled.append("## Retrieved source records")
        for i, r in enumerate(project["records"], 1):
            compiled.append(f"{i}. {r.get('authors') or 'Author not listed'} ({r.get('year') or 'n.d.'}). *{r.get('title','Untitled')}*. {r.get('venue','')}. {r.get('url','')}")
    markdown = "\n\n".join(compiled)
    st.download_button(
        "⬇️ Download current research draft (Markdown)",
        data=markdown.encode("utf-8"),
        file_name="research-paper-draft.md",
        mime="text/markdown",
    )
    save_name = st.text_input("Save research project name", value=config["topic"][:70], key="academic_save_name")
    if st.button("💾 Save research project to existing Supabase storage"):
        try:
            save_project(save_name.strip(), {
                "project_type": "academic_research_studio",
                "academic_studio": project,
                "saved_at": datetime.now(timezone.utc).isoformat(),
            })
            st.success("Research project and chapter drafts saved.")
        except Exception as exc:
            st.error(f"Could not save project: {exc}")
    st.caption("This first release saves the complete project when you click Save. Save after each chapter. Source links are discovery leads; verify original documents and final citations before academic submission.")
