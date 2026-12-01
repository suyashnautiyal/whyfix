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
        <h1 className="text-4xl font-semibold tracking-tight">whyfix</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Paste your resume. Get five open-source issues you&apos;d actually want to
          fix — each with one line on why it fits you.
        </p>
      </header>

      <form onSubmit={onSubmit} className="flex flex-col gap-3">
        <textarea
          value={resume}
          onChange={(e) => setResume(e.target.value)}
          placeholder="Paste your resume here — the fuller, the better the matches."
          className="min-h-56 rounded-xl border border-zinc-200 bg-white p-4 font-mono text-sm leading-6 outline-none transition focus:border-zinc-400 dark:border-zinc-800 dark:bg-zinc-900 dark:focus:border-zinc-600"
        />
        <div className="flex items-center justify-between text-sm">
          <span className="text-zinc-500">
            {resume.trim().length} / {MIN_CHARS} chars
          </span>
          <button
            type="submit"
            disabled={!canSubmit}
            className="rounded-lg bg-zinc-900 px-4 py-2 font-medium text-white transition disabled:cursor-not-allowed disabled:opacity-40 dark:bg-zinc-100 dark:text-zinc-900"
          >
            {loading ? "Matching…" : "Find issues"}
          </button>
        </div>
      </form>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-200">
          {error}
        </div>
      )}

      {matches && (
        <section className="flex flex-col gap-4">
          <div className="text-xs uppercase tracking-wide text-zinc-500">
            {matches.length} picks · {considered} candidates reranked
          </div>
          <ul className="flex flex-col gap-3">
            {matches.map((m) => (
              <li
                key={m.url}
                className="rounded-xl border border-zinc-200 bg-white p-4 dark:border-zinc-800 dark:bg-zinc-900"
              >
                <div className="flex items-center justify-between gap-2 text-xs text-zinc-500">
                  <span className="font-mono">{m.repo}</span>
                  <div className="flex gap-1 overflow-hidden">
                    {m.labels.slice(0, 3).map((l) => (
                      <span
                        key={l}
                        className="rounded-full bg-zinc-100 px-2 py-0.5 dark:bg-zinc-800"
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
                  className="mt-1 block text-base font-medium hover:underline"
                >
                  {m.title}
                </a>
                <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">
                  {m.why}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}

      {!matches && !loading && !error && (
        <p className="text-sm text-zinc-500">
          Nothing matched yet. Paste a resume and hit <em>Find issues</em>.
        </p>
      )}
    </main>
  );
}
