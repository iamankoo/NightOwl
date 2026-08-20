"use client";

import { useEffect, useState } from "react";

import { getApiHealth, getDbHealth, type HealthStatus } from "@/lib/api";

type CheckState = "checking" | "ok" | "error";

interface Check {
  label: string;
  state: CheckState;
  detail?: string;
}

function stateFromHealth(health: HealthStatus): CheckState {
  return health.status === "ok" ? "ok" : "error";
}

function StatusDot({ state }: { state: CheckState }) {
  const color =
    state === "ok"
      ? "bg-emerald-500"
      : state === "error"
        ? "bg-red-500"
        : "bg-zinc-400 animate-pulse";
  return <span className={`inline-block h-2.5 w-2.5 rounded-full ${color}`} />;
}

export default function HealthStatusPanel() {
  const [api, setApi] = useState<Check>({ label: "Backend API", state: "checking" });
  const [db, setDb] = useState<Check>({ label: "Database", state: "checking" });

  useEffect(() => {
    let cancelled = false;

    getApiHealth()
      .then((health) => {
        if (!cancelled) {
          setApi({ label: "Backend API", state: stateFromHealth(health) });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setApi({ label: "Backend API", state: "error", detail: "unreachable" });
        }
      });

    getDbHealth()
      .then((health) => {
        if (!cancelled) {
          setDb({
            label: "Database",
            state: stateFromHealth(health),
            detail: health.detail,
          });
        }
      })
      .catch(() => {
        if (!cancelled) {
          setDb({ label: "Database", state: "error", detail: "unreachable" });
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const checks = [api, db];

  return (
    <div className="w-full max-w-md rounded-lg border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
      <h2 className="mb-4 text-sm font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
        System status
      </h2>
      <ul className="flex flex-col gap-3">
        {checks.map((check) => (
          <li key={check.label} className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 text-zinc-800 dark:text-zinc-200">
              <StatusDot state={check.state} />
              {check.label}
            </span>
            <span className="text-zinc-500 dark:text-zinc-400">
              {check.state === "checking" ? "checking…" : check.state}
              {check.detail ? ` (${check.detail})` : ""}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
