// Browser speech input/output. No provider keys and no backend audio storage.
let recognition = null;
let finalText = "";

export function voiceSupported() {
  return !!(window.SpeechRecognition || window.webkitSpeechRecognition);
}

export function startVoiceInput(onResult, onFinal, onError) {
  const Ctor = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Ctor) {
    if (onError) onError(new Error("speech recognition unsupported"));
    return false;
  }
  stopVoiceInput();
  finalText = "";
  recognition = new Ctor();
  recognition.lang = "zh-CN";
  recognition.interimResults = true;
  recognition.continuous = false;
  recognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const text = event.results[i][0].transcript;
      if (event.results[i].isFinal) finalText += text;
      else interim += text;
    }
    if (onResult) onResult((finalText + interim).trim());
  };
  recognition.onerror = (event) => {
    if (onError) onError(new Error(event.error || "speech error"));
  };
  recognition.onend = () => {
    if (finalText.trim() && onFinal) onFinal(finalText.trim());
    recognition = null;
  };
  recognition.start();
  return true;
}

export function stopVoiceInput() {
  if (recognition) {
    try { recognition.stop(); } catch (e) {}
    recognition = null;
  }
}

export function speakText(text) {
  if (!text || !window.speechSynthesis) return false;
  const utterance = new SpeechSynthesisUtterance(String(text));
  utterance.lang = "zh-CN";
  window.speechSynthesis.speak(utterance);
  return true;
}
