import { useEffect, useState } from 'react';
import { ArrowUpRight, Search, Menu, X } from 'lucide-react';
import { Ask } from './Ask';
import { Dashboard, loadError, useQuery } from './shared';
import { createRoot } from 'react-dom/client';
import { Home } from './Home';
import { Studio } from './Studio';
import { Meds } from './Medications';
import { Quality } from './Quality';
import { Guide } from './Guide';
import { PrivacyLab } from './Evidence';
import './evidence.css';
import './style.css';
import { Analysis } from './Insights';
import { Access } from './Access';
const nav = [
  'Overview',
  'Research studio',
  'Medications',
  'Data quality',
  'Privacy Lab',
  'Insights',
];
const paths = ['overview', 'studio', 'medications', 'quality', 'privacy', 'insights'];
const readRoute = () =>
  location.hash
    .slice(1)
    .split('/')
    .map((x) => {
      try {
        return decodeURIComponent(x);
      } catch {
        return '';
      }
    });
export function Logo() {
  return (
    <a className="logo" href="#overview">
      <img src="/mark.svg" alt="" />
      Second Label
    </a>
  );
}
function App({ exit }: { exit?: React.ReactNode }) {
  const [route, setRoute] = useState(readRoute);
  const asking = ['ask', 'builder'].includes(route[0]);
  const [menu, toggle] = useState(false);
  const { value: d, error } = useQuery<Dashboard>('/api/dashboard');
  const idx = Math.max(0, paths.indexOf(route[0] === 'timeline' ? 'insights' : route[0]));
  useEffect(() => {
    const go = (event: HashChangeEvent) => {
      setRoute(readRoute());
      toggle(false);
      if (![event.oldURL, event.newURL].every((url) => new URL(url).hash.startsWith('#timeline')))
        window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', go);
    return () => window.removeEventListener('hashchange', go);
  }, []);
  useEffect(() => {
    document.title =
      (route[0] === 'guide'
        ? 'Methodology'
        : asking
          ? route[0] === 'ask'
            ? 'Ask'
            : 'Advanced builder'
          : nav[idx]) + ' · Second Label';
  }, [route]);
  return (
    <>
      <header>
        <div className={'wrap bar' + (exit ? ' signed' : '')}>
          <Logo />
          <nav className={menu ? 'shown' : ''}>
            {nav.map((n, i) => (
              <a
                key={n}
                aria-current={idx === i && !asking && route[0] !== 'guide' ? 'page' : undefined}
                href={'#' + paths[i]}
                onClick={() => toggle(false)}
              >
                {n}
              </a>
            ))}
            <a className="mobile" href="#ask" onClick={() => toggle(false)}>
              Ask Second Label
            </a>
            <a className="mobile" href="#guide">
              Methodology
            </a>
          </nav>
          <a href="#ask" className="method ask-link">
            <Search />
            Ask Second Label
          </a>
          {exit}
          <button
            className="mobile"
            aria-expanded={menu}
            aria-label="Navigation"
            onClick={() => toggle(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </button>
        </div>
      </header>
      <main>
        {error ? (
          loadError()
        ) : !d ? (
          <div className="notice">Reading clinical data…</div>
        ) : asking ? (
          <Ask key={route[0]} d={d} manual={route[0] === 'builder'} />
        ) : route[0] === 'guide' ? (
          <Guide d={d} />
        ) : idx === 1 ? (
          <Studio key={route.join('/')} d={d} route={route} />
        ) : idx === 2 ? (
          <Meds d={d} route={route} />
        ) : idx === 3 ? (
          <Quality d={d} />
        ) : idx === 4 ? (
          <PrivacyLab />
        ) : idx === 5 ? (
          <Analysis d={d} route={route} />
        ) : (
          <Home d={d} />
        )}
      </main>
      <footer>
        <div className="wrap">
          <Logo />
          <span>Synthetic records · MITRE Coherent</span>
          <a href="#guide">
            Methods & privacy <ArrowUpRight />
          </a>
        </div>
      </footer>
    </>
  );
}
createRoot(document.getElementById('root')!).render(
  <Access logo={<Logo />}>{(exit) => <App exit={exit} />}</Access>,
);
