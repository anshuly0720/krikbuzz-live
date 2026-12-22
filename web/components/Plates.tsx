/** Numbers the way a hand-worked scoreboard shows them: one hanging plate per digit. */
export default function Plates({ value, label }: { value: string; label: string }) {
  return (
    <span className="font-board font-extrabold leading-none tabular-nums">
      <span className="sr-only">{label}</span>
      <span aria-hidden="true" className="inline-flex items-center gap-[0.06em]">
        {[...value].map((character, i) =>
          /\d/.test(character) ? (
            // The digit is part of the key, so a changed digit is a new plate that swings in
            <span key={`${i}-${character}`} className="plate">
              {character}
            </span>
          ) : (
            <span key={i} className="px-[0.04em]">
              {character}
            </span>
          ),
        )}
      </span>
    </span>
  );
}
