/** Agent task runner: blocking runs and live streamed progress. */

import { useEffect, useRef, useState } from "react";

import { nexus } from "../lib/api";
import type { AgentRequest, AgentResult, ModelInfo, ProviderInfo } from "../lib/types";
import {
  Badge,
  type BadgeTone,
  Button,
  Card,
  Chip,
  EmptyState,
  Field,
  JsonView,
  Select,
  Spinner,
  Stat,
  TextArea,
  TextInput,
  useAsync,
  useToast,
} from "../components/ui";

function statusTone(status: string): BadgeTone {
  switch (status) {
    case "completed":
      return "success";
    case "partial":
      return "warning";
    case "failed":
    case "denied":
      return "danger";
    case "cancelled":
      return "accent";
    default:
      return "default";
  }
}

export default function TasksScreen() {
  const { notify } = useToast();
  const { data: providersData } = useAsync(() => nexus.providers.list(), []);
  const providers: ProviderInfo[] = providersData ?? [];
  const limitsAsync = useAsync(() => nexus.agent.limits(), []);
  const limits = limitsAsync.data;

  const [message, setMessage] = useState("");
  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [maxSteps, setMaxSteps] = useState("");
  const [running, setRunning] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [result, setResult] = useState<AgentResult | null>(null);
  const [events, setEvents] = useState<{ type: string; message: string }[]>([]);
  const [runId, setRunId] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!provider) {
      setModels([]);
      setModel("");
      return;
    }
    const info = providers.find((p) => p.id === provider);
    let cancelled = false;
    nexus.providers
      .models(provider)
      .then((list) => {
        if (cancelled) return;
        setModels(list);
        setModel(info?.default_model ?? list[0]?.id ?? "");
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [provider, providers]);

  const buildPayload = (): AgentRequest => ({
    message,
    provider: provider || null,
    model: model || null,
    max_steps: maxSteps.trim() ? Number(maxSteps) : null,
  });

  const runBlocking = async () => {
    if (!message.trim()) {
      notify("Enter a task message first", "error");
      return;
    }
    setRunning(true);
    setResult(null);
    try {
      const res = await nexus.agent.run(buildPayload());
      setResult(res);
      notify(`Task ${res.status}`, res.status === "completed" ? "success" : "info");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setRunning(false);
    }
  };

  const runStreaming = async () => {
    if (!message.trim()) {
      notify("Enter a task message first", "error");
      return;
    }
    const controller = new AbortController();
    abortRef.current = controller;
    setStreaming(true);
    setEvents([]);
    setResult(null);
    setRunId(null);
    try {
      await nexus.agent.stream(
        buildPayload(),
        (event) => {
          const type = String(event.type ?? "event");
          const msg = event.message != null ? String(event.message) : "";
          setEvents((cur) => [...cur, { type, message: msg }]);
          const data =
            event.data && typeof event.data === "object"
              ? (event.data as Record<string, unknown>)
              : null;
          if (data) {
            if (typeof data.run_id === "string") setRunId(data.run_id);
            if (typeof data.status === "string") setResult(data as unknown as AgentResult);
          }
        },
        controller.signal,
      );
    } catch (err) {
      if ((err as { name?: string } | null)?.name !== "AbortError") {
        notify(err instanceof Error ? err.message : String(err), "error");
      }
    } finally {
      setStreaming(false);
      abortRef.current = null;
    }
  };

  const cancel = () => {
    abortRef.current?.abort();
    if (runId) nexus.agent.cancel(runId).catch(() => undefined);
  };

  return (
    <div className="screen">
      <Card title="Run an agent task" subtitle="Describe a goal; Nexus plans and uses tools.">
        <div className="col" style={{ gap: 12 }}>
          <Field label="Task message">
            <TextArea
              rows={4}
              value={message}
              placeholder="e.g. Summarise open issues in the repo and draft a status update"
              onChange={(e) => setMessage(e.target.value)}
            />
          </Field>

          <div className="grid grid--3">
            <Field label="Provider">
              <Select value={provider} onChange={(e) => setProvider(e.target.value)}>
                <option value="">(default)</option>
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Model (optional)">
              <Select value={model} onChange={(e) => setModel(e.target.value)}>
                <option value="">(default)</option>
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name || m.id}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Max steps (optional)">
              <TextInput
                type="number"
                min={1}
                value={maxSteps}
                placeholder="auto"
                onChange={(e) => setMaxSteps(e.target.value)}
              />
            </Field>
          </div>

          <div className="row">
            <Button
              variant="primary"
              onClick={() => void runBlocking()}
              loading={running}
              disabled={streaming}
            >
              Run task
            </Button>
            {streaming ? (
              <Button variant="danger" onClick={cancel}>
                Cancel
              </Button>
            ) : (
              <Button onClick={() => void runStreaming()} disabled={running}>
                Stream progress
              </Button>
            )}
          </div>
        </div>
      </Card>

      {events.length > 0 ? (
        <Card title="Progress" subtitle={streaming ? "Streaming…" : "Finished"}>
          <div className="timeline">
            {events.map((ev, index) => (
              <div className="timeline__item" key={index}>
                <div className="timeline__dot" />
                <div className="row wrap" style={{ gap: 6 }}>
                  <Badge tone="info">{ev.type}</Badge>
                  {ev.message ? <span className="small">{ev.message}</span> : null}
                </div>
              </div>
            ))}
          </div>
        </Card>
      ) : null}

      {result ? (
        <Card title="Result" actions={<Badge tone={statusTone(result.status)}>{result.status}</Badge>}>
          <div className="col" style={{ gap: 16 }}>
            <div className="grid grid--3">
              <Stat value={result.iterations ?? 0} label="Iterations" />
              <Stat value={result.tool_calls ?? 0} label="Tool calls" />
              <Stat value={`${result.duration_ms ?? 0} ms`} label="Duration" />
            </div>

            <div className="stack">
              <span className="field__label">Goal</span>
              <p className="small">{result.goal ? String(result.goal) : "—"}</p>
            </div>

            {result.plan?.length ? (
              <div className="stack">
                <span className="field__label">Plan</span>
                <ol className="stack" style={{ margin: 0, paddingLeft: 20 }}>
                  {result.plan.map((item) => (
                    <li key={item.id}>
                      {item.description}
                      {item.status ? <span className="xs muted"> · {item.status}</span> : null}
                    </li>
                  ))}
                </ol>
              </div>
            ) : null}

            {result.steps?.length ? (
              <div className="stack">
                <span className="field__label">Steps</span>
                {result.steps.map((step) => (
                  <div key={step.step_id} className="card" style={{ padding: 12 }}>
                    <div className="row-between">
                      <span className="small">{step.description}</span>
                      <Badge tone={statusTone(step.status)}>{step.status}</Badge>
                    </div>
                    {step.output ? <pre className="json">{step.output}</pre> : null}
                    {step.error ? (
                      <div className="small" style={{ color: "var(--danger)" }}>
                        {step.error}
                      </div>
                    ) : null}
                    {step.tool_calls?.length ? (
                      <div className="row wrap" style={{ gap: 6 }}>
                        {step.tool_calls.map((call) => (
                          <Chip key={call.id}>
                            {call.name}
                            {call.ok ? "" : " ✕"}
                          </Chip>
                        ))}
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : null}

            {result.skills?.length ? (
              <div className="stack">
                <span className="field__label">Skills</span>
                <div className="row wrap" style={{ gap: 6 }}>
                  {result.skills.map((skill) => (
                    <Chip key={skill.skill_id}>{skill.name}</Chip>
                  ))}
                </div>
              </div>
            ) : null}

            {result.issues?.length ? (
              <div className="stack">
                <span className="field__label">Issues</span>
                <ul className="stack" style={{ margin: 0, paddingLeft: 20 }}>
                  {result.issues.map((issue, index) => (
                    <li key={index} className="small">
                      {issue}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {result.output ? (
              <div className="stack">
                <span className="field__label">Output</span>
                <pre className="json">{result.output}</pre>
              </div>
            ) : null}
          </div>
        </Card>
      ) : null}

      <Card title="Agent limits" subtitle="Hard caps enforced by the runtime">
        {limitsAsync.loading ? (
          <div className="row muted small">
            <Spinner /> Loading limits…
          </div>
        ) : limits ? (
          <div className="col" style={{ gap: 16 }}>
            <div className="grid grid--3">
              <Stat value={limits.limits.max_steps} label="Max steps" />
              <Stat value={limits.limits.max_iterations_per_step} label="Iterations / step" />
              <Stat value={limits.limits.max_tool_calls} label="Max tool calls" />
              <Stat value={limits.limits.max_tool_retries} label="Tool retries" />
              <Stat value={limits.limits.max_model_retries} label="Model retries" />
              <Stat value={`${limits.limits.timeout_seconds}s`} label="Timeout" />
            </div>
            <div className="stack">
              <span className="field__label">Policy</span>
              <JsonView value={limits.policy} />
            </div>
          </div>
        ) : (
          <EmptyState title="Limits unavailable" hint="Could not load agent limits from the backend." />
        )}
      </Card>
    </div>
  );
}
