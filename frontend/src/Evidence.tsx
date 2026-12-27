import { useState } from 'react';
import {
  ArrowRight,
  Check,
  ChevronDown,
  CircleAlert,
  FlaskConical,
  LockKeyhole,
  RotateCcw,
  ShieldCheck,
  LoaderCircle,
} from 'lucide-react';

type CheckResult = {
  title: string;
  change: string;
  expected: string;
  observed: string;
  passed: boolean;
};
type Suite = { checks: CheckResult[]; elapsed_ms: number };
type Step = { label: string; patients: number | null };

export function Evidence({ steps }: { steps: Step[] }) {
  const total = steps[0].patients || 1;
  return (
    <section className="card evidence">
      <h3>How the cohort narrows</h3>
      <p>Each step keeps patients who met all earlier criteria. Repeat visits count once.</p>
      <ol>
        {steps.map(({ label, patients }, i) => (
          <li key={i}>
            <div>
              <span>{label}</span>
              {patients === null ? (
                <small>
                  <LockKeyhole />
                  Withheld
                </small>
              ) : (
                <b>{patients.toLocaleString('en-US')}</b>
              )}
            </div>
            {patients !== null && (
              <div className="track">
                <i style={{ width: (100 * patients) / total + '%' }} />
              </div>
            )}
          </li>
        ))}
      </ol>
      {steps.some((s) => s.patients === null) && (
        <div className="explain">
          <LockKeyhole />
          <span>
            A step is hidden because its count or a difference from another released group could
            reveal fewer than ten people.
          </span>
        </div>
      )}
      <a href="#privacy" className="textlink">
        Test privacy safeguards <ArrowRight />
      </a>
    </section>
  );
}

export function PrivacyLab() {
  const [suite, save] = useState<Suite>();
  const [running, start] = useState(false);
  const [error, fail] = useState('');
  const [failedOnly, filter] = useState(false);
  const passed = suite?.checks.filter((c) => c.passed).length || 0;
  async function run() {
    start(true);
    fail('');
    save(undefined);
    filter(false);
    try {
      const response = await fetch('/api/privacy-lab', { method: 'POST' });
      if (!response.ok) {
        fail(
          response.status === 409
            ? 'The lab is busy or this dataset lacks the reference examples. Try again or check the import.'
            : 'The lab could not finish. Check the local service and rerun the checks.',
        );
        return;
      }
      save(await response.json());
    } catch {
      fail('The local research service is unavailable. Reconnect and try again.');
    } finally {
      start(false);
    }
  }
  return (
    <section className="wrap section lab">
      <div className="intro">
        <div className="eyebrow">
          <i />
          Validation & privacy
        </div>
        <h1>Privacy Lab</h1>
        <p>
          What happens when a lab result has the wrong unit, a drug label goes missing, or two
          counts reveal a small group?
        </p>
      </div>
      <div className="bench">
        <div className="eyebrow">
          <FlaskConical />
          Isolated test run
        </div>
        <div className="heading">
          <div aria-live="polite">
            <h2>
              {running
                ? 'Testing the pipeline…'
                : suite
                  ? passed + ' of ' + suite.checks.length + ' checks passed'
                  : 'Put the safeguards to the test'}
            </h2>
            <p>
              {suite
                ? 'Completed in ' +
                  (suite.elapsed_ms / 1000).toFixed(2) +
                  ' seconds. Expand a check to see what changed.'
                : 'Run the actual importer and disclosure rules on temporary examples derived from this dataset.'}
            </p>
          </div>
          <button className="btn" disabled={running} onClick={run}>
            {running ? <LoaderCircle className="spin" /> : suite ? <RotateCcw /> : <ShieldCheck />}
            {running ? 'Running…' : suite ? 'Run again' : 'Run all checks'}
          </button>
        </div>
        {error && <p role="alert">{error}</p>}
      </div>
      <div className="columns labcontent">
        {!suite ? (
          <div className="card labintro">
            <h3>What gets tested</h3>
            {[
              [
                '01',
                'Record integrity',
                'Duplicates, impossible dates, incorrect units, invalid numbers and broken patient links.',
              ],
              [
                '02',
                'Clinical normalization',
                'Code-based product recovery, approved descriptions and unit conversion when the source includes a compatible value.',
              ],
              [
                '03',
                'Privacy safeguards',
                'Date shifting across all four files, minimum cohort size and overlapping queries.',
              ],
            ].map(([i, t, p]) => (
              <div key={i}>
                <span>{i}</span>
                <div>
                  <b>{t}</b>
                  <p>{p}</p>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="card tests">
            <div className="heading">
              <h3>Check results</h3>
              <label className="check">
                <input
                  type="checkbox"
                  checked={failedOnly}
                  onChange={(e) => filter(e.target.checked)}
                />
                Failures only
              </label>
            </div>
            {suite.checks
              .filter((c) => !failedOnly || !c.passed)
              .map((c) => (
                <details key={c.title} open={!c.passed}>
                  <summary>
                    <span className={c.passed ? 'ok' : 'fail'}>
                      {c.passed ? <Check /> : <CircleAlert />}
                      {c.passed ? 'Pass' : 'Fail'}
                    </span>
                    {c.title}
                    <ChevronDown />
                  </summary>
                  <div>
                    <p>
                      <b>Test input</b> {c.change}
                    </p>
                    <p>
                      <b>Expected</b> {c.expected}.
                    </p>
                    <p>
                      <b>Observed</b> {c.observed}.
                    </p>
                  </div>
                </details>
              ))}
            {failedOnly && passed === suite.checks.length && <p>No failures in this run.</p>}
          </div>
        )}
        <aside className="note">
          <h3>
            <LockKeyhole />A separate test database
          </h3>
          <p>
            The lab reads a qualifying synthetic medication and lab result. It creates a small,
            deliberately altered dataset using new keys, runs two imports, then discards the
            temporary files.
          </p>
          <p>
            The research database stays read-only. No patient details or suppressed counts are sent
            to the browser.
          </p>
          <a className="textlink" href="#quality">
            Inspect the original import <ArrowRight />
          </a>
        </aside>
      </div>
    </section>
  );
}
