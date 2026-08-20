"use client";

import { useState } from "react";

import StatusBadge from "@/components/resumes/StatusBadge";
import { deleteResume } from "@/lib/resumeApi";
import type { ResumeSummary } from "@/lib/types";

interface Props {
  resumes: ResumeSummary[];
  onDeleted: (id: string) => void;
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString();
}

export default function ResumeList({ resumes, onDeleted }: Props) {
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (resumes.length === 0) {
    return (
      <p className="text-sm text-zinc-500" data-testid="resumes-empty">
        No resumes uploaded yet.
      </p>
    );
  }

  const handleDelete = async (id: string) => {
    setDeletingId(id);
    setError(null);
    try {
      await deleteResume(id);
      onDeleted(id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete resume");
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="flex flex-col gap-3">
      {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}
      <div className="overflow-x-auto rounded-lg border border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
        <table className="w-full min-w-[640px] text-left text-sm">
          <thead className="border-b border-zinc-200 text-xs uppercase text-zinc-500 dark:border-zinc-800 dark:text-zinc-400">
            <tr>
              <th className="px-4 py-3">Filename</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Uploaded</th>
              <th className="px-4 py-3">Extraction</th>
              <th className="px-4 py-3" />
            </tr>
          </thead>
          <tbody>
            {resumes.map((resume) => (
              <tr
                key={resume.id}
                className="border-b border-zinc-100 last:border-0 dark:border-zinc-800"
              >
                <td className="px-4 py-3 text-zinc-900 dark:text-zinc-100">
                  {resume.display_name}
                </td>
                <td className="px-4 py-3 uppercase text-zinc-600 dark:text-zinc-400">
                  {resume.file_type}
                </td>
                <td className="px-4 py-3 text-zinc-600 dark:text-zinc-400">
                  {formatDate(resume.created_at)}
                </td>
                <td className="px-4 py-3">
                  <StatusBadge status={resume.extraction_status} />
                  {resume.extraction_status === "failed" && resume.extraction_error && (
                    <p className="mt-1 max-w-xs text-xs text-red-600 dark:text-red-400">
                      {resume.extraction_error}
                    </p>
                  )}
                </td>
                <td className="px-4 py-3 text-right">
                  <button
                    onClick={() => handleDelete(resume.id)}
                    disabled={deletingId === resume.id}
                    className="text-xs text-red-600 hover:underline disabled:opacity-50 dark:text-red-400"
                  >
                    {deletingId === resume.id ? "Deleting…" : "Delete"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
