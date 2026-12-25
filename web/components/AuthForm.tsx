"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, useSyncExternalStore, type FormEvent, type InputHTMLAttributes } from "react";

import { ApiError, login, signup } from "@/lib/api";
import { saveSession } from "@/lib/session";

type FieldName = "name" | "email" | "password";
type Errors = Partial<Record<FieldName, string>>;

/** The same rules as the server (backend/app/schemas.py). The server decides in the end. */
function check(values: Record<FieldName, string>, isSignup: boolean): Errors {
  const errors: Errors = {};
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(values.email))
    errors.email = "Enter your email address, like name@example.com.";
  if (!values.password) errors.password = "Enter your password.";
  if (isSignup) {
    if (!values.name) errors.name = "Enter the name other fans will see.";
    if (values.password.length < 6) errors.password = "Use at least 6 characters.";
  }
  return errors;
}

type FieldProps = InputHTMLAttributes<HTMLInputElement> & {
  name: FieldName;
  label: string;
  hint?: string;
  error?: string;
};

function Field({ name, label, hint, error, ...input }: FieldProps) {
  const describedBy = [hint && `${name}-hint`, error && `${name}-error`].filter(Boolean).join(" ");
  return (
    <div>
      <label htmlFor={name} className="font-semibold">
        {label}
      </label>
      {hint && (
        <p id={`${name}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      <input
        id={name}
        name={name}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={`mt-1 h-12 w-full rounded border bg-panel px-3 text-base ${error ? "border-2 border-error" : "border-muted"}`}
        {...input}
      />
      {error && (
        <p id={`${name}-error`} className="mt-1 text-sm font-semibold text-error">
          {error}
        </p>
      )}
    </div>
  );
}

/** Where to go afterwards. Only pages of our own site, never an address from someone's link. */
function nextPage(): string {
  const next = new URLSearchParams(window.location.search).get("next") ?? "";
  return /^\/(?![/\\])/.test(next) ? next : "/match/demo/";
}

export default function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const isSignup = mode === "signup";
  const action = isSignup ? "Sign up" : "Log in";
  const router = useRouter();
  // Keeps ?next=... when somebody switches between "Log in" and "Sign up"
  const search = useSyncExternalStore(
    () => () => {},
    () => window.location.search,
    () => "",
  );
  const [errors, setErrors] = useState<Errors>({});
  const [failure, setFailure] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (sending) return;
    const form = event.currentTarget;
    const data = new FormData(form);
    const values = {
      name: String(data.get("name") ?? "").trim(),
      email: String(data.get("email")).trim(),
      password: String(data.get("password")), // spaces in a password are meant
    };
    const found = check(values, isSignup);
    setErrors(found);
    setFailure(null);
    const firstWrong = (["name", "email", "password"] as const).find((field) => found[field]);
    if (firstWrong) {
      form.querySelector<HTMLInputElement>(`#${firstWrong}`)?.focus();
      return;
    }

    setSending(true);
    try {
      const { name, email, password } = values;
      saveSession(await (isSignup ? signup(name, email, password) : login(email, password)));
      router.push(nextPage());
    } catch (reason) {
      setSending(false);
      if (reason instanceof ApiError && reason.code === "email_taken") {
        setErrors({ email: "This email already has an account. Log in instead." });
        form.querySelector<HTMLInputElement>("#email")?.focus();
      } else {
        setFailure(reason instanceof ApiError ? reason.message : "Something went wrong. Try again.");
      }
    }
  }

  return (
    <main id="content" className="mx-auto max-w-md px-4 py-8 lg:py-14">
      <h1 className="text-3xl font-bold tracking-tight">{action}</h1>
      <p className="mt-2 text-muted">
        {isSignup
          ? "You need an account to predict overs and to chat. Watching is free for everyone."
          : "Log in to predict overs and to chat with other fans."}
      </p>

      <form onSubmit={submit} noValidate className="mt-6 space-y-5">
        {failure && (
          <p role="alert" className="rounded bg-out-soft p-3 font-semibold">
            {failure}
          </p>
        )}
        {isSignup && (
          <Field name="name" label="Name" hint="Other fans will see this." autoComplete="nickname" maxLength={50} error={errors.name} />
        )}
        <Field name="email" label="Email" type="email" autoComplete="email" maxLength={254} error={errors.email} />
        <Field
          name="password"
          label="Password"
          type="password"
          hint={isSignup ? "At least 6 characters." : undefined}
          autoComplete={isSignup ? "new-password" : "current-password"}
          maxLength={128}
          error={errors.password}
        />
        <button
          type="submit"
          aria-disabled={sending}
          className="min-h-12 w-full rounded bg-board font-bold text-chalk hover:brightness-125 aria-disabled:opacity-70"
        >
          {sending ? "One moment…" : action}
        </button>
      </form>

      <p className="mt-6">
        {isSignup ? "Already have an account? " : "New here? "}
        <Link
          href={`${isSignup ? "/login/" : "/signup/"}${search}`}
          className="inline-flex min-h-11 items-center font-semibold text-link underline"
        >
          {isSignup ? "Log in" : "Sign up"}
        </Link>
      </p>
    </main>
  );
}
