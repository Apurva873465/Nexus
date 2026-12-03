/**
 * Documents — document generation engine status, available templates,
 * a file inspector and the document tool runner.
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
} from "../components/ui";
import { nexus } from "../lib/api";

type DocumentTab = "overview" | "templates" | "inspect" | "tools";

const TABS: { id: DocumentTab; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "templates", label: "Templates" },
  { id: "inspect", label: "Inspect" },
  { id: "tools", label: "Tools" },
];

export default function DocumentsScreen() {
  const { notify } = useToast();
  const [tab, setTab] = useState<DocumentTab>("overview");

  const status = useAsync(() => nexus.documents.status(), []);
  const templates = useAsync(() => nexus.documents.templates(), []);

  const [inspectPath, setInspectPath] = useState("");
  const [inspectResult, setInspectResult] = useState<Record<string, unknown> | null>(null);
  const [inspecting, setInspecting] = useState(false);

  const refreshAll = () => {
    status.reload();
    templates.reload();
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
      const outcome = await nexus.documents.inspect(value);
      setInspectResult(outcome);
      notify("Document inspection complete", "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setInspecting(false);
    }
  };

  const templateItems = templates.data?.templates ?? [];

  return (
    <div className="screen">
      <div className="row-between">
        <div className="stack" style={{ gap: 2 }}>
          <span className="section-title">Documents</span>
          <span className="small muted">Generate documents from templates and inspect workspace files.</span>
        </div>
        <Button variant="ghost" size="sm" onClick={refreshAll}>
          Refresh
        </Button>
      </div>

      <Tabs tabs={TABS} value={tab} onChange={setTab} />

      {tab === "overview" ? (
        <Card
          title="Document engine"
          subtitle="Status of the document generation backend"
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
      ) : null}

      {tab === "templates" ? (
        <Card title="Templates" subtitle="Reusable document templates">
          {templates.loading ? (
            <div className="row muted small">
              <Spinner /> Loading templates…
            </div>
          ) : templates.error ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {templates.error}
            </div>
          ) : templateItems.length === 0 ? (
            <EmptyState title="No templates" hint="Document templates will appear here once available." />
          ) : (
            <div className="grid grid--3">
              {templateItems.map((template) => (
                <Card
                  key={template.id}
                  title={template.name}
                  subtitle={<span className="mono">{template.id}</span>}
                  actions={template.kind ? <Badge tone="accent">{template.kind}</Badge> : null}
                >
                  {typeof template.description === "string" ? (
                    <div className="small muted">{template.description}</div>
                  ) : null}
                </Card>
              ))}
            </div>
          )}
        </Card>
      ) : null}

      {tab === "inspect" ? (
        <Card title="Inspect a document" subtitle="Read metadata for a file in the workspace">
          <div className="col" style={{ gap: 12 }}>
            <Field label="Workspace path" hint="e.g. outputs/documents/report.docx">
              <TextInput
                value={inspectPath}
                onChange={(e) => setInspectPath(e.target.value)}
                placeholder="outputs/documents/report.docx"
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
      ) : null}

      {tab === "tools" ? <ToolRunner category="document" title="Document tools" /> : null}
    </div>
  );
}
