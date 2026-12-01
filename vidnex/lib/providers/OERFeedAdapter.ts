import Parser from "rss-parser";
import type { VideoProvider } from "./VideoProvider";
import type { VideoResult, VideoSearchOptions, VideoSearchResponse } from "@/types/video";
import { cacheGet, cacheSet } from "@/lib/cache/memory";

const parser = new Parser({ customFields: { item: ["media:content", "media:thumbnail"] } });

export class OERFeedAdapter implements VideoProvider {
  readonly name = "oer";

  async search(options: VideoSearchOptions): Promise<VideoSearchResponse> {
    const urls = (process.env.OER_FEED_URLS ?? "").split(",").map(value => value.trim()).filter(Boolean);
    if (!urls.length) throw new Error("OER_FEED_URLS is not configured");
    const key = `oer:${options.query.toLowerCase()}:${urls.join("|")}`;
    const cached = cacheGet<VideoSearchResponse>(key);
    if (cached) return cached;

    const feeds = await Promise.allSettled(urls.map(url => parser.parseURL(url)));
    const warnings: string[] = [];
    const terms = options.query.toLowerCase().split(/\s+/).filter(Boolean);
    const items: VideoResult[] = [];

    for (const feed of feeds) {
      if (feed.status === "rejected") {
        warnings.push("One educational feed could not be reached.");
        continue;
      }

      for (const item of feed.value.items ?? []) {
        const title = item.title ?? "Untitled learning resource";
        const description = item.contentSnippet ?? item.content ?? "";
        const haystack = `${title} ${description}`.toLowerCase();
        if (!terms.every(term => haystack.includes(term))) continue;

        const link = item.link ?? "";
        if (!link) continue;

        const thumb = (item as typeof item & {
          "media:thumbnail"?: { $?: { url?: string } };
        })["media:thumbnail"];
        const author = (item as typeof item & { author?: string }).author;
        const sourceId = link;

        items.push({
          id: `oer:${sourceId}`,
          source: "oer",
          sourceId,
          title,
          description: String(description).slice(0, 2500),
          creator: item.creator ?? author ?? feed.value.title ?? "Open educational resource",
          thumbnailUrl: thumb?.$?.url ?? null,
          externalUrl: link,
          embedUrl: null,
          durationSeconds: null,
          publishedAt: item.isoDate ?? item.pubDate ?? null,
          tags: [],
          isEmbeddable: false
        });
      }
    }

    const result = { items: items.slice(0, Math.min(options.limit ?? 50, 50)), warnings };
    cacheSet(key, result, 300);
    return result;
  }
}
