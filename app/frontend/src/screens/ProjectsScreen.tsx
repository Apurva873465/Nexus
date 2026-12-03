/**
 * Project memory screen.
 *
 * Surfaces the persistent memory engine: overall status + counts, the list of
 * projects, per-project context building, semantic recall and create/update/
 * delete via the `upsert_project` / `delete_project` tools.
 */

import { useState } from "react";

import {
  Badge,
  Button,
  Card,
  Chip,
  EmptyState,
  Field,
  Modal,
  Select,
  Spinner,
  Stat,
  TextArea,
  TextInput,
  useAsync,
  useToast,
  type BadgeTone,
} from "../components/ui";
import { nexus } from "../lib/api";
import type { MemoryHit, ProjectContext, ProjectRecord } from "../lib/types";

const STATUS_OPTIONS = ["draft", "active", "paused", "archived"];

function statusTone(status: string): BadgeTone {
  const value = status.toLowerCase();
  if (value === "active" || value === "done" || value === "completed") return "success";
  if (value === "draft" || value === "planned") return "info";
  if (value === "paused" || value === "blocked" || value === "pending") return "warning";
  if (value === "archived" || value === "deleted") return "danger";
  return "default";
}

/** Memory entries may carry an optional similarity `score` at runtime. */
function entryScore(entry: unknown): number | null {
  if (entry && typeof entry === "object" && "score" in entry) {
    const score = (entry as { score?: unknown }).score;
    if (typeof score === "number") return score;
  }
  return null;
}

export default function ProjectsScreen() {
  const { notify } = useToast();

  const status = useAsync(() => nexus.memory.status(), []);
  const projects = useAsync(() => nexus.memory.projects(), []);

  const [selected, setSelected] = useState("");
  const [contextQuery, setContextQuery] = useState("");
  const context = useAsync<ProjectContext | null>(
    () => (selected ? nexus.memory.context(selected, contextQuery) : Promise.resolve(null)),
    [selected],
  );

  const [form, setForm] = useState({ name: "", title: "", description: "", status: "draft" });
  const [saving, setSaving] = useState(false);

  const [recallQuery, setRecallQuery] = useState("");
  const [hits, setHits] = useState<MemoryHit[] | null>(null);
  const [recalling, setRecalling] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<ProjectRecord | null>(null);
  const [deleting, setDeleting] = useState(false);

  const list = projects.data?.projects ?? [];
  const counts = status.data?.engine?.counts ?? {};

  const saveProject = async () => {
    if (!form.name.trim()) {
      notify("A project name is required", "error");
      return;
    }
    setSaving(true);
    try {
      const result = await nexus.tools.run("upsert_project", {
        name: form.name.trim(),
        title: form.title,
        description: form.description,
        status: form.status,
      });
      if (!result.ok) {
        notify(result.error ?? "upsert_project failed", "error");
        return;
      }
      notify(`Saved project "${form.name.trim()}"`, "success");
      projects.reload();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setSaving(false);
    }
  };

  const runRecall = async () => {
    if (!recallQuery.trim()) return;
    setRecalling(true);
    try {
      const result = await nexus.memory.recall(recallQuery.trim());
      setHits(result.hits ?? []);
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
      setHits([]);
    } finally {
      setRecalling(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      const result = await nexus.tools.run("delete_project", { name: deleteTarget.name });
      if (!result.ok) {
        notify(result.error ?? "delete_project failed", "error");
      } else {
        notify(`Deleted project "${deleteTarget.name}"`, "success");
        if (selected === deleteTarget.name) setSelected("");
        projects.reload();
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setDeleting(false);
      setDeleteTarget(null);
    }
  };

  const ctx = context.data;
  const memories = ctx && Array.isArray(ctx.memories) ? ctx.memories : [];
  const tasks = ctx && Array.isArray(ctx.tasks) ? ctx.tasks : [];
  const preferences = ctx && Array.isArray(ctx.preferences) ? ctx.preferences : [];

  return (
    <div className="screen">
      <Card
        title="Project memory"
        subtitle={status.data?.db_path ?? "Persistent context, tasks and preferences"}
        actions={
          <Button size="sm" variant="ghost" onClick={status.reload}>
            Refresh
          </Button>
        }
      >
        {status.loading ? (
          <Spinner />
        ) : status.error ? (
          <div className="small" style={{ color: "var(--danger)" }}>
            {status.error}
          </div>
        ) : (
          <div className="stack" style={{ gap: 12 }}>
            <div className="row wrap">
              <Badge tone={status.data?.enabled ? "success" : "danger"}>
                {status.data?.enabled ? "enabled" : "disabled"}
              </Badge>
              <Badge tone={status.data?.available ? "success" : "warning"}>
                {status.data?.available ? "available" : "unavailable"}
              </Badge>
              {status.data?.engine?.default_method ? (
                <Chip>{status.data.engine.default_method}</Chip>
              ) : null}
              {typeof status.data?.engine?.max_context === "number" ? (
                <Chip>max {status.data.engine.max_context}</Chip>
              ) : null}
            </div>
            {Object.keys(counts).length ? (
              <div className="grid grid--3">
                {Object.entries(counts).map(([key, value]) => (
                  <Stat key={key} value={value} label={key} />
                ))}
              </div>
            ) : (
              <div className="small muted">No statistics reported yet.</div>
            )}
          </div>
        )}
      </Card>

      <div className="grid grid--2">
        <div className="col">
          <Card
            title="Projects"
            subtitle={`${projects.data?.count ?? list.length} total`}
            actions={
              <Button size="sm" variant="ghost" onClick={projects.reload}>
                Reload
              </Button>
            }
          >
            {projects.loading ? (
              <Spinner />
            ) : projects.error ? (
              <div className="small" style={{ color: "var(--danger)" }}>
                {projects.error}
              </div>
            ) : list.length ? (
              <div className="stack" style={{ gap: 10 }}>
                {list.map((project) => (
                  <div
                    key={project.name}
                    className="card"
                    onClick={() => setSelected(project.name)}
                    style={{
                      cursor: "pointer",
                      padding: 14,
                      borderColor: selected === project.name ? "var(--accent)" : undefined,
                    }}
                  >
                    <div className="row-between">
                      <div className="stack" style={{ gap: 2 }}>
                        <span style={{ fontWeight: 650 }}>{project.title || project.name}</span>
                        <span className="xs muted mono">{project.name}</span>
                      </div>
                      <div className="row" style={{ gap: 6 }}>
                        <Badge tone={statusTone(project.status)}>{project.status}</Badge>
                        <Button
                          size="sm"
                          variant="danger"
                          onClick={(e) => {
                            e.stopPropagation();
                            setDeleteTarget(project);
                          }}
                        >
                          Delete
                        </Button>
                      </div>
                    </div>
                    {project.description ? (
                      <p className="small muted" style={{ marginTop: 8 }}>
                        {project.description}
                      </p>
                    ) : null}
                    {(project.tags ?? []).length ? (
                      <div className="row wrap" style={{ gap: 6, marginTop: 8 }}>
                        {(project.tags ?? []).map((tag) => (
                          <Chip key={tag}>{tag}</Chip>
                        ))}
                      </div>
                    ) : null}
                    {project.root_path ? (
                      <div className="xs muted mono" style={{ marginTop: 8 }}>
                        {project.root_path}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState icon="📁" title="No projects yet" hint="Create one with the form below." />
            )}
          </Card>

          <Card title="New / update project" subtitle="Upserts by name">
            <div className="col" style={{ gap: 12 }}>
              <div className="grid grid--2">
                <Field label="Name">
                  <TextInput
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                    placeholder="my-project"
                  />
                </Field>
                <Field label="Title">
                  <TextInput
                    value={form.title}
                    onChange={(e) => setForm({ ...form, title: e.target.value })}
                    placeholder="My project"
                  />
                </Field>
              </div>
              <Field label="Description">
                <TextArea
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  rows={3}
                />
              </Field>
              <Field label="Status">
                <Select
                  value={form.status}
                  onChange={(e) => setForm({ ...form, status: e.target.value })}
                >
                  {STATUS_OPTIONS.map((option) => (
                    <option key={option} value={option}>
                      {option}
                    </option>
                  ))}
                </Select>
              </Field>
              <div className="row">
                <Button variant="primary" onClick={saveProject} loading={saving}>
                  Save project
                </Button>
              </div>
            </div>
          </Card>

          <Card title="Recall" subtitle="Semantic memory search">
            <div className="col" style={{ gap: 12 }}>
              <Field label="Query">
                <TextInput
                  value={recallQuery}
                  onChange={(e) => setRecallQuery(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void runRecall();
                  }}
                  placeholder="what do you remember about…"
                />
              </Field>
              <div className="row">
                <Button onClick={runRecall} loading={recalling} disabled={!recallQuery.trim()}>
                  Recall
                </Button>
              </div>
              {hits === null ? null : hits.length ? (
                <div className="stack" style={{ gap: 10 }}>
                  {hits.map((hit, index) => (
                    <div key={hit.entry?.id || index} className="stack" style={{ gap: 4 }}>
                      <div className="row">
                        <Badge tone="accent">{hit.entry?.kind ?? "memory"}</Badge>
                        {typeof hit.score === "number" ? (
                          <span className="xs muted">score {hit.score.toFixed(3)}</span>
                        ) : null}
                      </div>
                      <div className="small">{hit.entry?.text}</div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="small muted">No matches.</div>
              )}
            </div>
          </Card>
        </div>

        <Card
          title="Context"
          subtitle={selected ? `Project: ${selected}` : "Select a project to build context"}
          actions={
            <Button
              size="sm"
              variant="primary"
              onClick={context.reload}
              disabled={!selected}
              loading={context.loading && Boolean(selected)}
            >
              Build context
            </Button>
          }
        >
          <div className="col" style={{ gap: 12 }}>
            <Field label="Query (optional)">
              <TextInput
                value={contextQuery}
                onChange={(e) => setContextQuery(e.target.value)}
                placeholder="focus the context on…"
                disabled={!selected}
              />
            </Field>

            {!selected ? (
              <EmptyState icon="🧭" title="No project selected" hint="Pick a project on the left." />
            ) : context.loading ? (
              <div className="row muted small">
                <Spinner /> Building context…
              </div>
            ) : context.error ? (
              <div className="small" style={{ color: "var(--danger)" }}>
                {context.error}
              </div>
            ) : ctx ? (
              <div className="stack" style={{ gap: 14 }}>
                <pre className="json">{ctx.text || "(empty context)"}</pre>

                <div className="stack" style={{ gap: 8 }}>
                  <span className="field__label">Memories</span>
                  {memories.length ? (
                    memories.map((memory, index) => {
                      const score = entryScore(memory);
                      return (
                        <div key={memory.id || index} className="stack" style={{ gap: 4 }}>
                          <div className="row">
                            <Badge tone="accent">{memory.kind}</Badge>
                            {score !== null ? (
                              <span className="xs muted">score {score.toFixed(3)}</span>
                            ) : null}
                          </div>
                          <div className="small">{memory.text}</div>
                        </div>
                      );
                    })
                  ) : (
                    <div className="small muted">No memories.</div>
                  )}
                </div>

                <div className="stack" style={{ gap: 8 }}>
                  <span className="field__label">Recent tasks</span>
                  {tasks.length ? (
                    tasks.map((task) => (
                      <div key={task.id} className="row-between">
                        <span className="small">{task.title}</span>
                        <Badge tone={statusTone(task.status)}>{task.status}</Badge>
                      </div>
                    ))
                  ) : (
                    <div className="small muted">No tasks.</div>
                  )}
                </div>

                <div className="stack" style={{ gap: 8 }}>
                  <span className="field__label">Preferences</span>
                  {preferences.length ? (
                    preferences.map((preference) => (
                      <div key={preference.key} className="row wrap" style={{ gap: 6 }}>
                        <Chip>{preference.key}</Chip>
                        <span className="small">{preference.value}</span>
                      </div>
                    ))
                  ) : (
                    <div className="small muted">No preferences.</div>
                  )}
                </div>
              </div>
            ) : null}
          </div>
        </Card>
      </div>

      {deleteTarget ? (
        <Modal
          title="Delete project"
          onClose={() => setDeleteTarget(null)}
          width={440}
          footer={
            <>
              <Button onClick={() => setDeleteTarget(null)}>Cancel</Button>
              <Button variant="danger" onClick={confirmDelete} loading={deleting}>
                Delete
              </Button>
            </>
          }
        >
          <p className="small">
            Delete <strong>{deleteTarget.name}</strong>? Its memories, tasks and preferences will be
            removed.
          </p>
        </Modal>
      ) : null}
    </div>
  );
}
