import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { YouTubeAdapter } from "@/lib/providers/YouTubeAdapter";
import { VimeoAdapter } from "@/lib/providers/VimeoAdapter";
import { OERFeedAdapter } from "@/lib/providers/OERFeedAdapter";
import { InternetArchiveAdapter } from "@/lib/providers/InternetArchiveAdapter";
import { PeerTubeAdapter } from "@/lib/providers/PeerTubeAdapter";

const querySchema = z.object({
  q: z.string().trim().min(2).max(180),
  limit: z.coerce.number().int().min(1).max(50).default(50),
  pageToken: z.string().optional(),
  source: z.enum(["all", "youtube", "other", "peertube", "archive", "vimeo", "oer"]).default("all")
});

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  const parsed = querySchema.safeParse({
    q: request.nextUrl.searchParams.get("q"),
    limit: request.nextUrl.searchParams.get("limit") ?? 50,
    pageToken: request.nextUrl.searchParams.get("pageToken") ?? undefined,
    source: request.nextUrl.searchParams.get("source") ?? "all"
  });
  if (!parsed.success) {
    return NextResponse.json({ error: "Enter a search term of at least 2 characters." }, { status: 400 });
  }

  const source = parsed.data.source;
  const youtube = new YouTubeAdapter();
  const peertube = new PeerTubeAdapter();
  const archive = new InternetArchiveAdapter();
  const vimeo = process.env.VIMEO_ACCESS_TOKEN ? new VimeoAdapter() : null;
  const oer = process.env.OER_FEED_URLS ? new OERFeedAdapter() : null;

  const providers = source === "youtube" ? [youtube]
    : source === "peertube" ? [peertube]
    : source === "archive" ? [archive]
    : source === "vimeo" ? (vimeo ? [vimeo] : [])
    : source === "oer" ? (oer ? [oer] : [])
    : source === "other" ? [peertube, archive, ...(vimeo ? [vimeo] : []), ...(oer ? [oer] : [])]
    : [youtube, peertube, archive, ...(vimeo ? [vimeo] : []), ...(oer ? [oer] : [])];

  const unavailable: Record<string, string> = {
    vimeo: "Vimeo is not enabled yet. Add VIMEO_ACCESS_TOKEN in Vercel Environment Variables.",
    oer: "Open educational feeds are not configured yet. Add OER_FEED_URLS in Vercel Environment Variables."
  };
  if (providers.length === 0 && unavailable[source]) {
    return NextResponse.json({ items: [], warnings: [unavailable[source]] });
  }

  const settled = await Promise.allSettled(
    providers.map(provider => provider.search({
      query: parsed.data.q,
      limit: parsed.data.limit,
      pageToken: provider.name === "youtube" ? parsed.data.pageToken : undefined
    }))
  );

  const items = settled.flatMap(result => result.status === "fulfilled" ? result.value.items : []);
  const warnings = settled.flatMap((result, index) =>
    result.status === "rejected"
      ? [`${providers[index].name}: ${result.reason instanceof Error ? result.reason.message : "provider unavailable"}`]
      : result.value.warnings
  );

  const nextPageToken = settled.flatMap(result =>
    result.status === "fulfilled" ? [result.value.nextPageToken] : []
  ).find(Boolean);

  return NextResponse.json({ items, warnings, nextPageToken }, {
    headers: { "Cache-Control": "public, s-maxage=120, stale-while-revalidate=300" }
  });
}
