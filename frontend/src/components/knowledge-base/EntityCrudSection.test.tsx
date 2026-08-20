import { fireEvent, render, screen, waitFor } from "@testing-library/react";

import EntityCrudSection from "./EntityCrudSection";
import type { FieldConfig } from "./fieldTypes";

interface Item {
  id: string;
  name: string;
}

const fields: FieldConfig[] = [{ name: "name", label: "Name", type: "text", required: true }];

function makeFakeApi(initial: Item[] = []) {
  let items = [...initial];
  let nextId = 1;
  return {
    list: jest.fn(async () => items),
    create: jest.fn(async (payload: { name: string }) => {
      const item = { id: `id-${nextId++}`, name: payload.name };
      items = [...items, item];
      return item;
    }),
    update: jest.fn(async (id: string, payload: { name: string }) => {
      items = items.map((i) => (i.id === id ? { ...i, name: payload.name } : i));
      return items.find((i) => i.id === id)!;
    }),
    remove: jest.fn(async (id: string) => {
      items = items.filter((i) => i.id !== id);
    }),
  };
}

function renderSection(api: ReturnType<typeof makeFakeApi>) {
  return render(
    <EntityCrudSection
      title="Widgets"
      fields={fields}
      api={api}
      emptyValues={{ name: "" }}
      toFormValues={(item: Item) => ({ name: item.name })}
      fromFormValues={(values) => ({ name: values.name })}
      renderSummary={(item: Item) => <span>{item.name}</span>}
    />,
  );
}

describe("EntityCrudSection", () => {
  it("shows an empty state when there are no items", async () => {
    const api = makeFakeApi([]);
    renderSection(api);
    expect(await screen.findByTestId("Widgets-empty")).toBeInTheDocument();
  });

  it("lists existing items", async () => {
    const api = makeFakeApi([{ id: "id-1", name: "Existing Widget" }]);
    renderSection(api);
    expect(await screen.findByText("Existing Widget")).toBeInTheDocument();
  });

  it("adds a new item", async () => {
    const api = makeFakeApi([]);
    renderSection(api);
    await screen.findByTestId("Widgets-empty");

    fireEvent.click(screen.getByRole("button", { name: "+ Add" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "New Widget" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    await waitFor(() => expect(api.create).toHaveBeenCalledWith({ name: "New Widget" }));
    expect(await screen.findByText("New Widget")).toBeInTheDocument();
  });

  it("edits an existing item", async () => {
    const api = makeFakeApi([{ id: "id-1", name: "Old Name" }]);
    renderSection(api);
    await screen.findByText("Old Name");

    fireEvent.click(screen.getByRole("button", { name: "Edit" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "New Name" } });
    fireEvent.click(screen.getByRole("button", { name: "Save changes" }));

    await waitFor(() =>
      expect(api.update).toHaveBeenCalledWith("id-1", { name: "New Name" }),
    );
    expect(await screen.findByText("New Name")).toBeInTheDocument();
  });

  it("deletes an item", async () => {
    const api = makeFakeApi([{ id: "id-1", name: "To Delete" }]);
    renderSection(api);
    await screen.findByText("To Delete");

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    await waitFor(() => expect(api.remove).toHaveBeenCalledWith("id-1"));
    expect(await screen.findByTestId("Widgets-empty")).toBeInTheDocument();
  });

  it("shows an error state when loading fails", async () => {
    const api = makeFakeApi([]);
    api.list.mockRejectedValueOnce(new Error("boom"));
    renderSection(api);
    expect(await screen.findByTestId("Widgets-error")).toHaveTextContent("boom");
  });

  it("shows a form error when saving fails", async () => {
    const api = makeFakeApi([]);
    api.create.mockRejectedValueOnce(new Error("save failed"));
    renderSection(api);
    await screen.findByTestId("Widgets-empty");

    fireEvent.click(screen.getByRole("button", { name: "+ Add" }));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "X" } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));

    expect(await screen.findByText("save failed")).toBeInTheDocument();
  });
});
