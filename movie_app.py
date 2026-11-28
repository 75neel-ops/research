import os
from urllib.parse import quote

import requests
import streamlit as st


# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

st.set_page_config(
    page_title="Movie Research",
    page_icon="🎬",
    layout="wide",
)

TMDB_BASE = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p/w500"
HEADERS = {
    "User-Agent": "MovieResearchApp/1.0 (Streamlit)"
}

# TMDb region codes used for country-specific provider searches.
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
    "China": "CN",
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
# Secrets and API helpers
# ---------------------------------------------------------------------

def get_secret(name):
    """Read a Streamlit secret or an environment variable."""
    try:
        value = st.secrets.get(name, "")
    except Exception:
        value = ""

    return value or os.getenv(name, "")


TMDB_API_KEY = get_secret("TMDB_API_KEY")

if not TMDB_API_KEY:
    st.error(
        "TMDB_API_KEY is missing. Add it in this app's "
        "Streamlit → Manage app → Settings → Secrets."
    )
    st.stop()


def tmdb_get(endpoint, params=None):
    """Call TMDb without displaying the API key in error messages."""
    request_params = dict(params or {})
    request_params["api_key"] = TMDB_API_KEY

    try:
        response = requests.get(
            f"{TMDB_BASE}/{endpoint.lstrip('/')}",
            params=request_params,
            headers=HEADERS,
            timeout=30,
        )
    except requests.RequestException as exc:
        raise RuntimeError("Could not connect to TMDb.") from exc

    if not response.ok:
        # Do not show response.url; it contains the API key.
        raise RuntimeError(
            f"TMDb returned HTTP {response.status_code}. "
            "Check that your API key is valid and try again later."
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
        # Common language fallback if the language endpoint is unavailable.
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
def search_tmdb_movies(query, api_key):
    return tmdb_get(
        "search/movie",
        {
            "query": query,
            "include_adult": "false",
            "page": 1,
        },
    ).get("results", [])


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_details(movie_id, api_key):
    return tmdb_get(f"movie/{movie_id}")


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_credits(movie_id, api_key):
    return tmdb_get(f"movie/{movie_id}/credits")


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_watch_providers(movie_id, api_key):
    return tmdb_get(f"movie/{movie_id}/watch/providers")


@st.cache_data(ttl=3600, show_spinner=False)
def get_movie_videos(movie_id, api_key):
    @st.cache_data(ttl=3600, show_spinner=False)
def get_movie_images(movie_id, api_key):
    # Ask TMDb for posters in the languages it lists, plus language-neutral posters.
    languages = get_tmdb_languages(api_key)
    language_codes = sorted(languages.keys())
    language_codes.append("null")

    return tmdb_get(
        f"movie/{movie_id}/images",
        {
            "include_image_language": ",".join(language_codes),
        },
    )
    return tmdb_get(f"movie/{movie_id}/videos")


@st.cache_data(ttl=86400, show_spinner=False)
def search_wikidata_awards(tmdb_id):
    """
    Look for award items associated with this TMDb movie ID in Wikidata.
    This is supplementary and incomplete, not an authoritative awards record.
    """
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
                "User-Agent": "MovieResearchApp/1.0 (research tool)",
                "Accept": "application/sparql-results+json",
            },
            timeout=25,
        )

        if not response.ok:
            return []

        data = response.json()
        bindings = (
            data.get("results", {})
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
# Archive search helpers
# ---------------------------------------------------------------------

@st.cache_data(ttl=1800, show_spinner=False)
def search_internet_archive_films(query, limit):
    params = [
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
    ]

    try:
        response = requests.get(
            "https://archive.org/advancedsearch.php",
            params=params,
            headers=HEADERS,
            timeout=35,
        )
        response.raise_for_status()
        documents = response.json().get("response", {}).get("docs", [])
    except Exception:
        return []

    results = []

    for item in documents:
        identifier = item.get("identifier", "")
        if not identifier:
            continue

        title = item.get("title", "")
        creator = item.get("creator", "")
        description = item.get("description", "")

        if isinstance(title, list):
            title = "; ".join(str(x) for x in title)
        if isinstance(creator, list):
            creator = ", ".join(str(x) for x in creator)
        if isinstance(description, list):
            description = " ".join(str(x) for x in description)

        results.append({
            "title": title or "Untitled archive record",
            "date": item.get("date", ""),
            "creator": creator or "",
            "description": description or "",
            "record_url": f"https://archive.org/details/{identifier}",
            "source": "Internet Archive",
            "access_note": (
                "Archive item page found. Check its rights statement and "
                "available playback options."
            ),
        })

    return results


@st.cache_data(ttl=1800, show_spinner=False)
def search_europeana_films(query, limit, api_key):
    if not api_key:
        return []

    try:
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
            timeout=35,
        )
        response.raise_for_status()
        items = response.json().get("items", [])
    except Exception:
        return []

    def value_as_text(value):
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            return "; ".join(value_as_text(x) for x in value if x)
        if isinstance(value, dict):
            parts = []
            for item in value.values():
                if isinstance(item, list):
                    parts.extend(str(x) for x in item if x)
                elif item:
                    parts.append(str(item))
            return "; ".join(parts)
        return ""

    results = []

    for item in items:
        # Keep video records only when the API supplies a media type.
        media_type = str(item.get("type", "")).strip().upper()
        if media_type and media_type != "VIDEO":
            continue

        record_url = (
            value_as_text(item.get("edmIsShownAt"))
            or item.get("guid", "")
        )
        digital_url = value_as_text(item.get("edmIsShownBy"))
        provider = value_as_text(item.get("dataProvider"))

        results.append({
            "title": value_as_text(item.get("title")) or "Untitled video record",
            "date": value_as_text(item.get("year")),
            "creator": value_as_text(item.get("dcCreator")),
            "description": value_as_text(item.get("dcDescription")),
            "record_url": record_url,
            "digital_url": digital_url,
            "source": f"Europeana — {provider}" if provider else "Europeana",
            "access_note": (
                "Europeana video record. The listed media link, if any, "
                "has not been verified and may have access restrictions."
            ),
        })

    return results


# ---------------------------------------------------------------------
# Film presentation helpers
# ---------------------------------------------------------------------

def format_money(amount):
    try:
        amount = int(amount)
    except (TypeError, ValueError):
        return "Not reported by TMDb"

    if amount <= 0:
        return "Not reported by TMDb"

    return f"${amount:,.0f} USD (TMDb figure)"


def names_from_credit(credits, jobs):
    names = []

    for person in credits.get("crew", []):
        if person.get("job") in jobs and person.get("name"):
            if person["name"] not in names:
                names.append(person["name"])

    return names


def display_watch_providers(provider_data, region_code, country_name):
    region = (
        provider_data.get("results", {})
        .get(region_code)
    )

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

    found = False

    for api_name, label in categories:
        providers = region.get(api_name, [])
        if not providers:
            continue

        found = True
        names = []

        for provider in providers:
            name = provider.get("provider_name")
            if name:
                names.append(name)

        if names:
            st.write(f"**{label}:** {', '.join(names)}")

    if not found:
        st.info(
            "A regional provider record exists, but TMDb did not return "
            "specific viewing categories."
        )

    st.caption(
        "Provider information is supplied by TMDb and may change. Check the "
        "provider directly; availability can depend on your location and account."
    )


def show_movie_details(movie, selected_country):
    movie_id = movie.get("id")
    if not movie_id:
        st.error("This search result does not have a TMDb movie ID.")
        return

    try:
        details = get_movie_details(movie_id, TMDB_API_KEY)
        credits = get_movie_credits(movie_id, TMDB_API_KEY)
        providers = get_movie_watch_providers(movie_id, TMDB_API_KEY)
        videos = get_movie_videos(movie_id, TMDB_API_KEY)
        images = get_movie_images(movie_id, TMDB_API_KEY)
    except Exception as exc:
        st.error(f"Could not load TMDb details: {exc}")
        return

    title = details.get("title") or movie.get("title") or "Untitled"
    original_title = details.get("original_title", "")
    overview = details.get("overview") or "No synopsis supplied by TMDb."
    release_date = details.get("release_date") or "Not reported"
    runtime = details.get("runtime")
    runtime_text = f"{runtime} minutes" if runtime else "Not reported"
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

    genres = ", ".join(
        item.get("name", "")
        for item in details.get("genres", [])
        if item.get("name")
    ) or "Not reported"

    production_companies = ", ".join(
        company.get("name", "")
        for company in details.get("production_companies", [])
        if company.get("name")
    ) or "Not reported by TMDb"

    directors = names_from_credit(credits, {"Director"})
    producers = names_from_credit(
        credits,
        {"Producer", "Executive Producer", "Co-Producer"},
    )
    writers = names_from_credit(
        credits,
        {"Writer", "Screenplay", "Story"},
    )

    cast = [
        person.get("name")
        for person in credits.get("cast", [])[:15]
        if person.get("name")
    ]

   posters = images.get("posters", [])

with st.expander(f"View all posters listed by TMDb ({len(posters)})"):
    if posters:
        columns = st.columns(4)

        for index, poster in enumerate(posters):
            poster_path = poster.get("file_path")
            if not poster_path:
                continue

            language_code = poster.get("iso_639_1") or "Language not listed"
            poster_url = f"{TMDB_IMAGE_BASE}{poster_path}"

            with columns[index % 4]:
                st.image(
                    poster_url,
                    caption=f"Poster language: {language_code}",
                    use_container_width=True,
                )
    else:
        st.info("TMDb does not list posters for this film.")

    st.markdown(f"## {title}")

    if original_title and original_title != title:
        st.caption(f"Original title: {original_title}")

    if details.get("homepage"):
        st.markdown(f"[Official film website]({details['homepage']})")

    tmdb_url = f"https://www.themoviedb.org/movie/{movie_id}"
    st.markdown(f"[Open TMDb film page]({tmdb_url})")

    st.write(overview)

    left, right = st.columns(2)

    with left:
        st.write(f"**Release date:** {release_date}")
        st.write(f"**Runtime:** {runtime_text}")
        st.write(f"**Genres:** {genres}")
        st.write(f"**Production countries:** {countries}")
        st.write(f"**Spoken languages:** {languages}")

    with right:
        st.write(f"**Budget:** {format_money(details.get('budget'))}")
        st.write(f"**Worldwide box office:** {format_money(details.get('revenue'))}")
        st.write(f"**Production companies/banner:** {production_companies}")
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

    st.write(
        f"**Cast:** {', '.join(cast) if cast else 'Not reported by TMDb'}"
    )

    # Awards are supplementary and not complete.
    with st.expander("Awards and recognition"):
        awards = search_wikidata_awards(movie_id)
        if awards:
            st.write("Wikidata lists these award/recognition items:")
            for award in awards:
                st.write(f"- {award}")
            st.markdown("[Check Wikidata](https://www.wikidata.org/)")
        else:
            st.write(
                "No awards were found in the supplementary Wikidata lookup. "
                "This does not mean the film received no awards."
            )
            st.caption(
                "TMDb does not provide complete awards data. Verify awards "
                "with official festival, academy, or award-organization sources."
            )

    video_results = videos.get("results", [])
    trailer = next(
        (
            item
            for item in video_results
            if item.get("site") == "YouTube"
            and item.get("type") in {"Trailer", "Teaser"}
        ),
        None,
    )

    if trailer and trailer.get("key"):
        st.markdown(
            f"[Watch a listed trailer on YouTube]"
            f"(https://www.youtube.com/watch?v={trailer['key']})"
        )

    display_watch_providers(
        providers,
        selected_country,
        next(
            (
                name
                for name, code in COUNTRIES.items()
                if code == selected_country
            ),
            selected_country,
        ),
    )

    # Film archive discovery: catalogue records, not guaranteed streaming.
    st.markdown("#### Archive and library records")
    st.caption(
        "These are supplementary catalogue searches. A record does not "
        "guarantee that the film is digitized or playable."
    )

    archive_results = search_internet_archive_films(title, 8)

    if archive_results:
        for item in archive_results:
            st.markdown(
                f"- [{item['title']}]({item['record_url']}) "
                f"({item.get('date') or 'date not listed'}) — "
                f"{item.get('source')}"
            )
    else:
        st.write("No matching Internet Archive film records were returned.")

    europeana_key = get_secret("EUROPEANA_API_KEY")
    if europeana_key:
        europeana_items = search_europeana_films(
            title,
            8,
            europeana_key,
        )

        if europeana_items:
            for item in europeana_items:
                if item.get("record_url"):
                    st.markdown(
                        f"- [{item['title']}]({item['record_url']}) — "
                        f"{item['source']}"
                    )
        else:
            st.write("No matching Europeana film records were returned.")
    else:
        st.caption(
            "To search Europeana, add EUROPEANA_API_KEY to this app's "
            "Streamlit Secrets."
        )


# ---------------------------------------------------------------------
# User interface
# ---------------------------------------------------------------------

st.title("🎬 Movie Research")
st.write(
    "Search documentary and general films, review available metadata, "
    "and check reported viewing options by country."
)

st.info(
    "No service contains every film worldwide. TMDb provides much of the "
    "film metadata and regional provider data. Missing figures are shown "
    "as not reported rather than guessed."
)

mode = st.radio(
    "Choose a search section",
    ["Documentary Films", "General Films"],
    horizontal=True,
)

with st.form("movie_search_form"):
    query = st.text_input(
        "Film title, person, event, topic, or idea",
        placeholder=(
            "For example: films about the Bengal famine, or a film title"
        ),
    )

    available_languages = get_tmdb_languages(TMDB_API_KEY)
    language_options = ["Any language"] + sorted(
        available_languages.values(),
        key=str.lower,
    )
    language_name = st.selectbox(
        "Language (optional)",
        language_options,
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
                raw_results = search_tmdb_movies(query, TMDB_API_KEY)

            language_code = None
            if language_name != "Any language":
                language_code = next(
                    (
                        code
                        for code, name in available_languages.items()
                        if name == language_name
                    ),
                    None,
                )

            filtered = []

            for film in raw_results:
                if language_code and film.get("original_language") != language_code:
                    continue

                genre_ids = film.get("genre_ids", [])

                if mode == "Documentary Films" and 99 not in genre_ids:
                    continue

                filtered.append(film)

            st.session_state["movie_results"] = filtered
            st.session_state["movie_query"] = query
            st.session_state["movie_mode"] = mode
            st.session_state["movie_country"] = COUNTRIES[country_name]

            if mode == "Documentary Films" and not filtered:
                st.info(
                    "TMDb did not return results tagged as documentaries "
                    "for this search. Try broader wording or search under "
                    "General Films; topic-based tagging is not complete."
                )

        except Exception as exc:
            st.error(f"Film search failed: {exc}")


results = st.session_state.get("movie_results", [])
selected_country_code = st.session_state.get(
    "movie_country",
    COUNTRIES["India"],
)

if results:
    labels = []

    for film in results:
        title = film.get("title") or "Untitled"
        year = (film.get("release_date") or "")[:4]
        original_language = film.get("original_language") or ""
        label_parts = [title]

        if year:
            label_parts.append(year)
        if original_language:
            label_parts.append(original_language.upper())

        labels.append(" — ".join(label_parts))

    selected_index = st.selectbox(
        "Choose a film to view its details",
        range(len(results)),
        format_func=lambda index: labels[index],
    )

    selected_film = results[selected_index]
    show_movie_details(selected_film, selected_country_code)

elif submitted and query.strip():
    st.info(
        "No matching films were returned. Try fewer words, a different title, "
        "or another language."
    )


# ---------------------------------------------------------------------
# TMDb attribution
# ---------------------------------------------------------------------

st.divider()
st.caption(
    "This product uses the TMDB API but is not endorsed or certified by TMDB."
)
st.caption(
    "Viewing-provider availability is supplied by TMDb, may change, and "
    "should be verified on the provider's own website."
)


# ---------------------------------------------------------------------
# Film Archive Finder
# Paste this block at the end of movie_app.py
# ---------------------------------------------------------------------

from urllib.parse import quote as url_quote


@st.cache_data(ttl=1800, show_spinner=False)
def film_archive_search_internet_archive(query, limit=10):
    """Search Internet Archive's public metadata API for film items."""
    response = requests.get(
        "https://archive.org/advancedsearch.php",
        params=[
            ("q", f"({query}) AND mediatype:movies"),
            ("fl[]", "identifier"),
            ("fl[]", "title"),
            ("fl[]", "date"),
            ("fl[]", "creator"),
            ("rows", str(limit)),
            ("page", "1"),
            ("output", "json"),
            ("sort[]", "score desc"),
        ],
        headers={"User-Agent": "MovieResearchApp/1.0"},
        timeout=40,
    )
    response.raise_for_status()

    documents = response.json().get("response", {}).get("docs", [])
    results = []

    for item in documents:
        identifier = item.get("identifier", "")
        if not identifier:
            continue

        title = item.get("title", "Untitled film record")
        creator = item.get("creator", "")

        if isinstance(title, list):
            title = "; ".join(str(value) for value in title)
        if isinstance(creator, list):
            creator = ", ".join(str(value) for value in creator)

        results.append({
            "Film / record title": title,
            "Date": item.get("date", ""),
            "Creator": creator,
            "Archive": "Internet Archive",
            "Record link": f"https://archive.org/details/{identifier}",
            "Result type": "API catalogue result; playback not verified",
        })

    return results


@st.cache_data(ttl=1800, show_spinner=False)
def film_archive_search_loc(query, limit=10):
    """Search the Library of Congress public catalogue API."""
    response = requests.get(
        "https://www.loc.gov/search/",
        params={
            "fo": "json",
            "q": f"{query} film video",
            "c": limit,
        },
        headers={"User-Agent": "MovieResearchApp/1.0"},
        timeout=40,
    )
    response.raise_for_status()

    results = []

    for item in response.json().get("results", []):
        title = item.get("title", "")
        record_url = item.get("url", "")

        if not title or not record_url:
            continue

        results.append({
            "Film / record title": title,
            "Date": item.get("date", ""),
            "Creator": "",
            "Archive": "Library of Congress",
            "Record link": record_url,
            "Result type": "API catalogue result; playback not verified",
        })

    return results


def film_archive_official_links(query):
    """Provide official archive/catalogue links; these are not API results."""
    encoded = url_quote(query.strip(), safe="")
    google_query = lambda domain: (
        "https://www.google.com/search?q="
        + url_quote(f'site:{domain} "{query}" film', safe="")
    )

    return [
        {
            "Archive": "National Film Archive of India (NFDC-NFAI)",
            "Country": "India",
            "Official site": "https://nfai.nfdcindia.com/",
            "Search link": google_query("nfai.nfdcindia.com"),
            "Access note": (
                "Official archive site. The app does not search its catalogue directly."
            ),
        },
        {
            "Archive": "Library of Congress — Film and Video",
            "Country": "United States",
            "Official site": "https://www.loc.gov/film-and-videos/",
            "Search link": google_query("loc.gov"),
            "Access note": (
                "The app also searches the Library of Congress public API above."
            ),
        },
        {
            "Archive": "BFI National Archive",
            "Country": "United Kingdom",
            "Official site": "https://www.bfi.org.uk/bfi-national-archive",
            "Search link": google_query("bfi.org.uk"),
            "Access note": (
                "Official archive information. The app does not search BFI records directly."
            ),
        },
        {
            "Archive": "National Film and Sound Archive of Australia",
            "Country": "Australia",
            "Official site": "https://www.nfsa.gov.au/collection",
            "Search link": google_query("nfsa.gov.au"),
            "Access note": (
                "Official collection site. Search and viewing access vary by item."
            ),
        },
        {
            "Archive": "Institut national de l'audiovisuel (INA)",
            "Country": "France",
            "Official site": "https://www.ina.fr/",
            "Search link": google_query("ina.fr"),
            "Access note": (
                "Official audiovisual archive site; some viewing may be restricted."
            ),
        },
        {
            "Archive": "EYE Filmmuseum",
            "Country": "Netherlands",
            "Official site": "https://www.eyefilm.nl/en/collection",
            "Search link": google_query("eyefilm.nl"),
            "Access note": (
                "Official collection site. A catalogue record may not mean online playback."
            ),
        },
        {
            "Archive": "FIAF — International Federation of Film Archives",
            "Country": "International directory",
            "Official site": "https://www.fiafnet.org/",
            "Search link": "https://www.fiafnet.org/pages/Resources/Catalogues.html",
            "Access note": (
                "Use FIAF's resources to identify member archives; it is not a global streaming service."
            ),
        },
        {
            "Archive": "National Archives Catalog (NARA)",
            "Country": "United States",
            "Official site": "https://catalog.archives.gov/",
            "Search link": (
                "https://catalog.archives.gov/search?"
                f"query={encoded}"
            ),
            "Access note": (
                "Archive catalogue; some material requires a request or onsite access."
            ),
        },
    ]


st.divider()
st.header("🗄️ Film Archive Finder")
st.write(
    "Look for archive catalogue records by film title, filmmaker, person, "
    "event, place, or topic."
)

st.caption(
    "Direct API searches currently cover Internet Archive and the Library "
    "of Congress. Other links open official archive sites or targeted web "
    "searches; they are not results from those archives' databases."
)

with st.form("film_archive_finder_form"):
    archive_query = st.text_input(
        "Film title, person, event, place, or topic",
        key="film_archive_finder_query",
        placeholder="For example: Satyajit Ray, Partition of India, or 1940s newsreels",
    )

    archive_limit = st.slider(
        "Maximum results from each searchable catalogue",
        min_value=5,
        max_value=25,
        value=10,
        key="film_archive_finder_limit",
    )

    archive_submitted = st.form_submit_button(
        "Search film archives",
        type="primary",
    )

if archive_submitted:
    if not archive_query.strip():
        st.error("Enter a film title, person, event, place, or topic.")
    else:
        archive_results = []

        try:
            with st.spinner("Searching Internet Archive..."):
                archive_results.extend(
                    film_archive_search_internet_archive(
                        archive_query,
                        int(archive_limit),
                    )
                )
        except Exception as exc:
            st.warning(f"Internet Archive search failed: {exc}")

        try:
            with st.spinner("Searching Library of Congress..."):
                archive_results.extend(
                    film_archive_search_loc(
                        archive_query,
                        int(archive_limit),
                    )
                )
        except Exception as exc:
            st.warning(f"Library of Congress search failed: {exc}")

        st.session_state["film_archive_finder_results"] = archive_results
        st.session_state["film_archive_finder_query_saved"] = archive_query

finder_results = st.session_state.get(
    "film_archive_finder_results",
    [],
)
finder_query = st.session_state.get(
    "film_archive_finder_query_saved",
    "",
)

if finder_results:
    st.subheader(f"Direct catalogue results: {len(finder_results)}")

    st.dataframe(
        finder_results,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Record link": st.column_config.LinkColumn("Record link"),
        },
    )
else:
    st.info(
        "No direct archive results are currently loaded. Search above; "
        "the official archive links below are still available."
    )

if finder_query.strip():
    st.subheader("Official archive and catalogue links")
    link_rows = film_archive_official_links(finder_query)

    st.dataframe(
        link_rows,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Official site": st.column_config.LinkColumn("Official site"),
            "Search link": st.column_config.LinkColumn("Search link"),
        },
    )

st.caption(
    "A catalogue result identifies a record or holding; it does not confirm "
    "that the film is digitized, playable online, or free to access. Contact "
    "the archive for rights, viewing, and reproduction information."
)
