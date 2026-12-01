import type { VideoResult, VideoSearchOptions, VideoSearchResponse } from "@/types/video";

export interface VideoProvider {
  readonly name: string;
  search(options: VideoSearchOptions): Promise<VideoSearchResponse>;
}

export function toEmbedUrl(video: VideoResult): string | null {
  if (!video.isEmbeddable) return null;
  if (video.source === "youtube") return `https://www.youtube-nocookie.com/embed/${encodeURIComponent(video.sourceId)}`;
  if (video.source === "vimeo") return `https://player.vimeo.com/video/${encodeURIComponent(video.sourceId)}`;
  return video.embedUrl;
}