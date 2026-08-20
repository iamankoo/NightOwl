import FormRow from "@/components/profile/FormRow";
import { inputClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { CandidateProfileUpdate } from "@/lib/types";

interface Props {
  value: CandidateProfileUpdate;
  onChange: (patch: Partial<CandidateProfileUpdate>) => void;
}

export default function LinksSection({ value, onChange }: Props) {
  return (
    <section className={sectionClass}>
      <h2 className={sectionTitleClass}>Links</h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <FormRow label="GitHub">
          <input
            className={inputClass}
            value={value.github ?? ""}
            onChange={(e) => onChange({ github: e.target.value || null })}
          />
        </FormRow>
        <FormRow label="LinkedIn">
          <input
            className={inputClass}
            value={value.linkedin ?? ""}
            onChange={(e) => onChange({ linkedin: e.target.value || null })}
          />
        </FormRow>
        <FormRow label="Portfolio">
          <input
            className={inputClass}
            value={value.portfolio ?? ""}
            onChange={(e) => onChange({ portfolio: e.target.value || null })}
          />
        </FormRow>
      </div>
    </section>
  );
}
