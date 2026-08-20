"use client";

import { useEffect, useState } from "react";

import EntityForm from "@/components/knowledge-base/EntityForm";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { sectionClass } from "@/components/profile/formStyles";

interface CrudClient<TRead extends { id: string }, TInput> {
  list: () => Promise<TRead[]>;
  create: (payload: TInput) => Promise<TRead>;
  update: (id: string, payload: TInput) => Promise<TRead>;
  remove: (id: string) => Promise<void>;
}

interface Props<TRead extends { id: string }, TInput> {
  title: string;
  description?: string;
  fields: FieldConfig[];
  api: CrudClient<TRead, TInput>;
  emptyValues: FormValues;
  toFormValues: (item: TRead) => FormValues;
  fromFormValues: (values: FormValues) => TInput;
  renderSummary: (item: TRead) => React.ReactNode;
}

type LoadState<T> =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: T[] };

export default function EntityCrudSection<TRead extends { id: string }, TInput>({
  title,
  description,
  fields,
  api,
  emptyValues,
  toFormValues,
  fromFormValues,
  renderSummary,
}: Props<TRead, TInput>) {
  const [state, setState] = useState<LoadState<TRead>>({ status: "loading" });
  const [editingId, setEditingId] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [values, setValues] = useState<FormValues>(emptyValues);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Refetches without resetting to the "loading" state first, so the
  // existing list stays visible (no flicker) while a background refresh
  // runs after a create/update/delete.
  const refresh = () => {
    api
      .list()
      .then((items) => setState({ status: "ready", items }))
      .catch((err) =>
        setState({
          status: "error",
          message: err instanceof Error ? err.message : "Failed to load",
        }),
      );
  };

  useEffect(() => {
    refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const openAddForm = () => {
    setEditingId(null);
    setValues(emptyValues);
    setFormError(null);
    setFormOpen(true);
  };

  const openEditForm = (item: TRead) => {
    setEditingId(item.id);
    setValues(toFormValues(item));
    setFormError(null);
    setFormOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setFormError(null);
    try {
      const payload = fromFormValues(values);
      if (editingId) {
        await api.update(editingId, payload);
      } else {
        await api.create(payload);
      }
      setFormOpen(false);
      refresh();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Failed to save");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.remove(id);
      refresh();
    } catch (err) {
      setState({
        status: "error",
        message: err instanceof Error ? err.message : "Failed to delete",
      });
    }
  };

  return (
    <section className={sectionClass}>
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-zinc-900 dark:text-zinc-50">
            {title}
          </h2>
          {description && (
            <p className="text-sm text-zinc-600 dark:text-zinc-400">{description}</p>
          )}
        </div>
        <button
          type="button"
          onClick={openAddForm}
          className="rounded-md bg-zinc-900 px-3 py-1.5 text-sm font-medium text-white hover:bg-zinc-700 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
        >
          + Add
        </button>
      </div>

      {formOpen && (
        <form
          onSubmit={handleSubmit}
          className="flex flex-col gap-3 rounded-md border border-zinc-200 p-4 dark:border-zinc-800"
        >
          <EntityForm
            fields={fields}
            values={values}
            onChange={(name, value) => setValues((prev) => ({ ...prev, [name]: value }))}
          />
          <div className="flex items-center gap-3">
            <button
              type="submit"
              disabled={saving}
              className="rounded-md bg-zinc-900 px-4 py-1.5 text-sm font-medium text-white hover:bg-zinc-700 disabled:opacity-50 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
            >
              {saving ? "Saving…" : editingId ? "Save changes" : "Add"}
            </button>
            <button
              type="button"
              onClick={() => setFormOpen(false)}
              className="rounded-md border border-zinc-300 px-4 py-1.5 text-sm text-zinc-700 hover:bg-zinc-100 dark:border-zinc-700 dark:text-zinc-300 dark:hover:bg-zinc-800"
            >
              Cancel
            </button>
            {formError && <span className="text-sm text-red-600">{formError}</span>}
          </div>
        </form>
      )}

      {state.status === "loading" && (
        <p className="text-sm text-zinc-500" data-testid={`${title}-loading`}>
          Loading…
        </p>
      )}
      {state.status === "error" && (
        <p className="text-sm text-red-600" data-testid={`${title}-error`}>
          {state.message}
        </p>
      )}
      {state.status === "ready" && state.items.length === 0 && (
        <p className="text-sm text-zinc-500" data-testid={`${title}-empty`}>
          Nothing added yet.
        </p>
      )}
      {state.status === "ready" && state.items.length > 0 && (
        <ul className="flex flex-col gap-2">
          {state.items.map((item) => (
            <li
              key={item.id}
              className="flex items-center justify-between gap-3 rounded-md border border-zinc-200 p-3 text-sm dark:border-zinc-800"
            >
              <div className="min-w-0">{renderSummary(item)}</div>
              <div className="flex shrink-0 gap-3">
                <button
                  type="button"
                  onClick={() => openEditForm(item)}
                  className="text-xs text-zinc-600 underline hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-50"
                >
                  Edit
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(item.id)}
                  className="text-xs text-red-600 hover:underline dark:text-red-400"
                >
                  Delete
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
