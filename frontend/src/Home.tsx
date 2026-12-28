import {
  ArrowRight,
  ArrowUpRight,
  UsersRound,
  Pill,
  FlaskConical,
  Database,
  ShieldCheck,
} from 'lucide-react';
import { Dashboard, fmt, cap } from './shared';
import { Capsule } from './Capsule';
function Stats({ d }: { d: Dashboard }) {
  const q = d.quality;
  return (
    <div className="stats">
      <div className="wrap">
        {(
          [
            [UsersRound, 'Patients', q.patients.accepted],
            [Pill, 'Prescriptions', q.medications.accepted],
            [FlaskConical, 'Observations', q.observations.accepted],
            [Database, 'Source records', d.records],
          ] as const
        ).map(([Icon, title, n]) => (
          <div key={title}>
            <span className="symbol">
              <Icon />
            </span>
            <div>
              <strong>{fmt(n)}</strong>
              {title}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
export function Hero({ actions }: { actions?: React.ReactNode }) {
  return (
    <section className="hero">
      <div className="wrap">
        <div className="copy">
          <div className="eyebrow">
            <i /> Clinical research platform
          </div>
          <h1>
            See beyond the
            <br />
            <em>prescription.</em>
          </h1>
          <p>
            Find out how many people were prescribed a medicine, which combinations a search might
            miss, and what their lab tests showed afterward.
          </p>
          {actions ?? (
            <div className="actions">
              <a className="btn" href="#studio">
                Open research studio <ArrowRight />
              </a>
              <a className="secondary" href="#medications">
                <Pill />
                Explore medications
              </a>
            </div>
          )}
        </div>
        <Capsule />
      </div>
    </section>
  );
}
export function Home({ d }: { d: Dashboard }) {
  return (
    <>
      <Hero />
      <Stats d={d} />
      <section className="wrap section">
        <div className="heading">
          <h2>Explore the data</h2>
          <span className="muted">
            <ShieldCheck />
            Synthetic dataset · Counts under 10 hidden
          </span>
        </div>
        <a className="insight-entry" href="#insights">
          <span>Automated insights</span>Compare lab readings before and after a first prescription{' '}
          <ArrowRight />
        </a>
        <div className="columns">
          <div className="card">
            <div className="heading">
              <h3>Most prescribed ingredients</h3>
              <a href="#medications">
                View all <ArrowRight />
              </a>
            </div>
            <p>Distinct patients with at least one prescription</p>
            <div className="chart">
              {d.drugs.slice(0, 6).map(([name, n]) => (
                <a key={name} href={'#medications/' + encodeURIComponent(name)}>
                  <span>{cap(name)}</span>
                  <b>
                    <i style={{ width: (100 * n) / d.drugs[0][1] + '%' }} />
                  </b>
                  {fmt(n)}
                </a>
              ))}
            </div>
          </div>
          <div className="card study">
            <div className="eyebrow">
              <FlaskConical />
              Featured study
            </div>
            <h2>Metformin & HbA1c</h2>
            <p>How many adults with diabetes had an HbA1c above 5.7% after starting metformin?</p>
            <a className="textlink" href="#studio">
              Open study <ArrowUpRight />
            </a>
          </div>
        </div>
      </section>
    </>
  );
}
