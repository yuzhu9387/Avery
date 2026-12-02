import type { PlanCriterion } from '../../api/types'

/** A criterion being edited: no id yet means a new one. */
export type CriterionDraft = Omit<PlanCriterion, 'id'> & { id?: string }

export function emptyCriterion(): CriterionDraft {
  return { text: '', result: null, actual: '' }
}

/** Drop blank rows before saving. */
export function cleanCriteria(value: CriterionDraft[]): CriterionDraft[] {
  return value.filter((c) => c.text.trim()).map((c) => ({ ...c, text: c.text.trim() }))
}
