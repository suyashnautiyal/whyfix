const BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type IssueMatch = {
  repo: string;
  title: string;
  url: string;
  labels: string[];
  why: string;
};

export type MatchResponse = {
  matches: IssueMatch[];
  candidates_considered: number;
};

export async function match(resume: string, k = 5): Promise<MatchResponse> {
  const res = await fetch(`${BASE}/match`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume, k }),
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`match failed (${res.status}): ${text}`);
  }
  return res.json();
}
