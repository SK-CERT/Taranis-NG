<template>
    <div class="attribute-link w-100 ps-2 pe-4 pt-2">
        <LinkListEditor
            :values="values"
            :read-only="readOnly"
            :disabled="!canModify"
            :min-occurrence="attributeGroup.min_occurrence ?? 0"
            :max-occurrence="attributeGroup.max_occurrence ?? null"
            :citation-count="references.citationCount"
            @insert="insertAt"
            @remove="del"
            @move="move"
            @focus="onFocus"
            @blur="onBlur"
            @keyup="onKeyUp"
            @paste="pasteLinks"
        >
            <template #actions>
                <v-menu
                    v-if="references.enabled && canModify && references.newsItemLinks.value.length > 0"
                    location="bottom end"
                >
                    <template #activator="{ props: menuProps }">
                        <v-btn
                            v-bind="menuProps"
                            variant="flat"
                            size="small"
                            :prepend-icon="ICONS.NEWSPAPER_PLUS"
                            :disabled="newsItemLinks.length === 0 || !canAdd"
                            data-test="link-from-news-items"
                            :aria-label="newsItemLinks.length === 0 ? t('links.no_news_item_links') : t('links.from_news_items')"
                        >
                            <v-tooltip
                                activator="parent"
                                :text="newsItemLinks.length === 0 ? t('links.no_news_item_links') : t('links.from_news_items')"
                                :disabled="!(newsItemLinks.length === 0 ? t('links.no_news_item_links') : t('links.from_news_items'))"
                                :open-delay="150"
                            />
                            {{ t('links.from_news_items') }}
                        </v-btn>
                    </template>
                    <v-list
                        density="compact"
                        max-width="560"
                    >
                        <v-list-item
                            v-if="newsItemLinks.length > 1"
                            :prepend-icon="ICONS.PLUS"
                            :title="t('links.add_all')"
                            data-test="link-from-news-items-all"
                            @click="addLinks(newsItemLinks)"
                        />
                        <v-list-item
                            v-for="url in newsItemLinks"
                            :key="url"
                            :title="url"
                            data-test="link-from-news-item"
                            @click="addLinks([url])"
                        />
                    </v-list>
                </v-menu>
            </template>
        </LinkListEditor>
    </div>
</template>

<script setup lang="ts">
    import { computed, onMounted } from 'vue'
    import { useI18n } from 'vue-i18n'
    import LinkListEditor from '@/components/common/links/LinkListEditor.vue'
    import { useLinkReferences } from '@/composables/useLinkReferences'
    import { ICONS } from '@/config/ui-constants'
    import type { LinkPaste } from '@/utils/linkReferences'
    import { useAttributes, type ValuePayload } from './useAttributes'

    type AttributeValueItem = {
        index?: string | number
        value: string | null
        value_description?: string
        remote?: boolean
        locked?: boolean
        [key: string]: unknown
    }

    type AttributeGroup = {
        min_occurrence?: number
        max_occurrence?: number | null
        [key: string]: unknown
    }

    const props = withDefaults(
        defineProps<{
            attributeGroup: AttributeGroup
            values: AttributeValueItem[]
            readOnly?: boolean
            edit?: boolean
            modify?: boolean
            reportItemId: number | null
        }>(),
        {
            readOnly: false,
            edit: false,
            modify: false
        }
    )

    const { t } = useI18n()
    const references = useLinkReferences()

    const { canModify, addInitialValues, add, del, onFocus, onBlur, onKeyUp, onEdit, move, applyPayloads } = useAttributes(props)

    const canAdd = computed(() => props.values.length < (props.attributeGroup.max_occurrence ?? Infinity))

    // News item sources that are not among the links yet.
    const newsItemLinks = computed(() => {
        const present = new Set(props.values.map((value) => String(value.value ?? '').trim()))
        return references.newsItemLinks.value.filter((url) => !present.has(url))
    })

    /** Add a link at `index`: appended first (that is what the backend can do), then moved up. */
    const insertAt = async (index: number): Promise<void> => {
        const before = props.values.length
        await add()
        if (props.values.length === before) return
        const last = props.values.length - 1
        if (index < last) {
            await move(last, index)
        }
    }

    /** Add the URLs as links, filling empty rows (like the one a required attribute starts with) first. */
    const addLinks = async (urls: string[]): Promise<void> => {
        for (const url of urls) {
            let index = props.values.findIndex((value) => !String(value.value ?? '').trim() && value.locked !== true)
            if (index === -1) {
                const before = props.values.length
                if (!canAdd.value) return
                await add()
                if (props.values.length === before) return
                index = props.values.length - 1
            }
            const value = props.values[index]
            if (!value) return
            value.value = url
            await onEdit(index)
        }
    }

    /** Set `url` on the value and save it, wherever the value is in the list by now. */
    const setLink = async (value: AttributeValueItem, url: string): Promise<void> => {
        value.value = url
        const at = props.values.indexOf(value)
        if (at !== -1) {
            await onEdit(at)
        }
    }

    /**
     * Paste several links (see LinkListEditor): the rows in `fill` take the first ones, the rest
     * get new rows at `insertAt`. The backend only appends values, so the new rows are added at
     * the end and the list is rotated once to put them in place - unless someone else holds a
     * row on the way, in which case they stay at the end.
     */
    const pasteLinks = async ({ fill, insertAt, urls }: LinkPaste): Promise<void> => {
        const filled = fill.map((index) => props.values[index]).filter((value): value is AttributeValueItem => value !== undefined)
        const rest = urls.slice(filled.length)
        for (const [n, value] of filled.entries()) {
            await setLink(value, urls[n] as string)
        }

        const added: AttributeValueItem[] = []
        for (let n = 0; n < rest.length && canAdd.value; n++) {
            const before = props.values.length
            await add()
            const value = props.values[props.values.length - 1]
            if (props.values.length === before || !value) break
            added.push(value)
        }
        if (added.length === 0) return

        const firstAdded = props.values.indexOf(added[0] as AttributeValueItem)
        const inPlace = insertAt >= firstAdded || props.values.slice(insertAt).some((value) => value.locked === true)
        if (inPlace) {
            for (const [n, value] of added.entries()) {
                await setLink(value, rest[n] as string)
            }
            return
        }

        const payloads: ValuePayload[] = props.values
            .filter((value) => !added.includes(value))
            .map((value) => ({ value: value.value, value_description: value.value_description }))
        payloads.splice(insertAt, 0, ...added.map((value, n) => ({ value: rest[n], value_description: value.value_description })))
        await applyPayloads(payloads)
    }

    onMounted(addInitialValues)
</script>
