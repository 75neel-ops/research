import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";
import { YouTubeAdapter } from "@/lib/providers/YouTubeAdapter";

const querySchema = z.object({
  q: z.string().trim().min(2).max(180),
  limit: z.coerce.number().int().min(1).max(50).default(50),
  pageToken: z.string().optional()
});

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  const parsed = querySchema.safeParse({
    q: request.nextUrl.searchParams.get("q"),
    limit: request.nextUrl.searchParams.get("limit") ?? 50,
    pageToken: request.nextUrl.searchParams.get("pageToken") ?? undefined
  });
  if (!parsed.success) {
    return NextResponse.json({ error: "Enter a search term of at least 2 characters." }, { status: 400 });
  }

  const providers = [new YouTubeAdapter()];
  const settled = await Promise.allSettled(
    providers.map(provider => provider.search({ query: parsed.data.q, limit: parsed.data.limit, pageToken: parsed.data.pageToken }))
  );

  const items = settled.flatMap(result => result.status === "fulfilled" ? result.value.items : []);
  const warnings = settled.flatMap((result, index) =>
    result.status === "rejected" ? [`${providers[index].name}: ${result.reason instanceof Error ? result.reason.message : "provider unavailable"}`] :
    result.value.warnings
  );

  const nextPageToken = settled.flatMap(result => result.status === "fulfilled" ? [result.value.nextPageToken] : []).find(Boolean);

  return NextResponse.json({ items, warnings, nextPageToken }, {
    headers: { "Cache-Control": "public, s-maxage=120, stale-while-revalidate=300" }
  });
}