import { getJson, sendFormData, sendJson } from "@/lib/apiClient";
import type { ResumeDetail, ResumeSummary } from "@/lib/types";

export function listResumes(): Promise<ResumeSummary[]> {
  return getJson<ResumeSummary[]>("/api/resumes");
}

export function getResume(id: string): Promise<ResumeDetail> {
  return getJson<ResumeDetail>(`/api/resumes/${id}`);
}

export function uploadResume(
  file: File,
  displayName?: string,
): Promise<ResumeDetail> {
  const formData = new FormData();
  formData.append("file", file);
  if (displayName) {
    formData.append("display_name", displayName);
  }
  return sendFormData<ResumeDetail>("/api/resumes", "POST", formData);
}

export function deleteResume(id: string): Promise<void> {
  return sendJson<void>(`/api/resumes/${id}`, "DELETE");
}
