import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Class names: clsx for conditions, tailwind-merge so a later class wins (frontend.md §9). */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}
