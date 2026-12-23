"use client";

import { useEffect, useRef, type KeyboardEvent, type ReactNode } from "react";

export type Tab = { id: string; label: string; content: ReactNode; news?: number };

type Props = { label: string; tabs: Tab[]; active: string; onSelect: (id: string) => void };

/** Tabs that also work with the arrow, Home and End keys, as screen reader users expect. */
export default function Tabs({ label, tabs, active, onSelect }: Props) {
  const buttons = useRef<Record<string, HTMLButtonElement | null>>({});
  const root = useRef<HTMLDivElement>(null);

  /** On a phone the scoreboard fills the screen, so bring the chosen tab into view. */
  function show() {
    if (window.matchMedia("(max-width: 1023px)").matches) root.current?.scrollIntoView();
  }

  useEffect(() => {
    // Opened with a tab in the address, for example after logging in
    if (window.location.hash === `#${active}`) show();
    // Only when the page opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function select(id: string) {
    onSelect(id);
    show();
  }

  function onKeyDown(event: KeyboardEvent) {
    const index = tabs.findIndex((tab) => tab.id === active);
    const next = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: tabs.length - 1 }[
      event.key
    ];
    if (next === undefined) return;
    event.preventDefault();
    const { id } = tabs[(next + tabs.length) % tabs.length];
    select(id);
    buttons.current[id]?.focus();
  }

  return (
    <div ref={root} className="min-h-dvh scroll-mt-[var(--strip)] bg-panel lg:min-h-0 lg:rounded-lg">
      <div
        role="tablist"
        aria-label={label}
        onKeyDown={onKeyDown}
        className="sticky top-[var(--strip)] z-10 flex overflow-x-auto border-b border-line bg-panel px-1 lg:static lg:rounded-t-lg"
      >
        {tabs.map((tab) => {
          const selected = tab.id === active;
          return (
            <button
              key={tab.id}
              ref={(element) => {
                buttons.current[tab.id] = element;
              }}
              type="button"
              role="tab"
              id={`tab-${tab.id}`}
              aria-selected={selected}
              aria-controls={`panel-${tab.id}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => select(tab.id)}
              className={`min-h-12 shrink-0 border-b-4 px-[0.56rem] font-semibold sm:px-4 ${
                selected ? "border-link text-ink" : "border-transparent text-muted hover:text-ink"
              }`}
            >
              {tab.label}
              {!!tab.news && (
                <span className="ml-1.5 inline-block min-w-5 rounded-full bg-out px-1.5 text-sm text-white">
                  {tab.news > 99 ? "99+" : tab.news}
                  <span className="sr-only"> new</span>
                </span>
              )}
            </button>
          );
        })}
      </div>
      {tabs.map((tab) => (
        <div
          key={tab.id}
          role="tabpanel"
          id={`panel-${tab.id}`}
          aria-labelledby={`tab-${tab.id}`}
          hidden={tab.id !== active}
        >
          {tab.id === active && tab.content}
        </div>
      ))}
    </div>
  );
}
