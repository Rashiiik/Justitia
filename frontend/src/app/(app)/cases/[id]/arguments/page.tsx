"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArgumentMapGraph } from "@/components/ArgumentMapGraph";
import { LoadError, PageTitle, useMe } from "@/components/Shell";
import { Empty, Tag } from "@/components/ui";
import { useLoad } from "@/lib/api";
import { words } from "@/lib/labels";

interface CaseBrief {
  case_id: string;
  name: string;
  status: "open" | "closed";
  access: "owner" | "edit" | "upload_only";
}

export default function CaseArgumentsPage() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const { data, error } = useLoad<CaseBrief>(`/cases/${id}`);

  if (!data) {
    return error ? (
      <>
        <PageTitle>Case not found</PageTitle>
        <p>It may have been deleted, or you are not on it.</p>
      </>
    ) : null;
  }

  const canView = data.access === "owner" || data.access === "edit";
  const canDecide = canView && me.role === "senior";

  return (
    <div className="argmap-full">
      <p className="muted">
        <Link href={`/cases/${id}`}>← Back to {data.name}</Link>
      </p>
      <PageTitle action={<Tag tone={data.status === "open" ? "good" : "plain"}>{words(data.status)}</Tag>}>
        Argument map — {data.name}
      </PageTitle>
      <LoadError message={error?.message} />
      {canView ? (
        <ArgumentMapGraph
          caseId={id}
          caseStatus={data.status}
          canEdit={canView}
          canDecide={canDecide}
          fullPage
        />
      ) : (
        <Empty>The argument map is available to advocates assigned to this case.</Empty>
      )}
    </div>
  );
}
