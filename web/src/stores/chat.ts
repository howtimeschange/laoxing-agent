import { create } from "zustand";
import { streamSSE, createSession, listSessions, getSession } from "../lib/api";

export interface Message {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: number;
}

interface ChatStore {
  sessions: { session_id: string; title: string; updated_at: number }[];
  activeSessionId: string | null;
  messages: Message[];
  isLoading: boolean;
  error: string | null;

  loadSessions: () => Promise<void>;
  selectSession: (id: string) => Promise<void>;
  newSession: (title?: string) => Promise<void>;
  sendMessage: (text: string) => Promise<void>;
  interrupt: () => void;
  clearError: () => void;
}

export const useChatStore = create<ChatStore>((set, get) => ({
  sessions: [],
  activeSessionId: null,
  messages: [],
  isLoading: false,
  error: null,

  loadSessions: async () => {
    try {
      const data = await listSessions(50, 0);
      set({ sessions: data.sessions || [] });
    } catch (e) {
      set({ error: `Failed to load sessions: ${e}` });
    }
  },

  selectSession: async (id: string) => {
    set({ activeSessionId: id, messages: [], isLoading: true, error: null });
    try {
      const data = await getSession(id);
      set({ messages: data.messages || [], isLoading: false });
    } catch (e) {
      set({ error: `Failed to load session: ${e}`, isLoading: false });
    }
  },

  newSession: async (title?: string) => {
    try {
      const data = await createSession(title);
      const session = data.session;
      set((s) => ({
        activeSessionId: session.session_id,
        messages: [],
        sessions: [session, ...s.sessions],
      }));
    } catch (e) {
      set({ error: `Failed to create session: ${e}` });
    }
  },

  sendMessage: async (text: string) => {
    const { activeSessionId } = get();
    if (!activeSessionId) {
      await get().newSession();
    }
    const sid = get().activeSessionId!;

    const userMsg: Message = {
      id: crypto.randomUUID(),
      role: "user",
      content: text,
      timestamp: Date.now(),
    };

    set((s) => ({
      messages: [...s.messages, userMsg],
      isLoading: true,
      error: null,
    }));

    try {
      const assistantId = crypto.randomUUID();
      set((s) => ({
        messages: [
          ...s.messages,
          { id: assistantId, role: "assistant", content: "", timestamp: Date.now() },
        ],
      }));

      for await (const event of streamSSE(sid, text)) {
        if (event.type === "error") {
          set((s) => ({
            messages: s.messages.map((m) =>
              m.id === assistantId ? { ...m, content: `Error: ${event.error}` } : m
            ),
            isLoading: false,
          }));
          return;
        }
        if (event.content !== undefined) {
          set((s) => ({
            messages: s.messages.map((m) =>
              m.id === assistantId ? { ...m, content: m.content + event.content } : m
            ),
          }));
        }
      }
    } catch (e) {
      set({ error: `Send failed: ${e}` });
    } finally {
      set({ isLoading: false });
    }
  },

  interrupt: () => {
    const { activeSessionId } = get();
    if (activeSessionId) {
      import("../lib/api").then(({ interruptSession }) => {
        interruptSession(activeSessionId);
      });
    }
  },

  clearError: () => set({ error: null }),
}));
