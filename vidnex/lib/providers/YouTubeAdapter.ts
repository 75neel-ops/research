import type { VideoProvider } from "./VideoProvider";
import type { VideoResult, VideoSearchOptions, VideoSearchResponse } from "@/types/video";
import { cacheGet, cacheSet } from "@/lib/cache/memory";

const API = "https://www.googleapis.com/youtube/v3";

function durationToSeconds(value?: string): number | null {
  if (!value) return null;
  const match = value.match(/PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?/);
  if (!match) return null;
  return Number(match[1] || 0) * 3600 + Number(match[2] || 0) * 60 + Number(match[3] || 0);
}

export class YouTubeAdapter implements VideoProvider {
  readonly name = "youtube";

  async search(options: VideoSearchOptions): Promise<VideoSearchResponse> {
    const apiKey = process.env.YOUTUBE_API_KEY;
    if (!apiKey) throw new Error("YOUTUBE_API_KEY is not configured");

    const query = options.query.trim();
    const limit = Math.min(Math.max(options.limit ?? 50, 1), 50);
    const cacheKey = `yt:${query.toLowerCase()}:${limit}:${options.pageToken ?? ""}`;
    const cached = cacheGet<VideoSearchResponse>(cacheKey);
    if (cached) return cached;

    const params = new URLSearchParams({
      key: apiKey,
      part: "snippet",
      type: "video",
      q: query,
      maxResults: String(limit)
    });
    if (options.pageToken) params.set("pageToken", options.pageToken);

    const searchRes = await fetch(`${API}/search?${params}`, { next: { revalidate: 300 } });
    if (!searchRes.ok) throw new Error(`YouTube search failed (${searchRes.status})`);
    const searchData = await searchRes.json();
    const ids = (searchData.items ?? []).map((item: any) => item.id?.videoId).filter(Boolean);
    if (!ids.length) return { items: [], warnings: [] };

    const detailParams = new URLSearchParams({
      key: apiKey,
      part: "contentDetails,status",
      id: ids.join(",")
    });
    const detailRes = await fetch(`${API}/videos?${detailParams}`, { next: { revalidate: 3600 } });
    if (!detailRes.ok) throw new Error(`YouTube details failed (${detailRes.status})`);
    const detailData = await detailRes.json();
    const details = new Map((detailData.items ?? []).map((item: any) => [item.id, item]));

    const items: VideoResult[] = (searchData.items ?? []).flatMap((item: any) => {
      const id = item.id?.videoId;
      if (!id) return [];
      const snippet = item.snippet ?? {};
      const detail: any = details.get(id);
      const isEmbeddable = detail?.status?.embeddable !== false;
      return [{
        id: `youtube:${id}`,
        source: "youtube" as const,
        sourceId: id,
        title: snippet.title ?? "Untitled video",
        description: snippet.description ?? "",
        creator: snippet.channelTitle ?? "Unknown creator",
        thumbnailUrl: snippet.thumbnails?.high?.url ?? snippet.thumbnails?.medium?.url ?? null,
        externalUrl: `https://www.youtube.com/watch?v=${encodeURIComponent(id)}`,
        embedUrl: isEmbeddable ? `https://www.youtube-nocookie.com/embed/${encodeURIComponent(id)}` : null,
        durationSeconds: durationToSeconds(detail?.contentDetails?.duration),
        publishedAt: snippet.publishedAt ?? null,
        tags: [],
        isEmbeddable
      }];
    });

    const result: VideoSearchResponse = {
      items,
      nextPageToken: searchData.nextPageToken,
      warnings: []
    };
    cacheSet(cacheKey, result, 300);
    return result;
  }
}