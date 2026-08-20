"use client";

import Link from "next/link";
import { useState } from "react";

import LinksSection from "@/components/profile/LinksSection";
import PersonalSection from "@/components/profile/PersonalSection";
import PreferencesSection from "@/components/profile/PreferencesSection";
import type { CandidateProfileUpdate } from "@/lib/types";

const KNOWLEDGE_BASE_LINKS = [
  { href: "/education", label: "Education" },
  { href: "/school-education", label: "School Education" },
  { href: "/experience", label: "Experience" },
  { href: "/projects", label: "Projects" },
  { href: "/skills", label: "Skills" },
  { href: "/certifications", label: "Certifications" },
  { href: "/achievements", label: "Achievements" },
  { href: "/open-source", label: "Open Source" },
  { href: "/research-publications", label: "Research & Publications" },
  { href: "/extracurriculars", label: "Extracurriculars" },
  { href: "/languages", label: "Languages" },
  { href: "/answer-bank", label: "Answer Bank" },
];

interface Props {
  initialValue: CandidateProfileUpdate;
  onSave: (value: CandidateProfileUpdate) => Promise<void>;
}

export default function ProfileForm({ initialValue, onSave }: Props) {
  const [value, setValue] = useState<CandidateProfileUpdate>(initialValue);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const handleChange = (patch: Partial<CandidateProfileUpdate>) => {
    setValue((prev) => ({ ...prev, ...patch }));
    setSaved(false);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSaved(false);
    try {
      await onSave(value);
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="flex w-full max-w-3xl flex-col gap-6">
      <PersonalSection value={value} onChange={handleChange} />
      <LinksSection value={value} onChange={handleChange} />
      <PreferencesSection value={value} onChange={handleChange} />

      <section className="flex flex-col gap-3 rounded-lg border border-zinc-200 bg-white p-6 shadow-sm dark:border-zinc-800 dark:bg-zinc-900">
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500 dark:text-zinc-400">
          Knowledge Base
        </h2>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">
          Education, experience, projects, skills, certifications,
          achievements, and saved answers each have their own page - add as
          many as you like.
        </p>
        <div className="flex flex-wrap gap-2">
          {KNOWLEDGE_BASE_LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="rounded-full border border-zinc-300 px-3 py-1 text-sm text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              {link.label}
            </Link>
          ))}
        </div>
      </section>

      <div className="flex items-center gap-3">
        <button
          type="submit"
          disabled={saving}
          className="rounded-md bg-zinc-900 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
        >
          {saving ? "Saving…" : "Save profile"}
        </button>
        {saved && (
          <span className="text-sm text-emerald-600 dark:text-emerald-400">
            Saved
          </span>
        )}
        {error && (
          <span className="text-sm text-red-600 dark:text-red-400">{error}</span>
        )}
      </div>
    </form>
  );
}
