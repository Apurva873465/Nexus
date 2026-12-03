/** Modal that surfaces tool calls waiting for an approve/deny decision. */

import { useState } from "react";

import { useApprovals } from "../state/ApprovalContext";
import { Badge, Button, JsonView, Modal, useToast } from "./ui";
import type { ApprovalRecord } from "../lib/types";

function argSummary(record: ApprovalRecord): string {
  const args = record.arguments;
  if (!args) return "";
  try {
    return JSON.stringify(args);
  } catch {
    return String(args);
  }
}

export function ApprovalDialog({ record }: { record: ApprovalRecord }) {
  const { decide } = useApprovals();
  const { notify } = useToast();
  const [busy, setBusy] = useState<"approve" | "deny" | null>(null);

  const resolve = async (approved: boolean) => {
    setBusy(approved ? "approve" : "deny");
    try {
      await decide(String(record.id), approved);
      notify(approved ? "Action approved" : "Action denied", approved ? "success" : "info");
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), "error");
    } finally {
      setBusy(null);
    }
  };

  const toolName = String(record.tool_name ?? record.tool ?? "tool");
  const level = record.level ? String(record.level) : undefined;

  return (
    <Modal
      title={
        <span className="row" style={{ gap: 10 }}>
          Approval required <Badge tone="warning">{toolName}</Badge>
        </span>
      }
      onClose={() => undefined}
      width={520}
    >
      <div className="stack" style={{ gap: 12 }}>
        <p className="small muted">
          Nexus paused a {level ? <strong>{level}</strong> : "risky"} tool call until you decide.
          If you do nothing it expires and is denied automatically.
        </p>
        {record.reason ? (
          <div className="small">
            <strong>Reason:</strong> {String(record.reason)}
          </div>
        ) : null}
        {argSummary(record) ? (
          <div className="stack" style={{ gap: 4 }}>
            <span className="field__label">Arguments (redacted)</span>
            <JsonView value={record.arguments ?? {}} />
          </div>
        ) : null}
      </div>
      <div className="modal__footer">
        <Button variant="danger" onClick={() => resolve(false)} loading={busy === "deny"}>
          Deny
        </Button>
        <Button variant="primary" onClick={() => resolve(true)} loading={busy === "approve"}>
          Approve
        </Button>
      </div>
    </Modal>
  );
}
