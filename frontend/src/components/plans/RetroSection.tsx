import { InlineTextarea } from './inline'
import { PANEL, SECTION_HEADING } from './styles'

/** The retrospective of a finished plan, in a fixed-size box. */
export function RetroSection({ retro, onSave }: { retro: string; onSave: (retro: string) => void }) {
  return (
    <section className="mb-10" aria-label="Looking back">
      <h2 className={SECTION_HEADING}>Looking back</h2>
      <div className={`${PANEL} px-3 py-2`}>
        <InlineTextarea
          value={retro}
          onCommit={onSave}
          ariaLabel="Looking back"
          placeholder="What worked, what didn't, what to do differently next time"
          rows={5}
          className="h-32 text-sm text-ink"
        />
      </div>
    </section>
  )
}
