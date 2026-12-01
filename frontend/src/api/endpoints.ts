/** Per-resource API functions. Server-state hooks live in src/api/hooks.ts. */

import { api } from "./client";
import type {
  Adjustment,
  CurrentUser,
  Doc,
  Ticket,
  SitePageContent,
  InventoryItem,
  Member,
  NewsPost,
  Paginated,
  Submission,
  TeamEvent,
  Template,
  TemplateVersion,
} from "./types";

// --- Auth -------------------------------------------------------------------

export const authApi = {
  register: (body: { name: string; email: string; password: string }) =>
    api.post<CurrentUser>("/auth/register", body),
  login: (body: { email: string; password: string }) =>
    api.post<{ token: string; user: CurrentUser }>("/auth/login", body),
  me: () => api.get<{ user: CurrentUser | null }>("/auth/me"),
};

// --- News -------------------------------------------------------------------

export const newsApi = {
  list: (params: { includeDrafts?: boolean; perPage?: number } = {}) => {
    const q = new URLSearchParams();
    if (params.includeDrafts) q.set("include_drafts", "1");
    q.set("per_page", String(params.perPage ?? 10));
    return api.get<Paginated<NewsPost>>(`/news?${q}`);
  },
  featured: () => api.get<{ post: NewsPost | null }>("/news/featured"),
  get: (id: number) => api.get<{ post: NewsPost }>(`/news/${id}`),
  create: (body: Partial<NewsPost> & { published?: boolean; featured?: boolean }) =>
    api.post<{ post: NewsPost }>("/news", body),
  update: (id: number, body: Record<string, unknown>) =>
    api.patch<{ post: NewsPost }>(`/news/${id}`, body),
  attachFile: (id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.upload<{ post: NewsPost }>(`/news/${id}/file`, form);
  },
  removeFile: (id: number) => api.delete<{ post: NewsPost }>(`/news/${id}/file`),
  downloadFile: async (id: number, filename: string) => {
    const res = await api.fetch(`/news/${id}/file`);
    if (!res.ok) throw new Error("Could not download the file.");
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
};

// --- Editable public pages ------------------------------------------------------

export const pagesApi = {
  get: (key: string) => api.get<{ page: SitePageContent }>(`/pages/${key}`),
  update: (key: string, body: { title: string; body: string }) =>
    api.put<{ page: SitePageContent }>(`/pages/${key}`, body),
};

// --- Tickets ---------------------------------------------------------------------

export const ticketsApi = {
  submit: (body: Record<string, string>) => api.post<{ ok: true }>("/tickets", body),
  list: (status = "") =>
    api.get<{ items: Ticket[]; total: number }>(`/tickets${status ? `?status=${status}` : ""}`),
  setStatus: (id: number, status: "open" | "resolved") => api.patch<Ticket>(`/tickets/${id}`, { status }),
};

// --- Documents ----------------------------------------------------------------

export const docsApi = {
  list: (params: { search?: string; category?: string } = {}) => {
    const q = new URLSearchParams();
    if (params.search) q.set("search", params.search);
    if (params.category) q.set("category", params.category);
    return api.get<{ items: Doc[]; total: number }>(`/documents?${q}`);
  },
  categories: () => api.get<{ items: string[] }>("/documents/categories"),
  get: (slug: string) => api.get<Doc>(`/documents/${slug}`),
  create: (body: Record<string, unknown>) => api.post<Doc>("/documents", body),
  createWithFile: (form: FormData) => api.upload<Doc>("/documents", form),
  downloadFile: async (slug: string, filename: string) => {
    const res = await api.fetch(`/documents/${slug}/file`);
    if (!res.ok) throw new Error("Could not download the file.");
    const url = URL.createObjectURL(await res.blob());
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
  update: (slug: string, body: Record<string, unknown>) => api.patch<Doc>(`/documents/${slug}`, body),
};

// --- Events -------------------------------------------------------------------

export const eventsApi = {
  list: (upcomingOnly = true) => api.get<{ items: TeamEvent[] }>(`/events${upcomingOnly ? "?upcoming=1" : ""}`),
  create: (body: Record<string, unknown>) => api.post<TeamEvent>("/events", body),
  update: (id: number, body: Record<string, unknown>) => api.patch<TeamEvent>(`/events/${id}`, body),
  remove: (id: number) => api.delete<{ ok: boolean }>(`/events/${id}`),
};

// --- Members -------------------------------------------------------------------

export const membersApi = {
  list: (params: { status?: string; role?: string; page?: number } = {}) => {
    const q = new URLSearchParams();
    if (params.status) q.set("status", params.status);
    if (params.role) q.set("role", params.role);
    q.set("per_page", "100");
    return api.get<Paginated<Member>>(`/members?${q}`);
  },
  get: (id: number) => api.get<Member>(`/members/${id}`),
  setRole: (id: number, role: string) => api.patch<Member>(`/members/${id}`, { role }),
  approve: (id: number) => api.post<Member>(`/members/${id}/approve`),
  suspend: (id: number) => api.post<Member>(`/members/${id}/suspend`),
  remove: (id: number) => api.delete<{ ok: boolean }>(`/members/${id}`),
};

// --- Uploads (news images) ---------------------------------------------------

export const uploadsApi = {
  upload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api.upload<{ url: string; filename: string }>("/uploads", form);
  },
};

// --- Scouting -----------------------------------------------------------------

export const scoutingApi = {
  listTemplates: (allStatuses = false) =>
    api.get<{ items: Template[]; total: number }>(`/scouting/templates${allStatuses ? "" : "?status=active"}`),
  getTemplate: (id: number) => api.get<Template>(`/scouting/templates/${id}`),
  createTemplate: (body: Record<string, unknown>) => api.post<Template>("/scouting/templates", body),
  updateTemplate: (id: number, body: Record<string, unknown>) =>
    api.patch<Template>(`/scouting/templates/${id}`, body),
  templateVersion: (templateId: number, version: number) =>
    api.get<TemplateVersion>(`/scouting/templates/${templateId}/versions/${version}`),
  listSubmissions: (params: {
    event?: string;
    team?: number;
    match?: string;
    template?: number;
    page?: number;
  } = {}) => {
    const q = new URLSearchParams();
    if (params.event) q.set("event", params.event);
    if (params.team) q.set("team", String(params.team));
    if (params.match) q.set("match", params.match);
    if (params.template) q.set("template", String(params.template));
    q.set("per_page", "50");
    return api.get<Paginated<Submission>>(`/scouting/submissions?${q}`);
  },
  getSubmission: (id: number) => api.get<Submission>(`/scouting/submissions/${id}`),
  createSubmission: (body: {
    event_name: string;
    team_number: number;
    match_key?: string | null;
    template_id: number;
    answers: Record<string, unknown>;
  }) => api.post<Submission>("/scouting/submissions", body),
  updateSubmission: (id: number, body: Record<string, unknown>) =>
    api.patch<Submission>(`/scouting/submissions/${id}`, body),
  deleteSubmission: (id: number) => api.delete<{ ok: boolean }>(`/scouting/submissions/${id}`),
};

// --- Inventory -----------------------------------------------------------------

export const inventoryApi = {
  listItems: (params: { search?: string; category?: string; location?: string; includeArchived?: boolean } = {}) => {
    const q = new URLSearchParams();
    if (params.search) q.set("search", params.search);
    if (params.category) q.set("category", params.category);
    if (params.location) q.set("location", params.location);
    if (params.includeArchived) q.set("include_archived", "1");
    return api.get<{ items: InventoryItem[]; total: number }>(`/inventory/items?${q}`);
  },
  categories: () => api.get<{ items: string[] }>("/inventory/categories"),
  getItem: (id: number) => api.get<InventoryItem>(`/inventory/items/${id}`),
  createItem: (body: Record<string, unknown>) => api.post<InventoryItem>("/inventory/items", body),
  updateItem: (id: number, body: Record<string, unknown>) =>
    api.patch<InventoryItem>(`/inventory/items/${id}`, body),
  adjust: (id: number, body: { quantity_change: number; reason: string }) =>
    api.post<{ item: InventoryItem; adjustment_created: boolean }>(`/inventory/items/${id}/adjust`, body),
  itemAdjustments: (id: number) =>
    api.get<{ items: Adjustment[]; total: number }>(`/inventory/items/${id}/adjustments`),
  allAdjustments: () => api.get<Paginated<Adjustment>>("/inventory/adjustments"),
};
