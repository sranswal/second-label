import { SearchSelect } from './SearchSelect';
import { useState } from 'react';
import { ArrowRight, Pill, Search, ChevronRight, Info, Layers } from 'lucide-react';
import { Dashboard, Detail, fmt, cap, loadError, useQuery, Intro } from './shared';
export function Meds({ d, route }: { d: Dashboard; route: string[] }) {
  const [search, setSearch] = useState('');
  const shown = d.drugs.filter(([s]) => s.includes(search.trim().toLowerCase()));
  const name = d.drugs.find(([s]) => s === route[1])?.[0] || d.drugs[0]?.[0] || '';
  return (
    <section className="wrap section">
      <Intro label="Medication explorer" title="Medications">
        Find a prescribed ingredient and test how a hypothetical safety review changes when you
        narrow the formulation.
      </Intro>
      <div className="columns reverse">
        <div className="card list">
          <div className="search">
            <Search />
            <input
              aria-label="Search ingredients"
              value={search}
              placeholder="Search ingredients"
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className="heading">
            <small>Ingredients ({shown.length})</small>
            <small>Patients</small>
          </div>
          <div className="scroll">
            {shown.map(([s, n]) => (
              <a
                key={s}
                className={s === name ? 'selected' : ''}
                href={'#medications/' + encodeURIComponent(s)}
              >
                <span>{cap(s)}</span>
                {fmt(n)}
                <ChevronRight />
              </a>
            ))}
            {!shown.length && <p>No visible matches. Try another generic name.</p>}
          </div>
        </div>
        {name ? <Medication key={name} name={name} /> : <p>No publishable ingredients.</p>}
      </div>
      <p className="muted">
        <Info />
        Ingredient searches exclude unresolved labels. A prescription cannot confirm use or exposure
        to a particular batch.
      </p>
    </section>
  );
}
function Medication({ name }: { name: string }) {
  const { value: v, error } = useQuery<Detail>('/api/exposure', { ingredient: name });
  const [choice, choose] = useState('');
  if (error) return loadError();
  if (!v) return <p>Calculating exposure…</p>;
  if (!v.patients) return <p>Count withheld.</p>;
  const total = v.patients;
  const combinationOnly = v.split?.single ? total - v.split.single : null;
  const n = v.partners.find(([s]) => s === choice)?.[1] || total;
  return (
    <div className="card detail">
      <div className="eyebrow">
        <Pill />
        Active ingredient
      </div>
      <h2>{cap(name)}</h2>
      <p>{fmt(total)} patients received a prescription containing this ingredient.</p>
      {v.split && (
        <div className="parts">
          {[v.split.single, v.split.combo, v.split.both].map((num, i) => (
            <div key={i}>
              <strong>{fmt(num)}</strong>
              {['Single ingredient', 'Combination', 'Both groups'][i]}
            </div>
          ))}
        </div>
      )}
      {combinationOnly !== null && combinationOnly >= 10 ? (
        <div className="finding">
          <b>Who would a single-ingredient search miss?</b>
          <p>
            {fmt(combinationOnly)} patients ({((combinationOnly / total) * 100).toFixed(1)}%) had
            prescriptions for {name} only in combination products. Include these products when
            reviewing the ingredient across all formulations.
          </p>
        </div>
      ) : (
        <small>Groups can overlap. A dash means no count is shown.</small>
      )}
      <hr />
      <h3>
        <Layers />
        Impact simulator
      </h3>
      <p>
        Hypothetical scenario only. Which prescriptions would match a review of a specific
        combination?
      </p>
      <SearchSelect
        title="Also in the same product"
        hint="Search ingredients"
        empty="All formulations"
        value={choice}
        onChange={choose}
        choices={v.partners.map(([name]) => ({ value: name, label: cap(name) }))}
      />
      {!v.partners.length && <small>No reportable combination for this ingredient.</small>}
      <div className="heading">
        <h3>{fmt(n)} matching patients</h3>
        <span>{((100 * n) / total).toFixed(1)}%</span>
      </div>
      <div className="track">
        <i style={{ width: (100 * n) / total + '%' }} />
      </div>
      {choice && (
        <p>
          These patients were prescribed {name} and {choice} in the same product. Separate
          prescriptions for the two ingredients do not qualify.
        </p>
      )}
      <a
        className="textlink"
        href={'#studio/' + encodeURIComponent(name) + '/' + encodeURIComponent(choice)}
      >
        Refine in research studio <ArrowRight />
      </a>
    </div>
  );
}
