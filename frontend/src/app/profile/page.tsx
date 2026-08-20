"use client";

import { useEffect, useState } from "react";

import ProfileForm from "@/components/profile/ProfileForm";
import { getProfile, updateProfile } from "@/lib/profileApi";
import type { CandidateProfile, CandidateProfileUpdate } from "@/lib/types";

function toUpdatePayload(profile: CandidateProfile): CandidateProfileUpdate {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { id, created_at, updated_at, ...rest } = profile;
  return rest;
}

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; profile: CandidateProfile };

export default function ProfilePage() {
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let cancelled = false;
    getProfile()
      .then((profile) => {
        if (!cancelled) setState({ status: "ready", profile });
      })
      .catch((err) => {
        if (!cancelled) {
          setState({
            status: "error",
            message: err instanceof Error ? err.message : "Failed to load profile",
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
          Candidate Profile
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          This information is reused across job applications. Leave anything
          you&apos;re unsure about blank.
        </p>
      </div>

      {state.status === "loading" && (
        <p className="text-sm text-zinc-500" data-testid="profile-loading">
          Loading profile…
        </p>
      )}

      {state.status === "error" && (
        <p className="text-sm text-red-600 dark:text-red-400" data-testid="profile-error">
          {state.message}
        </p>
      )}

      {state.status === "ready" && (
        <ProfileForm
          initialValue={toUpdatePayload(state.profile)}
          onSave={async (value) => {
            const updated = await updateProfile(value);
            setState({ status: "ready", profile: updated });
          }}
        />
      )}
    </div>
  );
}
