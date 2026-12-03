import type { SVGProps } from 'react'

/** Shared stroke setup for every line icon below: 16px, `currentColor`, no fill —
 *  minimal glyphs to replace the emoji that used to sit in the sidebar footer and
 *  the overlay shell's title row. Individual `<path>`/`<line>`/`<circle>` elements
 *  inherit `fill="none"` from the `<svg>` itself, so none of them need to repeat it. */
const BASE: SVGProps<SVGSVGElement> = {
  width: 16,
  height: 16,
  viewBox: '0 0 16 16',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 1.5,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
}

type IconProps = SVGProps<SVGSVGElement>

/** A checkbox-list glyph for Tasks. */
export function IconTasks(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="1.75" y="2" width="3" height="3" rx="0.5" />
      <path d="M2.35 3.5l0.55 0.55L4.25 2.8" />
      <line x1="7" y1="3.5" x2="14.25" y2="3.5" />
      <rect x="1.75" y="6.5" width="3" height="3" rx="0.5" />
      <line x1="7" y1="8" x2="14.25" y2="8" />
      <rect x="1.75" y="11" width="3" height="3" rx="0.5" />
      <line x1="7" y1="12.5" x2="14.25" y2="12.5" />
    </svg>
  )
}

/** A cycle/two-arrows glyph for Routine.
 *
 *  Drawn to the same optical box as its neighbours (x 1.75–14.25), not just the same
 *  16px `viewBox`. It used to occupy x 3–13 while Tasks and Rules ran the full
 *  1.75–14.25, so the three rows shared a bounding box but this glyph read as
 *  indented and a size smaller — which is what looked misaligned in the sidebar. */
export function IconRoutine(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M2.38 4.25A6.25 6.25 0 0 1 14.25 7.75" />
      <path d="M14.25 3.63v4.12h-4.12" />
      <path d="M13.63 11.75A6.25 6.25 0 0 1 1.75 8.25" />
      <path d="M1.75 12.38V8.25h4.12" />
    </svg>
  )
}

/** A sliders/scale glyph for Rules. */
export function IconRules(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <line x1="3" y1="2" x2="3" y2="14" />
      <circle cx="3" cy="6" r="1.3" />
      <line x1="8" y1="2" x2="8" y2="14" />
      <circle cx="8" cy="10" r="1.3" />
      <line x1="13" y1="2" x2="13" y2="14" />
      <circle cx="13" cy="5" r="1.3" />
    </svg>
  )
}

/** A flag on a pole for Plans — a goal you are heading towards. Drawn to the same
 *  1.75–14.25 optical box as its neighbours. */
export function IconPlans(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <line x1="3.25" y1="1.75" x2="3.25" y2="14.25" />
      <path d="M3.25 2.5h9.5l-2.25 3.25 2.25 3.25h-9.5" />
    </svg>
  )
}

/** A person glyph (head + shoulders) for Account — the overlay shell's title row
 *  and anywhere else the account area needs naming. */
export function IconAccount(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <circle cx="8" cy="5.25" r="2.75" />
      <path d="M2.75 14.25a5.25 5.25 0 0 1 10.5 0" />
    </svg>
  )
}

/** A bell for the notification dropdown beside the avatar. */
export function IconBell(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M4 11.25V7a4 4 0 0 1 8 0v4.25l1.25 1.25H2.75L4 11.25z" />
      <path d="M6.5 14.25a1.6 1.6 0 0 0 3 0" />
    </svg>
  )
}

/** A "G" monogram for the Google sign-in/connection rows. Drawn as a stroked arc
 *  with the crossbar into the counter — a brand-neutral mark in `currentColor`,
 *  per the repo rule of not importing third-party logo assets. */
export function IconGoogle(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M11.4 4.6A4.8 4.8 0 1 0 12.8 8" />
      <path d="M12.8 8H8.4" />
    </svg>
  )
}

/** A stylized bird-in-a-square for Lark — rounded tile with an upswept wing, in
 *  `currentColor` like every other glyph here. */
export function IconLark(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="1.75" y="1.75" width="12.5" height="12.5" rx="3" />
      <path d="M4.5 10.75c3.6 0 6.2-2.4 6.9-5.9" />
      <path d="M4.5 10.75c1.6 0 3-.4 4.1-1.2" />
    </svg>
  )
}

/** A trash-can glyph for the version delete control (item 2) — a proper icon in
 *  place of a bare "×", so the affordance reads as "delete" without hovering. */
export function IconTrash(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M2.75 4.25h10.5" />
      <path d="M6.25 4.25V3a1 1 0 0 1 1-1h1.5a1 1 0 0 1 1 1v1.25" />
      <path d="M4.25 4.25l0.55 8.25a1 1 0 0 0 1 0.93h4.4a1 1 0 0 0 1-0.93l0.55-8.25" />
      <line x1="6.5" y1="6.75" x2="6.5" y2="10.75" />
      <line x1="9.5" y1="6.75" x2="9.5" y2="10.75" />
    </svg>
  )
}

/** Task board toolbar: a checked box (status filter). */
export function IconStatus(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="2" y="2" width="12" height="12" rx="2" />
      <path d="M5 8.2l2.1 2.1L11 6" />
    </svg>
  )
}

/** Task board toolbar: a funnel (filter). */
export function IconFilter(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M2 3h12l-4.5 5.5V13l-3-1.5V8.5z" />
    </svg>
  )
}

/** Task board toolbar: up and down arrows (sort). */
export function IconSort(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M5 13V3" />
      <path d="M2.5 5.5L5 3l2.5 2.5" />
      <path d="M11 3v10" />
      <path d="M8.5 10.5L11 13l2.5-2.5" />
    </svg>
  )
}

/** Task board toolbar: stacked bars with a header (group). */
export function IconGroup(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="2" y="2.5" width="12" height="3.5" rx="1" />
      <rect x="2" y="9" width="12" height="4.5" rx="1" />
    </svg>
  )
}

/** Task board toolbar: a gear (fields). */
export function IconGear(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <circle cx="8" cy="8" r="2.25" />
      <path d="M8 1.75v1.5M8 12.75v1.5M1.75 8h1.5M12.75 8h1.5M3.6 3.6l1.05 1.05M11.35 11.35l1.05 1.05M3.6 12.4l1.05-1.05M11.35 4.65l1.05-1.05" />
    </svg>
  )
}

/** Task board fields panel: an open eye (column shown). */
export function IconEye(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8Z" />
      <circle cx="8" cy="8" r="2" />
    </svg>
  )
}

/** Task board fields panel: a struck-through eye (column hidden). */
export function IconEyeOff(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8Z" />
      <path d="M2.5 13.5l11-11" />
    </svg>
  )
}

/** Task board fields panel: a six-dot drag handle. */
export function IconGrip(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <circle cx="6" cy="4" r=".6" />
      <circle cx="10" cy="4" r=".6" />
      <circle cx="6" cy="8" r=".6" />
      <circle cx="10" cy="8" r=".6" />
      <circle cx="6" cy="12" r=".6" />
      <circle cx="10" cy="12" r=".6" />
    </svg>
  )
}

/** Gantt toolbar: the Timeline-mode toggle (two offset bars). */
export function IconTimeline(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="2" y="3.5" width="7" height="3" rx="1" />
      <rect x="6" y="9.5" width="8" height="3" rx="1" />
    </svg>
  )
}

/** Gantt toolbar: display settings (two sliders), distinct from the Fields gear. */
export function IconSliders(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M2 5h12M2 11h12" />
      <circle cx="5.5" cy="5" r="1.5" />
      <circle cx="10.5" cy="11" r="1.5" />
    </svg>
  )
}

/** Phone drawer view switch: one day. */
export function IconViewDay(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="2.5" y="2.5" width="11" height="11" rx="1.5" />
      <path d="M2.5 5.5h11" />
    </svg>
  )
}

/** Phone drawer view switch: three days. */
export function IconView3Days(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="2" y="2.5" width="12" height="11" rx="1.5" />
      <path d="M6 2.5v11M10 2.5v11" />
    </svg>
  )
}

/** Phone drawer view switch: the week. */
export function IconViewWeek(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="1.5" y="2.5" width="13" height="11" rx="1.5" />
      <path d="M4.75 2.5v11M8 2.5v11M11.25 2.5v11" />
    </svg>
  )
}

/** Phone drawer view switch: the month. */
export function IconViewSchedule(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <path d="M2.5 4h1.5M2.5 8h1.5M2.5 12h1.5M6.5 4h7M6.5 8h7M6.5 12h7" />
    </svg>
  )
}

export function IconViewMonth(props: IconProps) {
  return (
    <svg {...BASE} aria-hidden {...props}>
      <rect x="2" y="2.5" width="12" height="11" rx="1.5" />
      <path d="M2 6.25h12M2 9.75h12M6 2.5v11M10 2.5v11" />
    </svg>
  )
}
