/**
 * Global approval broker client.
 *
 * Polls `/permissions/approvals` so a risky tool call that is waiting for a
 * decision surfaces as a dialog no matter which screen triggered it, and lets
 * the user approve/deny it.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import { nexus } from "../lib/api";
import type { ApprovalRecord } from "../lib/types";

interface ApprovalApi {
  pending: ApprovalRecord[];
  reload: () => void;
  decide: (id: string, approved: boolean, note?: string) => Promise<void>;
}

const ApprovalContext = createContext<ApprovalApi>({
  pending: [],
  reload: () => undefined,
  decide: async () => undefined,
});

export function ApprovalProvider({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<ApprovalRecord[]>([]);

  const reload = useCallback(() => {
    nexus.permissions
      .pending()
      .then(setPending)
      .catch(() => setPending([]));
  }, []);

  useEffect(() => {
    let timer: number | undefined;

    const stop = () => {
      if (timer !== undefined) {
        window.clearInterval(timer);
        timer = undefined;
      }
    };
    const start = () => {
      if (timer !== undefined) return;
      reload();
      timer = window.setInterval(reload, 2500);
    };
    const onVisibility = () => {
      // Don't poll (and spam the backend log) while the window is hidden.
      if (document.hidden) stop();
      else start();
    };

    if (document.hidden) stop();
    else start();

    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      stop();
    };
  }, [reload]);

  const decide = useCallback(
    async (id: string, approved: boolean, note?: string) => {
      await nexus.permissions.decide(id, approved, note);
      reload();
    },
    [reload],
  );

  const api = useMemo(() => ({ pending, reload, decide }), [pending, reload, decide]);
  return <ApprovalContext.Provider value={api}>{children}</ApprovalContext.Provider>;
}

export const useApprovals = () => useContext(ApprovalContext);
