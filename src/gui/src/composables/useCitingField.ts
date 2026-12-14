import { nextTick, ref } from 'vue'
import { useLinkReferences } from '@/composables/useLinkReferences'
import { insertAtCaret, LINK_TOKEN_MAX_LENGTH, LINK_TOKEN_RE, linkToken } from '@/utils/linkReferences'

type CitingValue = { value?: unknown; [key: string]: unknown }

type FieldElement = HTMLInputElement | HTMLTextAreaElement

/** Match only the token containing the caret or the entire selection. */
function citationAt(text: string, start: number, end: number): string | undefined {
    const offset = Math.max(0, start - LINK_TOKEN_MAX_LENGTH)
    const nearby = text.slice(offset, start + LINK_TOKEN_MAX_LENGTH)
    for (const match of nearby.matchAll(LINK_TOKEN_RE)) {
        const from = offset + match.index
        const to = from + match[0].length
        if (from <= start && start < to && end <= to) return match[1]
    }
    return undefined
}

/**
 * Citing links from the text inputs of an attribute: remembers where the caret was in each
 * value's input, and inserts a citation token there.
 *
 * @param values The attribute's values.
 * @param save Persists the value at an index (useAttributes' onEdit; a no-op while creating).
 */
export function useCitingField(values: () => CitingValue[], save: (index: number) => Promise<void>) {
    const references = useLinkReferences()
    const fields = new Map<number, FieldElement>()
    const selections = new Map<number, { start: number | null; end: number | null }>()
    const activeIndex = ref<number>()
    const activeKey = ref<string>()
    const activeCitation = (index: number) => (activeIndex.value === index ? activeKey.value : undefined)

    /** Template ref callback for the Vuetify field of value `index`. */
    const setField = (index: number, component: unknown): void => {
        const root = (component as { $el?: Element } | null)?.$el
        const element = root?.querySelector?.('textarea, input') as FieldElement | null | undefined
        if (element) {
            fields.set(index, element)
        } else {
            fields.delete(index)
        }
    }

    /** Keep the insertion point on blur, but only highlight in the focused field. */
    const trackSelection = (index: number): void => {
        const element = fields.get(index)
        if (element) {
            const { selectionStart: start, selectionEnd: end } = element
            selections.set(index, { start, end })
            if (document.activeElement === element && start !== null && end !== null) {
                activeIndex.value = index
                activeKey.value = citationAt(element.value, start, end)
            } else if (activeIndex.value === index) {
                activeIndex.value = undefined
            }
        }
    }

    /** Insert a citation of `key` where the caret was, save, and put the caret after it. */
    const cite = async (index: number, key: string): Promise<void> => {
        const value = values()[index]
        if (!value) {
            return
        }
        const selection = selections.get(index)
        const { text, caret } = insertAtCaret(
            typeof value.value === 'string' ? value.value : '',
            linkToken(key),
            selection?.start,
            selection?.end
        )
        value.value = text
        selections.set(index, { start: caret, end: caret })
        await save(index)

        await nextTick()
        const element = fields.get(index)
        if (element && !element.disabled) {
            element.focus()
            element.setSelectionRange(caret, caret)
        }
    }

    return { references, setField, trackSelection, activeCitation, cite }
}
