import { useEffect, useRef, useState } from 'react';
import {
  ArrowRight,
  ArrowUpRight,
  LockKeyhole,
  Plus,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Trash2,
} from 'lucide-react';
import { type Dashboard, type Result, cap, fmt, useQuery } from './shared';
import { SearchSelect } from './SearchSelect';
import './ask.css';

type Kind = 'diagnosis' | 'drug' | 'lab';
type Rule = {
  kind: Kind;
  value: string;
  exclude?: boolean;
  unit?: string | null;
  op?: string;
  threshold?: number | null;
  upper?: number | null;
  first?: boolean;
  timing?: string;
  days?: number | null;
};
type Plan = {
  drug: string | null;
  partner: string | null;
  minimum: number | null;
  maximum: number | null;
  match: 'all' | 'any';
  logic?: string | null;
  rules: Rule[];
};
type Interpretation = { source: 'offline' | 'model' | 'clarify'; plan?: Plan; detail?: string };
const blank: Plan = {
  drug: null,
  partner: null,
  minimum: null,
  maximum: null,
  match: 'all',
  rules: [],
};
const examples = [
  'How many adults with diabetes had HbA1c above 5.7% after starting metformin?',
  'How many patients have both diabetes and hypertension?',
  'How many patients aged 35 to 60 started lisinopril?',
  'How many patients had no HbA1c test within 90 days of starting simvastatin?',
  'How many patients have (diabetes or hypertension) and (metformin or lisinopril)?',
  'How many patients had a first-ever HbA1c between 5.7% and 6.4%?',
];
const ops: Record<string, string> = {
  exists: 'Any value',
  gt: 'Above',
  ge: 'At least',
  lt: 'Below',
  le: 'At most',
  eq: 'Exactly',
  between: 'Between (inclusive)',
};
const options = (obj: Record<string, string>) =>
  Object.entries(obj).map(([value, label]) => ({ value, label }));
const numeric = (v: string) => (v === '' ? null : Number(v));
const testName = (code: string, label: string) =>
  code === '4548-4' ? 'HbA1c' : code === '18262-6' ? 'LDL cholesterol' : label;

async function submit<T>(url: string, body: unknown): Promise<T> {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw Error('Invalid request');
  return r.json();
}
function validLogic(p: Plan) {
  if (p.logic == null) return true;
  const unused = new Set(p.rules.map((_, i) => String(i + 1)));
  let depth = 0,
    operand = true;
  for (const token of p.logic.toUpperCase().match(/\d+|[A-Z]+|\S/g) ?? []) {
    if (operand && token === '(' && depth < 8) depth++;
    else if (operand && token === 'NOT') continue;
    else if (operand && unused.delete(token)) operand = false;
    else if (!operand && token === ')' && depth) depth--;
    else if (!operand && (token === 'AND' || token === 'OR')) operand = true;
    else return false;
  }
  return !operand && !depth && !unused.size;
}
function describe(p: Plan, d: Dashboard) {
  const terms: string[] = [];
  if (p.drug) {
    const age =
      p.minimum != null && p.maximum != null
        ? 'ages ' + p.minimum + '–' + p.maximum
        : p.minimum != null
          ? 'age ' + p.minimum + ' or older'
          : p.maximum != null
            ? 'age ' + p.maximum + ' or younger'
            : 'any age';
    terms.push(
      'First prescription of ' +
        p.drug +
        (p.partner ? ' with ' + p.partner + ' in the same product' : '') +
        ', ' +
        age +
        '.',
    );
  }
  function label(r: Rule) {
    if (r.kind === 'drug') return 'a prescription for ' + r.value;
    if (r.kind === 'diagnosis')
      return d.diagnoses.find(([id]) => id === r.value)?.[1] || 'Select a diagnosis';
    const name = d.labs.find(([id, u]) => id === r.value && u === r.unit)?.[2];
    const time =
      r.timing && r.timing !== 'any'
        ? (r.days ? ' within ' + r.days + ' days' : '') + ' ' + r.timing + ' the first prescription'
        : '';
    return (
      (r.first ? 'First recorded ' : '') +
      testName(r.value, name || 'Select a lab') +
      (r.op === 'between'
        ? ' between ' +
          (r.threshold ?? '…') +
          ' and ' +
          (r.upper ?? '…') +
          ' ' +
          (r.unit || '') +
          ' inclusive'
        : r.op && r.op !== 'exists'
          ? ' ' + ops[r.op].toLowerCase() + ' ' + (r.threshold ?? '…') + ' ' + r.unit
          : ' recorded') +
      time
    );
  }
  if (p.logic != null) {
    terms.push(
      validLogic(p) ? 'Match ' + p.logic.toUpperCase() : 'Complete the filter expression.',
    );
    p.rules.forEach((r, i) => terms.push(i + 1 + ' · ' + label(r)));
    return terms;
  }
  const positives = p.rules.filter((r) => !r.exclude).map(label);
  const negatives = p.rules.filter((r) => r.exclude).map(label);
  if (positives.length)
    terms.push(
      'Require ' +
        (positives.length > 1 ? (p.match === 'all' ? 'all of ' : 'any of ') : '') +
        positives.join(p.match === 'all' ? ' and ' : ' or ') +
        '.',
    );
  if (negatives.length) terms.push('Exclude anyone with ' + negatives.join(' or ') + '.');
  return terms;
}

function Editor({ d, plan: p, edit }: { d: Dashboard; plan: Plan; edit: (next: Plan) => void }) {
  const drugs = d.drugs.map(([value]) => ({ value, label: cap(value) }));
  const update = (fields: Partial<Plan>) => edit({ ...p, ...fields });
  const change = (i: number, r: Rule) =>
    update({ rules: p.rules.map((old, j) => (j === i ? r : old)) });
  const custom = p.logic != null;
  const add = (kind: Kind) =>
    update({
      rules: [...p.rules, { kind, value: '' }],
      logic: custom && validLogic(p) ? '(' + p.logic + ') AND ' + (p.rules.length + 1) : p.logic,
    });
  function group() {
    const included: string[] = [],
      excluded: string[] = [];
    p.rules.forEach((r, i) =>
      r.exclude ? excluded.push('NOT ' + (i + 1)) : included.push(String(i + 1)),
    );
    const expr = included.join(p.match === 'all' ? ' AND ' : ' OR ');
    update({
      match: 'all',
      rules: p.rules.map((r) => ({ ...r, exclude: false })),
      logic: [expr && '(' + expr + ')', ...excluded].filter(Boolean).join(' AND '),
    });
  }
  const timing = { any: 'Any date', after: 'After start', before: 'Before start' };
  return (
    <div className="card form criteria">
      <div className="heading">
        <h3>First prescription</h3>
        <small>Optional</small>
      </div>
      <SearchSelect
        title="Required ingredient"
        hint="Search ingredients"
        value={p.drug || ''}
        empty="No required prescription"
        choices={drugs}
        onChange={(v) =>
          update({
            drug: v || null,
            partner: null,
            ...(!v
              ? {
                  minimum: null,
                  maximum: null,
                  rules: p.rules.map((r) => ({ ...r, timing: 'any', days: null })),
                }
              : {}),
          })
        }
      />
      {p.drug && (
        <>
          <SearchSelect
            title="Second ingredient in the same product"
            hint="Search ingredients"
            value={p.partner || ''}
            empty="No restriction"
            choices={drugs.filter((x) => x.value !== p.drug)}
            onChange={(v) => update({ partner: v || null })}
          />
          <div className="pair">
            {(['minimum', 'maximum'] as const).map((key) => (
              <label key={key}>
                {cap(key)} age at start
                <input
                  type="number"
                  min="0"
                  max="130"
                  placeholder="Any"
                  value={p[key] ?? ''}
                  onChange={(e) => update({ [key]: numeric(e.target.value) })}
                />
              </label>
            ))}
          </div>
        </>
      )}
      <hr />
      <div className="heading">
        <h3>Clinical filters</h3>
        <button type="button" onClick={() => edit(blank)}>
          Clear all
        </button>
      </div>
      {custom ? (
        <div className="group-editor">
          <label>
            Filter logic
            <input
              autoComplete="off"
              maxLength={140}
              spellCheck={false}
              placeholder="(1 OR 2) AND 3"
              value={p.logic ?? ''}
              onChange={(e) => update({ logic: e.target.value })}
            />
          </label>
          <small>
            Use each filter number once. Parentheses group filters. NOT runs first, then AND, then
            OR.
          </small>
          {!validLogic(p) && (
            <small role="alert">Check the numbers, operators and parentheses.</small>
          )}
          <button type="button" onClick={() => update({ logic: null, match: 'all' })}>
            Reset to all filters (AND)
          </button>
        </div>
      ) : (
        p.rules.length > 1 && (
          <div className="heading">
            <button type="button" onClick={group}>
              Group filters with AND, OR and NOT
            </button>
          </div>
        )
      )}
      {!custom && p.rules.filter((r) => !r.exclude).length > 1 && (
        <SearchSelect
          title="Combine included filters"
          value={p.match}
          choices={options({ all: 'All must match (AND)', any: 'At least one must match (OR)' })}
          onChange={(v) => update({ match: v as Plan['match'] })}
        />
      )}
      {p.rules.map((r, i) => (
        <section key={i} className="criterion">
          <div className="heading">
            {custom ? (
              <strong className="filter-index">{i + 1}</strong>
            ) : (
              <button
                type="button"
                className="toggle"
                aria-pressed={!!r.exclude}
                onClick={() => change(i, { ...r, exclude: !r.exclude })}
              >
                {r.exclude ? 'Exclude' : 'Include'}
              </button>
            )}
            <span>
              {r.kind === 'drug'
                ? 'Prescription history'
                : r.kind === 'lab'
                  ? 'Lab measurement'
                  : 'Diagnosis'}
            </span>
            <button
              type="button"
              aria-label={'Remove filter ' + (i + 1)}
              onClick={() =>
                update({
                  rules: p.rules.filter((_, j) => i !== j),
                  logic: custom && p.rules.length > 2 ? '' : null,
                })
              }
            >
              <Trash2 />
            </button>
          </div>
          {r.kind === 'diagnosis' && (
            <SearchSelect
              title="Diagnosis on any date"
              hint="Search diagnoses or codes"
              value={r.value}
              empty="Choose diagnosis"
              choices={d.diagnoses.map(([value, label]) => ({ value, label, code: value }))}
              onChange={(v) => change(i, { ...r, value: v })}
            />
          )}
          {r.kind === 'drug' && (
            <SearchSelect
              title="Prescribed at any time"
              hint="Search ingredients"
              value={r.value}
              empty="Choose ingredient"
              choices={drugs}
              onChange={(v) => change(i, { ...r, value: v })}
            />
          )}
          {r.kind === 'lab' && (
            <>
              <SearchSelect
                title="Measurement"
                hint="Search tests or codes"
                empty="Choose measurement"
                value={r.value ? r.value + '|' + r.unit : ''}
                choices={d.labs.map(([id, u, t]) => ({
                  value: id + '|' + u,
                  label: testName(id, t) + ' (' + u + ')',
                  code: id,
                  aliases: t,
                }))}
                onChange={(v) => {
                  const [value, unit] = v.split('|');
                  change(i, { ...r, value, unit, threshold: null, upper: null });
                }}
              />
              <SearchSelect
                title="Which readings count?"
                value={r.first ? 'first' : 'any'}
                choices={options({
                  any: 'Any qualifying reading',
                  first: 'First recorded day only',
                })}
                onChange={(v) => change(i, { ...r, first: v === 'first' })}
              />
              {r.first && (
                <small>
                  Find the earliest valid day in the dataset before checking timing or values. Any
                  reading on that day can qualify.
                </small>
              )}
              <div className="pair">
                <SearchSelect
                  title="Comparison"
                  value={r.op || 'exists'}
                  choices={options(ops)}
                  onChange={(v) =>
                    change(i, {
                      ...r,
                      op: v,
                      threshold: v === 'exists' ? null : r.threshold,
                      upper: v === 'between' ? r.upper : null,
                    })
                  }
                />
                {r.op && r.op !== 'exists' && (
                  <label>
                    {r.op === 'between' ? 'Lower bound' : 'Threshold'}{' '}
                    {r.unit && '(' + r.unit + ')'}
                    <input
                      required
                      type="number"
                      step="any"
                      value={r.threshold ?? ''}
                      onChange={(e) => change(i, { ...r, threshold: numeric(e.target.value) })}
                    />
                  </label>
                )}
              </div>
              {r.op === 'between' && (
                <label>
                  Upper bound {r.unit && '(' + r.unit + ')'}
                  <input
                    type="number"
                    step="any"
                    required
                    min={r.threshold ?? undefined}
                    value={r.upper ?? ''}
                    onChange={(e) => change(i, { ...r, upper: numeric(e.target.value) })}
                  />
                  {r.threshold != null && r.upper != null && r.upper < r.threshold && (
                    <small role="alert">Upper bound must be at least the lower bound.</small>
                  )}
                </label>
              )}
              {p.drug && (
                <div className="pair">
                  <SearchSelect
                    title="Timing"
                    choices={options(timing)}
                    value={r.timing || 'any'}
                    onChange={(v) =>
                      change(i, { ...r, timing: v, days: v === 'any' ? null : r.days })
                    }
                  />
                  {r.timing && r.timing !== 'any' && (
                    <label>
                      Within days
                      <input
                        type="number"
                        min={1}
                        max={36500}
                        placeholder="No limit"
                        value={r.days ?? ''}
                        onChange={(e) => change(i, { ...r, days: numeric(e.target.value) })}
                      />
                    </label>
                  )}
                </div>
              )}
            </>
          )}
        </section>
      ))}
      {p.rules.length < 8 && (
        <div className="add-rules">
          {(['diagnosis', 'drug', 'lab'] as const).map((k) => (
            <button type="button" key={k} onClick={() => add(k)}>
              <Plus />
              {k === 'drug' ? 'Medication' : cap(k)}
            </button>
          ))}
        </div>
      )}
      <small>
        {custom
          ? 'Use NOT to exclude a filter or group. Removing a filter resets the expression.'
          : 'Click Include to switch a filter to Exclude. Exclusions always apply.'}{' '}
        Age and timing use the first required prescription. Before and after skip the start day.
      </small>
    </div>
  );
}

export function Ask({ d, manual }: { d: Dashboard; manual: boolean }) {
  const { value: status } = useQuery<{ localModel: boolean }>('/api/ask/status');
  const [text, setText] = useState('');
  const [plan, setPlan] = useState<Plan | null>(manual ? blank : null);
  const [result, setResult] = useState<Result>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState('');
  const [assisted, setAssisted] = useState(false);
  const answer = useRef<HTMLDivElement>(null);
  const editor = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (result) answer.current?.scrollIntoView({ block: 'center' });
  }, [result]);
  const reviewing = !!plan && !manual;
  useEffect(() => {
    if (reviewing) editor.current?.scrollIntoView({ block: 'start' });
  }, [reviewing]);
  const edit = (next: Plan | null) => {
    setPlan(next);
    setResult(undefined);
    setError('');
  };
  async function interpret(question: string) {
    setText(question);
    edit(null);
    setBusy(true);
    try {
      const reply = await submit<Interpretation>('/api/ask', { question, assist: assisted });
      if (reply.plan) {
        setSource(reply.source);
        setPlan(reply.plan);
      } else setError(reply.detail || 'Try a simpler count question.');
    } catch {
      setError(
        'Could not interpret this question. Check the research service or open the builder.',
      );
    } finally {
      setBusy(false);
    }
  }
  async function run() {
    setBusy(true);
    setError('');
    try {
      setResult(await submit<Result>('/api/advanced', plan));
    } catch {
      setError('Check your selected terms, age range and time windows, then try again.');
    } finally {
      setBusy(false);
    }
  }
  const ready =
    plan &&
    (plan.drug || plan.rules.some((r) => !r.exclude)) &&
    validLogic(plan) &&
    plan.rules.every(
      (r) =>
        r.value &&
        (!r.op || r.op === 'exists' || r.threshold != null) &&
        (r.op !== 'between' || (r.upper != null && r.threshold != null && r.upper >= r.threshold)),
    );
  const terms = plan ? describe(plan, d) : [];
  return (
    <section className="wrap section ask">
      <div className="switcher">
        <a href="#ask" aria-current={!manual ? 'page' : undefined}>
          <Search />
          Ask Second Label
        </a>
        <a href="#builder" aria-current={manual ? 'page' : undefined}>
          <SlidersHorizontal />
          Advanced builder
        </a>
      </div>
      <div className="intro">
        <h1>{manual ? 'Build a cohort' : 'Ask Second Label'}</h1>
        <p>
          {manual
            ? 'Combine diagnoses, prescriptions and lab results to count distinct patients.'
            : 'Ask how many patients meet your criteria. Check the interpretation, adjust the filters, then run the study.'}
        </p>
      </div>
      {!manual && (
        <>
          <form
            className="card question"
            onSubmit={(e) => {
              e.preventDefault();
              if (text.trim().length >= 3 && !busy) interpret(text);
            }}
          >
            <textarea
              aria-label="Research question"
              placeholder={examples[0]}
              maxLength={500}
              disabled={busy}
              value={text}
              onChange={(e) => {
                setText(e.target.value);
                edit(null);
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
            />
            <div className="heading">
              <small>
                <LockKeyhole />
                Built-in parser · No API key needed
              </small>
              <button className="btn" disabled={busy || text.trim().length < 3}>
                {busy && !plan ? 'Reading…' : 'Review filters'} <ArrowRight />
              </button>
            </div>
            {status?.localModel && (
              <label className="check">
                <input
                  type="checkbox"
                  checked={assisted}
                  onChange={(e) => setAssisted(e.target.checked)}
                />
                If the parser needs help, send this question and the clinical vocabulary to my local
                model.
              </label>
            )}
          </form>
          {!plan && (
            <>
              <p className="scope">
                Use clinical terms only. Leave out names and identifiers. For age or timing, name
                the first medication.
              </p>
              {error && (
                <div className="ask-error" role="alert">
                  {error}{' '}
                  <a href="#builder">
                    Build manually <ArrowUpRight />
                  </a>
                </div>
              )}
              <h3>Try a question</h3>
              <div className="examples">
                {examples.map((q) => (
                  <button key={q} disabled={busy} onClick={() => interpret(q)}>
                    {q}
                    <ArrowUpRight />
                  </button>
                ))}
              </div>
            </>
          )}
        </>
      )}
      {plan && (
        <form
          ref={editor}
          className="columns"
          onSubmit={(e) => {
            e.preventDefault();
            if (ready && !busy) run();
          }}
        >
          <fieldset disabled={busy}>
            <Editor d={d} plan={plan} edit={edit} />
          </fieldset>
          <aside aria-live="polite">
            <div className="card review">
              <div className="eyebrow">
                <ShieldCheck />
                Review before running
              </div>
              {source === 'model' && (
                <p>Local model suggestion. Verify each rule against your question.</p>
              )}
              {terms.length ? (
                <ul>
                  {terms.map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              ) : (
                <p>Choose an ingredient or add your first filter to begin.</p>
              )}
              {(plan.rules.some((r) => r.exclude) || plan.logic?.toUpperCase().includes('NOT')) && (
                <p>Missing records do not prove a patient never had a condition or test.</p>
              )}
              {error && <p role="alert">{error}</p>}
              <button className="btn" disabled={!ready || busy}>
                {busy ? 'Counting…' : 'Run study'}
                <ArrowRight />
              </button>
            </div>
            {result && (
              <div className="card output" ref={answer}>
                {result.status === 'ok' ? (
                  <>
                    <strong>{fmt(result.patients)}</strong>
                    <h3>Matching patients</h3>
                    <p>Each person counts once across the imported synthetic records.</p>
                  </>
                ) : (
                  <>
                    <h3>Count withheld</h3>
                    <p>This answer could reveal a small group, alone or alongside other results.</p>
                  </>
                )}
              </div>
            )}
            <div className="note">
              <small>
                Counts below ten and unsafe nested comparisons are withheld. Only the reviewed rules
                go to the query engine.
              </small>
            </div>
          </aside>
        </form>
      )}
    </section>
  );
}
