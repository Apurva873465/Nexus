/** Execution history: tool audit entries and approval decisions. */

import { useState } from "react";

import { nexus } from "../lib/api";
import type { ApprovalRecord, AuditEntry } from "../lib/types";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  JsonView,
  Modal,
  Select,
  Spinner,
  Tabs,
  useAsync,
} from "../components/ui";

type LogTab = "audit" | "approvals";

function approvalTone(status: string): "success" | "danger" | "default" {
  if (["approved", "allowed", "granted"].includes(status.toLowerCase())) return "success";
  if (["denied", "rejected", "expired"].includes(status.toLowerCase())) return "danger";
  return "default";
}

export default function LogsScreen() {
  const [tab, setTab] = useState<LogTab>("audit");
  const [limit, setLimit] = useState(50);
  const [auditRow, setAuditRow] = useState<AuditEntry | null>(null);
  const [approvalRow, setApprovalRow] = useState<ApprovalRecord | null>(null);

  const audit = useAsync(() => nexus.permissions.audit(limit), [limit]);
  const approvals = useAsync(() => nexus.permissions.history(limit), [limit]);

  const reload = () => {
    if (tab === "audit") audit.reload();
    else approvals.reload();
  };

  return (
    <div className="screen">
      <div className="row-between">
        <div className="section-title">Execution history</div>
        <div className="row">
          <Select
            value={String(limit)}
            onChange={(e) => setLimit(Number(e.target.value))}
            style={{ width: 120 }}
          >
            {[25, 50, 100, 200].map((n) => (
              <option key={n} value={n}>
                {n} rows
              </option>
            ))}
          </Select>
          <Button size="sm" onClick={reload}>
            Refresh
          </Button>
        </div>
      </div>

      <Tabs
        tabs={[
          { id: "audit", label: "Audit" },
          { id: "approvals", label: "Approvals" },
        ]}
        value={tab}
        onChange={setTab}
      />

      {tab === "audit" ? (
        <Card title="Tool audit" subtitle={`Last ${limit} entries`}>
          {audit.loading ? (
            <div className="center" style={{ padding: 24 }}>
              <Spinner />
            </div>
          ) : audit.error ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {audit.error}
            </div>
          ) : audit.data && audit.data.length ? (
            <table className="table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Tool</th>
                  <th>Level</th>
                  <th>Result</th>
                  <th>Latency</th>
                </tr>
              </thead>
              <tbody>
                {audit.data.map((entry, index) => (
                  <tr
                    key={index}
                    style={{ cursor: "pointer" }}
                    onClick={() => setAuditRow(entry)}
                  >
                    <td>{String(entry.created_at ?? "—")}</td>
                    <td>{String(entry.tool_name ?? "—")}</td>
                    <td>{entry.level ? <Badge tone="info">{String(entry.level)}</Badge> : "—"}</td>
                    <td>
                      {entry.denied ? (
                        <Badge tone="danger">denied</Badge>
                      ) : entry.ok ? (
                        <Badge tone="success">ok</Badge>
                      ) : (
                        <Badge tone="warning">failed</Badge>
                      )}
                    </td>
                    <td>{entry.latency_ms != null ? `${entry.latency_ms} ms` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <EmptyState title="No audit entries" hint="Run an agent task to populate history." />
          )}
        </Card>
      ) : (
        <Card title="Approval history" subtitle={`Last ${limit} decisions`}>
          {approvals.loading ? (
            <div className="center" style={{ padding: 24 }}>
              <Spinner />
            </div>
          ) : approvals.error ? (
            <div className="small" style={{ color: "var(--danger)" }}>
              {approvals.error}
            </div>
          ) : approvals.data && approvals.data.length ? (
            <table className="table">
              <thead>
                <tr>
                  <th>Tool</th>
                  <th>Status</th>
                  <th>Decided by</th>
                  <th>Decided at</th>
                </tr>
              </thead>
              <tbody>
                {approvals.data.map((record, index) => (
                  <tr
                    key={index}
                    style={{ cursor: "pointer" }}
                    onClick={() => setApprovalRow(record)}
                  >
                    <td>{String(record.tool_name ?? "—")}</td>
                    <td>
                      <Badge tone={approvalTone(String(record.status ?? ""))}>
                        {String(record.status ?? "—")}
                      </Badge>
                    </td>
                    <td>{String(record.decided_by ?? "—")}</td>
                    <td>{String(record.decided_at ?? "—")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <EmptyState
              title="No approval decisions"
              hint="Approvals appear here once you respond to a request."
            />
          )}
        </Card>
      )}

      {auditRow ? (
        <Modal
          title="Audit entry"
          onClose={() => setAuditRow(null)}
          width={640}
          footer={<Button onClick={() => setAuditRow(null)}>Close</Button>}
        >
          <JsonView value={auditRow} />
        </Modal>
      ) : null}

      {approvalRow ? (
        <Modal
          title="Approval record"
          onClose={() => setApprovalRow(null)}
          width={640}
          footer={<Button onClick={() => setApprovalRow(null)}>Close</Button>}
        >
          <JsonView value={approvalRow} />
        </Modal>
      ) : null}
    </div>
  );
}
