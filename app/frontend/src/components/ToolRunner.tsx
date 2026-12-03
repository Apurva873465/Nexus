/**
 * Reusable "run a tool" panel.
 *
 * Lists the tools in a category, lets the user pick one, edit its JSON
 * arguments and run it through the controlled backend pipeline
 * (`POST /api/tools/{name}/run`). The result (or error) is shown inline.
 */

import { useEffect, useMemo, useState } from "react";

import { nexus } from "../lib/api";
import type { ToolRunResponse, ToolSpec } from "../lib/types";
import { Badge, Button, Field, JsonView, Select, TextArea, useAsync, useToast } from "./ui";

export function ToolRunner({
  category,
  title = "Run a tool",
  defaultTool,
}: {
  category?: string;
  title?: string;
  defaultTool?: string;
}) {
  const { notify } = useToast();
  const { data, loading, error } = useAsync(() => nexus.tools.list(category), [category]);
  const tools: ToolSpec[] = data?.tools ?? [];

  const [selected, setSelected] = useState<string>("");
  const [argsText, setArgsText] = useState("{}");
  const [result, setResult] = useState<ToolRunResponse | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  useEffect(() => {
    if (!tools.length) return;
    const initial =
      (defaultTool && tools.find((t) => t.name === defaultTool)?.name) || tools[0].name;
    setSelected((current) => current || initial);
  }, [tools, defaultTool]);

  const current = useMemo(() => tools.find((t) => t.name === selected), [tools, selected]);

  const run = async () => {
    if (!selected) return;
    let parsed: Record<string, unknown>;
    try {
      parsed = argsText.trim() ? (JSON.parse(argsText) as Record<string, unknown>) : {};
    } catch {
      notify("Arguments must be valid JSON", "error");
      setRunError("Arguments must be valid JSON.");
      return;
    }
    setRunning(true);
    setRunError(null);
    setResult(null);
    try {
      const outcome = await nexus.tools.run(selected, parsed);
      setResult(outcome);
      if (!outcome.ok) notify(outcome.error ?? `${selected} failed`, "error");
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setRunError(message);
      notify(message, "error");
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="card">
      <div className="row-between" style={{ marginBottom: 12 }}>
        <div className="card__title">{title}</div>
        {current ? <Badge tone="info">{current.permission_level}</Badge> : null}
      </div>

      {loading ? (
        <div className="row muted small">
          <span className="spinner" /> Loading tools…
        </div>
      ) : error ? (
        <div className="small" style={{ color: "var(--danger)" }}>
          {error}
        </div>
      ) : (
        <div className="col" style={{ gap: 12 }}>
          <Field label="Tool">
            <Select value={selected} onChange={(e) => setSelected(e.target.value)}>
              {tools.map((tool) => (
                <option key={tool.name} value={tool.name}>
                  {tool.name} — {tool.description.slice(0, 60)}
                </option>
              ))}
            </Select>
          </Field>

          {current ? <p className="small muted">{current.description}</p> : null}

          <Field label="Arguments (JSON)">
            <TextArea
              className="textarea mono"
              rows={5}
              value={argsText}
              onChange={(e) => setArgsText(e.target.value)}
              spellCheck={false}
            />
          </Field>

          <div className="row">
            <Button variant="primary" onClick={run} loading={running} disabled={!selected}>
              Run
            </Button>
          </div>

          {runError ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {runError}
            </div>
          ) : null}

          {result ? (
            <div className="stack" style={{ gap: 6 }}>
              <div className="row">
                <Badge tone={result.ok ? "success" : "danger"}>{result.ok ? "ok" : "failed"}</Badge>
                <span className="xs muted">{result.latency_ms?.toFixed?.(0) ?? "—"} ms</span>
              </div>
              <pre className="json">{result.ok ? result.output : result.error ?? "Unknown error"}</pre>
              {result.ok ? <JsonView value={result} /> : null}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}
