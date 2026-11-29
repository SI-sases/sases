// Voice placeholders. Disabled until SASES_VOICE_ENABLED is turned on.
export const VOICE_ENABLED = false;

export async function startRecording() {
  throw new Error("voice disabled");
}

export async function stopRecording() {
  throw new Error("voice disabled");
}

export async function transcribe() {
  throw new Error("voice disabled");
}

export async function speak() {
  throw new Error("voice disabled");
}

export async function startCall() {
  throw new Error("voice disabled");
}

export async function endCall() {
  throw new Error("voice disabled");
}
