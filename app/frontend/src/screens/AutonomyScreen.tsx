/**
 * Autonomy screen (Phase 13).
 *
 * Surfaces the advanced autonomous-agent subsystem: the specialist roster,
 * multi-agent coordination, reusable workflows, background jobs, recurring
 * schedules, automatic error diagnosis, the skill marketplace and the optional
 * plugin / remote-access surface.
 */

import { useState } from "react";

import {
  Badge,
  Button,
  Card,
  Chip,
  EmptyState,
  Field,
  JsonView,
  Modal,
  Select,
  Spinner,
  Stat,
  Switch,
  Tabs,
  TextArea,
  TextInput,
  useAsync,
  useToast,
  type BadgeTone,
} from "../components/ui";
import { nexus } from "../lib/api";
import type {
  AutonomyStatus,
  CoordinationResult,
  Diagnosis,
  JobRecord,
  JobStatus,
  MarketplaceEntry,
  PluginInfo,
  ScheduleEntry,
} from "../lib/types";

type Tab =
  | "overview"
  | "coordinate"
  | "workflows"
  | "jobs"
  | "schedules"
  | "diagnose"
  | "marketplace"
  | "plugins";

const TABS: { id: Tab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "coordinate", label: "Coordinate" },
  { id: "workflows", label: "Workflows" },
  { id: "jobs", label: "Jobs" },
  { id: "schedules", label: "Schedules" },
  { id: "diagnose", label: "Diagnose" },
  { id: "marketplace", label: "Marketplace" },
  { id: "plugins", label: "Plugins & Remote" },
];

function jobTone(status: JobStatus): BadgeTone {
  switch (status) {
    case "completed":
      return "success";
    case "running":
    case "queued":
      return "info";
    case "failed":
      return "danger";
    case "cancelled":
      return "warning";
    default:
      return "default";
  }
}

function ErrorLine({ message }: { message: string }) {
  return (
    <div className="small" style={{ color: "var(--danger)" }}>
      {message}
    </div>
  );
}

// --------------------------------------------------------------------------
// overview
// --------------------------------------------------------------------------
function OverviewPanel({ status, onReload }: { status: AutonomyStatus; onReload: () => void }) {
  return (
    <Card
      title="Autonomy"
      subtitle="Specialists, workflows, jobs, schedules and remote access"
      actions={
        <Button size="sm" variant="ghost" onClick={onReload}>
          Reload
        </Button>
      }
    >
      <div className="row wrap" style={{ gap: 24, marginBottom: 16 }}>
        <Stat value={status.specialists.length} label="Specialists" />
        <Stat value={status.workflows.length} label="Workflows" />
        <Stat value={status.jobs} label="Jobs" />
        <Stat value={status.active_jobs} label="Active jobs" />
        <Stat value={status.schedules} label="Schedules" />
        <Stat value={status.bus_messages} label="Bus messages" />
      </div>

      <div className="row wrap" style={{ gap: 8, marginBottom: 16 }}>
        <Badge tone={status.scheduler_running ? "success" : "warning"}>
          Scheduler {status.scheduler_running ? "running" : "stopped"}
        </Badge>
        <Badge tone={status.remote.enabled ? "success" : "default"}>
          Remote {status.remote.enabled ? `${status.remote.host}:${status.remote.port}` : "off"}
        </Badge>
      </div>

      <div className="grid grid--2">
        {status.specialists.map((s) => (
          <Card key={s.role} title={s.name} subtitle={s.role}>
            <p className="small muted">{s.description}</p>
          </Card>
        ))}
      </div>
    </Card>
  );
}

// --------------------------------------------------------------------------
// coordinate
// --------------------------------------------------------------------------
function CoordinatePanel() {
  const { notify } = useToast();
  const [message, setMessage] = useState("");
  const [goal, setGoal] = useState("");
  const [running, setRunning] = useState(false);
  const [plan, setPlan] = useState<{ role: string; instruction: string }[] | null>(null);
  const [result, setResult] = useState<CoordinationResult | null>(null);

  const previewPlan = async () => {
    if (!message.trim()) return;
    try {
      const data = await nexus.autonomy.plan(message.trim());
      setPlan(data.delegations);
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    }
  };

  const run = async () => {
    if (!message.trim()) return;
    setRunning(true);
    setResult(null);
    try {
      const data = await nexus.autonomy.coordinate(message.trim(), goal.trim() || undefined);
      setResult(data);
      notify(`Coordination ${data.status}`, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="screen" style={{ padding: 0 }}>
      <Card title="Multi-agent coordination" subtitle="Delegate a request to specialist agents">
        <div className="col" style={{ gap: 12 }}>
          <Field label="Request">
            <TextArea
              rows={3}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="e.g. Research the market for solar panels then write a summary report"
            />
          </Field>
          <Field label="Goal (optional)">
            <TextInput value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="Override the derived goal" />
          </Field>
          <div className="row" style={{ gap: 8 }}>
            <Button variant="ghost" onClick={previewPlan} disabled={!message.trim() || running}>
              Preview plan
            </Button>
            <Button onClick={run} loading={running} disabled={!message.trim()}>
              Run coordination
            </Button>
          </div>

          {plan ? (
            <div className="stack" style={{ gap: 8 }}>
              <div className="small muted">Planned delegations ({plan.length})</div>
              <div className="row wrap" style={{ gap: 6 }}>
                {plan.map((d, i) => (
                  <Chip key={i}>
                    {d.role}: {d.instruction}
                  </Chip>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </Card>

      {result ? (
        <Card
          title="Result"
          subtitle={result.quality_summary}
          actions={<Badge tone={result.completed ? "success" : "warning"}>{result.status}</Badge>}
        >
          <div className="stack" style={{ gap: 12 }}>
            <pre className="code" style={{ whiteSpace: "pre-wrap" }}>{result.output}</pre>
            {result.results.map((r, i) => (
              <div key={i} className="card" style={{ padding: 12 }}>
                <div className="row-between">
                  <span style={{ fontWeight: 600 }}>
                    {r.role} · {r.status}
                  </span>
                  <span className="xs muted">{r.duration_ms.toFixed(0)} ms</span>
                </div>
                <p className="small muted" style={{ marginTop: 4 }}>
                  {r.instruction}
                </p>
                <pre className="code" style={{ whiteSpace: "pre-wrap", marginTop: 6 }}>{r.output}</pre>
                {r.error ? <ErrorLine message={r.error} /> : null}
              </div>
            ))}
          </div>
        </Card>
      ) : null}
    </div>
  );
}

// --------------------------------------------------------------------------
// workflows
// --------------------------------------------------------------------------
function WorkflowsPanel() {
  const { notify } = useToast();
  const workflows = useAsync(() => nexus.autonomy.workflows(), []);
  const list = workflows.data?.workflows ?? [];
  const [runningId, setRunningId] = useState<string | null>(null);
  const [report, setReport] = useState<{ id: string; value: unknown } | null>(null);

  const run = async (id: string) => {
    setRunningId(id);
    try {
      const data = await nexus.autonomy.runWorkflow(id);
      setReport({ id, value: data });
      notify(`Workflow '${id}' ${data.status}`, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setRunningId(null);
    }
  };

  const submit = async (id: string) => {
    try {
      const job = await nexus.autonomy.submitWorkflow(id, id);
      notify(`Queued job ${job.id}`, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    }
  };

  if (workflows.loading) return <Spinner />;
  if (workflows.error) return <ErrorLine message={workflows.error} />;

  return (
    <Card
      title="Workflows"
      subtitle={`${list.length} reusable pipelines`}
      actions={
        <Button size="sm" variant="ghost" onClick={workflows.reload}>
          Reload
        </Button>
      }
    >
      {list.length ? (
        <div className="grid grid--2">
          {list.map((wf) => (
            <Card
              key={wf.id}
              title={wf.name}
              subtitle={wf.id}
              actions={
                <div className="row" style={{ gap: 6 }}>
                  <Button size="sm" variant="ghost" onClick={() => void submit(wf.id)}>
                    Queue
                  </Button>
                  <Button size="sm" loading={runningId === wf.id} onClick={() => void run(wf.id)}>
                    Run
                  </Button>
                </div>
              }
            >
              <div className="stack" style={{ gap: 8 }}>
                {wf.description ? <p className="small muted">{wf.description}</p> : null}
                <div className="stack" style={{ gap: 4 }}>
                  {wf.steps.map((step) => (
                    <div key={step.id} className="small">
                      <Badge tone="info">{step.role}</Badge> {step.instruction}
                    </div>
                  ))}
                </div>
                {wf.tags.length ? (
                  <div className="row wrap" style={{ gap: 6 }}>
                    {wf.tags.map((tag) => (
                      <Chip key={tag}>{tag}</Chip>
                    ))}
                  </div>
                ) : null}
              </div>
            </Card>
          ))}
        </div>
      ) : (
        <EmptyState icon="🔀" title="No workflows" hint="Workflow templates appear here." />
      )}

      {report ? (
        <Modal
          title={`Run: ${report.id}`}
          width={640}
          onClose={() => setReport(null)}
          footer={<Button onClick={() => setReport(null)}>Close</Button>}
        >
          <JsonView value={report.value} />
        </Modal>
      ) : null}
    </Card>
  );
}

// --------------------------------------------------------------------------
// jobs
// --------------------------------------------------------------------------
function JobsPanel() {
  const { notify } = useToast();
  const jobs = useAsync(() => nexus.autonomy.jobs(), []);
  const list = jobs.data?.jobs ?? [];
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [detail, setDetail] = useState<JobRecord | null>(null);

  const refresh = () => jobs.reload();

  const cancel = async (id: string) => {
    setBusy(id);
    try {
      await nexus.autonomy.cancelJob(id);
      notify(`Cancelled ${id}`, "success");
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
    }
  };

  const remove = async (id: string) => {
    setBusy(id);
    try {
      await nexus.autonomy.deleteJob(id);
      notify(`Deleted ${id}`, "success");
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
    }
  };

  const submit = async () => {
    if (!message.trim()) return;
    try {
      const job = await nexus.autonomy.submitCoordination(message.trim());
      notify(`Queued ${job.id}`, "success");
      setMessage("");
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    }
  };

  return (
    <Card
      title="Background jobs"
      subtitle={`${list.length} tracked`}
      actions={
        <Button size="sm" variant="ghost" onClick={refresh}>
          Refresh
        </Button>
      }
    >
      <div className="row" style={{ gap: 8, marginBottom: 12 }}>
        <div className="grow">
          <TextInput
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder="Submit a coordination request as a background job"
            onKeyDown={(e) => {
              if (e.key === "Enter") void submit();
            }}
          />
        </div>
        <Button onClick={submit} disabled={!message.trim()}>
          Submit
        </Button>
      </div>

      {jobs.loading ? (
        <Spinner />
      ) : jobs.error ? (
        <ErrorLine message={jobs.error} />
      ) : list.length ? (
        <div className="stack" style={{ gap: 8 }}>
          {list.map((job) => (
            <div key={job.id} className="card" style={{ padding: 12 }}>
              <div className="row-between">
                <div className="row" style={{ gap: 8 }}>
                  <Badge tone={jobTone(job.status)}>{job.status}</Badge>
                  <span style={{ fontWeight: 600 }}>{job.label || job.kind}</span>
                  <Badge>{job.kind}</Badge>
                </div>
                <div className="row" style={{ gap: 6 }}>
                  <Button size="sm" variant="ghost" onClick={() => setDetail(job)}>
                    Details
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    loading={busy === job.id}
                    onClick={() => void cancel(job.id)}
                  >
                    Cancel
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    loading={busy === job.id}
                    onClick={() => void remove(job.id)}
                  >
                    Delete
                  </Button>
                </div>
              </div>
              {job.progress.length ? (
                <div className="xs muted" style={{ marginTop: 6 }}>
                  {job.progress[job.progress.length - 1]}
                </div>
              ) : null}
              {job.error ? <ErrorLine message={job.error} /> : null}
            </div>
          ))}
        </div>
      ) : (
        <EmptyState icon="⚙️" title="No jobs" hint="Submit a coordination or workflow job." />
      )}

      {detail ? (
        <Modal
          title={`Job ${detail.id}`}
          width={640}
          onClose={() => setDetail(null)}
          footer={<Button onClick={() => setDetail(null)}>Close</Button>}
        >
          <JsonView value={detail} />
        </Modal>
      ) : null}
    </Card>
  );
}

// --------------------------------------------------------------------------
// schedules
// --------------------------------------------------------------------------
function SchedulesPanel() {
  const { notify } = useToast();
  const schedules = useAsync(() => nexus.autonomy.schedules(), []);
  const workflows = useAsync(() => nexus.autonomy.workflows(), []);
  const list = schedules.data?.schedules ?? [];
  const wfList = workflows.data?.workflows ?? [];

  const [workflowId, setWorkflowId] = useState("");
  const [interval, setInterval] = useState("300");
  const [label, setLabel] = useState("");
  const [adding, setAdding] = useState(false);

  const refresh = () => schedules.reload();

  const add = async () => {
    const seconds = Number(interval);
    if (!workflowId || !Number.isFinite(seconds) || seconds <= 0) {
      notify("Pick a workflow and a positive interval", "error");
      return;
    }
    setAdding(true);
    try {
      await nexus.autonomy.addSchedule({
        workflow_id: workflowId,
        interval_seconds: seconds,
        label: label.trim(),
      });
      notify("Schedule added", "success");
      setLabel("");
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setAdding(false);
    }
  };

  const toggle = async (entry: ScheduleEntry) => {
    try {
      await nexus.autonomy.setScheduleEnabled(entry.id, !entry.enabled);
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    }
  };

  const remove = async (id: string) => {
    try {
      await nexus.autonomy.removeSchedule(id);
      notify("Schedule removed", "success");
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    }
  };

  return (
    <div className="screen" style={{ padding: 0 }}>
      <Card title="Add schedule" subtitle="Run a workflow on a recurring interval">
        <div className="row wrap" style={{ gap: 12, alignItems: "flex-end" }}>
          <div style={{ minWidth: 200 }}>
            <Field label="Workflow">
              <Select value={workflowId} onChange={(e) => setWorkflowId(e.target.value)}>
                <option value="">Select a workflow…</option>
                {wfList.map((wf) => (
                  <option key={wf.id} value={wf.id}>
                    {wf.name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <div style={{ width: 160 }}>
            <Field label="Interval (seconds)">
              <TextInput value={interval} onChange={(e) => setInterval(e.target.value)} />
            </Field>
          </div>
          <div className="grow">
            <Field label="Label (optional)">
              <TextInput value={label} onChange={(e) => setLabel(e.target.value)} />
            </Field>
          </div>
          <Button onClick={add} loading={adding}>
            Add
          </Button>
        </div>
      </Card>

      <Card
        title="Schedules"
        subtitle={`${list.length} configured`}
        actions={
          <Button size="sm" variant="ghost" onClick={refresh}>
            Refresh
          </Button>
        }
      >
        {schedules.loading ? (
          <Spinner />
        ) : schedules.error ? (
          <ErrorLine message={schedules.error} />
        ) : list.length ? (
          <div className="stack" style={{ gap: 8 }}>
            {list.map((entry) => (
              <div key={entry.id} className="card" style={{ padding: 12 }}>
                <div className="row-between">
                  <div className="row" style={{ gap: 8 }}>
                    <Badge tone={entry.enabled ? "success" : "warning"}>
                      {entry.enabled ? "enabled" : "paused"}
                    </Badge>
                    <span style={{ fontWeight: 600 }}>{entry.label || entry.workflow_id}</span>
                    <span className="xs muted">every {entry.interval_seconds}s · {entry.runs} runs</span>
                  </div>
                  <div className="row" style={{ gap: 10 }}>
                    <Switch checked={entry.enabled} onChange={() => void toggle(entry)} />
                    <Button size="sm" variant="danger" onClick={() => void remove(entry.id)}>
                      Remove
                    </Button>
                  </div>
                </div>
                {entry.next_run_at ? (
                  <div className="xs muted" style={{ marginTop: 6 }}>
                    next run: {entry.next_run_at}
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        ) : (
          <EmptyState icon="⏰" title="No schedules" hint="Add one above to run workflows automatically." />
        )}
      </Card>
    </div>
  );
}

// --------------------------------------------------------------------------
// diagnose
// --------------------------------------------------------------------------
function DiagnosePanel() {
  const { notify } = useToast();
  const [error, setError] = useState("");
  const [context, setContext] = useState("");
  const [running, setRunning] = useState(false);
  const [diagnosis, setDiagnosis] = useState<Diagnosis | null>(null);

  const run = async () => {
    if (!error.trim()) return;
    setRunning(true);
    try {
      const data = await nexus.autonomy.diagnose(error.trim(), context.trim());
      setDiagnosis(data);
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setRunning(false);
    }
  };

  return (
    <Card title="Automatic diagnosis" subtitle="Classify an error and suggest a fix (no model call)">
      <div className="col" style={{ gap: 12 }}>
        <Field label="Error output">
          <TextArea
            rows={4}
            value={error}
            onChange={(e) => setError(e.target.value)}
            placeholder="Paste a traceback or error message…"
          />
        </Field>
        <Field label="Context (optional)">
          <TextInput value={context} onChange={(e) => setContext(e.target.value)} />
        </Field>
        <div className="row">
          <Button onClick={run} loading={running} disabled={!error.trim()}>
            Diagnose
          </Button>
        </div>

        {diagnosis ? (
          <div className="stack" style={{ gap: 8 }}>
            <div className="row wrap" style={{ gap: 8 }}>
              <Badge tone="accent">{diagnosis.category}</Badge>
              <Badge>confidence {(diagnosis.confidence * 100).toFixed(0)}%</Badge>
            </div>
            <div style={{ fontWeight: 600 }}>{diagnosis.summary}</div>
            {diagnosis.likely_cause ? (
              <p className="small">
                <span className="muted">Likely cause: </span>
                {diagnosis.likely_cause}
              </p>
            ) : null}
            {diagnosis.suggested_fix ? (
              <p className="small">
                <span className="muted">Suggested fix: </span>
                {diagnosis.suggested_fix}
              </p>
            ) : null}
            {diagnosis.evidence.length ? (
              <div className="row wrap" style={{ gap: 6 }}>
                {diagnosis.evidence.map((item, i) => (
                  <Chip key={i}>{item}</Chip>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </Card>
  );
}

// --------------------------------------------------------------------------
// marketplace
// --------------------------------------------------------------------------
function MarketplacePanel() {
  const { notify } = useToast();
  const catalog = useAsync(() => nexus.autonomy.marketplace(), []);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<MarketplaceEntry[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [removeFor, setRemoveFor] = useState<MarketplaceEntry | null>(null);

  const list = results ?? catalog.data?.skills ?? [];
  const refresh = () => {
    setResults(null);
    catalog.reload();
  };

  const search = async () => {
    try {
      const data = await nexus.autonomy.marketplaceSearch(query.trim());
      setResults(data.skills);
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    }
  };

  const install = async (entry: MarketplaceEntry) => {
    setBusy(entry.id);
    try {
      await nexus.autonomy.installSkill(entry.id);
      notify(`Installed ${entry.name}`, "success");
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
    }
  };

  const confirmRemove = async () => {
    if (!removeFor) return;
    setBusy(removeFor.id);
    try {
      await nexus.autonomy.removeSkill(removeFor.id);
      notify(`Removed ${removeFor.name}`, "success");
      refresh();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
      setRemoveFor(null);
    }
  };

  return (
    <>
      <Card
        title="Skill marketplace"
        subtitle="Browse and install skills from the local catalog"
        actions={
          <Button size="sm" variant="ghost" onClick={refresh}>
            Reset
          </Button>
        }
      >
        <div className="row" style={{ gap: 8, marginBottom: 12 }}>
          <div className="grow">
            <TextInput
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search the catalog"
              onKeyDown={(e) => {
                if (e.key === "Enter") void search();
              }}
            />
          </div>
          <Button onClick={search} disabled={!query.trim()}>
            Search
          </Button>
        </div>

        {catalog.loading ? (
          <Spinner />
        ) : catalog.error ? (
          <ErrorLine message={catalog.error} />
        ) : list.length ? (
          <div className="grid grid--2">
            {list.map((entry) => (
              <Card
                key={entry.id}
                title={entry.name}
                subtitle={entry.id}
                actions={
                  entry.installed ? (
                    <Button size="sm" variant="danger" onClick={() => setRemoveFor(entry)}>
                      Uninstall
                    </Button>
                  ) : (
                    <Button size="sm" loading={busy === entry.id} onClick={() => void install(entry)}>
                      Install
                    </Button>
                  )
                }
              >
                <div className="stack" style={{ gap: 8 }}>
                  {entry.description ? <p className="small muted">{entry.description}</p> : null}
                  <div className="row wrap" style={{ gap: 6 }}>
                    {entry.version ? <Badge tone="info">v{entry.version}</Badge> : null}
                    {entry.installed ? <Badge tone="success">installed</Badge> : null}
                    {entry.tags.map((tag) => (
                      <Chip key={tag}>{tag}</Chip>
                    ))}
                  </div>
                </div>
              </Card>
            ))}
          </div>
        ) : (
          <EmptyState icon="🛍️" title="No catalog skills" hint="Populate the skill catalog to install skills." />
        )}
      </Card>

      {removeFor ? (
        <Modal
          title="Uninstall skill"
          width={440}
          onClose={() => setRemoveFor(null)}
          footer={
            <>
              <Button onClick={() => setRemoveFor(null)}>Cancel</Button>
              <Button variant="danger" loading={busy === removeFor.id} onClick={confirmRemove}>
                Uninstall
              </Button>
            </>
          }
        >
          <p className="small">
            Remove <strong>{removeFor.name}</strong> from the skills directory? This cannot be undone.
          </p>
        </Modal>
      ) : null}
    </>
  );
}

// --------------------------------------------------------------------------
// plugins & remote
// --------------------------------------------------------------------------
function PluginsPanel() {
  const { notify } = useToast();
  const plugins = useAsync(() => nexus.autonomy.plugins(), []);
  const remote = useAsync(() => nexus.autonomy.remote(), []);
  const list = plugins.data?.plugins ?? [];
  const allowed = plugins.data?.allowed ?? false;
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const data = await nexus.autonomy.loadPlugins();
      notify(`Loaded ${data.count} plugin(s)`, "success");
      plugins.reload();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="screen" style={{ padding: 0 }}>
      <Card
        title="Plugins"
        subtitle={`${list.length} discovered`}
        actions={
          <div className="row" style={{ gap: 6 }}>
            <Button size="sm" variant="ghost" onClick={plugins.reload}>
              Reload
            </Button>
            <Button size="sm" loading={loading} disabled={!allowed} onClick={load}>
              Load plugins
            </Button>
          </div>
        }
      >
        <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
          <Badge tone={allowed ? "success" : "warning"}>
            {allowed ? "plugin ecosystem enabled" : "plugin ecosystem disabled"}
          </Badge>
        </div>
        {plugins.loading ? (
          <Spinner />
        ) : plugins.error ? (
          <ErrorLine message={plugins.error} />
        ) : list.length ? (
          <div className="stack" style={{ gap: 8 }}>
            {list.map((plugin: PluginInfo) => (
              <div key={plugin.name} className="card" style={{ padding: 12 }}>
                <div className="row-between">
                  <span style={{ fontWeight: 600 }}>{plugin.name}</span>
                  <Badge tone={plugin.loaded ? "success" : "default"}>
                    {plugin.loaded ? "loaded" : "not loaded"}
                  </Badge>
                </div>
                {plugin.description ? <p className="small muted">{plugin.description}</p> : null}
                {plugin.error ? <ErrorLine message={plugin.error} /> : null}
              </div>
            ))}
          </div>
        ) : (
          <EmptyState icon="🧩" title="No plugins" hint="Drop plugin modules into the plugins directory." />
        )}
      </Card>

      <Card title="Remote access" subtitle="Optional networked access (off by default)">
        {remote.loading ? (
          <Spinner />
        ) : remote.error ? (
          <ErrorLine message={remote.error} />
        ) : remote.data ? (
          <div className="stack" style={{ gap: 8 }}>
            <div className="row wrap" style={{ gap: 8 }}>
              <Badge tone={remote.data.enabled ? "success" : "default"}>
                {remote.data.enabled ? "enabled" : "disabled"}
              </Badge>
              {remote.data.enabled ? (
                <Badge tone="info">
                  {remote.data.host}:{remote.data.port}
                </Badge>
              ) : null}
              <Badge tone={remote.data.token_required ? "warning" : "default"}>
                {remote.data.token_required ? "token required" : "no token"}
              </Badge>
            </div>
            {remote.data.note ? <p className="small muted">{remote.data.note}</p> : null}
          </div>
        ) : null}
      </Card>
    </div>
  );
}

// --------------------------------------------------------------------------
// screen
// --------------------------------------------------------------------------
export default function AutonomyScreen() {
  const [tab, setTab] = useState<Tab>("overview");
  const status = useAsync(() => nexus.autonomy.status(), []);

  if (status.loading) {
    return (
      <div className="screen">
        <Card title="Autonomy">
          <Spinner />
        </Card>
      </div>
    );
  }

  if (status.error) {
    return (
      <div className="screen">
        <Card title="Autonomy">
          <ErrorLine message={status.error} />
        </Card>
      </div>
    );
  }

  if (!status.data?.enabled) {
    return (
      <div className="screen">
        <Card title="Autonomy">
          <EmptyState
            icon="🤖"
            title="Autonomy is disabled"
            hint="Enable NEXUS_AUTONOMY_ENABLED to use multi-agent coordination."
          />
        </Card>
      </div>
    );
  }

  return (
    <div className="screen">
      <Tabs tabs={TABS} value={tab} onChange={setTab} />
      {tab === "overview" ? <OverviewPanel status={status.data} onReload={status.reload} /> : null}
      {tab === "coordinate" ? <CoordinatePanel /> : null}
      {tab === "workflows" ? <WorkflowsPanel /> : null}
      {tab === "jobs" ? <JobsPanel /> : null}
      {tab === "schedules" ? <SchedulesPanel /> : null}
      {tab === "diagnose" ? <DiagnosePanel /> : null}
      {tab === "marketplace" ? <MarketplacePanel /> : null}
      {tab === "plugins" ? <PluginsPanel /> : null}
    </div>
  );
}
