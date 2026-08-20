import { getJson, sendJson } from "@/lib/apiClient";
import type {
  AIStatus,
  AnswerLength,
  CoverLetter,
  CoverLetterLength,
  CoverLetterStyle,
  JobAnalysis,
  MatchResumesResult,
  QuestionAnswer,
} from "@/lib/types";

export function getAIStatus(): Promise<AIStatus> {
  return getJson<AIStatus>("/api/ai/status");
}

export function analyzeJob(jobDescription: string): Promise<JobAnalysis> {
  return sendJson<JobAnalysis>("/api/ai/analyze-job", "POST", {
    job_description: jobDescription,
  });
}

export function matchResumes(jobDescription: string): Promise<MatchResumesResult> {
  return sendJson<MatchResumesResult>("/api/ai/match-resumes", "POST", {
    job_description: jobDescription,
  });
}

export interface AnswerQuestionParams {
  question: string;
  jobDescription?: string;
  resumeId?: string;
  answerLength?: AnswerLength;
  formContext?: string;
}

export function answerQuestion(params: AnswerQuestionParams): Promise<QuestionAnswer> {
  return sendJson<QuestionAnswer>("/api/ai/answer-question", "POST", {
    question: params.question,
    job_description: params.jobDescription || null,
    resume_id: params.resumeId || null,
    answer_length: params.answerLength ?? "medium",
    form_context: params.formContext || null,
  });
}

export interface GenerateCoverLetterParams {
  jobDescription: string;
  resumeId?: string;
  style?: CoverLetterStyle;
  length?: CoverLetterLength;
}

export function generateCoverLetter(params: GenerateCoverLetterParams): Promise<CoverLetter> {
  return sendJson<CoverLetter>("/api/ai/generate-cover-letter", "POST", {
    job_description: params.jobDescription,
    resume_id: params.resumeId || null,
    style: params.style ?? "professional",
    length: params.length ?? "standard",
  });
}
