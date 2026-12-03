/**
 * Image Studio — image generation & editing engine status, profiles,
 * detected capabilities and the image tool runner.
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
import { fileUrl, nexus } from "../lib/api";

type ImageTab = "overview" | "profiles" | "capabilities" | "tools";

const TABS: { id: ImageTab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "profiles", label: "Profiles" },
  { id: "capabilities", label: "Capabilities" },
  { id: "tools", label: "Tools" },
];

const IMAGE_EXT = /\.(png|jpe?g|gif|webp|bmp|svg)$/i;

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

export default function ImageStudioScreen() {
  const { notify } = useToast();
  const [tab, setTab] = useState<ImageTab>("overview");

  const status = useAsync(() => nexus.images.status(), []);
  const profiles = useAsync(() => nexus.images.profiles(), []);
  const capabilities = useAsync(() => nexus.images.capabilities(), []);

  const [inspectPath, setInspectPath] = useState("");
  const [inspectedPath, setInspectedPath] = useState("");
  const [inspectResult, setInspectResult] = useState<Record<string, unknown> | null>(null);
  const [inspecting, setInspecting] = useState(false);

  const refreshAll = () => {
    status.reload();
    profiles.reload();
    capabilities.reload();
  };

  const runInspect = async () => {
    const value = inspectPath.trim();
    if (!value) {
      notify("Enter a workspace path to inspect", "error");
      return;
    }
    setInspecting(true);
    setInspectResult(null);
    setInspectedPath("");
    try {
      const outcome = await nexus.images.inspect(value);
      setInspectResult(outcome);
      setInspectedPath(value);
      notify("Image inspection complete", "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setInspecting(false);
    }
  };

  return (
    <div className="screen">
      <div className="row-between">
        <div className="stack" style={{ gap: 2 }}>
          <span className="section-title">Image Studio</span>
          <span className="small muted">Image generation &amp; editing engine, profiles and tools.</span>
        </div>
        <Button variant="ghost" size="sm" onClick={refreshAll}>
          Refresh
        </Button>
      </div>

      <Tabs tabs={TABS} value={tab} onChange={setTab} />

      {tab === "overview" ? (
        <div className="col">
          <Card
            title="Image engine"
            subtitle="Status of the image generation backend"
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

          <Card title="Inspect an image" subtitle="Read metadata for a file in the workspace">
            <div className="col" style={{ gap: 12 }}>
              <Field label="Workspace path" hint="e.g. outputs/images/hero.png">
                <TextInput
                  value={inspectPath}
                  onChange={(e) => setInspectPath(e.target.value)}
                  placeholder="outputs/images/hero.png"
                  spellCheck={false}
                />
              </Field>
              <div className="row">
                <Button variant="primary" onClick={runInspect} loading={inspecting}>
                  Inspect
                </Button>
              </div>
              {inspectResult ? (
                <div className="col" style={{ gap: 12 }}>
                  <JsonView value={inspectResult} />
                  {IMAGE_EXT.test(inspectedPath) ? (
                    <img
                      src={fileUrl(inspectedPath)}
                      alt={inspectedPath}
                      style={{ maxWidth: 320, borderRadius: 10 }}
                    />
                  ) : null}
                </div>
              ) : null}
            </div>
          </Card>
        </div>
      ) : null}

      {tab === "profiles" ? (
        <Card title="Profiles" subtitle="Available image generation profiles">
          <DataPanel state={profiles} emptyTitle="No image profiles" />
        </Card>
      ) : null}

      {tab === "capabilities" ? (
        <Card title="Capabilities" subtitle="Image features detected on this machine">
          <DataPanel state={capabilities} emptyTitle="No image capabilities" />
        </Card>
      ) : null}

      {tab === "tools" ? <ToolRunner category="image" title="Image tools" /> : null}
    </div>
  );
}
