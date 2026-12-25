"use client";

/**
 * Speaking a question and hearing the answer, with what the browser already has (Web Speech
 * API). Browsers without it, for example Firefox, simply don't show the microphone.
 */
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

type Heard = { results: ArrayLike<ArrayLike<{ transcript: string }>> };

/** The part of SpeechRecognition that we use. TypeScript doesn't know it yet. */
type Recognition = {
  lang: string;
  interimResults: boolean;
  onresult: ((event: Heard) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
  abort(): void;
};

type SpeechWindow = {
  SpeechRecognition?: new () => Recognition;
  webkitSpeechRecognition?: new () => Recognition;
};

const recognizer = () => {
  const { SpeechRecognition, webkitSpeechRecognition } = window as unknown as SpeechWindow;
  return SpeechRecognition ?? webkitSpeechRecognition;
};

const PROBLEMS: Record<string, string> = {
  "not-allowed": "The microphone is blocked for this site. Allow it in your browser's settings.",
  "service-not-allowed": "Your browser doesn't allow voice input here. You can type instead.",
  "audio-capture": "No microphone was found.",
  "no-speech": "I didn't hear anything. Tap the microphone and try again.",
  network: "Voice input needs a connection, and it didn't answer. You can type instead.",
};

/** "74/4 after 10.3 overs" is read aloud as "74 for 4 after 10.3 overs". */
export const spoken = (text: string) => text.replace(/\b(\d+)\/(\d+)\b/g, "$1 for $2");

const never = () => () => {};

export function useVoice(onHeard: (text: string) => void, onQuestion: (text: string) => void) {
  const supported = useSyncExternalStore(never, () => !!recognizer(), () => false);
  const [listening, setListening] = useState(false);
  const [reading, setReading] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const recognition = useRef<Recognition | null>(null);

  // Leaving the tab ends both the listening and the reading
  useEffect(
    () => () => {
      recognition.current?.abort();
      window.speechSynthesis?.cancel();
    },
    [],
  );

  function listen() {
    const Recognizer = recognizer();
    if (!Recognizer || listening) return;
    window.speechSynthesis?.cancel();
    // iPhones only read aloud if speaking started with a tap. This silent one counts.
    window.speechSynthesis?.speak(new SpeechSynthesisUtterance(""));
    let text = "";
    const current = new Recognizer();
    current.lang = "en-IN";
    current.interimResults = true;
    current.onresult = ({ results }) => {
      text = Array.from(results, (result) => result[0].transcript).join("").trim();
      onHeard(text);
    };
    current.onerror = ({ error }) => {
      if (error !== "aborted") setProblem(PROBLEMS[error] ?? "That didn't work. Try again.");
    };
    // Always comes last, after a result or an error
    current.onend = () => {
      setListening(false);
      recognition.current = null;
      if (text) onQuestion(text);
    };
    recognition.current = current;
    setProblem(null);
    setListening(true);
    current.start();
  }

  function read(text: string) {
    const speech = window.speechSynthesis;
    if (!speech) return;
    const utterance = new SpeechSynthesisUtterance(spoken(text));
    utterance.lang = /[\u0900-\u097f]/.test(text) ? "hi-IN" : "en-IN";
    utterance.onend = utterance.onerror = () => setReading(false);
    speech.cancel();
    setReading(true);
    speech.speak(utterance);
  }

  function stop() {
    recognition.current?.stop(); // what was heard so far still counts
    window.speechSynthesis?.cancel();
    setReading(false);
  }

  const clearProblem = () => setProblem(null);
  return { supported, listening, reading, problem, clearProblem, listen, read, stop };
}
