import FormRow from "@/components/profile/FormRow";
import { inputClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { CandidateProfileUpdate } from "@/lib/types";

interface Props {
  value: CandidateProfileUpdate;
  onChange: (patch: Partial<CandidateProfileUpdate>) => void;
}

export default function PersonalSection({ value, onChange }: Props) {
  return (
    <section className={sectionClass}>
      <h2 className={sectionTitleClass}>Personal Information</h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <FormRow label="First name">
          <input
            className={inputClass}
            value={value.first_name ?? ""}
            onChange={(e) => onChange({ first_name: e.target.value || null })}
          />
        </FormRow>
        <FormRow label="Last name">
          <input
            className={inputClass}
            value={value.last_name ?? ""}
            onChange={(e) => onChange({ last_name: e.target.value || null })}
          />
        </FormRow>
        <FormRow label="Email">
          <input
            type="email"
            className={inputClass}
            value={value.email ?? ""}
            onChange={(e) => onChange({ email: e.target.value || null })}
          />
        </FormRow>
        <FormRow label="Phone">
          <input
            className={inputClass}
            value={value.phone ?? ""}
            onChange={(e) => onChange({ phone: e.target.value || null })}
          />
        </FormRow>
        <FormRow label="Location">
          <input
            className={inputClass}
            value={value.location ?? ""}
            onChange={(e) => onChange({ location: e.target.value || null })}
          />
        </FormRow>
        <FormRow label="Date of birth">
          <input
            type="date"
            className={inputClass}
            value={value.date_of_birth ?? ""}
            onChange={(e) => onChange({ date_of_birth: e.target.value || null })}
          />
        </FormRow>
        <div className="sm:col-span-2">
          <FormRow label="Address">
            <input
              className={inputClass}
              value={value.address ?? ""}
              onChange={(e) => onChange({ address: e.target.value || null })}
            />
          </FormRow>
        </div>
      </div>
    </section>
  );
}
