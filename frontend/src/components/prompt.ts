/** The backend's limit for every free-text prompt (backend.md §6.7). */
export const MAX_PROMPT = 4000;

/** The backend's limit for a topic title (`MAX_TOPIC`, api/schemas/common.py). */
export const MAX_TOPIC = 200;

/** The prompt as the API wants it: trimmed, and null when empty. */
export function promptOrNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}
