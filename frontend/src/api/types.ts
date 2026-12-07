// Short names for the generated schema types (src/api/schema.d.ts). Aliases only: every shape
// comes from the backend's OpenAPI schema, never written by hand (frontend AGENTS.md).
import type { components } from "@/api/schema";

type S = components["schemas"];

export type Me = S["MeOut"];
export type Settings = S["SettingsOut"];
export type Provider = S["ProviderOut"];
export type ApiKey = S["KeyOut"];
export type Model = S["ModelOut"];
export type Models = S["ModelsOut"];
export type LlmStatus = S["LLMStatus"];

export type TopicSummary = S["TopicSummaryOut"];
export type TopicDetail = S["TopicDetailOut"];
export type TopicStatus = S["TopicStatus"];
export type DetailLevel = S["DetailLevel"];
export type Prerequisite = S["PrerequisiteOut"];
export type PrerequisiteState = S["PrerequisiteState"];
export type IdTitle = S["IdTitle"];
export type DeleteImpact = S["DeleteImpactOut"];

export type Video = S["VideoOut"];
export type VideoStatus = S["VideoStatus"];

export type TestItem = S["TestItemOut"];
export type TestStatus = S["TestStatus"];
export type TestMode = S["TestMode"];
export type Difficulty = S["Difficulty"];
export type QuestionType = S["QuestionType"];
export type TestForTaking = S["TestForTakingOut"];
export type PublicQuestion = S["PublicQuestionOut"];
export type SavedAnswer = S["SavedAnswerOut"];
export type AnswerIn = S["AnswerIn"];
export type TestResult = S["TestResultOut"];
export type ResultItem = S["ResultItemOut"];

export type Chat = S["ChatOut"];
export type ChatMessage = S["ChatMessageOut"];
export type ChatConcept = S["ChatConceptOut"];

/** The config panels whose model choice is remembered (`settings.last_models`, backend.md §3.0). */
export type ModelPanel = "explanation" | "video" | "test" | "chat";
