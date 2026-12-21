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

# Default scholarly narrative standard, modelled on the user's supplied 229-page Bengali paper.
DESCRIPTIVE_RESEARCH_STYLE = """
MANDATORY WRITING STYLE — DESCRIPTIVE, EXPLANATORY SCHOLARLY NARRATIVE:
Write like a carefully researched academic book chapter, not an exam answer,
abstract, outline, encyclopedia stub, or list of bullet points.

Build a continuous, readable narrative. Explain the subject patiently and fully:
introduce the issue; establish its historical or conceptual background; explain
how and why developments occurred; describe people, institutions, events and
processes; connect causes with consequences; use concrete, sourced examples;
compare interpretations; discuss exceptions and unresolved questions; and draw
a reasoned conclusion. Assume the reader is intelligent but may be new to the topic.

Use clear numbered headings and meaningful subheadings. Under EACH subheading,
write several developed paragraphs that explain the point in context. Do not make
a heading followed by one sentence. Do not replace explanation with bullet lists.
Use bullets only for genuinely enumerative material; use tables for useful
comparisons, chronology or verified quantitative data. Explain what each table
means in prose before or after it.

For historical topics, distinguish chronology, contemporary testimony,
administrative records, memoirs, later historiography and the researcher's
interpretation. Describe the people and institutions in their actual context.
Do not flatten different organisations, periods or individuals into one account.
Explain unfamiliar terms and give dates and examples where the evidence supports
them. Include relevant historiographical debate and counter-interpretations.

Keep the prose substantial but not repetitive. Every paragraph must add context,
evidence, explanation, comparison or analysis. Do not pad to reach a word target.
Do not turn the chapter into a sequence of short answers. Preserve nuance and
readability. Where the source base is thin, explain the gap honestly rather than
inventing detail.
"""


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


def _word_count(text):
    return len((text or "").split())


def _strip_repeated_chapter_title(title, draft):
    """Remove a leading Markdown heading that repeats the chapter title."""
    import re
    text = (draft or "").lstrip()
    if not text:
        return text
    first = text.splitlines()[0].strip()
    heading = re.match(r"^#{1,6}\s+(.+?)\s*#*\s*$", first)
    if heading:
        shown = re.sub(r"[*_\`]", "", heading.group(1)).strip().casefold()
        expected = re.sub(r"[*_\`]", "", str(title)).strip().casefold()
        if shown == expected:
            text = "\n".join(text.splitlines()[1:]).lstrip()
    return text


def _chapter_word_targets(length):
    """Per-section minimum and target; targets are not a paper-wide cap."""
    if length.startswith("Short"):
        return 350, 550
    if length.startswith("Standard"):
        return 650, 900
    if length.startswith("Elaborated"):
        return 1000, 1400
    return 1400, 1900


def _expand_short_chapter(title, draft, minimum, target, config, project, get_secret):
    """Ask the model to deepen an under-length section without padding or invented evidence."""
    current = _word_count(draft)
    if current >= minimum:
        return draft
    prompt = f"""
The following academic chapter is substantially shorter than required.
Rewrite and expand it into a complete, detailed chapter of approximately {target}
words, and do not return fewer than {minimum} words unless the available evidence
genuinely cannot support further analysis. This is a scholarly chapter, not a summary.

PROJECT: {config['topic']}
CHAPTER: {title}
LANGUAGE: {config['language']}
RESEARCH DEPTH: {DEPTHS[config['depth']]}
CITATION STYLE: {config['citation']}
CURRENT DRAFT: {current} words
REQUIRED: at least {minimum} words; target approximately {target} words.

SOURCE EVIDENCE:
{_evidence_digest(project)}

CURRENT CHAPTER:
{draft}

Follow this required descriptive narrative standard:
{DESCRIPTIVE_RESEARCH_STYLE}

Expand with substantial connected prose and meaningful subsections:
- historical / conceptual context and definitions;
- close examination of the evidence and what each source establishes;
- comparison of sources, interpretations and disagreements;
- causes, consequences, chronology and relevant examples where supported;
- critical evaluation, counterarguments and limitations;
- analytical synthesis, not repetitive filler.
Use only evidence actually present in the supplied material. Do not invent facts,
quotations, page references, archival identifiers or citations. If evidence is
insufficient for a requested subsection, explicitly identify the gap rather than
fabricating detail. Preserve and improve the chapter's argument and coherence.
Return the complete expanded chapter, not a description of changes.
"""
    return _ask_ai(prompt, get_secret)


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


class _VisibleTextParser(__import__("html.parser", fromlist=["HTMLParser"]).HTMLParser):
    """Extract readable text from HTML while ignoring scripts and styles."""
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in ("script", "style", "noscript", "svg"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag.lower() in ("script", "style", "noscript", "svg") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def _download_source_text(record):
    """Fetch and extract actual document text where an open link permits it."""
    import io
    from pypdf import PdfReader

    url = record.get("full_text_url") or ""
    if not url:
        return "", "No full-text URL supplied by the catalogue."
    try:
        if "archive.org/metadata/" in url:
            resolved = _resolve_archive_download(url)
            if resolved:
                url = resolved
            else:
                return "", "Internet Archive catalogue found, but no downloadable text/PDF file was listed."
        response = requests.get(
            url,
            headers={"User-Agent": "AcademicResearchStudio/1.0 (research access)"},
            timeout=(15, 45),
            allow_redirects=True,
        )
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").lower()
        payload = response.content
        if "pdf" in content_type or payload[:4] == b"%PDF" or url.lower().split("?")[0].endswith(".pdf"):
            reader = PdfReader(io.BytesIO(payload))
            pages = []
            for page in reader.pages[:35]:
                pages.append(page.extract_text() or "")
            text = "\\n".join(pages)
            if text.strip():
                return text[:24000], f"PDF downloaded; text extracted from up to {min(len(reader.pages), 35)} pages."
            # A scanned PDF has no text layer. Try Gemini's native PDF input.
            gemini_key = st.secrets.get("GEMINI_API_KEY", "") if hasattr(st, "secrets") else ""
            if gemini_key:
                import base64
                model = st.secrets.get("GEMINI_MODEL", "gemini-2.5-flash")
                ocr_response = requests.post(
                    "https://generativelanguage.googleapis.com/v1beta/"
                    f"models/{model}:generateContent",
                    params={"key": gemini_key},
                    json={
                        "contents": [{"parts": [
                            {"text": "Transcribe the readable text from this scanned PDF faithfully. Preserve headings, dates, names and paragraph order. Mark illegible portions as [illegible]. Do not summarise or invent text."},
                            {"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(payload[:18 * 1024 * 1024]).decode("ascii")}},
                        ]}],
                        "generationConfig": {"temperature": 0.0},
                    },
                    timeout=180,
                )
                ocr_response.raise_for_status()
                ocr_text = ocr_response.json()["candidates"][0]["content"]["parts"][0]["text"]
                if ocr_text.strip():
                    return ocr_text[:24000], "Scanned PDF processed using Gemini document text recognition; verify transcription against page images."
            return "", "PDF downloaded, but no extractable text was found. Scanned-PDF recognition was unavailable or unsuccessful."
        if "text/plain" in content_type or url.lower().split("?")[0].endswith(".txt"):
            text = payload.decode("utf-8", errors="replace")
            return text[:24000], "Plain-text file downloaded."
        parser = _VisibleTextParser()
        parser.feed(response.text)
        text = " ".join(parser.parts)
        if len(text) < 500:
            return "", "Page opened, but too little readable text was extracted."
        return text[:24000], "Web document downloaded; visible page text extracted."
    except Exception as exc:
        return "", "Full-text retrieval failed: " + str(exc)[:220]


def _search_books_and_archives(query, limit=20):
    """Search Open Library books and Internet Archive digitized text records."""
    results = []
    try:
        response = requests.get(
            "https://openlibrary.org/search.json",
            params={"q": query, "limit": limit, "fields": "key,title,author_name,first_publish_year,edition_count,subject"},
            timeout=35,
        )
        response.raise_for_status()
        for item in response.json().get("docs", []):
            key = item.get("key", "")
            title = item.get("title", "")
            authors = ", ".join(item.get("author_name", [])[:5])
            subjects = ", ".join(item.get("subject", [])[:8])
            if not title:
                continue
            results.append({
                "title": title,
                "authors": authors,
                "year": str(item.get("first_publish_year", "")),
                "abstract": "Open Library catalogue entry. Subjects: " + subjects,
                "url": "https://openlibrary.org" + key if key else "",
                "full_text_url": "",
                "database": "Open Library",
                "access_status": "Book catalogue metadata; full text not established.",
                "record_type": "Book catalogue record",
            })
    except Exception as exc:
        results.append({"title": "Open Library search notice", "abstract": str(exc)[:200], "database": "Open Library", "access_status": "Search unavailable"})
    try:
        response = requests.get(
            "https://archive.org/advancedsearch.php",
            params={
                "q": f'({query}) AND mediatype:texts',
                "fl[]": ["identifier", "title", "date", "creator", "description"],
                "rows": limit, "page": 1, "output": "json", "sort[]": "score desc",
            },
            timeout=45,
        )
        response.raise_for_status()
        docs = response.json().get("response", {}).get("docs", [])
        for item in docs:
            identifier = item.get("identifier", "")
            title = item.get("title", "")
            if not identifier or not title:
                continue
            creator = item.get("creator", "")
            if isinstance(creator, list):
                creator = ", ".join(str(x) for x in creator)
            description = item.get("description", "")
            if isinstance(description, list):
                description = " ".join(str(x) for x in description)
            results.append({
                "title": title,
                "authors": str(creator),
                "year": str(item.get("date", "")),
                "abstract": str(description)[:3000],
                "url": f"https://archive.org/details/{identifier}",
                "full_text_url": f"https://archive.org/metadata/{identifier}",
                "database": "Internet Archive",
                "access_status": "Digitized item catalogue record; downloadable files must be checked.",
                "record_type": "Digitized book / archive record",
            })
    except Exception as exc:
        results.append({"title": "Internet Archive search notice", "abstract": str(exc)[:200], "database": "Internet Archive", "access_status": "Search unavailable"})
    return results



def _search_news_and_lectures(query, limit=20):
    """Discover global newspaper/magazine coverage and recorded lectures."""
    results = []
    try:
        response = requests.get(
            "https://api.gdeltproject.org/api/v2/doc/doc",
            params={"query": query, "mode": "ArtList", "format": "json",
                    "maxrecords": min(max(int(limit), 5), 50), "sort": "HybridRel"},
            headers={"User-Agent": "AcademicResearchStudio/1.0"},
            timeout=35,
        )
        response.raise_for_status()
        for item in response.json().get("articles", []):
            url = item.get("url", "")
            if not item.get("title") or not url:
                continue
            results.append({
                "title": item.get("title", "Untitled news article"),
                "authors": item.get("authors") or "Not listed",
                "year": (item.get("seendate") or "")[:4],
                "abstract": "News-index record from " + str(item.get("domain") or "publisher") + ". Open the original article to examine its complete reporting and context.",
                "url": url, "full_text_url": url,
                "database": "GDELT global news index",
                "access_status": "News article discovered; original page must be opened and readable text extracted.",
                "record_type": "Newspaper / magazine article",
            })
    except Exception as exc:
        results.append({"title": "GDELT news search notice", "abstract": str(exc)[:200],
                        "database": "GDELT", "access_status": "Search unavailable"})
    try:
        response = requests.get(
            "https://archive.org/advancedsearch.php",
            params={"q": f"({query}) AND mediatype:audio",
                    "fl[]": ["identifier", "title", "date", "creator", "description"],
                    "rows": min(int(limit), 40), "output": "json", "sort[]": "score desc"},
            timeout=35,
        )
        response.raise_for_status()
        for item in response.json().get("response", {}).get("docs", []):
            ident = item.get("identifier", "")
            if not ident or not item.get("title"):
                continue
            creator = item.get("creator", "")
            if isinstance(creator, list):
                creator = ", ".join(str(x) for x in creator)
            desc = item.get("description", "")
            if isinstance(desc, list):
                desc = " ".join(str(x) for x in desc)
            results.append({
                "title": item.get("title", ""),
                "authors": str(creator), "year": str(item.get("date", "")),
                "abstract": str(desc)[:3000],
                "url": "https://archive.org/details/" + ident,
                "full_text_url": "",
                "database": "Internet Archive audio",
                "access_status": "Audio record discovered; transcript or audio review is required before citing its spoken content.",
                "record_type": "Lecture / recorded talk / audio",
            })
    except Exception as exc:
        results.append({"title": "Internet Archive audio search notice", "abstract": str(exc)[:200],
                        "database": "Internet Archive audio", "access_status": "Search unavailable"})
    return results


def _search_library_of_congress(query, limit=20):
    """Search Library of Congress digitized collections and catalogue records."""
    response = requests.get(
        "https://www.loc.gov/search/",
        params={"fo": "json", "q": query, "c": limit},
        headers={"User-Agent": "AcademicResearchStudio/1.0"},
        timeout=40,
    )
    response.raise_for_status()
    results = []
    for item in response.json().get("results", []):
        title = item.get("title", "")
        descriptions = item.get("description") or []
        if isinstance(descriptions, str):
            descriptions = [descriptions]
        resource_url = ""
        resources = item.get("resources") or []
        if resources and isinstance(resources[0], dict):
            resource_url = resources[0].get("url") or resources[0].get("image_url") or ""
        formats = item.get("online_format") or []
        if not resource_url and formats:
            first = formats[0]
            resource_url = first.get("url", "") if isinstance(first, dict) else (first if isinstance(first, str) else "")
        results.append({
            "title": title or "Untitled Library of Congress item",
            "authors": ", ".join(item.get("contributor", [])[:5]) if isinstance(item.get("contributor"), list) else str(item.get("contributor", "")),
            "year": str(item.get("date", "")),
            "abstract": " ".join(str(x) for x in descriptions),
            "url": item.get("url", ""),
            "full_text_url": resource_url,
            "database": "Library of Congress",
            "access_status": "Digitized collection/catalogue record; online resource requires access check.",
            "record_type": "Archive / primary-source catalogue record",
        })
    return results


def _resolve_archive_download(metadata_url):
    """Resolve an Internet Archive metadata URL to an actual text/PDF file."""
    try:
        response = requests.get(metadata_url, timeout=30)
        response.raise_for_status()
        data = response.json()
        files = data.get("files", [])
        # Prefer OCR/plain text; PDF is the fallback.
        ranked = sorted(
            files,
            key=lambda f: (
                0 if str(f.get("name", "")).lower().endswith(("_djvu.txt", "_text.pdf", ".txt")) else
                1 if str(f.get("name", "")).lower().endswith(".pdf") else 2
            ),
        )
        for item in ranked:
            name = item.get("name", "")
            if name.lower().endswith((".txt", ".pdf")) and not name.lower().endswith("_scandata.xml"):
                identifier = data.get("metadata", {}).get("identifier", "")
                if identifier and name:
                    from urllib.parse import quote
                    return f"https://archive.org/download/{quote(identifier)}/{quote(name)}"
    except Exception:
        return ""
    return ""


def _evidence_digest(project):
    blocks = []
    for i, item in enumerate(project.get("evidence", []), 1):
        blocks.append(
            f"[E{i}] Source [S{item.get('source_index')}]: {item.get('title')}\\n"
            f"Access: {item.get('access_note')}\\n"
            f"Evidence analysis: {item.get('analysis') or 'Not analysed'}"
        )
    return "\\n\\n".join(blocks) or "No full-text evidence analysis has been completed."


def _expand_search_queries(topic, get_secret):
    prompt = f"""
Create 5 distinct, precise academic database search queries for this research topic:
{topic}
Return only a JSON array of strings. Cover core concepts, historical/contextual
terms, alternative terminology, relevant populations/regions, and critical debates.
Do not add explanations. Avoid overly broad generic queries.
"""
    raw = _ask_ai(prompt, get_secret).strip()
    if raw.startswith("```"):
        raw = raw.split("\\n", 1)[1].rsplit("```", 1)[0].strip()
    queries = json.loads(raw)
    if not isinstance(queries, list):
        raise ValueError("Search-query expansion did not return a list.")
    return [str(q).strip() for q in queries if str(q).strip()][:5]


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
        try:
            search_queries = _expand_search_queries(topic.strip(), get_secret)
        except Exception:
            search_queries = [topic.strip()]
        search_queries = list(dict.fromkeys([topic.strip()] + search_queries))
        for name in ("OpenAlex", "Crossref", "DOAJ", "DataCite", "arXiv"):
            source_count = 0
            failures = []
            for search_query in search_queries:
                try:
                    found = searchers[name](search_query, 1800, 2100, int(limit))
                    records.extend(found)
                    source_count += len(found)
                except Exception as exc:
                    failures.append(str(exc)[:100])
            outcomes[name] = source_count if not failures else f"{source_count} records; {len(failures)} query errors"
        book_archive_records = []
        for search_query in search_queries[:3]:
            book_archive_records.extend(_search_books_and_archives(search_query, int(limit)))
        records.extend(book_archive_records)
        outcomes["Open Library / Internet Archive"] = len(book_archive_records)
        loc_records = []
        for search_query in search_queries[:3]:
            try:
                loc_records.extend(_search_library_of_congress(search_query, int(limit)))
            except Exception:
                pass
        records.extend(loc_records)
        outcomes["Library of Congress"] = len(loc_records)
        news_lecture_records = []
        for search_query in search_queries[:3]:
            news_lecture_records.extend(_search_news_and_lectures(search_query, int(limit)))
        records.extend(news_lecture_records)
        outcomes["Newspapers / magazines / lectures"] = len(news_lecture_records)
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

    st.subheader("Stage 2 — Retrieve and examine actual source documents")
    st.write(
        "This stage attempts to download open full-text documents and extract their contents. "
        "It then analyses the extracted text, rather than relying only on catalogue descriptions."
    )
    manual_urls = st.text_area(
        "Additional primary-source / document URLs (optional, one per line)",
        placeholder="Paste publicly accessible PDF or web-document links here...",
        key="studio_manual_source_urls",
        height=75,
    )
    if st.button("📖 Retrieve full texts and build evidence analysis", type="primary"):
        candidates = [
            (idx, record) for idx, record in enumerate(project.get("records", []), 1)
            if record.get("full_text_url")
        ][:12]
        next_index = len(project.get("records", [])) + 1
        for raw_url in manual_urls.splitlines():
            url = raw_url.strip()
            if url.startswith("https://") or url.startswith("http://"):
                candidates.append((next_index, {
                    "title": url.rsplit("/", 1)[-1] or f"User supplied document {next_index}",
                    "full_text_url": url,
                    "url": url,
                }))
                next_index += 1
        candidates = candidates[:15]
        if not candidates:
            st.warning(
                "The search results contain no direct full-text links. The app cannot "
                "claim to have examined full texts. Search results need broader open-access "
                "coverage or manually supplied document URLs."
            )
        else:
            project["evidence"] = []
            bar = st.progress(0, text="Retrieving source documents...")
            status = st.empty()
            for pos, (source_index, record) in enumerate(candidates, 1):
                status.info(f"Opening source {pos} of {len(candidates)}: {record.get('title', 'Untitled')}")
                extracted, access_note = _download_source_text(record)
                analysis = ""
                if extracted:
                    evidence_prompt = f"""
Analyse the following extracted source text for the research project:
TOPIC: {config['topic']}
SOURCE ID: [S{source_index}]
TITLE: {record.get('title')}
AUTHOR/YEAR: {record.get('authors')} / {record.get('year')}
DOCUMENT TEXT (extracted; may be incomplete):
{extracted[:16000]}

Return a structured evidence note with:
1. What this source actually investigates or documents.
2. Main arguments/findings explicitly present in the supplied text.
3. Specific evidence, examples, dates, cases or data stated in the text.
4. Methods and source base, if stated.
5. How it relates to the research question.
6. Limitations, bias, missing context or extraction uncertainty.
7. Claims it can support and claims it cannot support.
8. Useful short exact quotations only if they appear verbatim in the supplied text; otherwise no quotations.
Do not infer details absent from the text. Clearly say if the extract is incomplete.
"""
                    try:
                        analysis = _ask_ai(evidence_prompt, get_secret)
                    except Exception as exc:
                        analysis = "Analysis failed: " + str(exc)[:250]
                project["evidence"].append({
                    "source_index": source_index,
                    "title": record.get("title", "Untitled"),
                    "access_note": access_note,
                    "analysis": analysis,
                    "text_extracted": bool(extracted),
                    "characters_examined": len(extracted),
                })
                st.session_state["academic_studio_project"] = project
                bar.progress(pos / len(candidates), text=f"{pos} of {len(candidates)} source documents processed")
            project["evidence_reviewed_at"] = datetime.now(timezone.utc).isoformat()
            st.session_state["academic_studio_project"] = project
            try:
                save_project(config["topic"][:55] + " - Research", {
                    "project_type": "academic_research_studio",
                    "academic_studio": project,
                    "saved_at": datetime.now(timezone.utc).isoformat(),
                })
            except Exception as exc:
                st.warning("Evidence analysis is in this session but could not be saved: " + str(exc)[:180])
            status.success("Document retrieval and evidence analysis pass completed.")

    evidence = project.get("evidence", [])
    if evidence:
        extracted_count = sum(1 for item in evidence if item.get("text_extracted"))
        st.metric("Documents with extractable full text", f"{extracted_count} / {len(evidence)}")
        with st.expander("Read the evidence analysis", expanded=True):
            for item in evidence:
                st.markdown(f"**[S{item.get('source_index')}] {item.get('title')}**")
                st.caption(f"{item.get('access_note')} · {item.get('characters_examined', 0):,} characters extracted")
                st.markdown(item.get("analysis") or "No analysis available.")
    else:
        st.warning("No full-text evidence has been examined yet. Chapter generation should not be treated as completed research.")

    st.subheader("Complete research-paper generation")
    st.write(
        "The app can now build a chapter sequence from the approved research blueprint "
        "and draft the paper in stages. You can pause and continue if a long project "
        "takes more than one session."
    )

    if st.button("🧭 Create automatic chapter sequence", type="secondary"):
        try:
            chapter_prompt = f"""
Read this research blueprint and return ONLY valid JSON, with this exact shape:
{{"chapters":[{{"title":"Chapter title","purpose":"What this chapter must establish"}}]}}
Create a coherent, detailed academic monograph-style structure in {config['language']}.
Plan chapters that support sustained descriptive explanation, historical/contextual
background, detailed event/person/institution studies, thematic analysis and synthesis.
Avoid a shallow list of broad headings; give each chapter a clear narrative purpose.
For a short paper, use 4–6 substantial sections; standard, 6–8 chapters;
elaborated, 8–12 chapters; comprehensive monograph, 12–20 chapters or more
where justified. Include introduction, literature review/context, methodology
where appropriate, analytical chapters, conclusion, and research limitations.
Avoid duplicate chapters. Do not include references as a chapter.
TOPIC: {config['topic']}
LENGTH: {LENGTHS[config['length']]}
DEPTH: {DEPTHS[config['depth']]}
BLUEPRINT:
{project['plan']}
"""
            raw = _ask_ai(chapter_prompt, get_secret)
            clean = raw.strip()
            if clean.startswith("```"):
                clean = clean.split("\n", 1)[1].rsplit("```", 1)[0].strip()
            parsed = json.loads(clean)
            chapter_plan = parsed.get("chapters", [])
            if not chapter_plan:
                raise ValueError("The model returned an empty chapter sequence.")
            project["chapter_plan"] = chapter_plan
            project.setdefault("chapters", {})
            st.session_state["academic_studio_project"] = project
            st.success(f"Created a sequence of {len(chapter_plan)} sections.")
        except Exception as exc:
            st.error(f"Could not create the chapter sequence: {exc}")

    chapter_plan = project.get("chapter_plan", [])
    chapters = project.get("chapters", {})
    if chapter_plan:
        st.markdown("#### Planned paper structure")
        for idx, item in enumerate(chapter_plan, 1):
            title = item.get("title", f"Chapter {idx}")
            status = "Completed" if title in chapters else "Waiting"
            st.markdown(f"**{idx}. {title}** — {status}")
            if item.get("purpose"):
                st.caption(item["purpose"])

        remaining = [item for item in chapter_plan if item.get("title") not in chapters]
        completed = len(chapters)
        st.progress(completed / max(len(chapter_plan), 1), text=f"{completed} of {len(chapter_plan)} sections drafted")

        minimum_words, target_words = _chapter_word_targets(config["length"])
        st.info(
            f"Chapter length control: at least {minimum_words:,} words per section; "
            f"target approximately {target_words:,} words. Short sections are automatically expanded."
        )
        if st.button("📚 Generate complete paper automatically", type="primary", disabled=(not remaining or not any(x.get("text_extracted") for x in project.get("evidence", [])))):
            progress = st.progress(completed / max(len(chapter_plan), 1), text="Preparing the next section...")
            status = st.empty()
            for idx, item in enumerate(chapter_plan, 1):
                title = item.get("title", f"Chapter {idx}")
                if title in project.get("chapters", {}):
                    continue
                status.info(f"Writing section {idx} of {len(chapter_plan)}: {title} (target about {target_words:,} words)")
                chapter_prompt = f"""
Write a FULL-LENGTH, deeply developed academic chapter titled "{title}".
This must be a substantial chapter in a serious research paper, not an outline,
brief note, textbook summary or one-line answer.

MANDATORY LENGTH: at least {minimum_words} words; aim for approximately {target_words} words.
Do not stop after a few short paragraphs. Develop each major subsection in detail.
If the evidence base cannot support the target, explain precisely which evidence is
missing; do not fill the gap with invented information.

TOPIC: {config['topic']}
SCOPE: {config.get('period') or 'Use the scope established in the blueprint'}
OVERALL LENGTH: {LENGTHS[config['length']]}
RESEARCH DEPTH: {DEPTHS[config['depth']]}
LANGUAGE: {config['language']}
CITATION STYLE: {config['citation']}
SECTION PURPOSE: {item.get('purpose', 'Develop the topic according to the blueprint.')}

BLUEPRINT:
{project['plan']}

AVAILABLE SOURCE RECORDS:
{_source_digest(project.get('records', []))}

SOURCE-BY-SOURCE EVIDENCE ANALYSIS FROM RETRIEVED DOCUMENT TEXT:
{_evidence_digest(project)}

ALREADY WRITTEN SECTIONS:
{json.dumps(list(project.get('chapters', {}).keys()), ensure_ascii=False)}

{DESCRIPTIVE_RESEARCH_STYLE}

Required chapter architecture:
1. Introduce the precise issue, historical/conceptual setting and analytical argument.
2. Develop several substantial, logically ordered subsections.
3. Examine evidence and source contributions in detail.
4. Compare interpretations and address counterarguments.
5. Explain chronology, causes, consequences and relevant examples where supported.
6. Evaluate source reliability, bias, gaps and limits.
7. Synthesize the findings and provide a developed chapter conclusion.

Use source markers [S#] only for claims genuinely supported by the source record or
the extracted evidence analysis. Never fabricate quotations, page numbers, archival
call numbers, facts or citations. Explicitly mark claims requiring original-source
verification. Avoid repetition and maintain continuity with other chapters.
"""
                try:
                    draft = _ask_ai(chapter_prompt, get_secret)
                    # Enforce a minimum length with an evidence-led expansion pass.
                    for attempt in range(2):
                        count = _word_count(draft)
                        if count >= minimum_words:
                            break
                        status.warning(
                            f"{title}: first draft has {count:,} words; expanding "
                            f"(minimum {minimum_words:,}, target {target_words:,})."
                        )
                        draft = _expand_short_chapter(
                            title, draft, minimum_words, target_words,
                            config, project, get_secret
                        )
                    final_count = _word_count(draft)
                    project.setdefault("chapters", {})[title] = draft
                    project.setdefault("chapter_word_counts", {})[title] = final_count
                    project["last_completed_section"] = title
                    st.session_state["academic_studio_project"] = project
                    save_project(
                        (config["topic"][:55] + " - Research"),
                        {
                            "project_type": "academic_research_studio",
                            "academic_studio": project,
                            "saved_at": datetime.now(timezone.utc).isoformat(),
                        },
                    )
                    done = len(project["chapters"])
                    progress.progress(done / max(len(chapter_plan), 1), text=f"{done} of {len(chapter_plan)} sections drafted and saved")
                    if final_count < minimum_words:
                        status.warning(
                            f"{title} was saved at {final_count:,} words, below the "
                            f"{minimum_words:,}-word target. The available evidence or model output "
                            "may be limiting; review and expand this section before submission."
                        )
                    else:
                        status.success(f"{title}: {final_count:,} words drafted and saved.")
                except Exception as exc:
                    st.error(f"Stopped at section '{title}': {exc}. Completed sections have been retained; press the generate button again to continue.")
                    break
            status.success("Automatic drafting pass finished. Review the sections and continue if any remain.")
            st.rerun()

        existing_short = [
            title for title, draft in project.get("chapters", {}).items()
            if _word_count(draft) < minimum_words
        ]
        if existing_short and st.button(
            f"🛠️ Expand {len(existing_short)} existing short chapter(s)",
            type="secondary"
        ):
            bar = st.progress(0, text="Expanding existing short chapters...")
            for pos, title in enumerate(existing_short, 1):
                status.info(f"Expanding {title}...")
                expanded = _expand_short_chapter(
                    title, project["chapters"][title], minimum_words,
                    target_words, config, project, get_secret
                )
                project["chapters"][title] = expanded
                project.setdefault("chapter_word_counts", {})[title] = _word_count(expanded)
                st.session_state["academic_studio_project"] = project
                save_project(
                    (config["topic"][:55] + " - Research"),
                    {"project_type": "academic_research_studio", "academic_studio": project,
                     "saved_at": datetime.now(timezone.utc).isoformat()},
                )
                bar.progress(pos / len(existing_short), text=f"{pos} of {len(existing_short)} chapters expanded and saved")
            st.success("Expansion pass completed. Check the updated chapter word counts.")
            st.rerun()

        with st.expander("Add an extra section manually", expanded=False):
            extra_title = st.text_input("Additional section title", key="studio_extra_title")
            extra_instruction = st.text_area("What should it cover?", key="studio_extra_instruction")
            if st.button("Draft additional section", disabled=not extra_title.strip()):
                extra_prompt = f"""
Write a detailed, descriptive academic book-style chapter titled "{extra_title}" for {config['topic']}.
Language: {config['language']}. Citation style: {config['citation']}.
{DESCRIPTIVE_RESEARCH_STYLE}
Purpose/instructions: {extra_instruction}
Blueprint: {project['plan']}
Sources: {_source_digest(project.get('records', []))}
Use only supported [S#] citations. Do not invent sources, quotations, facts or page numbers.
Write analytical prose, identify evidence gaps, and distinguish established evidence from interpretation.
"""
                try:
                    draft = _ask_ai(extra_prompt, get_secret)
                    project.setdefault("chapters", {})[extra_title.strip()] = draft
                    st.session_state["academic_studio_project"] = project
                    st.success("Additional section drafted.")
                except Exception as exc:
                    st.error(f"Section drafting failed: {exc}")
    else:
        st.caption("Create the automatic chapter sequence first. The app will derive it from the research blueprint; you do not need to invent chapter titles.")
    if not any(x.get("text_extracted") for x in project.get("evidence", [])):
        st.warning("Automatic full-paper drafting is locked until at least one document's actual text has been retrieved and examined. Add accessible source URLs above if the database records do not provide full-text links.")

    chapters = project.get("chapters", {})
    if chapters:
        st.markdown("#### Completed chapter drafts")
        for title, draft in chapters.items():
            clean_draft = _strip_repeated_chapter_title(title, draft)
            with st.expander(title, expanded=False):
                st.caption(f"Chapter length: {_word_count(clean_draft):,} words")
                st.markdown(clean_draft)
                if st.button("Remove this draft", key="remove_" + str(abs(hash(title)))):
                    del project["chapters"][title]
                    st.session_state["academic_studio_project"] = project
                    st.rerun()

    # Keep the blueprint in the planning workspace, not in the compiled paper:
    # it often repeats background/introductory prose developed again in chapters.
    compiled = [f"# {config['topic']}", ""]
    for title, draft in chapters.items():
        compiled.extend([f"## {title}", _strip_repeated_chapter_title(title, draft), ""])
    if project.get("records"):
        compiled.append("## Retrieved source records")
        for i, r in enumerate(project["records"], 1):
            compiled.append(f"{i}. {r.get('authors') or 'Author not listed'} ({r.get('year') or 'n.d.'}). *{r.get('title','Untitled')}*. {r.get('venue','')}. {r.get('url','')}")
    markdown = "\n\n".join(compiled)
    word_count = len(markdown.split())
    st.metric("Current draft word count", f"{word_count:,}")
    citation_ids = [int(n) for n in __import__("re").findall(r"\[S(\d+)\]", markdown)]
    invalid_ids = sorted({n for n in citation_ids if n < 1 or n > len(project.get("records", []))})
    with st.expander("Preliminary citation and completeness check", expanded=False):
        st.write(f"Recognised source markers: {len(citation_ids)}")
        if invalid_ids:
            st.warning("These source markers do not match the current source list: " + ", ".join(f"[S{n}]" for n in invalid_ids))
        else:
            st.success("All numbered source markers refer to an item in the retrieved source list.")
        st.caption("This is a reference-number check only. It does not prove that a source supports a claim or verify facts, quotations, page numbers, or full-text contents.")
    st.download_button(
        "⬇️ Download current research paper (Markdown)",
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
    st.caption("The app automatically saves each generated section to Supabase. Review the finished draft against original full texts and archival documents before academic submission.")
