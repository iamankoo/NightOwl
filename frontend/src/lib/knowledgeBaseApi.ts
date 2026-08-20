import { getJson, sendJson } from "@/lib/apiClient";

/** Thin generic REST client matching the backend's generic CRUD router
 * (app/api/routes/crud_factory.py) - one implementation shared by every
 * knowledge-base entity instead of six near-identical copies. */
export function makeCrudClient<TRead extends { id: string }, TInput>(prefix: string) {
  return {
    list: () => getJson<TRead[]>(prefix),
    create: (payload: TInput) => sendJson<TRead>(prefix, "POST", payload),
    update: (id: string, payload: TInput) =>
      sendJson<TRead>(`${prefix}/${id}`, "PUT", payload),
    remove: (id: string) => sendJson<void>(`${prefix}/${id}`, "DELETE"),
  };
}
