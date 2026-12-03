/** Manage AI providers: keys, defaults, models and task routing. */

import { useCallback, useEffect, useState } from "react";

import { nexus } from "../lib/api";
import type { ModelInfo, ProviderInfo } from "../lib/types";
import {
  Badge,
  type BadgeTone,
  Button,
  Card,
  EmptyState,
  Field,
  Modal,
  Select,
  Spinner,
  TextInput,
  useAsync,
  useToast,
} from "../components/ui";

function statusTone(status: string): BadgeTone {
  const s = status.toLowerCase();
  if (["ready", "ok", "healthy", "active", "available"].includes(s)) return "success";
  if (["error", "failed", "unavailable"].includes(s)) return "danger";
  if (["unknown", "unconfigured", "disabled"].includes(s)) return "default";
  return "info";
}

function ProviderCard({
  provider,
  onChanged,
}: {
  provider: ProviderInfo;
  onChanged: () => void;
}) {
  const { notify } = useToast();
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [selectedModel, setSelectedModel] = useState(provider.default_model ?? "");
  const [testing, setTesting] = useState(false);
  const [testMessage, setTestMessage] = useState<string | null>(null);
  const [keyOpen, setKeyOpen] = useState(false);
  const [keyValue, setKeyValue] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    // Only discover models for providers that are actually reachable. Disabled
    // or unconfigured providers answer with an error, which would otherwise
    // spam the browser console and the backend log on every mount.
    if (!provider.enabled || !provider.base_url) {
      setModels([]);
      return;
    }
    nexus.providers
      .models(provider.id)
      .then((list) => {
        if (!cancelled) setModels(list);
      })
      .catch(() => {
        if (!cancelled) setModels([]);
      });
    return () => {
      cancelled = true;
    };
  }, [provider.id, provider.enabled, provider.base_url]);

  const test = async () => {
    setTesting(true);
    setTestMessage(null);
    try {
      const res = await nexus.providers.test(provider.id);
      const suffix = res.latency_ms != null ? ` (${res.latency_ms} ms)` : "";
      const msg = `${res.ok ? "OK" : "Failed"}: ${res.message}${suffix}`;
      setTestMessage(msg);
      notify(msg, res.ok ? "success" : "error");
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setTestMessage(msg);
      notify(msg, "error");
    } finally {
      setTesting(false);
    }
  };

  const makeDefault = async () => {
    setBusy("default");
    try {
      await nexus.providers.setDefault(provider.id);
      notify(`${provider.label} is now the default`, "success");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
    }
  };

  const saveKey = async () => {
    if (!keyValue.trim()) {
      notify("Enter an API key first", "error");
      return;
    }
    setBusy("key");
    try {
      await nexus.providers.setKey(provider.id, keyValue);
      notify("API key saved", "success");
      setKeyOpen(false);
      setKeyValue("");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
    }
  };

  const clearKey = async () => {
    setBusy("clear");
    try {
      await nexus.providers.clearKey(provider.id);
      notify("API key cleared", "success");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
    }
  };

  const applyModel = async (value: string) => {
    setSelectedModel(value);
    if (!value) return;
    setBusy("model");
    try {
      await nexus.providers.setModel(provider.id, value);
      notify("Default model updated", "success");
      onChanged();
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
    }
  };

  return (
    <Card
      title={
        <span className="row" style={{ gap: 8 }}>
          {provider.label}
          <span className="xs muted">{provider.id}</span>
        </span>
      }
      subtitle={`${provider.type} · ${provider.base_url}`}
      actions={<Badge tone={statusTone(provider.status)}>{provider.status}</Badge>}
    >
      <div className="col" style={{ gap: 12 }}>
        <div className="row wrap" style={{ gap: 6 }}>
          <Badge tone={provider.enabled ? "success" : "default"}>
            {provider.enabled ? "enabled" : "disabled"}
          </Badge>
          {provider.is_default ? <Badge tone="accent">default</Badge> : null}
          <Badge tone={provider.has_api_key ? "success" : "warning"}>
            {provider.has_api_key ? "key set" : "no key"}
          </Badge>
        </div>

        <Field
          label="Model"
          hint={provider.enabled ? undefined : "Enable this provider to discover models."}
        >
          <Select
            value={selectedModel}
            onChange={(e) => void applyModel(e.target.value)}
            disabled={busy === "model" || !provider.enabled}
          >
            {selectedModel && !models.some((m) => m.id === selectedModel) ? (
              <option value={selectedModel}>{selectedModel}</option>
            ) : null}
            {selectedModel ? null : <option value="">(none)</option>}
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name || m.id}
              </option>
            ))}
          </Select>
        </Field>

        <div className="row wrap">
          <Button size="sm" onClick={() => void test()} loading={testing}>
            Test
          </Button>
          <Button
            size="sm"
            onClick={() => void makeDefault()}
            loading={busy === "default"}
            disabled={provider.is_default}
          >
            Set default
          </Button>
          <Button size="sm" onClick={() => setKeyOpen(true)}>
            Set key
          </Button>
          <Button
            size="sm"
            variant="danger"
            onClick={() => void clearKey()}
            loading={busy === "clear"}
            disabled={!provider.has_api_key}
          >
            Clear key
          </Button>
        </div>

        {testMessage ? <div className="small">{testMessage}</div> : null}
        {provider.last_error ? (
          <div className="xs" style={{ color: "var(--danger)" }}>
            {provider.last_error}
          </div>
        ) : null}
      </div>

      {keyOpen ? (
        <Modal
          title={`Set API key · ${provider.label}`}
          onClose={() => setKeyOpen(false)}
          width={480}
          footer={
            <>
              <Button onClick={() => setKeyOpen(false)}>Cancel</Button>
              <Button variant="primary" onClick={() => void saveKey()} loading={busy === "key"}>
                Save key
              </Button>
            </>
          }
        >
          <Field label="API key" hint="Stored by the backend; never displayed again.">
            <TextInput
              type="password"
              value={keyValue}
              placeholder="sk-…"
              autoFocus
              onChange={(e) => setKeyValue(e.target.value)}
            />
          </Field>
        </Modal>
      ) : null}
    </Card>
  );
}

export default function ProvidersScreen() {
  const { notify } = useToast();
  const [providers, setProviders] = useState<ProviderInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setProviders(await nexus.providers.list());
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      setError(message);
      notify(message, "error");
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    void load();
  }, [load]);

  const { data: tasks, loading: tasksLoading } = useAsync(() => nexus.providers.tasks(), []);

  return (
    <div className="screen">
      <div className="row-between">
        <div className="section-title">Providers</div>
        <Button variant="primary" size="sm" onClick={() => void load()} loading={loading}>
          Refresh
        </Button>
      </div>

      {error ? (
        <div className="small" style={{ color: "var(--danger)" }}>
          {error}
        </div>
      ) : null}

      {loading && providers.length === 0 ? (
        <div className="center" style={{ padding: 32 }}>
          <Spinner large />
        </div>
      ) : providers.length ? (
        <div className="grid grid--2">
          {providers.map((p) => (
            <ProviderCard key={p.id} provider={p} onChanged={() => void load()} />
          ))}
        </div>
      ) : (
        <EmptyState title="No providers configured" hint="Install or enable a provider to chat." />
      )}

      <Card title="Task → provider defaults" subtitle="Which provider handles each task type">
        {tasksLoading ? (
          <div className="row muted small">
            <Spinner /> Loading…
          </div>
        ) : tasks && Object.keys(tasks).length ? (
          <table className="table">
            <thead>
              <tr>
                <th>Task</th>
                <th>Provider</th>
                <th>Model</th>
              </tr>
            </thead>
            <tbody>
              {Object.entries(tasks).map(([task, route]) => (
                <tr key={task}>
                  <td>{task}</td>
                  <td>{route.provider ? <Badge tone="accent">{route.provider}</Badge> : "—"}</td>
                  <td>{route.model ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <EmptyState title="No task defaults" hint="The backend has not reported any routing rules." />
        )}
      </Card>
    </div>
  );
}
