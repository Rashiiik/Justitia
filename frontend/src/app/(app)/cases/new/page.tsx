"use client";

import { useRouter } from "next/navigation";
import { CaseFields, caseBody } from "@/components/CaseFields";
import { PageTitle } from "@/components/Shell";
import { Alert, useSubmit } from "@/components/ui";
import { api } from "@/lib/api";

export default function NewCasePage() {
  const router = useRouter();
  const { busy, form, onSubmit, fieldError, formError } = useSubmit();
  const submit = onSubmit(async (data) => {
    const { case_id } = await api<{ case_id: string }>("POST", "/cases", caseBody(data));
    router.push(`/cases/${case_id}`);
  });
  return (
    <>
      <PageTitle>New case</PageTitle>
      <form ref={form} onSubmit={submit} noValidate className="narrow">
        <Alert>{formError}</Alert>
        <CaseFields fieldError={fieldError} />
        <button disabled={busy}>Create case</button>
      </form>
    </>
  );
}
