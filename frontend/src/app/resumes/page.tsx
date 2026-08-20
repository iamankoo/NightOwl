"use client";

import { useEffect, useState } from "react";

import ResumeList from "@/components/resumes/ResumeList";
import UploadForm from "@/components/resumes/UploadForm";
import { listResumes } from "@/lib/resumeApi";
import type { ResumeSummary } from "@/lib/types";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; resumes: ResumeSummary[] };

export default function ResumesPage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    listResumes()
      .then((resumes) => {
        if (!cancelled) setState({ status: "ready", resumes });
      })
      .catch((err) => {
        if (!cancelled) {
          setState({
            status: "error",
            message: err instanceof Error ? err.message : "Failed to load resumes",
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Resume Library
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Upload resumes here so later phases can automatically match them to
          job descriptions.
        </p>
      </div>

      <div className="flex w-full max-w-3xl flex-col gap-6">
        <UploadForm
          onUploaded={(resume) =>
            setState((prev) =>
              prev.status === "ready"
                ? { status: "ready", resumes: [resume, ...prev.resumes] }
                : { status: "ready", resumes: [resume] },
            )
          }
        />

        {state.status === "loading" && (
          <p className="text-sm text-zinc-500" data-testid="resumes-loading">
            Loading resumes…
          </p>
        )}

        {state.status === "error" && (
          <p className="text-sm text-red-600 dark:text-red-400" data-testid="resumes-error">
            {state.message}
          </p>
        )}

        {state.status === "ready" && (
          <ResumeList
            resumes={state.resumes}
            onDeleted={(id) =>
              setState((prev) =>
                prev.status === "ready"
                  ? { status: "ready", resumes: prev.resumes.filter((r) => r.id !== id) }
                  : prev,
              )
            }
          />
        )}
      </div>
    </div>
  );
}
