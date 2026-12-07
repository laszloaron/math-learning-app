// UI state that several panels share (frontend.md §7). Server data never goes here. Not
// persisted: a reload resets it, which is what US-28/29 need (a reload exits a practice test).
import { create } from "zustand";

export interface PinnedTest {
  testId: number;
  /** Its topic: the panel header names it, and deleting the topic closes the panel. */
  topicId: number;
}

interface UiState {
  practiceTest: PinnedTest | null;
  /** Topics where *Ask* was pressed in this page load (F4). */
  askClicked: ReadonlySet<number>;
  collapsed: { test: boolean; chat: boolean };
  /** Sheet state below 1024 px (F9). */
  sidebarOpen: boolean;
  rightPanelOpen: boolean;
  openPracticeTest(test: PinnedTest): void;
  closePracticeTest(): void;
  markAsk(topicId: number): void;
  clearAsk(topicId: number): void;
  setCollapsed(panel: "test" | "chat", collapsed: boolean): void;
  setSidebarOpen(open: boolean): void;
  setRightPanelOpen(open: boolean): void;
}

export const useUiStore = create<UiState>()((set) => ({
  practiceTest: null,
  askClicked: new Set(),
  collapsed: { test: false, chat: false },
  sidebarOpen: false,
  rightPanelOpen: false,
  openPracticeTest: (test) =>
    set((s) => ({ practiceTest: test, collapsed: { ...s.collapsed, test: false } })),
  closePracticeTest: () => set({ practiceTest: null }),
  markAsk: (topicId) =>
    set((s) => ({
      askClicked: new Set(s.askClicked).add(topicId),
      collapsed: { ...s.collapsed, chat: false },
    })),
  clearAsk: (topicId) =>
    set((s) => {
      const next = new Set(s.askClicked);
      next.delete(topicId);
      return { askClicked: next };
    }),
  setCollapsed: (panel, collapsed) =>
    set((s) => ({ collapsed: { ...s.collapsed, [panel]: collapsed } })),
  setSidebarOpen: (sidebarOpen) => set({ sidebarOpen }),
  setRightPanelOpen: (rightPanelOpen) => set({ rightPanelOpen }),
}));
