import { useState } from 'react';
import { ArrowRight, ArrowUpRight, ChevronRight, LockKeyhole } from 'lucide-react';
import { Dashboard, Result, fmt, cap, loadError, useQuery, Intro } from './shared';
const descriptions: Record<string, string> = {
  duplicate: 'Exact duplicates removed',
  open_death: 'No recorded death date',
  open_stop: 'No stop date recorded',
  stop_cleared: 'Invalid stop cleared, start retained',
  label_normalized: 'Product label standardized',
  code_recovery: 'Product restored from code',
  label_recovery: 'Product matched by approved name',
  approved_category: 'Approved category retained',
  text_redacted: 'Unapproved text value removed',
  unresolved_ingredient: 'Ingredient unresolved, excluded from ingredient searches',
  unit_converted: 'Converted g/dL to g/L',
  unit_alias: 'Unit spelling standardized',
  absolute_variant: 'Absolute measurement kept separate from indexed values',
  text_without_units: 'Text result without units',
  missing_encounter: 'Encounter absent, record retained',
  missing_reasoncode: 'No reason code',
  missing_reasondescription: 'No reason description',
};
export function Quality({ d }: { d: Dashboard }) {
  const [probe, run] = useState(false);
  return (
    <section className="wrap section">
      <Intro label="Import report" title="Data quality">
        Review how the engine handled {fmt(d.records)} source records. Expand a file for the rules
        applied during import.
      </Intro>
      <div className="columns">
        <div className="card quality">
          <div className="heading">
            <h3>Source file</h3>
            <small>Accepted / imported</small>
          </div>
          {Object.entries(d.quality).map(([file, f]) => (
            <details key={file} open={file === 'observations'}>
              <summary>
                <ChevronRight />
                {file}.csv{' '}
                <span>
                  {fmt(f.accepted)} / {fmt(f.rows)}
                </span>
              </summary>
              {Object.entries({ ...f.issues, ...f.flags }).map(([key, n]) => (
                <div className="heading" key={key}>
                  {descriptions[key] || cap(key.replaceAll('_', ' '))}
                  <b>{fmt(n)}</b>
                </div>
              ))}
            </details>
          ))}
          <p>
            Flags may overlap. A missing optional field does not disqualify a row. Small counts are
            withheld.
          </p>
        </div>
        <aside>
          <div className="card">
            <h3>
              <LockKeyhole />
              Privacy controls
            </h3>
            <p>
              Direct identifiers removed. Patient keys replaced with stable local pseudonyms.{' '}
              {d.shifted
                ? 'Dates shifted consistently within each patient.'
                : 'Date shifting disabled on this import.'}
            </p>
            <h3>Test count suppression</h3>
            <p>
              Send a query for an intentionally absent diagnosis. Even a zero count should be
              withheld.
            </p>
            {probe ? (
              <Probe />
            ) : (
              <button className="secondary" onClick={() => run(true)}>
                Run privacy check <ArrowRight />
              </button>
            )}
          </div>
          <div className="note">
            <a className="textlink" href="#privacy">
              Open the full Privacy Lab <ArrowUpRight />
            </a>
          </div>
        </aside>
      </div>
    </section>
  );
}
function Probe() {
  const { value, error } = useQuery<Result>('/count', { diagnosis: '__absent_test__' });
  return error ? (
    loadError()
  ) : (
    <strong role="status">
      {!value
        ? 'Testing…'
        : value.status === 'suppressed' && value.patients === undefined
          ? 'Passed · No count released'
          : 'Unexpected response'}
    </strong>
  );
}
