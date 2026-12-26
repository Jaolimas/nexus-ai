import type { Metadata } from "next";
import { DocumentView } from "@/components/knowledge/document-view";
import { PermissionDenied } from "@/components/ui/message";
import type { Department, DocumentDetail } from "@/services/api";
import { load, readSession } from "@/services/server-api";

export const metadata: Metadata = { title: "Documento" };

export default async function DocumentPage({
  params,
}: PageProps<"/knowledge/[id]">) {
  const { id } = await params;
  const [document, departments, session] = await Promise.all([
    load<DocumentDetail>(`/documents/${encodeURIComponent(id)}`),
    load<Department[]>("/departments"),
    readSession(),
  ]);
  if (!document) return <PermissionDenied />;
  return (
    <DocumentView
      document={document}
      departments={departments ?? []}
      canManage={
        session.state === "authenticated" &&
        session.user.permissions.includes("knowledge.manage")
      }
    />
  );
}
