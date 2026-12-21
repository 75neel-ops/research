"""Evidence-led Article Creation Studio."""
import json
import re
from datetime import datetime, timezone
import streamlit as st
from research_studio import _ask_ai, _source_digest, _evidence_digest, DESCRIPTIVE_RESEARCH_STYLE

LENGTHS = {
    "Small article (500–800 words)": (500, 800, 3, 4),
    "Medium article (1,500–2,500 words)": (1500, 2500, 4, 6),
    "Big article (4,000–7,000+ words)": (4000, 7000, 6, 10),
}
DEPTHS = {
    "Focused": "Use a targeted source base and answer a bounded question.",
    "Advanced": "Use a broad source base, explain context and compare interpretations.",
    "Deep Research": "Examine primary and secondary evidence, debates, uncertainty, source limitations and gaps.",
}
CITATIONS = ["APA 7th", "Chicago", "MLA 9th", "Harvard", "Numbered references"]


def _unique(records):
    result, seen = [], set()
    for record in records:
        key = record.get("doi") or record.get("url") or record.get("title")
        if key and key not in seen:
            seen.add(key)
            result.append(record)
    return result


def _word_count(value):
    return len((value or "").split())



def _web_discovery_sources(topic, scope, selected, limit):
    """Discover newspapers, books and recorded talks through public indexes."""
    import requests
    results = []
    session = requests.Session()
    session.headers.update({"User-Agent": "ResearchAssistant/1.0"})
    query = (topic + " " + scope).strip()

    def add(item, kind, url, authors="", year="", venue="", abstract="", full_text_url=""):
        if item and url:
            results.append({"title": str(item), "url": str(url), "doi": "",
                "authors": str(authors or "Author not listed"), "year": str(year or ""),
                "venue": str(venue or ""), "abstract": str(abstract or "")[:1800],
                "source_type": kind, "full_text_url": full_text_url})

    if "Newspapers & magazines (India and international)" in selected:
        try:
            data = session.get("https://api.gdeltproject.org/api/v2/doc/doc",
                params={"query": query, "mode": "ArtList", "format": "json",
                        "maxrecords": min(max(int(limit), 5), 50), "sort": "HybridRel"},
                timeout=25).json()
            for x in data.get("articles", []):
                add(x.get("title"), "Newspaper / magazine article", x.get("url"),
                    x.get("authors"), (x.get("seendate") or "")[:4],
                    x.get("domain") or x.get("sourceCountry"))
        except Exception:
            pass

    if "Books (Google Books and Internet Archive)" in selected:
        try:
            data = session.get("https://www.googleapis.com/books/v1/volumes",
                params={"q": query, "maxResults": min(int(limit), 40)}, timeout=25).json()
            for x in data.get("items", []):
                v = x.get("volumeInfo", {})
                add(v.get("title"), "Book", v.get("infoLink") or x.get("selfLink"),
                    ", ".join(v.get("authors", [])), (v.get("publishedDate") or "")[:4],
                    v.get("publisher"), v.get("description"))
        except Exception:
            pass
        try:
            data = session.get("https://archive.org/advancedsearch.php",
                params={"q": f"({query}) AND mediatype:texts",
                        "fl[]": ["identifier", "title", "creator", "year", "description"],
                        "rows": min(int(limit), 50), "output": "json"}, timeout=25).json()
            for x in data.get("response", {}).get("docs", []):
                ident = x.get("identifier", "")
                add(x.get("title"), "Digitised book / publication",
                    "https://archive.org/details/" + ident if ident else "",
                    x.get("creator"), x.get("year"), abstract=x.get("description"),\n                    full_text_url="https://archive.org/metadata/" + ident if ident else "")
        except Exception:
            pass

    if "Lectures, talks and recorded presentations" in selected:
        try:
            data = session.get("https://archive.org/advancedsearch.php",
                params={"q": f"({query}) AND mediatype:audio",
                        "fl[]": ["identifier", "title", "creator", "year", "description"],
                        "rows": min(int(limit), 40), "output": "json"}, timeout=25).json()
            for x in data.get("response", {}).get("docs", []):
                ident = x.get("identifier", "")
                add(x.get("title"), "Lecture / recorded talk",
                    "https://archive.org/details/" + ident if ident else "",
                    x.get("creator"), x.get("year"), abstract=x.get("description"))
        except Exception:
            pass
    return results


def _references(records, style):
    output = []
    for i, r in enumerate(records, 1):
        author = r.get("authors") or "Author not listed"
        year = r.get("year") or "n.d."
        title = r.get("title") or "Untitled"
        venue = r.get("venue") or ""
        link = r.get("doi") or r.get("url") or ""
        if style == "APA 7th":
            citation = f"{author} ({year}). {title}. {venue}. {link}"
        elif style == "MLA 9th":
            citation = f'{author}. "{title}." {venue}, {year}. {link}'
        elif style == "Chicago":
            citation = f"{author}. {year}. {title}. {venue}. {link}"
        elif style == "Harvard":
            citation = f"{author} ({year}) {title}. {venue}. Available at: {link}"
        else:
            citation = f"[S{i}] {author} ({year}). {title}. {venue}. {link}"
        output.append(f"{i}. {citation}".strip())
    return "\n".join(output)


def render_article_studio(searchers, deduplicate, get_secret, save_project):
    st.header("Article Creation Studio")
    st.write("Create small, medium or big articles using existing research or by conducting a fresh search.")
    st.info("References are generated only from retrieved records. The app distinguishes full-text evidence from abstracts and catalogue metadata. It must never invent sources, quotations, page numbers or DOI values.")

    old = st.session_state.get("article_studio_project", {})
    old_config = old.get("config", {})
    with st.form("article_studio_setup"):
        mode = st.radio("Research source", ["Use research already collected in this app", "Conduct fresh research for a new topic"], horizontal=True)
        topic = st.text_area("Article topic or central question", value=old_config.get("topic", ""), height=85)
        title = st.text_input("Preferred article title", value=old_config.get("title", ""))
        left, right = st.columns(2)
        with left:
            length = st.selectbox("Article size", list(LENGTHS), index=list(LENGTHS).index(old_config["length"]) if old_config.get("length") in LENGTHS else 1)
            depth = st.selectbox("Research depth", list(DEPTHS), index=list(DEPTHS).index(old_config["depth"]) if old_config.get("depth") in DEPTHS else 2)
            language = st.selectbox("Writing language", ["English", "Bengali"], index=1 if old_config.get("language") == "Bengali" else 0)
        with right:
            citation = st.selectbox("Reference style", CITATIONS, index=CITATIONS.index(old_config["citation"]) if old_config.get("citation") in CITATIONS else 0)
            custom_words = st.number_input("Custom word target, 0 uses selected size", min_value=0, max_value=30000, value=int(old_config.get("custom_words", 0)), step=100)
            source_limit = st.slider("Fresh search results per database", 5, 40, 20)
        scope = st.text_input("Period or geographical scope", value=old_config.get("scope", ""))
        databases = st.multiselect("Academic research databases", list(searchers.keys()), default=list(searchers.keys()))
        additional_sources = st.multiselect(
            "Newspapers, magazines, books and lectures",
            ["Newspapers & magazines (India and international)", "Books (Google Books and Internet Archive)", "Lectures, talks and recorded presentations"],
            default=["Newspapers & magazines (India and international)", "Books (Google Books and Internet Archive)", "Lectures, talks and recorded presentations"],
            help="These services discover records and links. A catalogue listing or news index is not proof that the full source was read."
        )
        submitted = st.form_submit_button("Prepare article", type="primary")

    if submitted:
        if not topic.strip():
            st.error("Enter an article topic.")
            return
        if mode.startswith("Use research"):
            gathered = []
            academic = st.session_state.get("academic_studio_project", {})
            gathered.extend(academic.get("records", []))
            categories = ["Research Papers", "Corporate & Historical Archives", "Archaeological Records", "Scientific Journals & Records", "Historical Newspapers"]
            for category in categories:
                gathered.extend(st.session_state.get(category + "_records", []))
            records = _unique(gathered)
        else:
            if not databases:
                st.error("Select at least one database for fresh research.")
                return
            queries = [topic.strip()]
            try:
                from research_studio import _expand_search_queries
                queries.extend(_expand_search_queries(topic.strip(), get_secret))
            except Exception:
                pass
            found, outcomes = [], {}
            for name in databases:
                count = 0
                try:
                    for query in list(dict.fromkeys(queries))[:5]:
                        items = searchers[name](query, 1800, 2100, int(source_limit))
                        found.extend(items)
                        count += len(items)
                    outcomes[name] = "Retrieved " + str(count) + " records"
                except Exception as exc:
                    outcomes[name] = "Search error: " + str(exc)[:180]
            extra = _web_discovery_sources(topic.strip(), scope.strip(), additional_sources, int(source_limit)) if additional_sources else []
            found.extend(extra)
            outcomes["Newspapers / magazines / books / lectures"] = "Retrieved " + str(len(extra)) + " records"
            records = _unique(deduplicate(found))
            st.session_state["article_fresh_search_outcomes"] = outcomes
        if not records:
            st.error("No source records were found. Search in another tab or broaden the fresh-search topic.")
            return
        config = {
            "topic": topic.strip(), "title": title.strip(), "length": length,
            "depth": depth, "language": language, "citation": citation,
            "custom_words": int(custom_words), "scope": scope.strip(), "mode": mode,
        }
        st.session_state["article_studio_project"] = {
            "config": config, "records": records, "sections": {}, "plan": [],
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        st.success("Article workspace prepared with " + str(len(records)) + " source records.")

    project = st.session_state.get("article_studio_project")
    if not project:
        st.caption("Choose existing research or fresh research above to begin.")
        return
    config = project["config"]
    records = project.get("records", [])
    academic = st.session_state.get("academic_studio_project", {})
    from research_studio import _download_source_text
    evidence = _evidence_digest({"evidence": project.get("evidence", [])})
    low, target, min_sections, max_sections = LENGTHS[config["length"]]
    if config.get("custom_words", 0):
        target = config["custom_words"]
    st.divider()
    st.subheader("Article workspace")
    st.write("**Topic:** " + config["topic"])
    st.write("**Sources:** " + str(len(records)) + " · **Target:** about " + format(target, ",") + " words")
    if config["mode"].startswith("Conduct fresh"):
        st.json(st.session_state.get("article_fresh_search_outcomes", {}))
    st.caption("A retrieved catalogue record does not prove that its full text has been examined. News discovery searches global coverage, while book and lecture discovery uses public catalogues and archives; access and geographic coverage vary.")

    if st.button("Retrieve and examine accessible source texts", type="secondary"):
        candidates = [(i, r) for i, r in enumerate(records, 1) if r.get("full_text_url")][:15]
        if not candidates:
            st.warning("No direct full-text URLs are available in the current source set. Open source records manually or add accessible document links in the research workspace.")
        else:
            project["evidence"] = []
            bar = st.progress(0, text="Retrieving source documents...")
            status = st.empty()
            for pos, (source_index, record) in enumerate(candidates, 1):
                status.info("Examining source " + str(pos) + " of " + str(len(candidates)) + ": " + str(record.get("title", "Untitled")))
                extracted, access_note = _download_source_text(record)
                analysis = ""
                if extracted:
                    evidence_prompt = f"""
Analyse the extracted source text for this article project.
TOPIC: {config['topic']}
SOURCE ID: [S{source_index}]
TITLE: {record.get('title')}
AUTHOR / YEAR: {record.get('authors')} / {record.get('year')}
EXTRACTED TEXT (may be incomplete):
{extracted[:16000]}
Explain the source's actual argument or reporting, evidence, dates/examples, methods if stated,
relevance, bias/limitations, and exactly what claims it can and cannot support.
Quote only short passages that appear verbatim in the supplied text. Do not invent details.
State clearly if the extraction is incomplete or the text is an opinion/news report rather than research.
"""
                    try:
                        analysis = _ask_ai(evidence_prompt, get_secret)
                    except Exception as exc:
                        analysis = "Analysis failed: " + str(exc)[:200]
                project["evidence"].append({
                    "source_index": source_index, "title": record.get("title", "Untitled"),
                    "access_note": access_note, "analysis": analysis,
                    "text_extracted": bool(extracted), "characters_examined": len(extracted),
                })
                st.session_state["article_studio_project"] = project
                bar.progress(pos / len(candidates), text=f"{pos} of {len(candidates)} sources processed")
            status.success("Source examination pass completed.")
            st.rerun()

    if project.get("evidence"):
        examined = sum(1 for x in project["evidence"] if x.get("text_extracted"))
        st.metric("Sources with extracted text", f"{examined} / {len(project['evidence'])}")
        with st.expander("View source-by-source examination", expanded=False):
            for item in project["evidence"]:
                st.markdown("**[S" + str(item.get("source_index")) + "] " + str(item.get("title")) + "**")
                st.caption(item.get("access_note", ""))
                st.markdown(item.get("analysis") or "No text analysis available.")

    if st.button("Create article structure", type="secondary"):
        prompt = f"""
Return ONLY valid JSON with title and sections, where sections is a list of heading and purpose objects.
Create a coherent article structure in {config['language']} about {config['topic']}.
Preferred title: {config['title'] or 'Choose a suitable title'}
Scope: {config['scope'] or 'Set a defensible scope'}
Target: about {target} words in {min_sections} to {max_sections} main sections.
Research depth: {DEPTHS[config['depth']]}
Include introduction, context, developed analysis, relevant debates and limitations, and conclusion.
SOURCE RECORDS:
{_source_digest(records)}
EXAMINED DOCUMENT EVIDENCE:
{evidence}
Do not imply that abstracts or catalogue records are full-text reading. Do not create references in the outline.
"""
        try:
            with st.spinner("Planning article structure..."):
                raw = _ask_ai(prompt, get_secret).strip()
            raw = raw.replace(chr(96) * 3 + "json", "").replace(chr(96) * 3, "").strip()
            plan = json.loads(raw)
            if not plan.get("sections"):
                raise ValueError("No sections were returned.")
            project["title"] = plan.get("title") or config["title"] or config["topic"]
            project["plan"] = plan["sections"]
            project["sections"] = {}
            st.session_state["article_studio_project"] = project
            st.rerun()
        except Exception as exc:
            st.error("Could not create article structure: " + str(exc))

    plan = project.get("plan", [])
    sections = project.get("sections", {})
    if plan:
        st.markdown("#### Article structure and drafting")
        for i, item in enumerate(plan, 1):
            heading = item.get("heading", "Section " + str(i))
            st.markdown(str(i) + ". **" + heading + "** — " + ("Drafted" if heading in sections else "Waiting"))
            if item.get("purpose"):
                st.caption(item["purpose"])
        pending = [item for item in plan if item.get("heading") not in sections]
        if st.button("Draft next article section", type="primary", disabled=not pending):
            item = pending[0]
            heading = item.get("heading", "Article section")
            prompt = f"""
Write a complete, developed section titled "{heading}" for this article. Examine relevant Indian and international newspapers, magazines, books, journals, research reports, articles and lectures represented in the source set; distinguish reporting, opinion and scholarly findings.
TOPIC: {config['topic']}
TITLE: {project.get('title', config['topic'])}
LANGUAGE: {config['language']}
SCOPE: {config['scope'] or 'As appropriate to topic'}
DEPTH: {DEPTHS[config['depth']]}
OVERALL TARGET: {target} words
SECTION PURPOSE: {item.get('purpose', '')}
OTHER SECTIONS: {json.dumps([x.get('heading') for x in plan], ensure_ascii=False)}
ALREADY DRAFTED: {json.dumps(list(sections.keys()), ensure_ascii=False)}
SOURCE RECORDS:
{_source_digest(records)}
EXAMINED DOCUMENT EVIDENCE:
{evidence}
WRITING STANDARD:
{DESCRIPTIVE_RESEARCH_STYLE}
Write connected explanatory prose with meaningful subheadings. Examine relevant Indian and international newspapers, magazines, books, peer-reviewed journals, research reports, articles and lectures represented in the sources. Compare contemporary reporting with scholarly analysis; distinguish news, opinion, memoir, lecture and peer-reviewed findings. Avoid thin descriptions, one-line answers and repetitive padding. Use [S1], [S2] markers only where the selected source genuinely supports the claim. Never invent facts, quotations, authors, page numbers, DOI values or references. Do not imply full-text reading when only metadata or an abstract is available. Identify evidence gaps honestly.
Return only the section text.
"""
            try:
                with st.spinner("Writing " + heading + "..."):
                    draft = _ask_ai(prompt, get_secret)
                project.setdefault("sections", {})[heading] = draft
                st.session_state["article_studio_project"] = project
                try:
                    save_project((config["topic"][:55] + " - Article")[:70], {
                        "project_type": "article_creation_studio",
                        "article_studio": project,
                        "saved_at": datetime.now(timezone.utc).isoformat(),
                    })
                except Exception as exc:
                    st.warning("Draft created, but automatic save failed: " + str(exc)[:160])
                st.rerun()
            except Exception as exc:
                st.error("Section generation failed: " + str(exc))

        if sections:
            st.markdown("#### Review and edit article")
            for heading, draft in list(sections.items()):
                with st.expander(heading):
                    edited = st.text_area("Article text", value=draft, height=300, key="article_edit_" + str(abs(hash(heading))))
                    if st.button("Save edits", key="article_save_" + str(abs(hash(heading)))):
                        project["sections"][heading] = edited
                        st.session_state["article_studio_project"] = project
                        st.success("Edits saved in this session.")
            parts = ["# " + project.get("title", config["topic"]), ""]
            for heading, draft in project["sections"].items():
                parts.extend(["## " + heading, draft, ""])
            parts.extend(["## References", _references(records, config["citation"])])
            article = "\n\n".join(parts)
            st.metric("Draft word count", format(_word_count(article), ","))
            st.download_button("Download article (Markdown)", article.encode("utf-8"), "research-article.md", "text/markdown")
            st.download_button("Download references (TXT)", _references(records, config["citation"]).encode("utf-8"), "article-references.txt", "text/plain")
            st.caption("Reference formatting uses available metadata and is not an independent source verification. Check original publications before submission.")
            if st.button("Save complete article to Supabase"):
                try:
                    save_project((config["topic"][:55] + " - Article")[:70], {
                        "project_type": "article_creation_studio",
                        "article_studio": project,
                        "saved_at": datetime.now(timezone.utc).isoformat(),
                    })
                    st.success("Article project saved.")
                except Exception as exc:
                    st.error("Could not save article: " + str(exc))
    else:
        st.caption("Create the article structure first, then draft it section by section.")
