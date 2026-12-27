import {
  Activity,
  ArrowRight,
  CalendarRange,
  ChartNoAxesColumn,
  LockKeyhole,
  Pill,
} from 'lucide-react';
import { cap, Dashboard, fmt, loadError, useQuery } from './shared';
import { SearchSelect } from './SearchSelect';
import './insights.css';

type Pair = { drug: string; lab: string; unit: string; days: number };
type Summary = {
  status: 'ok';
  total: number;
  paired: number;
  before: number;
  after: number;
  beforeDay: number;
  afterDay: number;
  change: number;
  lower: number | null;
};
type Feed = {
  studies: (Pair & Summary & { title: string })[];
  shorter: number | null;
  overlooked: { drug: string; total: number; missed: number } | null;
};
const percent = (n: number, total: number) => ((n * 100) / total).toFixed(1) + '%';
const number = (n: number) => n.toLocaleString('en-US', { maximumSignificantDigits: 5 });
const signed = (n: number) => (n > 0 ? '+' : '') + number(n);
const units = (u: string) => (u === '%' ? 'percentage points' : u);
const shortName = (id: string, title: string) =>
  id === '18262-6' ? 'LDL cholesterol' : id === '4548-4' ? 'HbA1c' : title;
const windows = [90, 180, 365, 730];
export const timelineLink = (drug: string, code: string, unit: string, days = 365) =>
  '#timeline/' + [drug, code, unit, days].map((x) => encodeURIComponent(x)).join('/');

export function Analysis({ d, route }: { d: Dashboard; route: string[] }) {
  const timeline = route[0] === 'timeline';
  return (
    <section className="wrap section analysis">
      <div className="switcher">
        <a href="#insights" aria-current={!timeline ? 'page' : undefined}>
          <ChartNoAxesColumn />
          Automated insights
        </a>
        <a href="#timeline" aria-current={timeline ? 'page' : undefined}>
          <Activity />
          Clinical timeline
        </a>
      </div>
      {timeline ? <Timeline d={d} route={route} /> : <Insights />}
    </section>
  );
}

function Insights() {
  const { value, error } = useQuery<Feed>('/api/insights');
  if (error) return loadError();
  if (!value) return <p role="status">Checking prescription histories and paired measurements…</p>;
  const { studies, shorter, overlooked } = value;
  const top = studies[0];
  return (
    <>
      <div className="intro">
        <h1>What the records reveal</h1>
        <p>
          See who a medication search could miss and how much the follow-up window changes a study.
          Findings are calculated from the current synthetic dataset.
        </p>
      </div>
      <div className="columns findings">
        {top && (
          <article className="card highlight">
            <div className="eyebrow">
              <CalendarRange />
              Measurement coverage
            </div>
            <h2>
              {cap(top.drug)} and {shortName(top.lab, top.title)}
            </h2>
            <p>
              Of {fmt(top.total)} patients prescribed {top.drug}, only{' '}
              <b>{percent(top.paired, top.total)}</b> had a reading both before and after the first
              prescription within a year on each side.
            </p>
            {shorter != null && (
              <div className="window-bars">
                {[
                  [180, shorter],
                  [365, top.paired],
                ].map(([days, n]) => (
                  <a key={days} href={timelineLink(top.drug, top.lab, top.unit, days)}>
                    <span>{days} days</span>
                    <span className="track">
                      <i style={{ width: (100 * n) / top.paired + '%' }} />
                    </span>
                    <b>{fmt(n)}</b>
                  </a>
                ))}
              </div>
            )}
            {shorter != null && top.paired - shorter >= 10 && (
              <p>
                Extending the window from 180 to 365 days adds{' '}
                <b>{fmt(top.paired - shorter)} patients</b>. The two comparisons describe different
                groups.
              </p>
            )}
            <a className="textlink" href={timelineLink(top.drug, top.lab, top.unit)}>
              Inspect the timeline <ArrowRight />
            </a>
          </article>
        )}
        {overlooked && (
          <article className="card blind">
            <div className="eyebrow">
              <Pill />
              Combination products
            </div>
            <h2>
              {fmt(overlooked.missed)} of {fmt(overlooked.total)}
            </h2>
            <p>
              patients prescribed {overlooked.drug} had it <b>only in combination products</b>. A
              search limited to single-ingredient prescriptions would miss{' '}
              {percent(overlooked.missed, overlooked.total)} of them.
            </p>
            <p>
              This is the largest reportable gap among ingredients with both types of prescription.
            </p>
            <a className="textlink" href={'#medications/' + encodeURIComponent(overlooked.drug)}>
              Review {overlooked.drug} combinations <ArrowRight />
            </a>
          </article>
        )}
      </div>
      <div className="heading">
        <h2>Before and after prescribing</h2>
        <a href="#timeline">
          Choose a study <ArrowRight />
        </a>
      </div>
      <p>
        Ranked by patients with paired results within 365 days on each side. Change is the median of
        individual differences.
      </p>
      <div className="card study-list">
        {studies.map((s) => (
          <a key={s.drug + s.lab} href={timelineLink(s.drug, s.lab, s.unit)}>
            <div>
              <b>{cap(s.drug)}</b>
              <small>{shortName(s.lab, s.title)}</small>
            </div>
            <div>
              <b>
                {fmt(s.paired)} of {fmt(s.total)}
              </b>
              <small>Paired patients</small>
            </div>
            <div>
              <b>
                {signed(s.change)} {units(s.unit)}
              </b>
              <small>Median change</small>
            </div>
            <ArrowRight />
          </a>
        ))}
        {!studies.length && <p>No comparisons can be released for this import.</p>}
      </div>
      <details className="methods">
        <summary>How are insights selected?</summary>
        <p>
          We check simvastatin with LDL and total cholesterol, lisinopril and amlodipine with
          systolic blood pressure, and metformin with HbA1c. We feature the first study with the
          most reportable pairs. Restricted comparisons are omitted. Ties follow the listed order.
        </p>
        <p>
          We also scan ingredients for patients whose prescriptions always contain another
          ingredient. A patient with both types of prescription is counted only once in the total.
          Neither analysis establishes treatment effects.
        </p>
      </details>
    </>
  );
}

function Timeline({ d, route }: { d: Dashboard; route: string[] }) {
  const drug = d.drugs.find(([key]) => key === (route[1] || 'simvastatin'))?.[0];
  const lab = d.labs.find(
    ([code, u]) => code === (route[2] || '18262-6') && u === (route[3] || 'mg/dL'),
  );
  if (!drug || !lab) {
    const first = d.labs[0];
    return (
      <div className="card">
        <h3>This comparison is unavailable.</h3>
        {first && d.drugs.length > 0 && (
          <a className="textlink" href={timelineLink(d.drugs[0][0], first[0], first[1])}>
            Choose from the available records <ArrowRight />
          </a>
        )}
      </div>
    );
  }
  const days = windows.find((w) => w === Number(route[4])) || 365;
  const [code, unit] = lab;
  const label = shortName(code, lab[2]);
  return (
    <>
      <div className="intro">
        <h1>Clinical timeline</h1>
        <p>
          Compare the same patients before and after their first recorded prescription. Choose a
          measurement and set the number of days to look back and forward.
        </p>
      </div>
      <div className="card analysis-fields">
        <SearchSelect
          title="Active ingredient"
          hint="Search ingredients"
          value={drug}
          choices={d.drugs.map(([key]) => ({ value: key, label: cap(key) }))}
          onChange={(v) => (location.hash = timelineLink(v, code, unit, days))}
        />
        <SearchSelect
          title="Measurement"
          hint="Name, unit or LOINC code"
          value={code + '|' + unit}
          choices={d.labs.map(([id, u, t]) => ({
            value: id + '|' + u,
            label: shortName(id, t) + ' (' + u + ')',
            code: id,
            aliases: t,
          }))}
          onChange={(v) => {
            const [id, u] = v.split('|');
            location.hash = timelineLink(drug, id, u, days);
          }}
        />
        <SearchSelect
          title="Days on each side"
          value={String(days)}
          choices={windows.map((w) => ({ value: String(w), label: w + ' days' }))}
          onChange={(v) => (location.hash = timelineLink(drug, code, unit, Number(v)))}
        />
      </div>
      <Comparison drug={drug} lab={code} unit={unit} days={days} label={label} />
      <details className="methods">
        <summary>What counts as a pair?</summary>
        <p>
          Day zero is the earliest prescription containing the selected ingredient, including
          combinations. We exclude that day, take the closest reading on each side within the chosen
          window and use the median if a day has several results. Each patient contributes one pair,
          regardless of refills.
        </p>
        <p>
          This comparison includes all ages and diagnoses. It differs from the featured diabetes
          study, which requires a later test above a threshold but no earlier test. Missing
          measurements can reflect incomplete records or limited observation time.
        </p>
      </details>
    </>
  );
}

function Comparison({ drug, lab, unit, days, label }: Pair & { label: string }) {
  const { value: v, error } = useQuery<Summary | { status: 'suppressed' }>('/api/timeline', {
    drug,
    lab,
    unit,
    days,
  });
  if (error) return loadError();
  if (!v) return <p role="status">Matching measurements…</p>;
  if (v.status === 'suppressed')
    return (
      <div className="card blocked" role="status">
        <h3>
          <LockKeyhole />
          Comparison withheld
        </h3>
        <p>
          There are too few matched patients to publish, or comparing this group with a previous
          result could expose a small group. No counts or measurements are shown.
        </p>
        <a className="textlink" href="#insights">
          View reportable comparisons <ArrowRight />
        </a>
      </div>
    );
  return (
    <div className="columns paired" aria-live="polite">
      <div className="card">
        <div className="eyebrow">
          <Activity />
          Paired measurements
        </div>
        <h2>{label}</h2>
        <p>
          {fmt(v.paired)} patients had a reading on both sides of the first {drug} prescription.
        </p>
        <div className="time-axis">
          {[
            [v.beforeDay, v.before],
            [v.afterDay, v.after],
          ].map(([day, val], i) => (
            <div key={i}>
              <span>{i ? 'After' : 'Before'}</span>
              <strong>{number(val)}</strong>
              {unit}
              <small>Median day {signed(day)}</small>
            </div>
          ))}
          <div className="anchor">
            <Pill />
            Day 0<small>First start</small>
          </div>
        </div>
        <div className="finding">
          <b>How to read these values</b>
          <p>
            Each side shows the median reading and median timing for the group. The change is
            calculated separately for each patient before taking the median, so it can differ from
            subtracting these two values.
          </p>
        </div>
      </div>
      <div>
        <div className="card output delta">
          <div className="eyebrow">Median individual change</div>
          <h2>
            {signed(v.change)} <span>{units(unit)}</span>
          </h2>
          {v.lower != null && (
            <p>
              {fmt(v.lower)} of {fmt(v.paired)} patients ({percent(v.lower, v.paired)}) had a lower
              reading afterward.
            </p>
          )}
          <p className="caveat">These records cannot establish that {drug} caused a change.</p>
        </div>
        <div className="card coverage">
          <h3>Who is represented?</h3>
          <p>
            {percent(v.paired, v.total)} of {fmt(v.total)} patients prescribed {drug} had comparable
            measurements in this window.
          </p>
          <div className="track">
            <i style={{ width: (100 * v.paired) / v.total + '%' }} />
          </div>
          {v.paired < v.total && (
            <small>People without both readings are excluded. Their outcomes may differ.</small>
          )}
        </div>
      </div>
    </div>
  );
}
