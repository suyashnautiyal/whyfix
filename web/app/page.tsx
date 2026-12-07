"use client";

import { useState } from "react";
import { match, type IssueMatch } from "@/lib/api";

const MIN_CHARS = 120;

export default function Home() {
  const [resume, setResume] = useState("");
  const [matches, setMatches] = useState<IssueMatch[] | null>(null);
  const [considered, setConsidered] = useState<number>(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = resume.trim().length >= MIN_CHARS && !loading;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    setLoading(true);
    setError(null);
    setMatches(null);
    try {
      const res = await match(resume, 5);
      setMatches(res.matches);
      setConsidered(res.candidates_considered);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-10 px-6 py-16">
      <header className="flex flex-col gap-3">
        <h1 className="text-4xl font-bold tracking-tight text-slate-900 dark:text-white">whyfix</h1>
        <p className="text-lg text-slate-600 dark:text-slate-400">
          Paste your resume. Get five open-source issues you&apos;d actually want to
          fix — each with one line on why it fits you.
        </p>
      </header>

      <form onSubmit={onSubmit} className="flex flex-col gap-3">
        <textarea
          value={resume}
          onChange={(e) => setResume(e.target.value)}
          placeholder="Paste your resume here — the fuller, the better the matches."
          className="min-h-56 rounded-xl border border-slate-200 bg-slate-50 p-5 font-sans text-sm leading-relaxed text-slate-800 outline-none transition focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100 dark:border-zinc-800 dark:bg-zinc-900 dark:text-slate-200 dark:focus:border-indigo-600 dark:focus:ring-indigo-900/30"
        />
        <div className="flex items-center justify-between text-sm">
          <span className="text-slate-500">
            {resume.trim().length} chars {resume.trim().length > 0 && resume.trim().length < MIN_CHARS && `(need at least ${MIN_CHARS})`}
          </span>
          <button
            type="submit"
            disabled={!canSubmit}
            className="rounded-lg bg-indigo-600 px-6 py-2.5 font-medium text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-40 dark:bg-indigo-500 dark:hover:bg-indigo-600"
          >
            {loading ? "Matching…" : "Find issues"}
          </button>
        </div>
      </form>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm font-medium text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
          {error}
        </div>
      )}

      {matches && (
        <section className="flex flex-col gap-5">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
            {matches.length} picks · {considered} candidates reranked
          </div>
          <ul className="flex flex-col gap-4">
            {matches.map((m) => (
              <li
                key={m.url}
                className="group rounded-xl border border-slate-200 bg-white p-6 shadow-sm transition hover:shadow-md dark:border-zinc-800 dark:bg-zinc-900 dark:hover:border-zinc-700"
              >
                <div className="flex items-center justify-between gap-4 mb-2">
                  <span className="font-mono text-xs font-semibold text-slate-500">{m.repo}</span>
                  <div className="flex flex-wrap gap-1.5 overflow-hidden">
                    {m.labels.slice(0, 3).map((l) => (
                      <span
                        key={l}
                        className="rounded-full bg-indigo-50 px-2.5 py-0.5 text-xs font-medium text-indigo-700 dark:bg-indigo-950/50 dark:text-indigo-300"
                      >
                        {l}
                      </span>
                    ))}
                  </div>
                </div>
                
                <a
                  href={m.url}
                  target="_blank"
                  rel="noreferrer"
                  className="block text-lg font-semibold text-slate-900 hover:text-indigo-600 hover:underline dark:text-slate-100 dark:hover:text-indigo-400"
                >
                  {m.title}
                </a>
                
                {/* THE HERO: Why this matches */}
                <div className="mt-4 rounded-r-lg border-l-4 border-indigo-500 bg-indigo-50/50 p-4 text-sm font-medium text-slate-800 dark:border-indigo-400 dark:bg-indigo-950/20 dark:text-slate-200">
                  {m.why}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!matches && !loading && !error && (
        <p className="text-center text-sm text-slate-500 py-10">
          Nothing matched yet. Paste a resume and hit <em>Find issues</em>.
        </p>
      )}
    </main>
  );
}