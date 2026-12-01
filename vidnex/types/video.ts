export type VideoSource = "youtube" | "vimeo" | "oer" | "watchmode" | "archive" | "peertube";

export interface VideoResult {
  id: string;
  source: VideoSource;
  sourceId: string;
  title: string;
  description: string;
  creator: string;
  thumbnailUrl: string | null;
  externalUrl: string;
  embedUrl: string | null;
  durationSeconds: number | null;
  publishedAt: string | null;
  language?: string | null;
  tags: string[];
  isEmbeddable: boolean;
}

export interface VideoSearchOptions {
  query: string;
  limit?: number;
  pageToken?: string;
}

export interface VideoSearchResponse {
  items: VideoResult[];
  nextPageToken?: string;
  warnings: string[];
}
