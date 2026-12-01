import type { VideoProvider } from "./VideoProvider";
import type { VideoResult, VideoSearchOptions, VideoSearchResponse } from "@/types/video";
import { cacheGet, cacheSet } from "@/lib/cache/memory";

type PeerTubeVideo = {
  uuid?: string;
  shortUUID?: string;
  name?: string;
  description?: string;
  duration?: number;
  publishedAt?: string;
  createdAt?: string;
  url?: string;
  embedPath?: string;
  thumbnailPath?: string;
  previewPath?: string;
  channel?: { displayName?: string };
  account?: { displayName?: string };
  language?: { label?: string };
  tags?: string[];
};

type PeerTubeResponse = { data?: PeerTubeVideo[] };

/**
 * Searches public PeerTube instances through their documented REST API.
 * No account, API key, media download, or re-hosting is required.
 *
 * PEERTUBE_INSTANCES can contain comma-separated instance origins. Searching
 * several instances improves coverage; global/federated results depend on
 * each instance's own search configuration.
 */
export class PeerTubeAdapter implements VideoProvider {
  readonly name = "peertube";

  async search(options: VideoSearchOptions): Promise<VideoSearchResponse> {
    const instances = (process.env.PEERTUBE_INSTANCES || "https://peertube.cpy.re")
      .split(",")
      .map(value => value.trim().replace(/\/$/, ""))
      .filter(value => /^https:\/\/[a-z0-9.-]+(?::\d+)?$/i.test(value))
      .slice(0, 5);

    if (!instances.length) {
      return { items: [], warnings: ["PeerTube: no valid instances configured."] };
    }

    const limit = Math.min(Math.max(options.limit ?? 30, 1), 50);
    const query = options.query.trim();
    const key = `peertube:${instances.join(",")}:${query.toLowerCase()}:${limit}`;
    const cached = cacheGet<VideoSearchResponse>(key);
    if (cached) return cached;

    const responses = await Promise.allSettled(instances.map(async instance => {
      const params = new URLSearchParams({
        search: query,
        count: String(Math.min(limit, 20)),
        sort: "-publishedAt"
      });
      const response = await fetch(`${instance}/api/v1/search/videos?${params}`, {
        headers: { Accept: "application/json" },
        signal: AbortSignal.timeout(10000),
        next: { revalidate: 300 }
      });
      if (!response.ok) throw new Error(`${new URL(instance).hostname} returned HTTP ${response.status}`);
      const data = await response.json() as PeerTubeResponse;
      return { instance, data };
    }));

    const warnings: string[] = [];
    const items: VideoResult[] = [];
    const seen = new Set<string>();

    for (const result of responses) {
      if (result.status === "rejected") {
        warnings.push(`PeerTube: ${result.reason instanceof Error ? result.reason.message : "an instance is unavailable"}`);
        continue;
      }
      const { instance, data } = result.value;
      for (const video of data.data ?? []) {
        const uuid = video.uuid ?? video.shortUUID;
        if (!uuid) continue;
        const id = `peertube:${new URL(instance).hostname}:${uuid}`;
        if (seen.has(id)) continue;
        seen.add(id);

        const absolute = (path?: string) => {
          if (!path) return null;
          try { return new URL(path, instance).toString(); } catch { return null; }
        };
        const externalUrl = video.url || `${instance}/videos/watch/${encodeURIComponent(uuid)}`;
        const embedUrl = absolute(video.embedPath) || `${instance}/videos/embed/${encodeURIComponent(uuid)}`;

        items.push({
          id,
          source: "peertube",
          sourceId: uuid,
          title: video.name ?? "Untitled PeerTube video",
          description: (video.description ?? "").slice(0, 2500),
          creator: video.channel?.displayName ?? video.account?.displayName ?? "PeerTube creator",
          thumbnailUrl: absolute(video.thumbnailPath) ?? absolute(video.previewPath),
          externalUrl,
          embedUrl,
          durationSeconds: typeof video.duration === "number" ? video.duration : null,
          publishedAt: video.publishedAt ?? video.createdAt ?? null,
          language: video.language?.label ?? null,
          tags: Array.isArray(video.tags) ? video.tags : [],
          isEmbeddable: true
        });
      }
    }

    const result: VideoSearchResponse = {
      items: items.slice(0, limit),
      warnings
    };
    cacheSet(key, result, 300);
    return result;
  }
}
