# VIDNEX

**Discover. Understand. Explore.**  
A multi-platform video discovery engine by **NilanjanC**.

VIDNEX searches video metadata across independent providers. It does not download, copy, or re-host videos.

## Video sources

| Provider | Search | Credentials | Playback |
| --- | --- | --- | --- |
| YouTube | YouTube Data API v3 | `YOUTUBE_API_KEY` | YouTube privacy-enhanced embed where permitted |
| PeerTube | Public PeerTube REST API across configured instances | None | PeerTube embed or source page |
| Internet Archive | Public Advanced Search API | None | Internet Archive embed |
| Vimeo | Vimeo API | `VIMEO_ACCESS_TOKEN` | Vimeo player when embedding is allowed |
| Open educational feeds | RSS feeds supplied by the owner | Feed URLs | Opens the publisher's page |

**Coverage note:** PeerTube is federated, not one central catalogue. VIDNEX queries the configured instances; results depend on their indexing and federation settings. The default instance is a public test instance. Add several reliable instance origins in `PEERTUBE_INSTANCES` to broaden coverage. RSS feeds are only as broad and current as the feeds configured by the owner.

## Configure on Vercel

In the VIDNEX Vercel project, open **Settings → Environment Variables** and add:

- `YOUTUBE_API_KEY` — required for YouTube.
- `PEERTUBE_INSTANCES` — optional comma-separated HTTPS origins, e.g. `https://peertube.cpy.re,https://peertube2.cpy.re`.
- `VIMEO_ACCESS_TOKEN` — optional; enables Vimeo search.
- `OER_FEED_URLS` — optional comma-separated RSS feed URLs.

Redeploy after changing environment variables. Never put private API tokens in client-side code or commit real secrets to GitHub.

## Local development

1. Install Node.js 20 or later.
2. Copy `.env.example` to `.env.local` and add the keys you have.
3. Run `npm install`.
4. Run `npm run dev` and open `http://localhost:3000`.
5. Run `npm run build` before deployment.

## Provider behaviour

- A provider failure does not stop other providers from returning results.
- Search results contain metadata and source URLs only.
- Playback uses provider-hosted embeds only where supported; otherwise VIDNEX opens the original provider page.
- Search responses are cached for a short period to reduce repeated upstream requests.
- YouTube pagination is provider-specific; the other providers currently return the first result page.

## Roadmap

- Add provider-specific pagination and richer source filters.
- Add verified curated OER feed presets.
- Add transcript ingestion only from permitted, owner-provided or provider-authorized sources.
- Add semantic transcript search after transcript indexing is implemented.
