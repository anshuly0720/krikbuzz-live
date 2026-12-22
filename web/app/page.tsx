import MatchList from "@/components/MatchList";

export default function Home() {
  return (
    <main id="content" className="mx-auto max-w-2xl px-4 py-8 lg:py-14">
      <h1 className="text-balance text-3xl font-bold leading-tight tracking-tight sm:text-4xl">
        Cricket that never stops for tea
      </h1>
      <p className="mt-3 max-w-prose text-lg text-muted">
        Two made-up teams play a twenty-over match around the clock. Every ball reaches you within a
        second, and if your connection drops, you get the balls you missed.
      </p>
      <MatchList />
    </main>
  );
}
