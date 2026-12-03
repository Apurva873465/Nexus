/**
 * Settings screen: appearance, backend URL, permission policy, agent limits
 * and backend health.
 */

import { useEffect, useState } from "react";

import {
  Badge,
  Button,
  Card,
  EmptyState,
  Field,
  JsonView,
  Select,
  Spinner,
  Stat,
  Switch,
  Tabs,
  TextInput,
  useAsync,
  useToast,
} from "../components/ui";
import { getApiBase, nexus, setApiBase } from "../lib/api";
import { useTheme } from "../state/ThemeContext";

const PERMISSION_MODES = ["guard", "auto", "read_only", "ask", "deny"];
const AUTO_APPROVE_LEVELS = ["SAFE", "LOW", "MODERATE", "HIGH", "CRITICAL"];

type SettingsTab = "permissions" | "agent" | "about";

function parseList(value: string): string[] {
  return value
    .split(",")
    .map((part) => part.trim())
    .filter(Boolean);
}

export default function SettingsScreen() {
  const { notify } = useToast();
  const { theme, setTheme, toggle } = useTheme();

  const [apiBase, setApiBaseValue] = useState(() => getApiBase());
  const [tab, setTab] = useState<SettingsTab>("permissions");

  const permissions = useAsync(() => nexus.permissions.get(), []);
  const [mode, setMode] = useState("guard");
  const [autoMax, setAutoMax] = useState("LOW");
  const [allowed, setAllowed] = useState("");
  const [denied, setDenied] = useState("");
  const [savingPerms, setSavingPerms] = useState(false);

  useEffect(() => {
    const data = permissions.data;
    if (!data) return;
    setMode(data.mode);
    setAutoMax(data.auto_approve_max);
    setAllowed((data.allowed_tools ?? []).join(", "));
    setDenied((data.denied_tools ?? []).join(", "));
  }, [permissions.data]);

  const limits = useAsync(() => nexus.agent.limits(), []);
  const health = useAsync(() => nexus.healthFull(), []);

  const saveBackend = () => {
    setApiBase(apiBase.trim());
    window.location.reload();
  };

  const resetBackend = () => {
    setApiBase("");
    window.location.reload();
  };

  const savePermissions = async () => {
    setSavingPerms(true);
    try {
      const updated = await nexus.permissions.update({
        mode,
        auto_approve_max: autoMax,
        allowed_tools: parseList(allowed),
        denied_tools: parseList(denied),
      });
      setMode(updated.mode);
      setAutoMax(updated.auto_approve_max);
      setAllowed((updated.allowed_tools ?? []).join(", "));
      setDenied((updated.denied_tools ?? []).join(", "));
      notify("Permissions updated", "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setSavingPerms(false);
    }
  };

  const limitValues = limits.data?.limits;
  const healthInfo = health.data;
  const checks = Object.entries(health.data?.checks ?? {});

  return (
    <div className="screen">
      <div className="grid grid--2">
        <Card title="Appearance">
          <div className="row-between">
            <Switch
              checked={theme === "dark"}
              onChange={(value) => setTheme(value ? "dark" : "light")}
              label={`Dark mode (current: ${theme})`}
            />
            <Button size="sm" variant="ghost" onClick={toggle}>
              Toggle theme
            </Button>
          </div>
        </Card>

        <Card title="Backend" subtitle="Nexus API base URL">
          <div className="col" style={{ gap: 12 }}>
            <Field label="API base URL" hint={`Current: ${apiBase}`}>
              <TextInput
                value={apiBase}
                onChange={(e) => setApiBaseValue(e.target.value)}
                placeholder="http://127.0.0.1:8765/api"
              />
            </Field>
            <div className="row">
              <Button variant="primary" onClick={saveBackend}>
                Save &amp; reload
              </Button>
              <Button onClick={resetBackend}>Reset to default</Button>
            </div>
          </div>
        </Card>
      </div>

      <Tabs
        tabs={[
          { id: "permissions", label: "Permissions" },
          { id: "agent", label: "Agent limits" },
          { id: "about", label: "About" },
        ]}
        value={tab}
        onChange={setTab}
      />

      {tab === "permissions" ? (
        <Card
          title="Permissions"
          subtitle="How tool calls are approved"
          actions={
            <Button size="sm" variant="ghost" onClick={permissions.reload}>
              Reload
            </Button>
          }
        >
          {permissions.loading ? (
            <Spinner />
          ) : permissions.error ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {permissions.error}
            </div>
          ) : (
            <div className="col" style={{ gap: 12 }}>
              <div className="grid grid--2">
                <Field label="Mode">
                  <Select value={mode} onChange={(e) => setMode(e.target.value)}>
                    {PERMISSION_MODES.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Auto-approve up to">
                  <Select value={autoMax} onChange={(e) => setAutoMax(e.target.value)}>
                    {AUTO_APPROVE_LEVELS.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </Select>
                </Field>
              </div>
              <Field label="Allowed tools" hint="Comma-separated; empty means all">
                <TextInput
                  value={allowed}
                  onChange={(e) => setAllowed(e.target.value)}
                  placeholder="read_file, list_directory"
                />
              </Field>
              <Field label="Denied tools" hint="Comma-separated">
                <TextInput
                  value={denied}
                  onChange={(e) => setDenied(e.target.value)}
                  placeholder="delete_file"
                />
              </Field>
              <div className="row">
                <Button variant="primary" onClick={savePermissions} loading={savingPerms}>
                  Save permissions
                </Button>
              </div>
            </div>
          )}
        </Card>
      ) : null}

      {tab === "agent" ? (
        <Card
          title="Agent limits"
          subtitle="Execution guardrails"
          actions={
            <Button size="sm" variant="ghost" onClick={limits.reload}>
              Reload
            </Button>
          }
        >
          {limits.loading ? (
            <Spinner />
          ) : limits.error ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {limits.error}
            </div>
          ) : limitValues ? (
            <div className="col" style={{ gap: 16 }}>
              <div className="grid grid--3">
                {Object.entries(limitValues).map(([key, value]) => (
                  <Stat key={key} value={value} label={key} />
                ))}
              </div>
              <div className="stack" style={{ gap: 6 }}>
                <span className="field__label">Policy</span>
                <JsonView value={limits.data?.policy ?? {}} />
              </div>
            </div>
          ) : (
            <EmptyState icon="⚙️" title="No limits reported" />
          )}
        </Card>
      ) : null}

      {tab === "about" ? (
        <Card title="About" subtitle="Backend health and build info">
          {health.loading ? (
            <Spinner />
          ) : health.error ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {health.error}
            </div>
          ) : (
            <div className="col" style={{ gap: 16 }}>
              <div className="row wrap">
                <Badge tone={healthInfo?.status === "ok" ? "success" : "warning"}>
                  {healthInfo?.status ?? "unknown"}
                </Badge>
                {healthInfo?.app ? <Badge tone="info">{healthInfo.app}</Badge> : null}
                {healthInfo?.version ? <Badge>v{healthInfo.version}</Badge> : null}
                {healthInfo?.root ? <Badge>{healthInfo.root}</Badge> : null}
              </div>
              {checks.length ? (
                <div className="grid grid--3">
                  {checks.map(([name, ok]) => (
                    <div key={name} className="row" style={{ gap: 6 }}>
                      <Badge tone={ok ? "success" : "danger"}>{ok ? "ok" : "fail"}</Badge>
                      <span className="small">{name}</span>
                    </div>
                  ))}
                </div>
              ) : null}
              <div className="stack" style={{ gap: 6 }}>
                <span className="field__label">Raw</span>
                <JsonView value={health.data ?? {}} />
              </div>
            </div>
          )}
        </Card>
      ) : null}
    </div>
  );
}
