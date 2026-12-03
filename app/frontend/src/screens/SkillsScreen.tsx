/**
 * Skills screen.
 *
 * Lists installed skills as cards with inspect / test / delete actions and a
 * task-based selector that ranks the best-matching skills.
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
  Spinner,
  TextInput,
  useAsync,
  useToast,
} from "../components/ui";
import { nexus } from "../lib/api";
import type { SkillInfo } from "../lib/types";

function readString(source: unknown, key: string): string | null {
  if (source && typeof source === "object" && key in source) {
    const value = (source as Record<string, unknown>)[key];
    if (typeof value === "string") return value;
    if (typeof value === "number") return String(value);
  }
  return null;
}

function readNumber(source: unknown, key: string): number | null {
  if (source && typeof source === "object" && key in source) {
    const value = (source as Record<string, unknown>)[key];
    if (typeof value === "number") return value;
  }
  return null;
}

/** Accepts either a raw array or an object wrapping the matches. */
function extractMatches(raw: unknown): unknown[] {
  if (Array.isArray(raw)) return raw;
  if (raw && typeof raw === "object") {
    for (const key of ["matches", "skills", "results", "selected"]) {
      const value = (raw as Record<string, unknown>)[key];
      if (Array.isArray(value)) return value;
    }
  }
  return [];
}

export default function SkillsScreen() {
  const { notify } = useToast();
  const skills = useAsync(() => nexus.skills.list(), []);
  const list = Array.isArray(skills.data) ? skills.data : [];

  const [detailsFor, setDetailsFor] = useState<SkillInfo | null>(null);
  const [detailsData, setDetailsData] = useState<SkillInfo | null>(null);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const [detailsError, setDetailsError] = useState<string | null>(null);

  const [testFor, setTestFor] = useState<SkillInfo | null>(null);
  const [testReport, setTestReport] = useState<Record<string, unknown> | null>(null);
  const [testLoading, setTestLoading] = useState(false);
  const [testError, setTestError] = useState<string | null>(null);

  const [deleteFor, setDeleteFor] = useState<SkillInfo | null>(null);
  const [deleting, setDeleting] = useState(false);

  const [selectTask, setSelectTask] = useState("");
  const [selectLoading, setSelectLoading] = useState(false);
  const [selectResult, setSelectResult] = useState<unknown | null>(null);
  const [selectError, setSelectError] = useState<string | null>(null);

  const openDetails = async (skill: SkillInfo) => {
    setDetailsFor(skill);
    setDetailsData(null);
    setDetailsError(null);
    setDetailsLoading(true);
    try {
      setDetailsData(await nexus.skills.get(skill.id));
    } catch (err) {
      setDetailsError(err instanceof Error ? err.message : String(err));
    } finally {
      setDetailsLoading(false);
    }
  };

  const runTest = async (skill: SkillInfo) => {
    setTestFor(skill);
    setTestReport(null);
    setTestError(null);
    setTestLoading(true);
    try {
      const report = await nexus.skills.test(skill.id);
      setTestReport(report);
      notify(`${skill.name}: test finished`, "success");
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setTestError(message);
      notify(message, "error");
    } finally {
      setTestLoading(false);
    }
  };

  const confirmDelete = async () => {
    if (!deleteFor) return;
    setDeleting(true);
    try {
      await nexus.skills.remove(deleteFor.id);
      notify(`Removed ${deleteFor.name}`, "success");
      skills.reload();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setDeleting(false);
      setDeleteFor(null);
    }
  };

  const runSelect = async () => {
    if (!selectTask.trim()) return;
    setSelectLoading(true);
    setSelectError(null);
    try {
      const raw: unknown = await nexus.skills.select(selectTask.trim());
      setSelectResult(raw);
    } catch (err) {
      setSelectError(err instanceof Error ? err.message : String(err));
      setSelectResult(null);
    } finally {
      setSelectLoading(false);
    }
  };

  const matches = extractMatches(selectResult);

  return (
    <div className="screen">
      <Card
        title="Skills"
        subtitle={`${list.length} installed`}
        actions={
          <Button size="sm" variant="ghost" onClick={skills.reload}>
            Reload
          </Button>
        }
      >
        {skills.loading ? (
          <Spinner />
        ) : skills.error ? (
          <div className="small" style={{ color: "var(--danger)" }}>
            {skills.error}
          </div>
        ) : list.length ? (
          <div className="grid grid--2">
            {list.map((skill) => (
              <Card
                key={skill.id}
                title={skill.name}
                subtitle={skill.id}
                actions={
                  <div className="row" style={{ gap: 6 }}>
                    <Button size="sm" variant="ghost" onClick={() => void openDetails(skill)}>
                      Details
                    </Button>
                    <Button size="sm" onClick={() => void runTest(skill)}>
                      Test
                    </Button>
                    <Button size="sm" variant="danger" onClick={() => setDeleteFor(skill)}>
                      Delete
                    </Button>
                  </div>
                }
              >
                <div className="stack" style={{ gap: 8 }}>
                  {skill.description ? <p className="small muted">{skill.description}</p> : null}
                  <div className="row wrap" style={{ gap: 6 }}>
                    {skill.version ? <Badge tone="info">v{skill.version}</Badge> : null}
                    {skill.author ? <Badge>by {skill.author}</Badge> : null}
                    {skill.enabled === false ? <Badge tone="warning">disabled</Badge> : null}
                  </div>
                  {(skill.tags ?? []).length ? (
                    <div className="row wrap" style={{ gap: 6 }}>
                      {(skill.tags ?? []).map((tag) => (
                        <Chip key={tag}>{tag}</Chip>
                      ))}
                    </div>
                  ) : null}
                  {(skill.requires_tools ?? []).length ? (
                    <div className="row wrap" style={{ gap: 6 }}>
                      {(skill.requires_tools ?? []).map((tool) => (
                        <Chip key={tool}>🔧 {tool}</Chip>
                      ))}
                    </div>
                  ) : null}
                </div>
              </Card>
            ))}
          </div>
        ) : (
          <EmptyState icon="🧩" title="No skills installed" hint="Add skills to extend Nexus." />
        )}
      </Card>

      <Card title="Select skills for a task" subtitle="Rank the best-matching skills">
        <div className="col" style={{ gap: 12 }}>
          <Field label="Task description">
            <TextInput
              value={selectTask}
              onChange={(e) => setSelectTask(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") void runSelect();
              }}
              placeholder="e.g. resize and watermark an image"
            />
          </Field>
          <div className="row">
            <Button onClick={runSelect} loading={selectLoading} disabled={!selectTask.trim()}>
              Match skills
            </Button>
          </div>
          {selectError ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {selectError}
            </div>
          ) : matches.length ? (
            <div className="stack" style={{ gap: 10 }}>
              {matches.map((match, index) => {
                const name =
                  readString(match, "name") ??
                  readString(match, "skill_id") ??
                  readString(match, "id");
                const description =
                  readString(match, "description") ?? readString(match, "reason");
                const score = readNumber(match, "score");
                if (!name) return <JsonView key={index} value={match} />;
                return (
                  <div key={index} className="card" style={{ padding: 12 }}>
                    <div className="row-between">
                      <span style={{ fontWeight: 600 }}>{name}</span>
                      {score !== null ? (
                        <Badge tone="accent">score {score.toFixed(3)}</Badge>
                      ) : null}
                    </div>
                    {description ? (
                      <p className="small muted" style={{ marginTop: 4 }}>
                        {description}
                      </p>
                    ) : null}
                  </div>
                );
              })}
            </div>
          ) : selectResult !== null ? (
            <JsonView value={selectResult} />
          ) : (
            <div className="small muted">No results yet.</div>
          )}
        </div>
      </Card>

      {detailsFor ? (
        <Modal
          title={`Skill: ${detailsFor.name}`}
          onClose={() => setDetailsFor(null)}
          width={560}
          footer={<Button onClick={() => setDetailsFor(null)}>Close</Button>}
        >
          {detailsLoading ? (
            <div className="row muted small">
              <Spinner /> Loading…
            </div>
          ) : detailsError ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {detailsError}
            </div>
          ) : (
            <JsonView value={detailsData ?? detailsFor} />
          )}
        </Modal>
      ) : null}

      {testFor ? (
        <Modal
          title={`Test: ${testFor.name}`}
          onClose={() => setTestFor(null)}
          width={560}
          footer={<Button onClick={() => setTestFor(null)}>Close</Button>}
        >
          {testLoading ? (
            <div className="row muted small">
              <Spinner /> Running test…
            </div>
          ) : testError ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {testError}
            </div>
          ) : (
            <JsonView value={testReport ?? {}} />
          )}
        </Modal>
      ) : null}

      {deleteFor ? (
        <Modal
          title="Delete skill"
          onClose={() => setDeleteFor(null)}
          width={440}
          footer={
            <>
              <Button onClick={() => setDeleteFor(null)}>Cancel</Button>
              <Button variant="danger" onClick={confirmDelete} loading={deleting}>
                Delete
              </Button>
            </>
          }
        >
          <p className="small">
            Remove <strong>{deleteFor.name}</strong> from Nexus? This cannot be undone.
          </p>
        </Modal>
      ) : null}
    </div>
  );
}
