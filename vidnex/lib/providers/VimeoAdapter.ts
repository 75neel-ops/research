import type { VideoProvider } from "./VideoProvider";
import type { VideoResult, VideoSearchOptions, VideoSearchResponse } from "@/types/video";
import { cacheGet, cacheSet } from "@/lib/cache/memory";

export class VimeoAdapter implements VideoProvider {
  readonly name = "vimeo";

  async search(options: VideoSearchOptions): Promise<VideoSearchResponse> {
    const token = process.env.VIMEO_ACCESS_TOKEN;
    if (!token) throw new Error("VIMEO_ACCESS_TOKEN is not configured");
    const limit = Math.min(Math.max(options.limit ?? 20, 1), 50);
    const key = `vimeo:${options.query.toLowerCase()}:${limit}`;
    const cached = cacheGet<VideoSearchResponse>(key);
    if (cached) return cached;

    const params = new URLSearchParams({ query: options.query, per_page: String(limit), sort: "relevant", fields: "uri,name,description,link,pictures,created_time,duration,user.name,embed" });
    const response = await fetch(`https://api.vimeo.com/videos?${params}`, {
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.vimeo.*+json;version=3.4" },
      next: { revalidate: 300 }
    });
    if (!response.ok) throw new Error(`Vimeo search failed (${response.status})`);
    const data = await response.json();

    const items: VideoResult[] = (data.data ?? []).map((item: any) => {
      const sourceId = String(item.uri ?? "").split("/").filter(Boolean).pop() ?? "";
      const embedAllowed = Boolean(item.embed?.html || item.embed?.buttons?.embed);
      return {
        id: `vimeo:${sourceId}`, source: "vimeo", sourceId,
        title: item.name ?? "Untitled video", description: item.description ?? "",
        creator: item.user?.name ?? "Vimeo creator",
        thumbnailUrl: item.pictures?.sizes?.slice(-1)[0]?.link ?? null,
        externalUrl: item.link ?? `https://vimeo.com/${sourceId}`,
        embedUrl: embedAllowed ? `https://player.vimeo.com/video/${sourceId}` : null,
        durationSeconds: typeof item.duration === "number" ? item.duration : null,
        publishedAt: item.created_time ?? null, tags: [], isEmbeddable: embedAllowed
      };
    }).filter((item: VideoResult) => item.sourceId);

    const result = { items, warnings: [] };
    cacheSet(key, result, 300);
    return result;
  }
}
