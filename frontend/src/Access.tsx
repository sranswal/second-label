import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ArrowRight, LogOut, Search, ChartNoAxesCombined, ShieldCheck, X } from 'lucide-react';
import { Hero } from './Home';
import './access.css';

type Mode = 'visitor' | 'member' | 'guest' | 'direct';
const features = [
  [
    Search,
    'Ask a question',
    'Describe a cohort in plain English, then review the filters before you run it.',
  ],
  [
    ChartNoAxesCombined,
    'Follow a treatment',
    'Compare lab readings before and after a first prescription.',
  ],
  [ShieldCheck, 'See privacy in action', 'Run live checks and see why some results are withheld.'],
] as const;

export function Access({
  logo,
  children,
}: {
  logo: ReactNode;
  children: (exit?: ReactNode) => ReactNode;
}) {
  const [mode, setMode] = useState<Mode>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const dialog = useRef<HTMLDialogElement>(null);
  const revision = useRef(0);

  useEffect(() => {
    async function check() {
      if (busy) return;
      const current = ++revision.current;
      try {
        const r = await fetch('/session', { cache: 'no-store' });
        if (!r.ok) throw Error();
        const result = await r.json();
        if (current === revision.current) setMode(result.status);
      } catch {
        if (current === revision.current) setError('Could not reach Second Label.');
      }
    }
    if (!mode) check();
    const refresh = () => {
      if (document.visibilityState === 'visible') check();
    };
    document.addEventListener('visibilitychange', refresh);
    // Recheck on return and near expiry without keeping an idle service awake.
    const timer = window.setTimeout(refresh, 7200000);
    return () => {
      document.removeEventListener('visibilitychange', refresh);
      clearTimeout(timer);
    };
  }, [mode, busy]);

  async function change(action: 'guest' | 'member' | 'end', form?: HTMLFormElement) {
    // A slower status response must never undo a newer sign-in or sign-out.
    revision.current++;
    setBusy(true);
    setError('');
    try {
      const headers = new Headers();
      if (form) {
        const fields = new FormData(form);
        headers.set(
          'Authorization',
          'Basic ' + btoa(fields.get('username') + ':' + fields.get('password')),
        );
      }
      const r = await fetch('/session/' + action, { method: 'POST', headers });
      if (!r.ok) {
        setError(
          r.status === 401
            ? 'Check your credentials and their expiry date.'
            : 'Please wait a moment and try again.',
        );
        return;
      }
      const next = (await r.json()).status;
      if (action === 'end') history.replaceState(null, '', '/');
      else if (!location.hash || location.hash === '#overview') location.hash = '#studio';
      window.scrollTo(0, 0);
      setMode(next);
    } catch {
      setError('Could not update your session. Please try again.');
    } finally {
      setBusy(false);
    }
  }

  if (!mode)
    return (
      <div className="notice">
        {error ? (
          <>
            {error} <button onClick={() => location.reload()}>Retry</button>
          </>
        ) : (
          'Opening Second Label…'
        )}
      </div>
    );
  if (mode === 'direct') return children();
  if (mode !== 'visitor')
    return (
      <>
        {error && (
          <div role="alert" className="access-error">
            {error}
          </div>
        )}
        {children(
          <button
            className="end-session"
            disabled={busy}
            onClick={() => change('end')}
            title="Sign out"
            aria-label="Sign out"
          >
            <span>{mode === 'guest' ? 'Guest' : 'Researcher'}</span>
            <LogOut />
          </button>,
        )}
      </>
    );

  const guest = (
    <button className="btn" disabled={busy} onClick={() => change('guest')}>
      Explore as guest <ArrowRight />
    </button>
  );
  const warning = error && (
    <div role="alert" className="access-error">
      {error}
    </div>
  );
  return (
    <div className="entrance">
      <header>
        <div className="wrap bar">
          {logo}
          <button
            className="secondary"
            onClick={() => {
              setError('');
              dialog.current?.showModal();
            }}
          >
            Sign in <ArrowRight />
          </button>
        </div>
      </header>
      <main>
        <Hero
          actions={
            <>
              <div className="actions">
                {guest}
                <span>No account required</span>
              </div>
              {!dialog.current?.open && warning}
            </>
          }
        />
        <section className="tour" aria-label="Inside the workspace">
          <div className="wrap">
            {features.map(([Icon, title, description]) => (
              <article key={title}>
                <Icon />
                <h3>{title}</h3>
                <p>{description}</p>
              </article>
            ))}
          </div>
        </section>
        <p className="wrap access-note">
          Synthetic records from MITRE Coherent · Group results only · Counts under 10 are hidden
        </p>
      </main>
      <dialog
        ref={dialog}
        className="access-panel"
        aria-labelledby="access-title"
        onClose={() => {
          setError('');
          dialog.current?.querySelector('form')?.reset();
        }}
      >
        <button className="dismiss" aria-label="Close" onClick={() => dialog.current?.close()}>
          <X />
        </button>
        <img src="/mark.svg" alt="" width="42" />
        <h2 id="access-title">Open your workspace</h2>
        <p>Explore all research tools with a two-hour guest session.</p>
        {guest}
        <form
          method="post"
          onSubmit={(e) => {
            e.preventDefault();
            change('member', e.currentTarget);
          }}
        >
          <strong>Researcher sign-in</strong>
          <label>
            Username
            <input
              required
              name="username"
              autoComplete="username"
              maxLength={40}
              pattern="[A-Za-z0-9_\-]+"
            />
          </label>
          <label>
            Password
            <input
              required
              name="password"
              type="password"
              autoComplete="current-password"
              maxLength={128}
            />
          </label>
          {warning}
          <button disabled={busy} className="secondary">
            Sign in <ArrowRight />
          </button>
        </form>
      </dialog>
    </div>
  );
}
