import { useEffect, useState, type ReactNode } from 'react';
export type Stat = number | null;
export type Row = [string, number];
export type FileStats = {
  rows: Stat;
  accepted: Stat;
  issues: Record<string, Stat>;
  flags: Record<string, Stat>;
};
export type Dashboard = {
  records: Stat;
  shifted: boolean;
  quality: Record<string, FileStats>;
  drugs: Row[];
  diagnoses: [string, string][];
  labs: [string, string, string][];
};
export type Result = {
  status: string;
  patients?: number;
  steps?: { label: string; patients: Stat }[];
};
export type Detail = Result & {
  partners: Row[];
  split: { single: Stat; combo: Stat; both: Stat } | null;
};
export const fmt = (v?: Stat) => (v == null ? '—' : v.toLocaleString('en-US'));
export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
async function request<T>(path: string, body?: object): Promise<T> {
  const r = await fetch(
    path,
    body
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok) throw Error('Request failed');
  return r.json();
}
export function loadError() {
  return (
    <div className="notice">
      Could not reach the research engine. Check the local server and database.{' '}
      <button onClick={() => location.reload()}>Retry</button>
    </div>
  );
}
export function useQuery<T>(url: string, body?: object): { value?: T; error?: boolean } {
  const key = url + JSON.stringify(body);
  const [state, set] = useState<{ key: string; value?: T; error?: boolean }>();
  useEffect(() => {
    let active = true;
    request<T>(url, body)
      .then((value) => active && set({ key, value }))
      .catch(() => active && set({ key, error: true }));
    return () => {
      active = false;
    };
  }, [key]);
  return state?.key === key ? state : {};
}
export function Intro({
  label,
  title,
  children,
}: {
  label: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="intro">
      <div className="eyebrow">
        <i />
        {label}
      </div>
      <h1>{title}</h1>
      <p>{children}</p>
    </div>
  );
}
export function Field({ title, children }: { title: string; children: ReactNode }) {
  return (
    <label>
      {title}
      {children}
    </label>
  );
}
