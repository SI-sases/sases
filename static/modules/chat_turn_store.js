// Pure event reducer for chat events.
export class ChatTurnStore {
  constructor(conversationId) {
    this.conversationId = conversationId;
    this.lastSeq = 0;
    this.status = 'idle';
    this.turnId = null;
    this.messages = [];
    this.pending = [];
  }

  reset(conversationId) {
    this.conversationId = conversationId;
    this.lastSeq = 0;
    this.status = 'idle';
    this.turnId = null;
    this.messages = [];
    this.pending = [];
  }

  apply(event) {
    if (!event || !event.seq || event.seq <= this.lastSeq) return false;
    this.lastSeq = event.seq;
    const payload = event.payload || {};
    if (event.type === 'user') {
      this.messages.push({ role: 'user', text: payload.content || '' });
      this.status = 'running';
      this.turnId = event.turn_id || this.turnId;
    } else if (event.type === 'assistant_delta') {
      const last = this.messages[this.messages.length - 1];
      if (last && last.role === 'assistant') last.text += payload.text || '';
      else this.messages.push({ role: 'assistant', text: payload.text || '' });
      this.status = 'streaming';
    } else if (event.type === 'final') {
      this.messages.push({ role: 'assistant', text: payload.reply || '' });
      this.status = 'completed';
    } else if (event.type === 'turn_end') {
      this.status = payload.status === 'cancelled' ? 'cancelled' : 'completed';
    } else if (event.type === 'error') {
      this.status = 'failed';
      this.messages.push({ role: 'error', text: payload.error || 'error' });
    }
    return true;
  }

  applyAll(events) {
    for (const ev of (events || [])) this.apply(ev);
    return this;
  }
}
