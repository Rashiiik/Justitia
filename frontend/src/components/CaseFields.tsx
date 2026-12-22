"use client";

import { Field } from "./ui";

export interface CaseDetails {
  name: string;
  thana: string | null;
  district: string | null;
  court: string | null;
  incident_date: string | null;
  fir_date: string | null;
  charge_sheet_date: string | null;
  charge_framed_date: string | null;
  charged_sections: string[];
}

export const CASE_DATES = {
  incident_date: "Date of incident",
  fir_date: "Date of FIR",
  charge_sheet_date: "Date of charge sheet",
  charge_framed_date: "Date charge was framed",
} as const;

export function CaseFields({ value, fieldError }: { value?: CaseDetails; fieldError: (name: string) => string | undefined }) {
  const text = (name: "name" | "thana" | "district" | "court", label: string, hint?: string) => (
    <Field label={label} name={name} hint={hint} defaultValue={value?.[name] ?? ""} required={name === "name"} error={fieldError(name)} />
  );
  return (
    <>
      {text("name", "Case name")}
      <div className="pair">{text("thana", "Thana")}{text("district", "District")}</div>
      {text("court", "Court")}
      <div className="pair">
        {Object.entries(CASE_DATES).map(([name, label]) => (
          <Field key={name} label={label} name={name} type="date" defaultValue={value?.[name as keyof typeof CASE_DATES] ?? ""} error={fieldError(name)} />
        ))}
      </div>
      <Field label="Charged sections" name="charged_sections" hint="Separate with commas, for example: Penal Code s.302, Penal Code s.34" defaultValue={value?.charged_sections.join(", ") ?? ""} error={fieldError("charged_sections")} />
    </>
  );
}

export function caseBody(data: FormData) {
  const fields = Object.fromEntries(data) as Record<string, string>;
  const dates = Object.fromEntries(Object.keys(CASE_DATES).map((name) => [name, fields[name] || null]));
  const sections = fields.charged_sections.split(",").map((s) => s.trim()).filter(Boolean);
  return { ...fields, ...dates, charged_sections: sections };
}
