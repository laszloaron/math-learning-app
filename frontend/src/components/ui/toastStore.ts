import type { ReactNode } from "react";

// Toasts are pushed from anywhere (a failed mutation, "video ready" from the SSE mapping), so the
// list is a tiny external store; <Toaster/> (in the providers) renders it. Only UI state.

export interface ToastInput {
  title: string;
  description?: string;
  tone?: "info" | "success" | "error";
  /** An action, e.g. a link to the topic whose video is ready (US-20). */
  action?: ReactNode;
}

export interface ToastItem extends ToastInput {
  id: number;
}

let items: ToastItem[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function emit() {
  for (const listener of listeners) listener();
}

export function toast(input: ToastInput): void {
  items = [...items, { ...input, id: nextId++ }];
  emit();
}

export function dismissToast(id: number) {
  items = items.filter((t) => t.id !== id);
  emit();
}

export function subscribeToasts(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function getToasts(): ToastItem[] {
  return items;
}
