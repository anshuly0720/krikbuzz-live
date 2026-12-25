"use client";

import { useEffect, useState, type FormEvent } from "react";

import { useVoice } from "@/hooks/useVoice";
import { ApiError, ask, type Session } from "@/lib/api";
import type { Answer } from "@/lib/types";

const MAX = 300;
const KEPT = 20;

const IDEAS = [
  "Who is the top scorer?",
  "What was the score after 5 overs?",
  "Which over cost the most runs?",
  "Who got out last?",
];

const HOW: Record<Answer["source"], string> = {
  scorecard: "Read from the scorecard",
  ai: "Written by AI and checked against the scorecard",
  none: "",
};

type Entry = Answer & { id: number; question: string; overs: string };

function Microphone() {
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" className="size-6" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
      <rect x="9" y="3" width="6" height="11" rx="3" fill="currentColor" stroke="none" />
      <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" />
    </svg>
  );
}

type Props = {
  matchId: string;
  session: Session | null;
  overs: string; // overs bowled so far: an answer is only true for that moment
};

/** Questions about this match, typed or spoken. The newest answer comes first. */
export default function AskPanel({ matchId, session, overs }: Props) {
  const [text, setText] = useState("");
  const [asking, setAsking] = useState<string | null>(null);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [wait, setWait] = useState(0); // seconds until we may ask again
  // A question that was spoken gets its answer read aloud
  const voice = useVoice(setText, (question) => void send(question.slice(0, MAX), true));

  useEffect(() => {
    if (wait === 0) return;
    const timer = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  async function send(question: string, aloud = false) {
    if (!question.trim() || asking !== null || wait > 0) return;
    setAsking(question.trim());
    setError(null);
    voice.clearProblem();
    try {
      const answer = await ask(matchId, question, session?.token);
      const entry = { ...answer, id: Date.now(), question: question.trim(), overs };
      setEntries((known) => [entry, ...known].slice(0, KEPT));
      setText("");
      if (aloud) voice.read(answer.answer);
    } catch (reason) {
      if (!(reason instanceof ApiError)) throw reason;
      if (reason.status === 429) setWait(reason.retryAfter || 10);
      else setError(reason.message); // the question stays, so it can be sent again
      setText(question);
    } finally {
      setAsking(null);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(text);
  }

  const busy = asking !== null || wait > 0;
  return (
    <div>
      <div className="border-b border-line p-4">
        <form onSubmit={submit}>
          <label htmlFor="question" className="font-semibold">
            Ask anything about this match
          </label>
          <div className="mt-1 flex gap-2">
            {voice.supported && (
              <button
                type="button"
                aria-disabled={busy}
                aria-label={voice.listening ? "Stop listening" : "Ask by voice"}
                onClick={busy ? undefined : voice.listening ? voice.stop : voice.listen}
                className={`grid size-12 shrink-0 place-items-center rounded border aria-disabled:opacity-60 ${
                  voice.listening
                    ? "listening border-out bg-out text-white"
                    : "border-muted text-link hover:border-link"
                }`}
              >
                <Microphone />
              </button>
            )}
            <input
              id="question"
              value={text}
              onChange={(event) => setText(event.target.value)}
              maxLength={MAX}
              autoComplete="off"
              enterKeyHint="send"
              aria-describedby="ask-note"
              placeholder={voice.listening ? "Listening…" : undefined}
              className="h-12 min-w-0 flex-1 rounded border border-muted bg-panel px-3 text-base"
            />
            <button
              type="submit"
              aria-disabled={busy}
              className="min-h-12 rounded bg-board px-5 font-bold text-chalk hover:brightness-125 aria-disabled:opacity-60"
            >
              Ask
            </button>
          </div>
        </form>
        <p id="ask-note" className="mt-1 min-h-6 text-sm text-muted">
          {wait > 0
            ? `That was a lot of questions. You can ask again in ${wait} s.`
            : "You get an answer from this match's data, or none at all."}
        </p>
        <p role="status" className="sr-only">
          {voice.listening && "Listening"}
        </p>
        {(error ?? voice.problem) && (
          <p role="alert" className="mt-1 rounded bg-out-soft p-3 font-semibold">
            {error ?? voice.problem}
          </p>
        )}
        {voice.reading && (
          <button
            type="button"
            onClick={voice.stop}
            className="mt-1 min-h-11 rounded border border-muted px-3 font-semibold"
          >
            Stop reading aloud
          </button>
        )}
        <ul className="mt-2 flex flex-wrap gap-2" aria-label="Questions to try">
          {IDEAS.map((idea) => (
            <li key={idea}>
              <button
                type="button"
                aria-disabled={busy}
                onClick={() => void send(idea)}
                className="min-h-11 rounded border border-line px-3 text-left font-semibold text-link hover:border-link aria-disabled:opacity-60"
              >
                {idea}
              </button>
            </li>
          ))}
        </ul>
      </div>

      <div role="log" aria-label="Answers, newest first">
        {asking && (
          <div className="border-b border-line px-4 py-3">
            <p className="font-semibold">{asking}</p>
            <p className="mt-1 text-muted">Looking it up</p>
            <div className="bone mt-2 h-5 w-3/4" />
          </div>
        )}
        <ul className="divide-y divide-line">
          {entries.map((entry) => (
            <li key={entry.id} className="px-4 py-3">
              <p className="break-words font-semibold">{entry.question}</p>
              <p className={`mt-1 break-words ${entry.refused ? "text-muted" : "text-lg leading-snug"}`}>
                {entry.answer}
              </p>
              {!entry.refused && (
                <p className="mt-1 text-sm text-muted">
                  {HOW[entry.source]}, after {entry.overs} overs
                </p>
              )}
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
