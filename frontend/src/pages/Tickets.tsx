import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError } from "../api/client";
import { ticketsApi } from "../api/endpoints";
import { Alert, Badge, Button, Card, EmptyState, ErrorState, LoadingState, Select, formatDate } from "../components/ui";
import { TICKET_FIELDS } from "./SubmitTicket";

export default function Tickets() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("open");
  const [error, setError] = useState<string | null>(null);
  const { data, isLoading, isError, error: loadError, refetch } = useQuery({
    queryKey: ["tickets", status],
    queryFn: () => ticketsApi.list(status),
  });
  const toggle = useMutation({
    mutationFn: ({ id, next }: { id: number; next: "open" | "resolved" }) => ticketsApi.setStatus(id, next),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["tickets"] }),
    onError: (e) => setError(e instanceof ApiError ? e.message : "Could not update the ticket."),
  });
  const label = (v: string) => TICKET_FIELDS.find((f) => f.value === v)?.label ?? v;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Help tickets</h1>
          <p className="mt-1 text-slate-600">Requests submitted by other teams through the public form.</p>
        </div>
        <div className="w-40">
          <Select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filter by status">
            <option value="open">Open</option>
            <option value="resolved">Resolved</option>
            <option value="">All</option>
          </Select>
        </div>
      </header>
      {error && <Alert tone="error">{error}</Alert>}
      {isLoading && <LoadingState />}
      {isError && <ErrorState message={loadError.message} retry={() => refetch()} />}
      {data && data.items.length === 0 && (
        <Card>
          <EmptyState title="No tickets" description="New tickets from other teams will appear here." />
        </Card>
      )}
      <div className="space-y-4">
        {data?.items.map((t) => (
          <Card key={t.id} className="p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="font-semibold text-slate-900">{t.team}</h2>
                <p className="mt-0.5 text-xs text-slate-500">Submitted {formatDate(t.created_at)}</p>
              </div>
              <div className="flex items-center gap-2">
                <Badge tone="blue">{label(t.field)}</Badge>
                <Badge tone={t.status === "open" ? "yellow" : "green"}>{t.status === "open" ? "Open" : "Resolved"}</Badge>
              </div>
            </div>
            <p className="mt-3 whitespace-pre-line text-sm text-slate-700">{t.description}</p>
            <dl className="mt-3 space-y-1 text-sm">
              <div>
                <dt className="inline font-medium text-slate-600">Contact: </dt>
                <dd className="inline text-slate-800">{t.contact}</dd>
              </div>
              {t.drive_link && (
                <div>
                  <dt className="inline font-medium text-slate-600">Drive file: </dt>
                  <dd className="inline">
                    <a href={t.drive_link} target="_blank" rel="noopener noreferrer" className="break-all text-brand-700 hover:underline">
                      {t.drive_link}
                    </a>
                  </dd>
                </div>
              )}
            </dl>
            <div className="mt-4">
              <Button
                size="sm"
                variant="secondary"
                disabled={toggle.isPending}
                onClick={() => {
                  setError(null);
                  toggle.mutate({ id: t.id, next: t.status === "open" ? "resolved" : "open" });
                }}
              >
                {t.status === "open" ? "Mark resolved" : "Reopen"}
              </Button>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
