// ChatView owns the conversation lifecycle and its QueueDock.
import { chatSessionStore } from './chat_session_store.js';
import { refreshQueue } from './queue_dock.js';

export class ChatView {
  constructor(root = document) {
    this.root = root;
    this.unsubscribe = null;
    this.cid = null;
  }

  async mount(cid) {
    this.cid = cid ? parseInt(cid, 10) : null;
    chatSessionStore.setConversation(this.cid);
    await refreshQueue(this.cid);
    this.unsubscribe = chatSessionStore.subscribe(() => {
      const box = this.root.getElementById('queue-dock');
      if (box && chatSessionStore.active) {
        box.dataset.turn = chatSessionStore.active.turnId || '';
        box.dataset.status = chatSessionStore.active.status || 'idle';
      }
    });
  }

  unmount() {
    if (this.unsubscribe) this.unsubscribe();
    this.unsubscribe = null;
    this.cid = null;
  }
}
