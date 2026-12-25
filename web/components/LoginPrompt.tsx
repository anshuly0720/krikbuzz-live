import Link from "next/link";

const link = "inline-flex min-h-12 items-center rounded px-5 font-bold";

type Props = {
  why: string;
  back: string;
  signup?: boolean; // false where a new account wouldn't help
};

/** Asks a visitor to log in, and brings them back to the same tab afterwards. */
export default function LoginPrompt({ why, back, signup = true }: Props) {
  const next = `?next=${encodeURIComponent(back)}`;
  return (
    <div className="rounded-lg border border-line p-4">
      <p>{why}</p>
      <p className="mt-3 flex flex-wrap gap-2">
        <Link href={`/login/${next}`} className={`${link} bg-board text-chalk hover:brightness-125`}>
          Log in
        </Link>
        {signup && (
          <Link href={`/signup/${next}`} className={`${link} border border-muted hover:bg-page`}>
            Sign up
          </Link>
        )}
      </p>
    </div>
  );
}
