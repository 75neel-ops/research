"use client";

import { useState } from "react";
import { Search, Play, ExternalLink, Clock3, Sparkles, GraduationCap, Code2, Film } from "lucide-react";
import type { VideoResult } from "@/types/video";

function duration(seconds: number | null) {
  if (seconds == null) return "Duration unavailable";
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = seconds % 60;
  return h ? `${h}h ${m}m` : `${m}m ${s}s`;
}

export default function Home() {
  const [query, setQuery] = useState("");
  const [sourceFilter, setSourceFilter] = useState<"all" | "youtube" | "other" | "peertube" | "archive" | "vimeo" | "oer">("all");
  const [videos, setVideos] = useState<VideoResult[]>([]);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const [nextPageToken, setNextPageToken] = useState<string | null>(null);
  const [selected, setSelected] = useState<VideoResult | null>(null);

  async function search(term = query, pageToken?: string, append = false, selectedSource = sourceFilter) {
    if (term.trim().length < 2 || loading) return;
    setLoading(true);
    setSearched(true);
    if (!append) {
      setSelected(null);
      setNextPageToken(null);
    }
    try {
      const params = new URLSearchParams({ q: term, limit: "50", source: selectedSource });
      if (pageToken) params.set("pageToken", pageToken);
      const response = await fetch(`/api/search?${params.toString()}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.error ?? "Search failed");
      setVideos(current => append ? [...current, ...(data.items ?? [])] : (data.items ?? []));
      setNextPageToken(data.nextPageToken ?? null);
      setWarnings(data.warnings ?? []);
    } catch (error) {
      if (!append) setVideos([]);
      setWarnings([error instanceof Error ? error.message : "Search service is temporarily unavailable. Please try again."]);
    } finally {
      setLoading(false);
    }
  }

  const suggestions = ["neuroscience lectures", "Python software engineering", "human behaviour research", "documentary science"];

  return (
    <main className="min-h-screen">
      <header className="mx-auto flex max-w-7xl items-center justify-between px-6 py-6">
        <a href="/" className="text-xl font-black tracking-[0.22em]">VIDNEX<span className="text-indigo-300">.</span></a>
        <span className="rounded-full border border-white/10 px-4 py-2 text-xs text-slate-400">A NilanjanC project</span>
      </header>

      <section className="mx-auto max-w-5xl px-6 pb-12 pt-16 text-center sm:pt-24">
        <div className="mb-6 inline-flex items-center gap-2 rounded-full border border-indigo-300/20 bg-indigo-300/10 px-4 py-2 text-xs font-medium text-indigo-200">
          <Sparkles size={14} /> One search. Many learning sources.
        </div>
        <h1 className="text-4xl font-black leading-tight tracking-tight sm:text-6xl">
          Discover videos.<br /><span className="text-indigo-300">Understand more.</span>
        </h1>
        <p className="mx-auto mt-5 max-w-2xl text-base leading-7 text-slate-400 sm:text-lg">
          Find academic lectures, software engineering tutorials, educational documentaries and research talks across the web.
        </p>

        <div className="mx-auto mb-5 flex max-w-2xl flex-wrap items-center justify-center gap-3" aria-label="Choose video sources">
          <span className="w-full text-center text-xs font-semibold uppercase tracking-[0.18em] text-slate-400">Choose where to search</span>
          {([{value:"all",label:"All sources"},{value:"youtube",label:"YouTube"},{value:"peertube",label:"PeerTube"},{value:"archive",label:"Internet Archive"},{value:"vimeo",label:"Vimeo"},{value:"oer",label:"Open education"},{value:"other",label:"All other platforms"}] as const).map(option => <button key={option.value} type="button" aria-pressed={sourceFilter === option.value} onClick={() => { setSourceFilter(option.value); if (query.trim().length >= 2) void search(query, undefined, false, option.value); }} className={`rounded-xl border-2 px-4 py-3 text-sm font-bold transition ${sourceFilter === option.value ? "border-indigo-300 bg-indigo-300 text-slate-950 shadow-lg shadow-indigo-950/30" : "border-slate-600 bg-slate-900 text-slate-200 hover:border-indigo-300 hover:bg-slate-800"}`}>{option.label}</button>)}
        </div>

        <form className="mx-auto mt-0 flex max-w-3xl items-center gap-2 rounded-2xl border border-white/10 bg-white/[0.06] p-2 shadow-2xl shadow-indigo-950/30" onSubmit={e => { e.preventDefault(); void search(); }}>
          <Search className="ml-3 shrink-0 text-slate-400" size={21} />
          <input value={query} onChange={e => setQuery(e.target.value)} placeholder="What do you want to learn today?" className="min-w-0 flex-1 bg-transparent px-2 py-3 text-sm outline-none placeholder:text-slate-500 sm:text-base" />
          <button disabled={loading || query.trim().length < 2} className="rounded-xl bg-indigo-300 px-5 py-3 text-sm font-bold text-slate-950 transition hover:bg-indigo-200 disabled:opacity-50">{loading ? "Searching…" : "Search"}</button>
        </form>

        <div className="mt-5 flex flex-wrap justify-center gap-2">
          {suggestions.map(item => <button key={item} onClick={() => { setQuery(item); void search(item); }} className="rounded-full border border-white/10 px-3 py-2 text-xs text-slate-400 transition hover:border-indigo-300/50 hover:text-white">{item}</button>)}
        </div>
      </section>

      <section className="mx-auto grid max-w-5xl grid-cols-1 gap-3 px-6 pb-12 sm:grid-cols-3">
        {[{icon: GraduationCap,title:"Academic learning",desc:"Lectures and explainers"},{icon:Code2,title:"Technology",desc:"Engineering and practical skills"},{icon:Film,title:"Documentaries",desc:"Ideas, science and society"}].map(item => <div key={item.title} className="flex items-center gap-4 rounded-2xl border border-white/10 bg-white/[0.03] p-5"><div className="rounded-xl bg-indigo-300/10 p-3 text-indigo-200"><item.icon size={22}/></div><div><div className="font-semibold">{item.title}</div><div className="mt-1 text-xs text-slate-500">{item.desc}</div></div></div>)}
      </section>

      {searched && <section className="mx-auto max-w-7xl px-6 pb-20">
        <div className="mb-5 flex items-end justify-between"><div><p className="text-xs uppercase tracking-[0.2em] text-indigo-300">Search results</p><h2 className="mt-2 text-2xl font-bold">{videos.length} videos found</h2></div><span className="text-xs text-slate-500">Source: {{all:"All platforms",youtube:"YouTube",other:"All other platforms",peertube:"PeerTube",archive:"Internet Archive",vimeo:"Vimeo",oer:"Open educational feeds"}[sourceFilter]}</span></div>
        {warnings.map(w => <p key={w} className="mb-3 rounded-xl border border-amber-300/20 bg-amber-300/5 p-3 text-sm text-amber-200">{w}</p>)}
        {!loading && videos.length === 0 && <div className="rounded-2xl border border-white/10 p-10 text-center text-slate-400">No results yet. Try a broader search phrase.</div>}
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {videos.map(video => <article key={video.id} className="overflow-hidden rounded-2xl border border-white/10 bg-panel">
            <button onClick={() => setSelected(video)} className="group relative block aspect-video w-full bg-slate-900 text-left">
              {video.thumbnailUrl ? <img src={video.thumbnailUrl} alt="" className="h-full w-full object-cover transition duration-300 group-hover:scale-[1.03]"/> : <div className="flex h-full items-center justify-center text-slate-600">No preview</div>}
              <span className="absolute inset-0 flex items-center justify-center bg-black/0 transition group-hover:bg-black/30"><span className="rounded-full bg-white/90 p-4 text-slate-950"><Play size={20} fill="currentColor"/></span></span>
            </button>
            <div className="p-4"><div className="mb-2 inline-flex rounded-full border border-indigo-300/20 bg-indigo-300/10 px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-indigo-200">{({youtube:"YouTube",vimeo:"Vimeo",oer:"Open education",archive:"Internet Archive",peertube:"PeerTube",watchmode:"Watchmode"} as Record<string,string>)[video.source] ?? video.source}</div><h3 className="line-clamp-2 min-h-12 font-semibold leading-6">{video.title}</h3><p className="mt-2 truncate text-sm text-slate-400">{video.creator}</p><div className="mt-4 flex items-center justify-between text-xs text-slate-500"><span className="flex items-center gap-1"><Clock3 size={13}/>{duration(video.durationSeconds)}</span><a href={video.externalUrl} target="_blank" rel="noreferrer" className="flex items-center gap-1 hover:text-indigo-200">Open source <ExternalLink size={12}/></a></div></div>
          </article>)}
        </div>
        {nextPageToken && <div className="mt-8 text-center"><button disabled={loading} onClick={() => void search(query, nextPageToken, true)} className="rounded-xl border border-indigo-300/30 px-6 py-3 text-sm font-semibold text-indigo-200 transition hover:bg-indigo-300/10 disabled:opacity-50">{loading ? "Loading…" : "Load more videos"}</button></div>}
      </section>}

      {selected && <div role="dialog" aria-modal="true" className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4" onClick={() => setSelected(null)}>
        <div className="w-full max-w-5xl overflow-hidden rounded-2xl border border-white/10 bg-slate-950" onClick={e => e.stopPropagation()}>
          <div className="flex items-center justify-between p-4"><div className="pr-4 font-semibold">{selected.title}</div><button onClick={() => setSelected(null)} className="rounded-lg px-3 py-1 text-slate-400 hover:bg-white/10">Close</button></div>
          {selected.embedUrl && selected.isEmbeddable ? <div className="aspect-video"><iframe className="h-full w-full" src={selected.embedUrl} title={selected.title} allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" allowFullScreen referrerPolicy="strict-origin-when-cross-origin"/></div> : <div className="p-10 text-center"><p className="mb-4 text-slate-300">This provider does not allow embedded playback.</p><a className="inline-flex items-center gap-2 rounded-xl bg-indigo-300 px-4 py-3 font-semibold text-slate-950" href={selected.externalUrl} target="_blank" rel="noreferrer">Watch on provider <ExternalLink size={16}/></a></div>}
        </div>
      </div>}

      <footer className="border-t border-white/10 px-6 py-8 text-center text-xs text-slate-600">VIDNEX · Discover. Understand. Explore. · Built by NilanjanC</footer>
    </main>
  );
}