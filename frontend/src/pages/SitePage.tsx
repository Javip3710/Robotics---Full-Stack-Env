import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "../api/client";
import { pagesApi } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { can } from "../auth/permissions";
import RichTextEditor from "../components/RichTextEditor";
import { Alert, Button, Card, EmptyState, ErrorState, Field, Input, LoadingState } from "../components/ui";

/** Public page whose content mentors and captains can edit in place. */
export default function SitePage({ pageKey, heading }: { pageKey: string; heading: string }) {
  const { user } = useAuth();
  const qc = useQueryClient();
  const canEdit = can(user, "edit_site_pages");
  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ["pages", pageKey],
    queryFn: () => pagesApi.get(pageKey),
  });
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const save = useMutation({
    mutationFn: () => pagesApi.update(pageKey, { title, body }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["pages", pageKey] });
      setEditing(false);
      setSaved(true);
    },
    onError: (err) => setMessage(err instanceof ApiError ? err.message : "Could not save the page."),
  });

  if (isLoading) return <LoadingState />;
  if (isError) return <ErrorState message={error.message} retry={() => refetch()} />;

  const page = data!.page;
  const isEmpty = !page.title && !page.body.replace(/<[^>]*>/g, "").trim();

  function startEdit() {
    setTitle(page.title);
    setBody(page.body);
    setMessage(null);
    setSaved(false);
    setEditing(true);
  }

  if (editing) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <h1 className="text-2xl font-bold">Edit {heading}</h1>
        {message && (
          <Alert tone="error" title="Could not save">
            {message}
          </Alert>
        )}
        <Card className="space-y-5 p-6">
          <Field label="Title" htmlFor="page-title" help={`Leave blank to show "${heading}".`}>
            <Input id="page-title" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} />
          </Field>
          <Field label="Content">
            <RichTextEditor value={body} onChange={setBody} placeholder="Write the page content." />
          </Field>
          <div className="flex gap-3 border-t border-slate-200 pt-4">
            <Button onClick={() => save.mutate()} disabled={save.isPending}>
              {save.isPending ? "Saving…" : "Save"}
            </Button>
            <Button variant="secondary" onClick={() => setEditing(false)} disabled={save.isPending}>
              Cancel
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  return (
    <article className="mx-auto max-w-3xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">{page.title || heading}</h1>
        {canEdit && <Button onClick={startEdit}>Edit page</Button>}
      </div>
      {saved && <Alert tone="success">Page saved.</Alert>}
      {isEmpty ? (
        <Card>
          <EmptyState
            title="Nothing here yet"
            description={canEdit ? "Use Edit page to add content." : "This page has not been written yet."}
          />
        </Card>
      ) : (
        <Card className="p-6 sm:p-8">
          <div className="rich-text" dangerouslySetInnerHTML={{ __html: page.body }} />
        </Card>
      )}
    </article>
  );
}
