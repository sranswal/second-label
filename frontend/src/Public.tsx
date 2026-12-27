import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { ArrowRight, ArrowUpRight, Check, ChevronDown, RotateCcw, ShieldCheck } from 'lucide-react';
import { Capsule } from './Capsule';
import { fmt } from './shared';
import './style.css';
import './evidence.css';
import './public.css';

const fields = [
  [
    'study',
    'Metformin follow-up study',
    'Diabetes recorded at any time, age 18 or older at first metformin prescription, and HbA1c above 5.7% on a later day.',
  ],
  ['diabetes', 'Type 2 diabetes', 'Diabetes diagnosis at any time · SNOMED 44054006'],
  ['metformin', 'Metformin', 'At least one recorded prescription, at any age.'],
  ['hypertension', 'Hypertension', 'Diagnosis at any time · SNOMED 59621000'],
  ['obesity', 'BMI of 30 or above', 'Recorded obesity finding · SNOMED 162864005'],
] as const;
type Filter = (typeof fields)[number][0];
type Choice = Partial<Record<Filter, 'Include' | 'Exclude' | 'Any'>>;
type Cell = { filters: Filter[]; count: number };
type Snapshot = {
  cells: Cell[];
  checks: { title: string; change: string; expected: string; passed: boolean }[];
};
const repo = 'https://github.com/sranswal/second-label';
const questions: [string, Choice, boolean][] = [
  ['Metformin follow-up', { study: 'Include' }, false],
  ['Diabetes and hypertension', { diabetes: 'Include', hypertension: 'Include' }, false],
  ['Diabetes without metformin', { diabetes: 'Include', metformin: 'Exclude' }, false],
  ['Hypertension or obesity', { hypertension: 'Include', obesity: 'Include' }, true],
];

function interpret(question: string) {
  const text = question.trim().toLowerCase().replace(/\s+/g, ' ').replace(/\?$/, '');
  if (
    /^(how many )?adults with (type 2 )?diabetes had (hb)?a1c (above|>) *5\.7% after starting metformin$/.test(
      text,
    )
  )
    return { filters: questions[0][1], any: false };
  const terms = text
    .replace(/^how many /, '')
    .replace(/^(patients|people) (who )?(have |had |with |were prescribed |are on |take )?/, '')
    .replace(/\btype 2 diabetes\b/g, 'diabetes')
    .replace(/\bhigh blood pressure\b/g, 'hypertension')
    .replace(/\bmetformin follow[- ]up( study)?\b/g, 'study')
    .replace(/\bbut (not|without)\b/g, 'without')
    .split(/ (and|or|without|on|taking|with) /);
  const filters: Choice = {};
  const any = terms.includes('or');
  for (let i = 0; i < terms.length; i += 2) {
    const key = fields.find(([k]) => k === terms[i])?.[0];
    if (!key || filters[key] || (any && i && terms[i - 1] !== 'or')) return null;
    filters[key] = terms[i - 1] === 'without' ? 'Exclude' : 'Include';
  }
  return { filters, any };
}

function Explorer({ cells }: Snapshot) {
  const [filters, update] = useState<Choice>(questions[0][1]);
  const [any, toggle] = useState(false);
  const [question, type] = useState('');
  const [unsupported, warn] = useState(false);
  function set(next: Choice) {
    type('');
    warn(false);
    update(next);
  }
  function combine(next: boolean) {
    type('');
    warn(false);
    toggle(next);
  }
  const included = fields.filter(([id]) => filters[id] === 'Include');
  const excluded = fields.filter(([id]) => filters[id] === 'Exclude');
  const count = (group: Cell[]) => group.reduce((sum, c) => sum + c.count, 0);
  let group = cells;
  const steps = [{ title: 'All patients', value: count(group) }];
  if (included.length) {
    group = group.filter((c) =>
      any
        ? included.some(([k]) => c.filters.includes(k))
        : included.every(([k]) => c.filters.includes(k)),
    );
    steps.push({
      title: included.map((f) => f[1]).join(any ? ' or ' : ' and '),
      value: count(group),
    });
  }
  for (const [k, label] of excluded) {
    group = group.filter((c) => !c.filters.includes(k));
    steps.push({ title: 'Without ' + label, value: count(group) });
  }
  const n = count(group);
  return (
    <section className="wrap section" id="studio">
      <div className="eyebrow">
        <i /> Research studio
      </div>
      <h2>Who meets the criteria?</h2>
      <p className="public-intro">
        Start with a question or change the filters. Your browser counts each person once using
        published groups. No search leaves your device.
      </p>
      <form
        className="public-ask"
        onSubmit={(e) => {
          e.preventDefault();
          const answer = interpret(question);
          warn(!answer);
          if (answer) {
            update(answer.filters);
            toggle(answer.any);
          }
        }}
      >
        <input
          aria-label="Ask Second Label"
          maxLength={200}
          required
          value={question}
          onChange={(e) => type(e.target.value)}
          autoComplete="off"
          placeholder="How many patients have diabetes without metformin?"
        />
        <button className="btn" disabled={!question.trim()}>
          Ask Second Label <ArrowRight />
        </button>
      </form>
      {unsupported && (
        <p role="alert">
          This question is outside the five public criteria. Try the examples below or use the local
          workspace. The previous selection is unchanged.
        </p>
      )}
      <div className="samples">
        {questions.map(([label, f, a]) => (
          <button
            key={label}
            onClick={() => {
              set(f);
              combine(a);
            }}
          >
            {label}
            <ArrowUpRight />
          </button>
        ))}
      </div>
      <a className="compact-total" href="#result">
        {n >= 10 ? fmt(n) + ' patients' : 'Count withheld'} · View result <ArrowRight />
      </a>
      <div className="columns">
        <div className="card">
          <div className="heading">
            <h3>Study criteria</h3>
            <button
              type="button"
              onClick={() => {
                set({});
                combine(false);
              }}
            >
              <RotateCcw />
              Clear filters
            </button>
          </div>
          {fields.map(([id, label, tip]) => (
            <div className="choice" key={id}>
              <div>
                <b>{label}</b>
                <small>{tip}</small>
              </div>
              <div role="group" aria-label={label} className="choices">
                {(['Any', 'Include', 'Exclude'] as const).map((v) => (
                  <button
                    key={v}
                    aria-pressed={(filters[id] || 'Any') === v}
                    onClick={() => set({ ...filters, [id]: v })}
                  >
                    {v}
                  </button>
                ))}
              </div>
            </div>
          ))}
          <div className="heading">
            <b>Combine included filters</b>
            <div className="choices">
              {['All (AND)', 'Any (OR)'].map((s, i) => (
                <button key={s} aria-pressed={any === !!i} onClick={() => combine(!!i)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
          <p>
            Any leaves a field unrestricted. Exclusions apply to the entire group. Missing records
            cannot establish clinical absence.
          </p>
        </div>
        <aside aria-live="polite" id="result">
          <div className="card output">
            <div className="eyebrow">
              <ShieldCheck /> Distinct patients
            </div>
            {n >= 10 ? (
              <>
                <strong>{fmt(n)}</strong>
                <h3>{((100 * n) / steps[0].value).toFixed(1)}% of the synthetic population</h3>
              </>
            ) : (
              <h3>Count withheld</h3>
            )}
            <p>
              {n >= 10
                ? 'Each person counts once across all recorded visits.'
                : 'All results below ten, including zero, are withheld.'}
            </p>
          </div>
          <div className="card evidence">
            <h3>How the cohort narrows</h3>
            <ol>
              {steps.map(({ title, value }) => (
                <li key={title}>
                  <div>
                    <span>{title}</span>
                    <b>{value >= 10 ? fmt(value) : 'Withheld'}</b>
                  </div>
                  {value >= 10 && (
                    <div className="track">
                      <i style={{ width: (100 * value) / steps[0].value + '%' }} />
                    </div>
                  )}
                </li>
              ))}
            </ol>
            <a className="textlink" href="#privacy">
              Inspect the privacy checks <ArrowRight />
            </a>
          </div>
          <div className="note">
            Need other medications, lab thresholds or free-text questions?{' '}
            <a href={repo + '#run-locally'}>
              Open the full local workspace <ArrowUpRight />
            </a>
          </div>
        </aside>
      </div>
    </section>
  );
}

function Public() {
  const [data, show] = useState<Snapshot>();
  const [error, fail] = useState(false);
  useEffect(() => {
    fetch('/cohorts.json', { credentials: 'omit' })
      .then((r) => r.json())
      .then((s: Snapshot) => {
        if (
          !s.cells.length ||
          !s.checks.length ||
          s.cells.some((c) => !Number.isSafeInteger(c.count) || c.count < 10) ||
          s.checks.some((c) => !c.passed)
        )
          throw Error();
        show(s);
        if (location.hash)
          requestAnimationFrame(() =>
            document.getElementById(location.hash.slice(1))?.scrollIntoView(),
          );
      })
      .catch(() => fail(true));
  }, []);
  return (
    <div className="public-site">
      <header>
        <div className="wrap bar">
          <a className="logo" href="#top">
            <img src="/mark.svg" alt="" />
            Second Label
          </a>
          <div className="public-links">
            <a href="#studio">Research studio</a>
            <a href="#privacy">Privacy Lab</a>
            <a className="method" href={repo}>
              Source code <ArrowUpRight />
            </a>
          </div>
        </div>
      </header>
      <main id="top">
        <section className="hero">
          <div className="wrap">
            <div className="copy">
              <div className="eyebrow">
                <i /> Public explorer · Synthetic data
              </div>
              <h1>
                See beyond the
                <br />
                <em>prescription.</em>
              </h1>
              <p>
                Explore how diagnoses, prescriptions and follow-up tests overlap. Build a cohort
                from five clinical criteria without opening a patient record.
              </p>
              <div className="actions">
                <a href="#studio" className="btn">
                  Explore cohorts <ArrowRight />
                </a>
                <a className="secondary" href="#privacy">
                  <ShieldCheck />
                  Privacy Lab
                </a>
              </div>
            </div>
            <Capsule />
          </div>
        </section>
        {error ? (
          <div className="notice" role="alert">
            The verified public counts could not be loaded.
          </div>
        ) : !data ? (
          <div className="notice">Loading clinical groups…</div>
        ) : (
          <>
            <Explorer {...data} />
            <section id="privacy" className="wrap section lab">
              <div className="eyebrow">
                <i /> Release checks
              </div>
              <h2>Privacy Lab</h2>
              <div className="columns">
                <div className="card tests">
                  <h3>{data.checks.length} checks passed during preparation</h3>
                  {data.checks.map((c) => (
                    <details key={c.title}>
                      <summary>
                        <span className="ok">
                          <Check />
                          Pass
                        </span>
                        {c.title}
                        <ChevronDown />
                      </summary>
                      <div>
                        <p>
                          <b>Test input</b> {c.change}
                        </p>
                        <p>
                          <b>Verified outcome</b> {c.expected}.
                        </p>
                      </div>
                    </details>
                  ))}
                </div>
                <aside className="note">
                  <h3>What the browser receives</h3>
                  <p>
                    The local importer grouped patients by every combination of the five criteria.
                    Each of the {data.cells.length} nonempty groups contains at least ten people.
                    All answers here add whole groups, even when you apply exclusions.
                  </p>
                  <p>
                    The site contains no patient rows, dates, database or live research API. These
                    checks ran on isolated synthetic examples before publication. This approach
                    cannot protect against all outside information or comparisons with other
                    releases.
                  </p>
                  <a href={repo + '#privacy-model'} className="textlink">
                    Read the methods <ArrowUpRight />
                  </a>
                </aside>
              </div>
            </section>
          </>
        )}
      </main>
      <footer>
        <div className="wrap">
          <a href="https://registry.opendata.aws/synthea-coherent-data/">MITRE Coherent Data Set</a>
          <span>Normalized and aggregated synthetic records</span>
          <a href="https://creativecommons.org/licenses/by/4.0/">
            CC BY 4.0 <ArrowUpRight />
          </a>
        </div>
      </footer>
    </div>
  );
}
createRoot(document.getElementById('root')!).render(<Public />);
