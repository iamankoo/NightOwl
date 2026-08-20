"use client";

import EntityCrudSection from "@/components/knowledge-base/EntityCrudSection";
import type { FieldConfig, FormValues } from "@/components/knowledge-base/fieldTypes";
import { makeCrudClient } from "@/lib/knowledgeBaseApi";
import type { AnswerBankEntry, AnswerBankInput } from "@/lib/types";

const api = makeCrudClient<AnswerBankEntry, AnswerBankInput>("/api/answer-bank");

const fields: FieldConfig[] = [
  { name: "question", label: "Question", type: "text", required: true },
  { name: "category", label: "Category", type: "text" },
  { name: "tags", label: "Tags", type: "list" },
  { name: "answer", label: "Answer", type: "textarea", required: true },
];

const emptyValues: FormValues = { question: "", category: "", tags: "", answer: "" };

function toFormValues(item: AnswerBankEntry): FormValues {
  return {
    question: item.question,
    category: item.category ?? "",
    tags: item.tags.join(", "),
    answer: item.answer,
  };
}

function fromFormValues(values: FormValues): AnswerBankInput {
  return {
    question: values.question,
    category: values.category || null,
    tags: values.tags
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean),
    answer: values.answer,
  };
}

export default function AnswerBankPage() {
  return (
    <div className="flex flex-1 flex-col items-center gap-6 px-6 py-12">
      <div className="w-full max-w-3xl">
        <h1 className="text-2xl font-semibold text-zinc-900 dark:text-zinc-50">
          Answer Bank
        </h1>
        <p className="mt-1 text-sm text-zinc-600 dark:text-zinc-400">
          Reusable answers to common application questions. When NightOwl
          encounters a question, it checks here (an exact match on the
          question, normalized) before ever calling the AI model.
        </p>
      </div>
      <div className="w-full max-w-3xl">
        <EntityCrudSection
          title="Answer Bank"
          fields={fields}
          api={api}
          emptyValues={emptyValues}
          toFormValues={toFormValues}
          fromFormValues={fromFormValues}
          renderSummary={(item) => (
            <div>
              <p className="font-medium text-zinc-900 dark:text-zinc-100">
                {item.question}
              </p>
              <p className="line-clamp-1 text-xs text-zinc-500">{item.answer}</p>
              <div className="mt-1 flex flex-wrap gap-1">
                {item.category && (
                  <span className="text-xs text-zinc-400">{item.category}</span>
                )}
                {item.tags.map((tag) => (
                  <span
                    key={tag}
                    className="rounded-full bg-zinc-100 px-1.5 py-0.5 text-xs text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400"
                  >
                    {tag}
                  </span>
                ))}
              </div>
            </div>
          )}
        />
      </div>
    </div>
  );
}
