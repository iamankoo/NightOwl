"use client";

import { useEffect, useState } from "react";

import { getAIStatus } from "@/lib/aiApi";
import type { AIStatus } from "@/lib/types";

type State = { status: "loading" } | { status: "error" } | { status: "ready"; data: AIStatus };

export default function AIStatusBanner() {
  const [state, setState] = useState<State>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    getAIStatus()
      .then((data) => {
        if (!cancelled) setState({ status: "ready", data });
      })
      .catch(() => {
        if (!cancelled) setState({ status: "error" });
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (state.status === "loading") {
    return (
      <p className="text-sm text-zinc-500" data-testid="ai-status-loading">
        Checking Ollama status…
      </p>
    );
  }

  if (state.status === "error") {
    return (
      <p
        className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
        data-testid="ai-status-error"
      >
        Could not reach the backend to check Ollama status.
      </p>
    );
  }

  const { data } = state;

  if (!data.ollama_available) {
    return (
      <p
        className="rounded-md border border-red-200 bg-red-50 px-4 py-2 text-sm text-red-700 dark:border-red-900 dark:bg-red-950 dark:text-red-300"
        data-testid="ai-status-unavailable"
      >
        Ollama is not reachable at the configured OLLAMA_BASE_URL. Start
        Ollama (`ollama serve`) and try again.
      </p>
    );
  }

  if (!data.model_available) {
    return (
      <p
        className="rounded-md border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-300"
        data-testid="ai-status-model-missing"
      >
        Ollama is running, but the configured model &quot;{data.configured_model}
        &quot; is not pulled. Run: <code>ollama pull {data.configured_model}</code>
        {data.available_models.length > 0 && (
          <> (available: {data.available_models.join(", ")})</>
        )}
      </p>
    );
  }

  return (
    <p
      className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-300"
      data-testid="ai-status-ready"
    >
      Ollama ready — using model &quot;{data.configured_model}&quot;.
    </p>
  );
}
