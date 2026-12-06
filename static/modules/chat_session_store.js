// Single source of truth for the active chat session.
import { ChatTurnStore } from './chat_turn_store.js';

const KEY = 'sases_chat_session_v2';

export class ChatSessionStore {
  constructor() {
    this.turns = new Map();
    this.listeners = new Set();
    this.activeCid = null;
  }

  get active() {
    return this.activeCid == null ? null : this.turns.get(this.activeCid) || null;
  }

  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  }

  _emit() {
    for (const fn of this.listeners) {
      try { fn(this); } catch (e) {}
    }
  }

  setConversation(cid) {
    const n = cid ? parseInt(cid, 10) : null;
    this.activeCid = n || null;
    if (n && !this.turns.has(n)) this.turns.set(n, new ChatTurnStore(n));
    this._persist();
    this._emit();
  }

  applyEvent(cid, event) {
    const n = parseInt(cid, 10);
    if (!this.turns.has(n)) this.turns.set(n, new ChatTurnStore(n));
    const changed = this.turns.get(n).apply(event);
    if (changed) { this._persist(); this._emit(); }
    return changed;
  }

  cancelActive() {
    const t = this.active;
    if (t) t.status = 'cancelled';
    this._persist();
    this._emit();
  }

  _persist() {
    try {
      const t = this.active;
      if (!t) return;
      localStorage.setItem(KEY, JSON.stringify({
        conversationId: t.conversationId, lastSeq: t.lastSeq,
        status: t.status, turnId: t.turnId
      }));
    } catch (e) {}
  }
}

export const chatSessionStore = new ChatSessionStore();
