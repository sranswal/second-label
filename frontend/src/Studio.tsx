import { SearchSelect } from './SearchSelect';
import { timelineLink } from './Insights';
import { useState } from 'react';
import { ArrowRight, ShieldCheck, Download, RotateCcw, Activity } from 'lucide-react';
import { Dashboard, Result, fmt, cap, loadError, useQuery, Intro, Field } from './shared';
import { Evidence } from './Evidence';
const comparisons: Record<string, string> = {
  gt: 'Above',
  ge: 'At least',
  lt: 'Below',
  le: 'At most',
  eq: 'Exactly',
};

export function Studio({ d, route }: { d: Dashboard; route: string[] }) {
  const preset = route[1] && route[1] !== 'study';
  const [drug, drugSet] = useState(preset ? route[1] : 'metformin');
  const [partner, partnerSet] = useState(route[2] || '');
  const [dx, dxSet] = useState(preset ? '' : '44054006');
  const [age, ageSet] = useState(preset ? '' : '18');
  const [lab, labSet] = useState(preset ? '' : '4548-4|%');
  const [op, opSet] = useState('gt');
  const [threshold, thresholdSet] = useState(preset ? '' : '5.7');
  const [after, afterSet] = useState(!preset);
  const [code, unit] = lab.split('|');
  const body = {
    ...(dx && { diagnosis: dx }),
    ...(drug && {
      drug,
      ...(partner && { combined_with: partner }),
      ...(age && { min_age_at_start: Number(age) }),
    }),
    ...(lab && { lab: code, unit, op, threshold: Number(threshold), after_start: !!drug && after }),
  };
  const valid =
    !!(dx || drug || lab) &&
    (!lab || !!threshold) &&
    (!drug || !age || (Number.isInteger(+age) && +age >= 0 && +age <= 130));
  const [sent, send] = useState(JSON.stringify(body));
  const { value, error } = useQuery<Result>('/api/explain', JSON.parse(sent));
  const stale = sent !== JSON.stringify(body) || !valid;
  const drugs = d.drugs.map(([name]) => ({ value: name, label: cap(name) }));
  const diagnosis = d.diagnoses.find(([id]) => id === dx)?.[1] ?? dx;
  const test = code === '4548-4' ? 'HbA1c' : (d.labs.find(([id]) => id === code)?.[2] ?? code);
  const facts = [
    dx && 'had a recorded diagnosis of ' + diagnosis,
    drug &&
      'were first prescribed ' +
        drug +
        (partner ? ' with ' + partner + ' in one product' : '') +
        (age ? ' at age ' + age + ' or older' : ''),
    lab &&
      'had at least one ' +
        test +
        ' result ' +
        comparisons[op].toLowerCase() +
        ' ' +
        threshold +
        (unit === '%' ? '%' : ' ' + unit) +
        (after && drug ? ' on a later day' : ''),
  ].filter(Boolean);
  const summary = 'These patients ' + new Intl.ListFormat('en').format(facts as string[]) + '.';
  function download() {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(
      new Blob(
        [
          JSON.stringify(
            {
              criteria: body,
              summary,
              result: value,
              datesShifted: d.shifted,
              source: 'MITRE Coherent · synthetic',
            },
            null,
            2,
          ),
        ],
        { type: 'application/json' },
      ),
    );
    a.download = 'second-label-study.json';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  return (
    <section className="wrap section">
      <div className="switcher">
        <a href="#studio" aria-current="page">
          Research studio
        </a>
        <a href="#ask">Ask Second Label</a>
        <a href="#builder">Advanced builder</a>
      </div>
      <Intro title="Research studio" label="Cohort builder">
        Count distinct patients who meet every selected condition. Leave a field blank to remove
        that filter.
      </Intro>
      <div className="columns">
        <form
          className="card form"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid) send(JSON.stringify(body));
          }}
        >
          <div className="heading">
            <h3>Study criteria</h3>
            <button
              type="button"
              onClick={() => {
                dxSet('44054006');
                drugSet('metformin');
                partnerSet('');
                ageSet('18');
                labSet('4548-4|%');
                opSet('gt');
                thresholdSet('5.7');
                afterSet(true);
              }}
            >
              <RotateCcw />
              Metformin preset
            </button>
          </div>
          <SearchSelect
            title="Diagnosis · any date"
            hint="Search diagnoses or SNOMED codes"
            empty="Any diagnosis"
            value={dx}
            onChange={dxSet}
            choices={d.diagnoses.map(([id, label]) => ({
              value: id,
              label,
              code: id,
              aliases: id === '44054006' ? 'type 2 diabetes t2dm' : '',
            }))}
          />
          <div className="pair">
            <SearchSelect
              title="Active ingredient"
              hint="Search ingredients"
              empty="Any ingredient"
              value={drug}
              onChange={(name) => {
                drugSet(name);
                partnerSet('');
              }}
              choices={drugs}
            />
            <Field title="Minimum age at first start">
              <input
                disabled={!drug}
                placeholder="Any age"
                type="number"
                min={0}
                max={130}
                value={age}
                onChange={(e) => ageSet(e.target.value)}
              />
            </Field>
          </div>
          {drug && (
            <SearchSelect
              title="Second ingredient in the same formulation"
              hint="Search ingredients"
              empty="No restriction"
              value={partner}
              onChange={partnerSet}
              choices={drugs.filter((x) => x.value !== drug)}
            />
          )}
          <SearchSelect
            title="Lab measurement"
            hint="Search lab names, units or LOINC codes"
            empty="Any measurement"
            value={lab}
            onChange={(key) => {
              labSet(key);
              thresholdSet('');
            }}
            choices={d.labs.map(([id, u, title]) => ({
              value: id + '|' + u,
              label: title + ' (' + u + ')',
              code: id,
              aliases: id === '4548-4' ? 'hba1c a1c glycated hemoglobin' : '',
            }))}
          />
          {lab && (
            <>
              <div className="pair">
                <SearchSelect
                  title="Comparison"
                  value={op}
                  onChange={opSet}
                  choices={Object.entries(comparisons).map(([value, label]) => ({ value, label }))}
                />
                <Field title={'Threshold (' + unit + ')'}>
                  <input
                    type="number"
                    required
                    step="any"
                    value={threshold}
                    onChange={(e) => thresholdSet(e.target.value)}
                  />
                </Field>
              </div>
              {drug && (
                <label className="check">
                  <input
                    type="checkbox"
                    checked={after}
                    onChange={(e) => afterSet(e.target.checked)}
                  />
                  Only tests on a later day than the first prescription
                </label>
              )}
            </>
          )}
          <button className="btn" disabled={!valid}>
            Run query <ArrowRight />
          </button>
        </form>
        <aside>
          <div className="card output" aria-live="polite">
            <div className="eyebrow">
              <Activity />
              Cohort result
            </div>
            {stale ? (
              <h2>{valid ? 'Run your new criteria' : 'Complete your criteria'}</h2>
            ) : error ? (
              loadError()
            ) : !value ? (
              <h2>Counting…</h2>
            ) : value.status === 'suppressed' ? (
              <>
                <h2>Count withheld</h2>
                <p>
                  This result could disclose a small group on its own or in combination with earlier
                  results. Try broader criteria.
                </p>
              </>
            ) : (
              <>
                <strong>{fmt(value.patients)}</strong>
                <h3>Matching patients</h3>
                <p>{summary}</p>
                {drug && lab && after && (
                  <p className="caveat">
                    Timing alone cannot show whether the medicine caused the result.
                  </p>
                )}
                <button className="textlink" onClick={download}>
                  <Download />
                  Save study as JSON
                </button>
              </>
            )}
          </div>
          {!stale && value?.steps ? (
            <>
              {drug && lab && (
                <a className="timeline-entry" href={timelineLink(drug, code, unit)}>
                  <b>Compare before and after →</b>
                  <span>
                    Open a separate timeline for all patients prescribed {drug}. Other study filters
                    will not carry over.
                  </span>
                </a>
              )}
              <Evidence steps={value.steps} />
            </>
          ) : (
            <div className="note">
              <h3>
                <ShieldCheck />
                How this works
              </h3>
              <p>
                Each patient counts once. The first matching prescription sets the age and date
                boundary, even if later refills qualify.
              </p>
              <p>
                Counts below ten are withheld, including zero. Listings include only terms with at
                least ten patients.
              </p>
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}
