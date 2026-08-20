"use client";

import { useEffect, useState } from "react";

import { inputClass } from "@/components/profile/formStyles";
import { listResumes } from "@/lib/resumeApi";
import type { ResumeSummary } from "@/lib/types";

interface Props {
  value: string;
  onChange: (resumeId: string) => void;
}

export default function ResumeSelect({ value, onChange }: Props) {
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);

  useEffect(() => {
    listResumes()
      .then(setResumes)
      .catch(() => setResumes([]));
  }, []);

  return (
    <select className={inputClass} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">No resume selected</option>
      {resumes.map((resume) => (
        <option key={resume.id} value={resume.id}>
          {resume.display_name}
        </option>
      ))}
    </select>
  );
}
