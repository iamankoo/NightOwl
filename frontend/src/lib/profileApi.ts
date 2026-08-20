import { getJson, sendJson } from "@/lib/apiClient";
import type { CandidateProfile, CandidateProfileUpdate } from "@/lib/types";

export function getProfile(): Promise<CandidateProfile> {
  return getJson<CandidateProfile>("/api/profile");
}

export function updateProfile(
  payload: CandidateProfileUpdate,
): Promise<CandidateProfile> {
  return sendJson<CandidateProfile>("/api/profile", "PUT", payload);
}
