import type { VideoProvider } from "./VideoProvider";
import type { VideoResult, VideoSearchOptions, VideoSearchResponse } from "@/types/video";
import { cacheGet, cacheSet } from "@/lib/cache/memory";

/**
 * Searches Internet Archive's public metadata API. It does not download or
 * re-host media; playback is linked/embedded from archive.org itself.
 */
export class InternetArchiveAdapter implements VideoProvider {
  readonly name = "internet-archive";

  async search(options: VideoSearchOptions): Promise<VideoSearchResponse> {
    const limit = Math.min(Math.max(options.limit ?? 30, 1), 50);
    const query = options.query.trim();
    const key = `archive:${query.toLowerCase()}:${limit}`;
    const cached = cacheGet<VideoSearchResponse>(key);
    if (cached) return cached;

    const terms = query.split(/\s+/).filter(Boolean);
    // Keep query terms to simple characters so the Archive Lucene query
    // cannot be broken by punctuation or malformed regular-expression syntax.
    const textQuery = terms.map(term => {
      const safe = term.replace(/[^a-zA-Z0-9_-]/g, " ").trim();
      return safe
        ? `(${safe.split(/\s+/).map(word => `title:${word} OR description:${word}`).join(" OR ")})`
        : "";
    }).filter(Boolean).join(" AND ");

    if (!textQuery) return { items: [], warnings: [] };

    const params = new URLSearchParams({
      q: `mediatype:movies AND ${textQuery}`,
      "fl[]": "identifier,title,description,creator,date,mediatype",
      rows: String(limit),
      page: "1",
      output: "json",
      sort: "downloads desc"
    });

    const response = await fetch(`https://archive.org/advancedsearch.php?${params}`, {
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(12000),
      next: { revalidate: 300 }
    });
    if (!response.ok) throw new Error(`Internet Archive search failed (${response.status})`);
    const data = await response.json() as {
      response?: { docs?: Array<Record<string, unknown>> };
    };

    const items: VideoResult[] = (data.response?.docs ?? []).flatMap(doc => {
      const sourceId = String(doc.identifier ?? "");
      if (!sourceId) return [];
      const title = String(doc.title ?? "Untitled video");
      const creatorValue = doc.creator;
      const creator = Array.isArray(creatorValue)
        ? creatorValue.map(String).join(", ")
        : String(creatorValue ?? "Internet Archive contributor");
      const descriptionValue = doc.description;
      const description = Array.isArray(descriptionValue)
        ? descriptionValue.map(String).join(" ")
        : String(descriptionValue ?? "");

      return [{
        id: `archive:${sourceId}`,
        source: "archive",
        sourceId,
        title,
        description: description.slice(0, 2500),
        creator,
        thumbnailUrl: `https://archive.org/services/img/${encodeURIComponent(sourceId)}`,
        externalUrl: `https://archive.org/details/${encodeURIComponent(sourceId)}`,
        embedUrl: `https://archive.org/embed/${encodeURIComponent(sourceId)}`,
        durationSeconds: null,
        publishedAt: doc.date ? String(doc.date) : null,
        tags: ["Internet Archive"],
        isEmbeddable: true
      }];
    });

    const result = { items, warnings: [] };
    cacheSet(key, result, 300);
    return result;
  }
}
