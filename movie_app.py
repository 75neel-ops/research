import os
import re
from urllib.parse import quote

import requests
import streamlit as st


# ---------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------

st.set_page_config(
    page_title="Movie Research",
    page_icon="🎬",
    layout="wide",
)

TMDB_BASE = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"
HEADERS = {"User-Agent": "MovieResearchApp/1.0"}

COUNTRIES = {
    "India": "IN",
    "United States": "US",
    "United Kingdom": "GB",
    "Australia": "AU",
    "Canada": "CA",
    "Singapore": "SG",
    "Malaysia": "MY",
    "Indonesia": "ID",
    "Philippines": "PH",
    "Thailand": "TH",
    "Vietnam": "VN",
    "Japan": "JP",
    "South Korea": "KR",
    "France": "FR",
    "Germany": "DE",
    "Italy": "IT",
    "Spain": "ES",
    "Netherlands": "NL",
    "Sweden": "SE",
    "South Africa": "ZA",
    "Nigeria": "NG",
    "Kenya": "KE",
    "Egypt": "EG",
    "Brazil": "BR",
    "Mexico": "MX",
    "New Zealand": "NZ",
}


# ---------------------------------------------------------------------
# Secrets
# ---------------------------------------------------------------------

def get_secret(name):
    try:
        value = st.secrets.get(name, "")
    except Exception:
        value = ""

    return value or os.getenv(name, "")


TMDB_API_KEY = get_secret("TMDB_API_KEY")

if not TMDB_API_KEY:
    st.error(
        "TMDB_API_KEY is missing. Add it in this Movie Research app's "
        "Manage app → Settings → Secrets."
    )
    st.stop()


# ---------------------------------------------------------------------
# TMDb helpers
# ---------------------------------------------------------------------

def tmdb_get(endpoint, params=None):
    """Call TMDb without exposing the API key in errors."""
    request_params = dict(params or {})
    request_params["api_key"] = TMDB_API_KEY

    try:
        response = requests.get(
            f"{TMDB_BASE}/{endpoint.lstrip('/')}",
            params=request_params,
            headers=HEADERS,
            timeout=35,
        )
    except requests.RequestException as exc:
        raise RuntimeError("Could not connect to TMDb.") from exc

    if not response.ok:
        raise RuntimeError(
            f"TMDb returned HTTP {response.status_code}. "
            "Check the API key or try again later."
        )

    try:
        return response.json()
    except ValueError as exc:
        raise RuntimeError("TMDb returned an unreadable response.") from exc


@st.cache_data(ttl=86400, show_spinner=False)
def get_tmdb_languages(api_key):
    try:
        data = tmdb_get("configuration/languages")
        languages = {}

        for item in data:
            code = item.get("iso_639_1")
            name = item.get("english_name") or item.get("name")
            if code and name:
                languages[code] = name

        return languages
    except Exception:
        return {
            "en": "English",
            "hi": "Hindi",
            "bn": "Bengali",
            "ta": "Tamil",
            "te": "Telugu",
            "ml": "Malayalam",
            "kn": "Kannada",
            "mr": "Marathi",
            "ur": "Urdu",
            "fr": "French",
            "es": "Spanish",
            "de": "German",
            "it": "Italian",
            "ja": "Japanese",
            "ko": "Korean",
            "zh": "Chinese",
            "ar": "Arabic",
            "pt": "Portuguese",
            "ru": "Russian",
            "th": "Thai",
            "id": "Indonesian",
            "ms": "Malay",
            "vi": "Vietnamese",
        }


@st.cache_data(ttl=1800, show_spinner=False)
def search_tmdb_movies(query):
    data = tmdb_get(
        "search/movie",
        {
            "query": query,
            "include_adult": "false",
            "page": 1,
        },
    )
    return data.get("results", [])


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_details(movie_id):
    return tmdb_get(f"movie/{movie_id}")


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_credits(movie_id):
    return tmdb_get(f"movie/{movie_id}/credits")


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_watch_providers(movie_id):
    return tmdb_get(f"movie/{movie_id}/watch/providers")


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_videos(movie_id):
    return tmdb_get(f"movie/{movie_id}/videos")


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_images(movie_id, original_language):
    """Fetch TMDb posters in English, original language, or no language."""
    languages = ["en", "null"]

    if original_language and original_language not in languages:
        languages.insert(1, original_language)

    return tmdb_get(
        f"movie/{movie_id}/images",
        {"include_image_language": ",".join(languages)},
    )


@st.cache_data(ttl=86400, show_spinner=False)
def get_wikidata_awards(tmdb_id):
    """Supplementary Wikidata lookup; award coverage is incomplete."""
    query = f"""
    SELECT DISTINCT ?awardLabel WHERE {{
      ?film wdt:P4947 "{int(tmdb_id)}".
      ?film wdt:P166 ?award.
      SERVICE wikibase:label {{
        bd:serviceParam wikibase:language "en".
      }}
    }}
    LIMIT 30
    """

    try:
        response = requests.get(
            "https://query.wikidata.org/sparql",
            params={"query": query, "format": "json"},
            headers={
                "User-Agent": "MovieResearchApp/1.0",
                "Accept": "application/sparql-results+json",
            },
            timeout=25,
        )

        if not response.ok:
            return []

        bindings = (
            response.json()
            .get("results", {})
            .get("bindings", [])
        )

        awards = []
        for item in bindings:
            label = item.get("awardLabel", {}).get("value")
            if label and label not in awards:
                awards.append(label)

        return awards

    except Exception:
        return []


# ---------------------------------------------------------------------
# Film archive API searches
# ---------------------------------------------------------------------

@st.cache_data(ttl=1800, show_spinner=False)
def search_internet_archive_films(query, limit):
    """Internet Archive search. This does not require a Europeana API key."""
    response = requests.get(
        "https://archive.org/advancedsearch.php",
        params=[
            ("q", f"({query}) AND mediatype:movies"),
            ("fl[]", "identifier"),
            ("fl[]", "title"),
            ("fl[]", "date"),
            ("fl[]", "creator"),
            ("fl[]", "description"),
            ("rows", str(limit)),
            ("page", "1"),
            ("output", "json"),
            ("sort[]", "score desc"),
        ],
        headers=HEADERS,
        timeout=45,
    )
    response.raise_for_status()

    documents = response.json().get("response", {}).get("docs", [])
    results = []

    for item in documents:
        identifier = item.get("identifier", "")
        if not identifier:
            continue

        title = item.get("title", "")
        creator = item.get("creator", "")
        description = item.get("description", "")

        if isinstance(title, list):
            title = "; ".join(str(value) for value in title)
        if isinstance(creator, list):
            creator = ", ".join(str(value) for value in creator)
        if isinstance(description, list):
            description = " ".join(str(value) for value in description)

        results.append({
            "title": title or "Untitled archive record",
            "date": item.get("date", ""),
            "creator": creator or "",
            "description": description or "",
            "record_url": f"https://archive.org/details/{identifier}",
            "source": "Internet Archive",
            "access_note": (
                "Archive item page found. Check its rights statement and "
                "playback options on the item page."
            ),
        })

    return results


@st.cache_data(ttl=1800, show_spinner=False)
def search_library_of_congress_films(query, limit):
    response = requests.get(
        "https://www.loc.gov/search/",
        params={
            "fo": "json",
            "q": f"{query} film video",
            "c": limit,
        },
        headers=HEADERS,
        timeout=40,
    )
    response.raise_for_status()

    results = []

    for item in response.json().get("results", []):
        title = item.get("title", "")
        record_url = item.get("url", "")

        if not title or not record_url:
            continue

        descriptions = item.get("description") or []
        if isinstance(descriptions, str):
            descriptions = [descriptions]

        results.append({
            "title": title,
            "date": item.get("date", ""),
            "creator": "",
            "description": " ".join(str(value) for value in descriptions),
            "record_url": record_url,
            "source": "Library of Congress",
            "access_note": (
                "Library catalogue result. The record does not guarantee "
                "that the film is playable online."
            ),
        })

    return results


def europeana_text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "; ".join(europeana_text(item) for item in value if item)
    if isinstance(value, dict):
        parts = []
        for item in value.values():
            if isinstance(item, list):
                parts.extend(str(part) for part in item if part)
            elif item:
                parts.append(str(item))
        return "; ".join(parts)
    return ""


@st.cache_data(ttl=1800, show_spinner=False)
def search_europeana_films(query, limit, api_key):
    """Optional Europeana video search; unrelated record types are filtered."""
    if not api_key:
        return []

    response = requests.get(
        "https://api.europeana.eu/record/v2/search.json",
        params={
            "wskey": api_key,
            "query": query,
            "qf": "TYPE:VIDEO",
            "media": "true",
            "rows": limit,
            "profile": "rich",
        },
        headers=HEADERS,
        timeout=45,
    )
    response.raise_for_status()

    items = response.json().get("items", [])
    results = []

    for item in items:
        media_type = str(item.get("type", "")).upper()
        if media_type and media_type != "VIDEO":
            continue

        record_url = (
            europeana_text(item.get("edmIsShownAt"))
            or item.get("guid", "")
        )
        digital_url = europeana_text(item.get("edmIsShownBy"))
        provider = europeana_text(item.get("dataProvider"))

        results.append({
            "title": (
                europeana_text(item.get("title"))
                or "Untitled video record"
            ),
            "date": europeana_text(item.get("year")),
            "creator": europeana_text(item.get("dcCreator")),
            "description": europeana_text(item.get("dcDescription")),
            "record_url": record_url,
            "digital_url": digital_url,
            "source": f"Europeana — {provider}" if provider else "Europeana",
            "access_note": (
                "Europeana video record. A listed media link is not verified "
                "and may have access restrictions."
            ),
        })

    return results


# ---------------------------------------------------------------------
# Display helpers
# ---------------------------------------------------------------------

def format_money(amount):
    try:
        amount = int(amount)
    except (TypeError, ValueError):
        return "Not reported by TMDb"

    if amount <= 0:
        return "Not reported by TMDb"

    return f"${amount:,.0f} USD (TMDb figure)"


def names_for_jobs(credits, jobs):
    names = []

    for person in credits.get("crew", []):
        if person.get("job") in jobs and person.get("name"):
            if person["name"] not in names:
                names.append(person["name"])

    return names


def show_watch_providers(provider_data, region_code, country_name):
    region = provider_data.get("results", {}).get(region_code)

    st.markdown(f"#### Viewing options reported for {country_name}")

    if not region:
        st.info(
            "TMDb does not currently list viewing providers for this film "
            "in this country. This does not prove the film is unavailable."
        )
        return

    if region.get("link"):
        st.markdown(
            f"[Check current availability on the provider page]"
            f"({region['link']})"
        )

    categories = [
        ("free", "Free"),
        ("ads", "Free with ads"),
        ("flatrate", "Subscription"),
        ("rent", "Rent"),
        ("buy", "Buy"),
    ]

    found_category = False

    for key, label in categories:
        providers = region.get(key, [])
        names = [
            provider.get("provider_name")
            for provider in providers
            if provider.get("provider_name")
        ]

        if names:
            found_category = True
            st.write(f"**{label}:** {', '.join(names)}")

    if not found_category:
        st.info(
            "TMDb returned a regional provider entry but no specific "
            "viewing categories."
        )

    st.caption(
        "Provider information comes from TMDb and may change. Confirm "
        "availability on the provider's own website."
    )


def show_movie_posters(images):
    posters = images.get("posters", [])

    with st.expander(f"View posters listed by TMDb ({len(posters)})"):
        if not posters:
            st.info("TMDb does not list posters for this film.")
            return

        columns = st.columns(4)

        for index, poster in enumerate(posters):
            poster_path = poster.get("file_path")
            if not poster_path:
                continue

            language = poster.get("iso_639_1") or "Language not listed"
            image_url = f"{TMDB_IMAGE_BASE}{poster_path}"

            with columns[index % 4]:
                st.image(
                    image_url,
                    caption=f"Poster language: {language}",
                    use_container_width=True,
                )

    st.caption(
        "These are the posters TMDb lists for this film, not necessarily "
        "every poster ever produced."
    )


def show_archive_results(title):
    st.markdown("#### Archive and library records")
    st.caption(
        "These are catalogue searches. A record does not prove the film is "
        "digitized, playable online, or free to access."
    )

    all_results = []

    try:
        all_results.extend(search_internet_archive_films(title, 8))
    except Exception as exc:
        st.warning(f"Internet Archive search failed: {exc}")

    try:
        all_results.extend(search_library_of_congress_films(title, 8))
    except Exception as exc:
        st.warning(f"Library of Congress search failed: {exc}")

    europeana_key = get_secret("EUROPEANA_API_KEY")

    if europeana_key:
        try:
            all_results.extend(
                search_europeana_films(title, 8, europeana_key)
            )
        except Exception:
            st.warning(
                "Europeana search failed. Check the Europeana key in this "
                "Movie Research app's Streamlit Secrets."
            )

    if not all_results:
        st.info(
            "No matching archive records were returned. This does not mean "
            "the film is absent from archives."
        )
        return

    for item in all_results:
        st.markdown(
            f"**{item.get('title', 'Untitled record')}** "
            f"({item.get('date') or 'date not listed'}) — "
            f"{item.get('source', 'Archive')}"
        )

        if item.get("record_url"):
            st.markdown(f"[Open catalogue record]({item['record_url']})")

        if item.get("digital_url"):
            st.markdown(
                f"[Open listed digital item]({item['digital_url']})"
            )

        if item.get("creator"):
            st.caption(f"Creator: {item['creator']}")

        if item.get("description"):
            st.write(item["description"])

        if item.get("access_note"):
            st.caption(item["access_note"])

        st.divider()


def show_movie_details(movie, country_code):
    movie_id = movie.get("id")

    if not movie_id:
        st.error("This search result does not have a TMDb movie ID.")
        return

    try:
        details = get_movie_details(movie_id)
        credits = get_movie_credits(movie_id)
        providers = get_movie_watch_providers(movie_id)
        videos = get_movie_videos(movie_id)
        images = get_movie_images(
            movie_id,
            details.get("original_language", ""),
        )
    except Exception as exc:
        st.error(f"Could not load movie details: {exc}")
        return

    title = details.get("title") or movie.get("title") or "Untitled"
    overview = details.get("overview") or "TMDb does not provide a synopsis."
    release_date = details.get("release_date") or "Not reported"
    runtime = details.get("runtime")
    runtime_text = f"{runtime} minutes" if runtime else "Not reported"

    genres = ", ".join(
        item.get("name", "")
        for item in details.get("genres", [])
        if item.get("name")
    ) or "Not reported"

    countries = ", ".join(
        item.get("name", "")
        for item in details.get("production_countries", [])
        if item.get("name")
    ) or "Not reported"

    languages = ", ".join(
        item.get("english_name") or item.get("name", "")
        for item in details.get("spoken_languages", [])
        if item.get("english_name") or item.get("name")
    ) or "Not reported"

    companies = ", ".join(
        item.get("name", "")
        for item in details.get("production_companies", [])
        if item.get("name")
    ) or "Not reported by TMDb"

    directors = names_for_jobs(credits, {"Director"})
    producers = names_for_jobs(
        credits,
        {"Producer", "Executive Producer", "Co-Producer"},
    )
    writers = names_for_jobs(credits, {"Writer", "Screenplay", "Story"})

    cast = [
        person.get("name")
        for person in credits.get("cast", [])[:15]
        if person.get("name")
    ]

    poster_path = details.get("poster_path")
    if poster_path:
        st.image(
            f"{TMDB_IMAGE_BASE}{poster_path}",
            width=220,
            caption="Main poster listed by TMDb",
        )

    st.markdown(f"## {title}")

    original_title = details.get("original_title", "")
    if original_title and original_title != title:
        st.caption(f"Original title: {original_title}")

    st.write(overview)

    tmdb_url = f"https://www.themoviedb.org/movie/{movie_id}"
    st.markdown(f"[Open this film's TMDb page]({tmdb_url})")

    left, right = st.columns(2)

    with left:
        st.write(f"**Release date:** {release_date}")
        st.write(f"**Runtime:** {runtime_text}")
        st.write(f"**Genres:** {genres}")
        st.write(f"**Countries:** {countries}")
        st.write(f"**Languages:** {languages}")
        st.write(
            f"**Director(s):** "
            f"{', '.join(directors) if directors else 'Not reported by TMDb'}"
        )
        st.write(
            f"**Producer(s):** "
            f"{', '.join(producers) if producers else 'Not reported by TMDb'}"
        )
        st.write(
            f"**Writer(s):** "
            f"{', '.join(writers) if writers else 'Not reported by TMDb'}"
        )

    with right:
        st.write(f"**Budget:** {format_money(details.get('budget'))}")
        st.write(
            f"**Box-office revenue:** "
            f"{format_money(details.get('revenue'))}"
        )
        st.write(f"**Production companies/banner:** {companies}")
        st.write(
            f"**Cast:** "
            f"{', '.join(cast) if cast else 'Not reported by TMDb'}"
        )

    show_movie_posters(images)

    with st.expander("Awards and recognition"):
        awards = get_wikidata_awards(movie_id)

        if awards:
            st.write("Wikidata lists these award items:")
            for award in awards:
                st.write(f"- {award}")
            st.markdown("[Check Wikidata](https://www.wikidata.org/)")
        else:
            st.write(
                "No awards were found in the supplementary Wikidata lookup."
            )
            st.caption(
                "This does not mean the film received no awards. TMDb does "
                "not provide complete awards data; verify with official "
                "festival or award-organization sources."
            )

    trailer = next(
        (
            item
            for item in videos.get("results", [])
            if item.get("site") == "YouTube"
            and item.get("type") in {"Trailer", "Teaser"}
        ),
        None,
    )

    if trailer and trailer.get("key"):
        st.markdown(
            "[Watch a listed trailer on YouTube]"
            f"(https://www.youtube.com/watch?v={trailer['key']})"
        )

    selected_country_name = next(
        (
            name for name, code in COUNTRIES.items()
            if code == country_code
        ),
        country_code,
    )

    show_watch_providers(
        providers,
        country_code,
        selected_country_name,
    )

    show_archive_results(title)


def show_archive_finder():
    st.header("🗄️ Film Archive Finder")
    st.write(
        "Search archive catalogue records by film title, filmmaker, person, "
        "event, place, or topic."
    )

    archive_query = st.text_input(
        "Archive search",
        key="archive_finder_query",
        placeholder="For example: Satyajit Ray or 1940s newsreels",
    )

    archive_limit = st.slider(
        "Maximum results per directly searched archive",
        min_value=5,
        max_value=25,
        value=10,
        key="archive_finder_limit",
    )

    if st.button("Search film archives", type="primary"):
        if not archive_query.strip():
            st.error("Enter a title, person, event, place, or topic.")
        else:
            results = []

            try:
                with st.spinner("Searching Internet Archive..."):
                    results.extend(
                        search_internet_archive_films(
                            archive_query,
                            archive_limit,
                        )
                    )
            except Exception as exc:
                st.warning(f"Internet Archive search failed: {exc}")

            try:
                with st.spinner("Searching Library of Congress..."):
                    results.extend(
                        search_library_of_congress_films(
                            archive_query,
                            archive_limit,
                        )
                    )
            except Exception as exc:
                st.warning(f"Library of Congress search failed: {exc}")

            europeana_key = get_secret("EUROPEANA_API_KEY")
            if europeana_key:
                try:
                    with st.spinner("Searching Europeana video records..."):
                        results.extend(
                            search_europeana_films(
                                archive_query,
                                archive_limit,
                                europeana_key,
                            )
                        )
                except Exception:
                    st.warning(
                        "Europeana search failed. Check its key in this "
                        "app's Streamlit Secrets."
                    )

            st.session_state["archive_finder_results"] = results
            st.session_state["archive_finder_last_query"] = archive_query

    results = st.session_state.get("archive_finder_results", [])

    if results:
        st.subheader(f"Direct catalogue results: {len(results)}")

        for item in results:
            st.markdown(
                f"**{item.get('title', 'Untitled record')}** — "
                f"{item.get('source', 'Archive')} "
                f"({item.get('date') or 'date not listed'})"
            )

            if item.get("record_url"):
                st.markdown(f"[Open catalogue record]({item['record_url']})")

            if item.get("digital_url"):
                st.markdown(
                    f"[Open listed digital item]({item['digital_url']})"
                )

            if item.get("creator"):
                st.caption(f"Creator: {item['creator']}")

            if item.get("description"):
                st.write(item["description"])

            if item.get("access_note"):
                st.caption(item["access_note"])

            st.divider()
    elif st.session_state.get("archive_finder_last_query"):
        st.info(
            "No matching direct catalogue records were returned. This does "
            "not prove the film is absent from archives."
        )

    query = st.session_state.get(
        "archive_finder_last_query",
        archive_query if "archive_query" in locals() else "",
    )

    if query:
        encoded = quote(query.strip(), safe="")

        st.subheader("Official film archive catalogues")
        st.caption(
            "These links open official archive sites or targeted searches. "
            "The app does not automatically search every archive."
        )

        archive_links = [
            (
                "NFDC–National Film Archive of India",
                "India",
                "https://nfai.nfdcindia.com/",
                f"https://www.google.com/search?q={quote('site:nfai.nfdcindia.com ' + query, safe='')}",
                "Official site; not directly searched by this app.",
            ),
            (
                "Library of Congress Film and Video",
                "United States",
                "https://www.loc.gov/film-and-videos/",
                f"https://www.loc.gov/search/?q={encoded}+film+video",
                "The app also searches the Library of Congress API.",
            ),
            (
                "BFI National Archive",
                "United Kingdom",
                "https://www.bfi.org.uk/bfi-national-archive",
                f"https://www.google.com/search?q={quote('site:bfi.org.uk ' + query + ' film archive', safe='')}",
                "Official site; catalogue search is not integrated here.",
            ),
            (
                "National Film and Sound Archive of Australia",
                "Australia",
                "https://www.nfsa.gov.au/collection",
                f"https://www.google.com/search?q={quote('site:nfsa.gov.au ' + query, safe='')}",
                "Official collection site; viewing access varies.",
            ),
            (
                "Institut national de l'audiovisuel (INA)",
                "France",
                "https://www.ina.fr/",
                f"https://www.google.com/search?q={quote('site:ina.fr ' + query, safe='')}",
                "Official audiovisual archive; access varies by item.",
            ),
            (
                "EYE Filmmuseum",
                "Netherlands",
                "https://www.eyefilm.nl/en/collection",
                f"https://www.google.com/search?q={quote('site:eyefilm.nl ' + query, safe='')}",
                "Official collection site; not directly searched here.",
            ),
            (
                "FIAF archive directory",
                "International",
                "https://www.fiafnet.org/",
                "https://www.fiafnet.org/pages/Resources/Catalogues.html",
                "Directory of film archives; not a global streaming service.",
            ),
            (
                "US National Archives Catalog",
                "United States",
                "https://catalog.archives.gov/",
                f"https://catalog.archives.gov/search?query={encoded}",
                "Some materials require a request or onsite access.",
            ),
        ]

        st.dataframe(
            [
                {
                    "Archive": name,
                    "Country": country,
                    "Official site": site,
                    "Search/catalogue link": search_link,
                    "Notes": note,
                }
                for name, country, site, search_link, note in archive_links
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "Official site": st.column_config.LinkColumn("Official site"),
                "Search/catalogue link": st.column_config.LinkColumn(
                    "Search/catalogue link"
                ),
            },
        )

        st.caption(
            "A catalogue record does not guarantee that a film is digitized, "
            "playable online, or free to access. Contact the archive for "
            "viewing and rights information."
        )


# ---------------------------------------------------------------------
# Main user interface
# ---------------------------------------------------------------------

st.title("🎬 Movie Research")
st.write(
    "Research documentary and general films, view available film details "
    "and posters, check reported viewing options, and locate archive records."
)

st.info(
    "No single service covers every film worldwide. TMDb supplies much of "
    "the film metadata and provider information. Missing values are shown "
    "as not reported rather than guessed."
)

film_tab, archive_tab = st.tabs(
    ["Film Search", "Film Archive Finder"]
)

with film_tab:
    mode = st.radio(
        "Search type",
        ["Documentary Films", "General Films"],
        horizontal=True,
    )

    languages = get_tmdb_languages(TMDB_API_KEY)
    language_choices = ["Any language"] + sorted(
        languages.values(),
        key=str.lower,
    )

    with st.form("film_search_form"):
        query = st.text_input(
            "Film title, person, event, topic, or idea",
            placeholder="For example: films about the Bengal famine",
        )

        selected_language = st.selectbox(
            "Language (optional)",
            language_choices,
        )

        country_name = st.selectbox(
            "Country for viewing availability",
            list(COUNTRIES.keys()),
            index=list(COUNTRIES.keys()).index("India"),
        )

        submitted = st.form_submit_button(
            "Search films",
            type="primary",
        )

    if submitted:
        if not query.strip():
            st.error("Enter a film title, person, event, topic, or idea.")
        else:
            try:
                with st.spinner("Searching TMDb..."):
                    raw_results = search_tmdb_movies(query)

                language_code = None
                if selected_language != "Any language":
                    language_code = next(
                        (
                            code
                            for code, name in languages.items()
                            if name == selected_language
                        ),
                        None,
                    )

                filtered_results = []

                for film in raw_results:
                    if (
                        language_code
                        and film.get("original_language") != language_code
                    ):
                        continue

                    # TMDb genre ID 99 is Documentary.
                    if mode == "Documentary Films":
                        if 99 not in film.get("genre_ids", []):
                            continue

                    filtered_results.append(film)

                st.session_state["movie_results"] = filtered_results
                st.session_state["movie_country_code"] = COUNTRIES[country_name]
                st.session_state["movie_search_mode"] = mode

                if mode == "Documentary Films" and not filtered_results:
                    st.info(
                        "No results tagged as documentaries were returned. "
                        "TMDb's genre tagging is not complete. Try broader "
                        "keywords or use General Films."
                    )

            except Exception as exc:
                st.error(f"Film search failed: {exc}")

    movie_results = st.session_state.get("movie_results", [])
    country_code = st.session_state.get(
        "movie_country_code",
        COUNTRIES["India"],
    )

    if movie_results:
        labels = []

        for film in movie_results:
            title = film.get("title") or "Untitled"
            year = (film.get("release_date") or "")[:4]
            language = film.get("original_language", "").upper()

            parts = [title]
            if year:
                parts.append(year)
            if language:
                parts.append(language)

            labels.append(" — ".join(parts))

        selected_index = st.selectbox(
            "Choose a film",
            range(len(movie_results)),
            format_func=lambda index: labels[index],
        )

        show_movie_details(
            movie_results[selected_index],
            country_code,
        )
    elif submitted and query.strip():
        st.info(
            "No matching films were returned. Try fewer words, another "
            "language, or General Films."
        )

with archive_tab:
    show_archive_finder()

st.divider()
st.caption(
    "This product uses the TMDB API but is not endorsed or certified by TMDB."
)
st.caption(
    "Streaming availability can change. Check the linked provider directly. "
    "Respect each archive's copyright and access conditions."
)
