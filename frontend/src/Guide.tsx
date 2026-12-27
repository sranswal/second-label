import { ArrowRight, ArrowLeft } from 'lucide-react';
import { Dashboard, Intro } from './shared';
export function Guide({ d }: { d: Dashboard }) {
  return (
    <section className="wrap section guide">
      <Intro label="Second Label" title="Methodology">
        How to interpret the results, where the data comes from, and what this release can tell you.
      </Intro>
      <article>
        <h2>Source and scope</h2>
        <p>
          The four synthetic files come from the{' '}
          <a href="https://registry.opendata.aws/synthea-coherent-data/">MITRE Coherent Data Set</a>{' '}
          under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>. We standardize
          labels and units, remove exact repeats, and track rejected rows privately. All counts
          describe this dataset alone.
        </p>
        <h2>Reproduce the featured study</h2>
        <p>
          Select diabetes (SNOMED 44054006) at any time and metformin. Require age 18 or older on
          the earliest prescription date. Count a patient once if an HbA1c measurement (LOINC
          4548-4) is strictly above 5.7% on a later calendar day. Same-day results and exactly 5.7%
          do not qualify.
        </p>
        <a href="#studio" className="textlink">
          Run this study <ArrowRight />
        </a>
        <h2>Interpret medication exposure</h2>
        <p>
          Products are grouped by generic ingredient using their descriptions. A combination
          requires both ingredients in the same product. Missing mappings can understate coverage.
          These results measure prescribing history, not consumption, treatment effects or medical
          risk.
        </p>
        <h2>Privacy and limits</h2>
        <p>
          Only patient counts of ten or more are returned.{' '}
          {d.shifted
            ? 'Dates use a consistent offset per patient, preserving event order.'
            : 'This import retains original calendar dates.'}{' '}
          The local service also checks previously released cohorts. It hides nested groups whose
          difference would reveal fewer than ten people. This history resets when the server
          restarts. More complex comparisons may still reveal information. Use only synthetic
          records.
        </p>
        <a href="#privacy" className="textlink">
          Run the privacy checks <ArrowRight />
        </a>
        <h2>What comes next</h2>
        <p>
          Planned work includes comparing official regulatory notices across countries, matching
          packaging to formulations, and preparing questions for clinicians. The simulator does not
          report actual restrictions or recommend treatment changes.
        </p>
        <a className="textlink" href="#overview">
          <ArrowLeft />
          Back to overview
        </a>
      </article>
    </section>
  );
}
