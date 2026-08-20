import FormRow from "@/components/profile/FormRow";
import { inputClass, sectionClass, sectionTitleClass } from "@/components/profile/formStyles";
import type { CandidateProfileUpdate } from "@/lib/types";

interface Props {
  value: CandidateProfileUpdate;
  onChange: (patch: Partial<CandidateProfileUpdate>) => void;
}

function parseCsv(text: string): string[] {
  return text
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

export default function PreferencesSection({ value, onChange }: Props) {
  return (
    <section className={sectionClass}>
      <h2 className={sectionTitleClass}>Job Preferences</h2>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <FormRow label="Preferred roles (comma-separated)">
          <input
            className={inputClass}
            value={value.preferred_roles.join(", ")}
            onChange={(e) =>
              onChange({ preferred_roles: parseCsv(e.target.value) })
            }
          />
        </FormRow>
        <FormRow label="Preferred locations (comma-separated)">
          <input
            className={inputClass}
            value={value.preferred_locations.join(", ")}
            onChange={(e) =>
              onChange({ preferred_locations: parseCsv(e.target.value) })
            }
          />
        </FormRow>
        <FormRow label="Remote preference">
          <select
            className={inputClass}
            value={value.remote_preference ?? ""}
            onChange={(e) =>
              onChange({
                remote_preference:
                  (e.target.value as CandidateProfileUpdate["remote_preference"]) ||
                  null,
              })
            }
          >
            <option value="">Not specified</option>
            <option value="remote">Remote</option>
            <option value="onsite">Onsite</option>
            <option value="hybrid">Hybrid</option>
            <option value="flexible">Flexible</option>
          </select>
        </FormRow>
        <FormRow label="Open to relocation">
          <select
            className={inputClass}
            value={value.relocation_preference ?? ""}
            onChange={(e) =>
              onChange({
                relocation_preference:
                  (e.target.value as CandidateProfileUpdate["relocation_preference"]) ||
                  null,
              })
            }
          >
            <option value="">Not specified</option>
            <option value="yes">Yes</option>
            <option value="no">No</option>
            <option value="maybe">Maybe</option>
          </select>
        </FormRow>
        <FormRow label="Work authorization">
          <input
            className={inputClass}
            value={value.work_authorization ?? ""}
            onChange={(e) =>
              onChange({ work_authorization: e.target.value || null })
            }
          />
        </FormRow>
        <FormRow label="Availability">
          <input
            className={inputClass}
            value={value.availability ?? ""}
            onChange={(e) => onChange({ availability: e.target.value || null })}
          />
        </FormRow>
        <FormRow label="I am an immediate joiner">
          <input
            type="checkbox"
            checked={value.immediate_joiner ?? false}
            onChange={(e) => onChange({ immediate_joiner: e.target.checked })}
            className="h-4 w-4"
          />
        </FormRow>
        <FormRow label="Notice period (number)">
          <input
            type="number"
            min={0}
            className={inputClass}
            value={value.notice_period_days ?? ""}
            onChange={(e) =>
              onChange({
                notice_period_days: e.target.value === "" ? null : Number(e.target.value),
              })
            }
          />
        </FormRow>
        <FormRow label="Notice period unit">
          <select
            className={inputClass}
            value={value.notice_period_unit ?? ""}
            onChange={(e) =>
              onChange({
                notice_period_unit:
                  (e.target.value as CandidateProfileUpdate["notice_period_unit"]) || null,
              })
            }
          >
            <option value="">Not specified</option>
            <option value="days">Days</option>
            <option value="weeks">Weeks</option>
            <option value="months">Months</option>
          </select>
        </FormRow>
        <FormRow label="Preferred start time (for datetime application fields)">
          <input
            type="time"
            className={inputClass}
            value={value.preferred_start_time ?? ""}
            onChange={(e) => onChange({ preferred_start_time: e.target.value || null })}
          />
        </FormRow>
      </div>
      <p className="text-xs text-zinc-500 dark:text-zinc-400">
        The browser automation engine uses these to calculate a &ldquo;when can
        you start?&rdquo; answer deterministically - it never guesses a date. An
        explicit &ldquo;Earliest joining date&rdquo; (set via the API) always takes
        priority over the notice period calculation.
      </p>
    </section>
  );
}
