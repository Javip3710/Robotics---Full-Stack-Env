import { useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api/client";
import { ticketsApi } from "../api/endpoints";
import { Alert, Button, Card, Field, Input, Select, Textarea } from "../components/ui";

export const TICKET_FIELDS = [
  { value: "electrical", label: "Electrical" },
  { value: "mechanical", label: "Mechanical" },
  { value: "programming", label: "Programming" },
  { value: "cad", label: "CAD" },
  { value: "manufacturing", label: "Manufacturing a piece" },
];

const blank = { team: "", field: "", description: "", drive_link: "", contact: "", website: "" };

export default function SubmitTicket() {
  const [form, setForm] = useState(blank);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);

  const set = (key: keyof typeof blank) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    const next: Record<string, string> = {};
    if (!form.team.trim()) next.team = "Team number or name is required.";
    if (!form.field) next.field = "Choose a field.";
    if (!form.description.trim()) next.description = "A short description is required.";
    if (!form.contact.trim()) next.contact = "Contact info is required.";
    setErrors(next);
    setTopError(null);
    if (Object.keys(next).length) return;
    setBusy(true);
    try {
      await ticketsApi.submit(form);
      setSent(true);
      setForm(blank);
    } catch (err) {
      if (err instanceof ApiError && err.details) setErrors(err.details);
      setTopError(err instanceof ApiError ? err.message : "Could not send the ticket.");
    } finally {
      setBusy(false);
    }
  }

  if (sent) {
    return (
      <div className="mx-auto max-w-2xl space-y-4">
        <Alert tone="success" title="Ticket sent">
          Thanks. Our mentors and captains will review it and use your contact info to follow up.
        </Alert>
        <Button variant="secondary" onClick={() => setSent(false)}>
          Submit another ticket
        </Button>{" "}
        <Link to="/" className="text-sm text-brand-700 hover:underline">
          Back to home
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <header>
        <h1 className="text-2xl font-bold">Submit a ticket</h1>
        <p className="mt-1 text-slate-600">Ask Robo-Nerds for help. Fields marked * are required.</p>
      </header>
      {topError && (
        <Alert tone="error" title="Could not send">
          {topError}
        </Alert>
      )}
      <Card className="p-6">
        <form onSubmit={submit} className="space-y-5" noValidate>
          <Field label="Team number / name" htmlFor="t-team" required error={errors.team}>
            <Input id="t-team" value={form.team} onChange={set("team")} maxLength={120} />
          </Field>
          <Field label="What do you need help with?" htmlFor="t-field" required error={errors.field}>
            <Select id="t-field" value={form.field} onChange={set("field")}>
              <option value="">Select a field…</option>
              {TICKET_FIELDS.map((f) => (
                <option key={f.value} value={f.value}>
                  {f.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Short description" htmlFor="t-desc" required error={errors.description}>
            <Textarea id="t-desc" value={form.description} onChange={set("description")} rows={4} maxLength={1000} />
          </Field>
          <Field
            label="Google Drive link"
            htmlFor="t-drive"
            error={errors.drive_link}
            help="Optional. Make sure the file is shared so our team can open it."
          >
            <Input id="t-drive" type="url" value={form.drive_link} onChange={set("drive_link")} placeholder="https://drive.google.com/..." />
          </Field>
          <Field label="Contact info" htmlFor="t-contact" required error={errors.contact} help="Email or phone where we can reach your team.">
            <Input id="t-contact" value={form.contact} onChange={set("contact")} maxLength={200} />
          </Field>
          {/* Honeypot: hidden from people, bots tend to fill it in. */}
          <div className="hidden" aria-hidden="true">
            <label>
              Leave blank
              <input tabIndex={-1} autoComplete="off" value={form.website} onChange={set("website")} />
            </label>
          </div>
          <Button type="submit" disabled={busy}>
            {busy ? "Sending…" : "Send ticket"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
