"use client";

import { useEffect, useState, type FormEvent } from "react";

import LoginPrompt from "@/components/LoginPrompt";
import { ApiError, sendChat, type Session } from "@/lib/api";
import { saveSession } from "@/lib/session";
import type { ChatMessage } from "@/lib/types";

const MAX = 280;

type Props = {
  matchId: string;
  messages: ChatMessage[] | null;
  session: Session | null;
  onSent: (message: ChatMessage) => void;
};

function WriteMessage({ matchId, session, onSent }: Omit<Props, "messages"> & { session: Session }) {
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [wait, setWait] = useState(0); // seconds until we may write again

  useEffect(() => {
    if (wait === 0) return;
    const timer = setTimeout(() => setWait(wait - 1), 1000);
    return () => clearTimeout(timer);
  }, [wait]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim() || sending || wait > 0) return;
    setSending(true);
    setError(null);
    try {
      onSent(await sendChat(matchId, session.token, text));
      setText("");
    } catch (reason) {
      if (!(reason instanceof ApiError)) throw reason;
      if (reason.status === 401) return saveSession(null);
      if (reason.status === 429) setWait(reason.retryAfter || 10);
      else setError(reason.message); // the text stays, so it can be changed
    } finally {
      setSending(false);
    }
  }

  return (
    <form onSubmit={submit}>
      <label htmlFor="chat-text" className="font-semibold">
        Your message
      </label>
      <div className="mt-1 flex gap-2">
        <input
          id="chat-text"
          value={text}
          onChange={(event) => setText(event.target.value)}
          maxLength={MAX}
          autoComplete="off"
          enterKeyHint="send"
          aria-describedby="chat-note"
          className="h-12 min-w-0 flex-1 rounded border border-muted bg-panel px-3 text-base"
        />
        <button
          type="submit"
          aria-disabled={sending || wait > 0}
          className="min-h-12 rounded bg-board px-5 font-bold text-chalk hover:brightness-125 aria-disabled:opacity-60"
        >
          Send
        </button>
      </div>
      <p id="chat-note" className="mt-1 min-h-6 text-sm text-muted">
        {wait > 0
          ? `Five messages in 10 seconds is the limit. You can write again in ${wait} s.`
          : text.length > MAX - 60 && `${MAX - text.length} characters left`}
      </p>
      {/* The countdown changes every second, so a screen reader hears this once instead */}
      <p className="sr-only" role="status">
        {wait > 0 && "Not sent. Five messages in 10 seconds is the limit."}
      </p>
      {error && (
        <p role="alert" className="rounded bg-out-soft p-3 font-semibold">
          {error}
        </p>
      )}
    </form>
  );
}

/** Newest message first, right below the text field: no scrolling to follow the talk. */
export default function ChatPanel({ matchId, messages, session, onSent }: Props) {
  return (
    <div>
      <div className="border-b border-line p-4">
        {session ? (
          <WriteMessage matchId={matchId} session={session} onSent={onSent} />
        ) : (
          <LoginPrompt
            why="Log in to write. Everyone can read along."
            back={`/match/${matchId}/#chat`}
          />
        )}
      </div>
      {!messages ? (
        <div className="space-y-4 p-4" aria-busy="true">
          {[0, 1, 2].map((i) => (
            <div key={i} className="bone h-10 w-full" />
          ))}
        </div>
      ) : messages.length === 0 ? (
        <p className="p-4 text-muted">No messages yet. Say what you think of the match.</p>
      ) : (
        <div role="log" aria-label="Chat, newest message first">
          <ol className="divide-y divide-line">
            {[...messages].reverse().map((message) => (
              <li key={message.id} className="px-4 py-3">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="truncate font-semibold">
                    {message.name}
                    {message.userId === session?.user.id && " (you)"}
                  </span>
                  <time
                    dateTime={new Date(message.ts).toISOString()}
                    className="shrink-0 text-sm text-muted"
                  >
                    {new Date(message.ts).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </time>
                </span>
                <span className="block break-words">{message.text}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
    </div>
  );
}
