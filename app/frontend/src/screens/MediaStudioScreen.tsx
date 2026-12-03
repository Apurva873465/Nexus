/**
 * Media Studio — video & media engine status, encoding profiles,
 * detected capabilities, the render queue and the media tool runner.
 */

import { useState } from "react";

import { ToolRunner } from "../components/ToolRunner";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  JsonView,
  Spinner,
  Tabs,
  TextInput,
  useAsync,
  useToast,
  type AsyncState,
} from "../components/ui";
import { nexus } from "../lib/api";

type MediaTab = "overview" | "profiles" | "capabilities" | "renders" | "tools";

const TABS: { id: MediaTab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "profiles", label: "Profiles" },
  { id: "capabilities", label: "Capabilities" },
  { id: "renders", label: "Renders" },
  { id: "tools", label: "Tools" },
];

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function toList(value: unknown): unknown[] {
  if (Array.isArray(value)) return value;
  for (const candidate of Object.values(record(value))) {
    if (Array.isArray(candidate)) return candidate;
  }
  return [];
}

function hasList(value: unknown): boolean {
  return Array.isArray(value) || Object.values(record(value)).some(Array.isArray);
}

/** Renders a loose payload: a grid of cards when it contains a list, otherwise JSON. */
function LooseList({ value, emptyTitle }: { value: unknown; emptyTitle: string }) {
  if (value === null || value === undefined) return null;
  if (!hasList(value)) return <JsonView value={value} />;
  const items = toList(value);
  if (!items.length) return <EmptyState title={emptyTitle} />;
  return (
    <div className="grid grid--3">
      {items.map((raw, index) => {
        const obj = raw !== null && typeof raw === "object" ? (raw as Record<string, unknown>) : null;
        if (!obj) return <Card key={index} title={String(raw)} />;
        const title = obj.name ?? obj.id ?? obj.title ?? `Item ${index + 1}`;
        return (
          <Card key={index} title={String(title)}>
            <JsonView value={obj} />
          </Card>
        );
      })}
    </div>
  );
}

function DataPanel({ state, emptyTitle }: { state: AsyncState<Record<string, unknown>>; emptyTitle: string }) {
  if (state.loading) {
    return (
      <div className="row muted small">
        <Spinner /> Loading…
      </div>
    );
  }
  if (state.error) {
    return (
      <div className="small" style={{ color: "var(--danger)" }}>
        {state.error}
      </div>
    );
  }
  return <LooseList value={state.data} emptyTitle={emptyTitle} />;
}

function RendersTable({
  state,
  onCancel,
}: {
  state: AsyncState<Record<string, unknown>>;
  onCancel: (id: string) => void;
}) {
  if (state.loading) {
    return (
      <div className="row muted small">
        <Spinner /> Loading renders…
      </div>
    );
  }
  if (state.error) {
    return (
      <div className="small" style={{ color: "var(--danger)" }}>
        {state.error}
      </div>
    );
  }
  const rows = toList(state.data);
  if (!rows.length) {
    return <EmptyState title="No renders" hint="Queued and finished media renders will show up here." />;
  }
  return (
    <table className="table">
      <thead>
        <tr>
          <th>Job</th>
          <th>Status</th>
          <th style={{ textAlign: "right" }}>Actions</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((raw, index) => {
          const item = record(raw);
          const rawId = item.id ?? item.job_id ?? item.name;
          const jobId = rawId === null || rawId === undefined ? null : String(rawId);
          const statusValue = item.status ?? item.state;
          return (
            <tr key={jobId ?? index}>
              <td className="mono">{jobId ?? `Job ${index + 1}`}</td>
              <td>
                {statusValue === null || statusValue === undefined ? (
                  <span className="muted">—</span>
                ) : (
                  <Badge tone="info">{String(statusValue)}</Badge>
                )}
              </td>
              <td style={{ textAlign: "right" }}>
                {jobId ? (
                  <Button size="sm" variant="danger" onClick={() => onCancel(jobId)}>
                    Cancel
                  </Button>
                ) : null}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

export default function MediaStudioScreen() {
  const { notify } = useToast();
  const [tab, setTab] = useState<MediaTab>("overview");

  const status = useAsync(() => nexus.media.status(), []);
  const profiles = useAsync(() => nexus.media.profiles(), []);
  const capabilities = useAsync(() => nexus.media.capabilities(), []);
  const renders = useAsync(() => nexus.media.renders(), []);

  const [inspectPath, setInspectPath] = useState("");
  const [inspectResult, setInspectResult] = useState<Record<string, unknown> | null>(null);
  const [inspecting, setInspecting] = useState(false);

  const refreshAll = () => {
    status.reload();
    profiles.reload();
    capabilities.reload();
    renders.reload();
  };

  const runInspect = async () => {
    const value = inspectPath.trim();
    if (!value) {
      notify("Enter a workspace path to inspect", "error");
      return;
    }
    setInspecting(true);
    setInspectResult(null);
    try {
      const outcome = await nexus.media.inspect(value);
      setInspectResult(outcome);
      notify("Media inspection complete", "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setInspecting(false);
    }
  };

  const cancelRender = async (jobId: string) => {
    try {
      await nexus.media.cancel(jobId);
      notify(`Cancelled ${jobId}`, "success");
      renders.reload();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    }
  };

  return (
    <div className="screen">
      <div className="row-between">
        <div className="stack" style={{ gap: 2 }}>
          <span className="section-title">Media Studio</span>
          <span className="small muted">Video &amp; media engine, profiles, render queue and tools.</span>
        </div>
        <Button variant="ghost" size="sm" onClick={refreshAll}>
          Refresh
        </Button>
      </div>

      <Tabs tabs={TABS} value={tab} onChange={setTab} />

      {tab === "overview" ? (
        <div className="col">
          <Card
            title="Media engine"
            subtitle="Status of the media rendering backend"
            actions={
              <div className="row">
                <Badge tone={status.data?.enabled ? "success" : "default"}>
                  {status.data?.enabled ? "enabled" : "disabled"}
                </Badge>
                <Badge tone={status.data?.available ? "success" : "danger"}>
                  {status.data?.available ? "available" : "unavailable"}
                </Badge>
              </div>
            }
          >
            {status.loading ? (
              <div className="row muted small">
                <Spinner /> Loading status…
              </div>
            ) : status.error ? (
              <div className="small" style={{ color: "var(--danger)" }}>
                {status.error}
              </div>
            ) : (
              <JsonView value={status.data} />
            )}
          </Card>

          <Card title="Inspect a media file" subtitle="Read metadata for a file in the workspace">
            <div className="col" style={{ gap: 12 }}>
              <Field label="Workspace path" hint="e.g. outputs/videos/clip.mp4">
                <TextInput
                  value={inspectPath}
                  onChange={(e) => setInspectPath(e.target.value)}
                  placeholder="outputs/videos/clip.mp4"
                  spellCheck={false}
                />
              </Field>
              <div className="row">
                <Button variant="primary" onClick={runInspect} loading={inspecting}>
                  Inspect
                </Button>
              </div>
              {inspectResult ? <JsonView value={inspectResult} /> : null}
            </div>
          </Card>
        </div>
      ) : null}

      {tab === "profiles" ? (
        <Card title="Profiles" subtitle="Available media encoding profiles">
          <DataPanel state={profiles} emptyTitle="No media profiles" />
        </Card>
      ) : null}

      {tab === "capabilities" ? (
        <Card title="Capabilities" subtitle="Media features detected on this machine">
          <DataPanel state={capabilities} emptyTitle="No media capabilities" />
        </Card>
      ) : null}

      {tab === "renders" ? (
        <Card title="Renders" subtitle="Render jobs tracked by the media engine">
          <RendersTable state={renders} onCancel={cancelRender} />
        </Card>
      ) : null}

      {tab === "tools" ? <ToolRunner category="media" title="Media tools" /> : null}
    </div>
  );
}
