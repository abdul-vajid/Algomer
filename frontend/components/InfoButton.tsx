"use client";

/**
 * Small "ⓘ" help button. Shows an explanatory popover on hover or focus
 * (tap on mobile). CSS-only — no state, no click-outside handling needed.
 */
export function InfoButton({
  text,
  align = "left",
  title,
}: {
  text: string;
  align?: "left" | "right";
  title?: string;
}) {
  return (
    <span className="relative inline-flex group align-middle">
      <button
        type="button"
        aria-label={title ? `Info: ${title}` : "Info"}
        className="grid place-items-center w-4 h-4 rounded-full border border-neutral-600 text-[10px] leading-none text-neutral-400 hover:text-neutral-100 hover:border-neutral-400 focus:outline-none focus:text-neutral-100 transition"
      >
        i
      </button>
      <span
        role="tooltip"
        className={`pointer-events-none invisible opacity-0 group-hover:visible group-hover:opacity-100 group-focus-within:visible group-focus-within:opacity-100 transition-opacity absolute top-full mt-2 z-30 w-64 rounded-lg border border-neutral-700 bg-neutral-900 p-3 text-xs font-normal leading-relaxed text-neutral-300 shadow-xl ${
          align === "right" ? "right-0" : "left-0"
        }`}
      >
        {title && <span className="block font-medium text-neutral-100 mb-1">{title}</span>}
        {text}
      </span>
    </span>
  );
}
