import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Database,
  FileText,
  Gauge,
  Info,
  ShieldCheck,
  Target,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Card, EmptyState, Note, SectionHeader, Spinner, Stat } from "../components/ui";
import { useSystem } from "../hooks/useSystem";
import { api, errorMessage, humaniseLabel } from "../lib/api";
import type { EvaluationResponse } from "../lib/types";

const EXPERIMENTS = [
  { key: "runtime_benchmark", title: "Runtime benchmark", icon: Gauge },
  { key: "lowlight_benchmark", title: "Low-light benchmark", icon: Activity },
  { key: "recognition_eval", title: "Recognition & signer generalisation", icon: Target },
  { key: "integration_eval", title: "End-to-end integration", icon: CheckCircle2 },
] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "number") {
    if (Number.isInteger(value)) return String(value);
    return Number(value.toFixed(4)).toString();
  }
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (typeof value === "string") return value;
  const serialised = JSON.stringify(value);
  return serialised.length > 90 ? `${serialised.slice(0, 87)}…` : serialised;
}

function KeyValueGrid({ entries }: { entries: [string, unknown][] }) {
  if (!entries.length) return null;
  return (
    <dl className="kv-grid">
      {entries.map(([key, value]) => (
        <div key={key}>
          <dt>{humaniseLabel(key)}</dt>
          <dd className={typeof value === "number" ? "mono" : undefined}>{formatValue(value)}</dd>
        </div>
      ))}
    </dl>
  );
}

function DataTable({ rows }: { rows: Record<string, unknown>[] }) {
  const columns = Array.from(
    rows.reduce((set, row) => {
      Object.keys(row).forEach((key) => {
        if (!isRecord(row[key]) && !Array.isArray(row[key])) set.add(key);
      });
      return set;
    }, new Set<string>()),
  ).slice(0, 10);

  if (!columns.length) {
    return <pre className="json-block">{JSON.stringify(rows, null, 2)}</pre>;
  }

  return (
    <div className="table-wrap">
      <table className="table table--compact">
        <thead>
          <tr>
            {columns.map((column) => (
              <th scope="col" key={column}>
                {humaniseLabel(column)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index}>
              {columns.map((column) => (
                <td key={column} className={typeof row[column] === "number" ? "mono small" : "small"}>
                  {formatValue(row[column])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ResultView({ data }: { data: unknown }) {
  if (Array.isArray(data)) {
    const rows = data.filter(isRecord);
    if (rows.length) return <DataTable rows={rows} />;
    return <pre className="json-block">{JSON.stringify(data, null, 2)}</pre>;
  }

  if (!isRecord(data)) {
    return <pre className="json-block">{JSON.stringify(data, null, 2)}</pre>;
  }

  const scalarEntries = Object.entries(data).filter(
    ([, value]) => !isRecord(value) && !Array.isArray(value),
  );
  const nestedEntries = Object.entries(data).filter(
    ([, value]) => isRecord(value) && Object.values(value).some((inner) => !isRecord(inner) && !Array.isArray(inner)),
  );
  const tableEntries = Object.entries(data).filter(
    ([, value]) =>
      Array.isArray(value) &&
      value.length > 0 &&
      value.every(isRecord),
  ) as [string, Record<string, unknown>[]][];

  return (
    <div className="stack-sm">
      <KeyValueGrid entries={scalarEntries} />
      {nestedEntries.map(([key, value]) => (
        <div key={key}>
          <h4 className="result-subhead">{humaniseLabel(key)}</h4>
          <KeyValueGrid
            entries={Object.entries(value as Record<string, unknown>).filter(
              ([, inner]) => !isRecord(inner) && !Array.isArray(inner),
            )}
          />
        </div>
      ))}
      {tableEntries.map(([key, rows]) => (
        <div key={key}>
          <h4 className="result-subhead">{humaniseLabel(key)}</h4>
          <DataTable rows={rows} />
        </div>
      ))}
      <details className="raw-json">
        <summary>Raw JSON</summary>
        <pre className="json-block">{JSON.stringify(data, null, 2)}</pre>
      </details>
    </div>
  );
}

export function Performance() {
  const { health, vocabulary } = useSystem();
  const [evaluation, setEvaluation] = useState<EvaluationResponse | null>(null);
  const [log, setLog] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.evaluation(), api.experimentLog()])
      .then(([results, experimentLog]) => {
        if (cancelled) return;
        setEvaluation(results);
        setLog(experimentLog);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const recognizer = vocabulary?.recognizer;
  const measured = evaluation
    ? EXPERIMENTS.filter((experiment) => Boolean(evaluation.results[experiment.key]?.data)).length
    : 0;
  const notRun = evaluation?.not_run.length ?? EXPERIMENTS.length;
  const experimentLog = log as { experiments?: unknown[] } | null;
  const hasExperimentLog = Boolean(
    experimentLog && Array.isArray(experimentLog.experiments) && experimentLog.experiments.length > 0,
  );

  return (
    <div className="stack">
      <Note tone="warn" title="Measured values only">
        This page reads JSON files written by the evaluation scripts. It never fills missing
        experiments with invented numbers. “Not run” means the experiment has not been executed on
        the current dataset and hardware.
      </Note>

      <div className="grid grid-4">
        <Stat label="Experiments measured" value={loading ? "—" : measured} hint="Out of four planned" icon={FileText} tone={measured ? "ok" : "warn"} />
        <Stat label="Not run" value={loading ? "—" : notRun} hint="Reported honestly, not estimated" icon={AlertTriangle} tone={notRun ? "warn" : "ok"} />
        <Stat label="Enrolled labels" value={recognizer?.labels.length ?? 0} hint={`${vocabulary?.samples ?? 0} template samples`} icon={Database} />
        <Stat label="Feature vector" value="165-D" hint="Pose + both hands, shoulder-normalised" icon={Cpu} />
      </div>

      {error ? (
        <Note tone="bad" title="Evaluation endpoint failed">
          {error}. Run the backend and reload this page.
        </Note>
      ) : null}

      {loading ? (
        <div className="center-pad">
          <Spinner label="Reading evaluation results…" />
        </div>
      ) : evaluation ? (
        <>
          <div className="grid grid-2">
            {EXPERIMENTS.map((experiment) => {
              const Icon = experiment.icon;
              const entry = evaluation.results[experiment.key];
              const hasData = Boolean(entry?.data);
              return (
                <Card key={experiment.key}>
                  <SectionHeader
                    title={experiment.title}
                    subtitle={entry?.description ?? "Planned experiment"}
                    icon={Icon}
                    action={
                      <Badge tone={hasData ? "ok" : "warn"}>
                        {hasData ? "Measured" : "Not run"}
                      </Badge>
                    }
                  />
                  {entry?.error ? (
                    <Note tone="bad" title="Result file unreadable">
                      {entry.error}
                    </Note>
                  ) : hasData ? (
                    <ResultView data={entry.data} />
                  ) : (
                    <EmptyState icon={Info} title="No measured result yet">
                      This result file does not exist in <code>{evaluation.results_dir}</code>. The
                      UI shows an empty state instead of a placeholder score.
                    </EmptyState>
                  )}
                </Card>
              );
            })}
          </div>

          <div className="grid grid-2">
            <Card>
              <SectionHeader
                title="Recognition configuration"
                subtitle="Every threshold below is a configurable parameter, not a learned probability."
                icon={Target}
              />
              {recognizer ? (
                <div className="stack-sm">
                  <dl className="kv-grid">
                    <div>
                      <dt>Recogniser</dt>
                      <dd>{humaniseLabel(recognizer.kind)}</dd>
                    </div>
                    <div>
                      <dt>Max DTW distance</dt>
                      <dd className="mono">{recognizer.max_distance}</dd>
                    </div>
                    <div>
                      <dt>Minimum margin</dt>
                      <dd className="mono">{recognizer.min_margin}</dd>
                    </div>
                    <div>
                      <dt>Samples</dt>
                      <dd className="mono">{recognizer.samples}</dd>
                    </div>
                    <div>
                      <dt>Labels</dt>
                      <dd className="mono">{recognizer.labels.length}</dd>
                    </div>
                    <div>
                      <dt>Calibrated scores</dt>
                      <dd>
                        <Badge tone="warn">No</Badge>
                      </dd>
                    </div>
                  </dl>
                  <p className="muted small">{recognizer.note}</p>
                  {recognizer.labels.length ? (
                    <div className="gloss-row">
                      {recognizer.labels.map((label) => (
                        <span className="gloss gloss--small" key={label}>
                          {humaniseLabel(label)}
                        </span>
                      ))}
                    </div>
                  ) : (
                    <Note tone="warn">
                      No labels are enrolled. Accuracy cannot be measured until templates exist.
                    </Note>
                  )}
                </div>
              ) : (
                <p className="muted small">Waiting for vocabulary information.</p>
              )}
            </Card>

            <Card>
              <SectionHeader
                title="What is measured — and what is not"
                subtitle="The protocol the project intends to report, with current status."
                icon={ShieldCheck}
              />
              <ul className="protocol-list">
                <li>
                  <div>
                    <strong>Top-1 sign accuracy</strong>
                    <small>Correct accepted sign divided by all evaluated segments.</small>
                  </div>
                  <Badge tone="warn">Pending data</Badge>
                </li>
                <li>
                  <div>
                    <strong>Macro F1</strong>
                    <small>Balanced across labels so frequent signs do not hide weak ones.</small>
                  </div>
                  <Badge tone="warn">Pending data</Badge>
                </li>
                <li>
                  <div>
                    <strong>Signer-held-out accuracy</strong>
                    <small>Evaluate on signers excluded from enrolment; this is the honest generalisation test.</small>
                  </div>
                  <Badge tone="warn">Pending data</Badge>
                </li>
                <li>
                  <div>
                    <strong>False-accept rate</strong>
                    <small>Unknown signs wrongly accepted under the distance and margin rules.</small>
                  </div>
                  <Badge tone="warn">Pending data</Badge>
                </li>
                <li>
                  <div>
                    <strong>Latency & low-light gain</strong>
                    <small>Per-frame milliseconds, brightness lift and downstream landmark stability.</small>
                  </div>
                  <Badge tone="warn">Pending data</Badge>
                </li>
              </ul>
              <p className="muted small">
                The current build has no genuine webcam/signing recordings in the repository. Until
                the team enrols signs or imports a licensed ISL dataset, these numbers must stay
                unmeasured. Fabricating them would make the evaluation worthless.
              </p>
            </Card>
          </div>

          <Card>
            <SectionHeader
              title="Environment"
              subtitle="Context for interpreting any runtime number."
              icon={Cpu}
              action={<Badge tone="neutral">{health?.version ? `v${health.version}` : "API"}</Badge>}
            />
            <dl className="kv-grid">
              <div>
                <dt>Platform</dt>
                <dd>Windows 11 · Python 3.14 · Node 24</dd>
              </div>
              <div>
                <dt>CPU</dt>
                <dd>Intel Core i5-13450HX</dd>
              </div>
              <div>
                <dt>Memory</dt>
                <dd>16 GB</dd>
              </div>
              <div>
                <dt>GPU</dt>
                <dd>NVIDIA RTX 3050 6 GB (not required by the baseline)</dd>
              </div>
              <div>
                <dt>MediaPipe</dt>
                <dd className="mono">{String(health?.components.mediapipe_model.version ?? "—")}</dd>
              </div>
              <div>
                <dt>Recognition kind</dt>
                <dd>{health?.components.recognizer.kind ?? "dtw-template"}</dd>
              </div>
            </dl>
            <Note tone="info" title="Hardware claims">
              The hardware above is the target laptop. Runtime results are only meaningful when the
              benchmark script is run on it; this page does not copy numbers from another machine.
            </Note>
          </Card>

          {hasExperimentLog ? (
            <Card>
              <SectionHeader
                title="Experiment log"
                subtitle="Chronological notes written by scripts and maintainers."
                icon={FileText}
              />
              <ResultView data={log} />
            </Card>
          ) : null}
        </>
      ) : null}

      <Note tone="info" title="How to produce real results">
        Run the evaluation scripts after enrolling signs (or preparing a licensed dataset):
        <code>python scripts/run_benchmarks.py</code> and{" "}
        <code>python scripts/evaluate_recognition.py</code>. Results are written to{" "}
        <code>experiments/results/</code> and appear here automatically on refresh.
      </Note>
    </div>
  );
}
