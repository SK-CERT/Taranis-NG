<template>
    <v-autocomplete
        :model-value="modelValue"
        :items="items"
        :label="label"
        :loading="loading"
        :no-data-text="t('common.no_data')"
        item-title="title"
        item-value="value"
        multiple
        chips
        closable-chips
        density="compact"
        variant="outlined"
        hide-details
        dir="auto"
        :data-test="`gcve-facet-${field}`"
        @update:search="onSearch"
        @update:model-value="(value: string[]) => emit('update:modelValue', value)"
        @update:focused="(focused: boolean) => focused && load('')"
    />
</template>

<script setup lang="ts">
    import { ref } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { getGcveFacets } from '@/api/gcve'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'

    /** Picks vendors or products among those the stored vulnerabilities affect, most frequent first. */
    const props = withDefaults(
        defineProps<{
            field: 'vendor' | 'product'
            modelValue: string[]
            label: string
            vendors?: string[]
        }>(),
        { vendors: () => [] }
    )
    const emit = defineEmits<{ (e: 'update:modelValue', value: string[]): void }>()

    const { t } = useI18n()
    const { formatNumber } = useLocaleFormatters()
    const items = ref<Array<{ title: string; value: string }>>([])
    const loading = ref(false)
    let timer: ReturnType<typeof setTimeout> | undefined
    let request = 0

    const load = async (search: string): Promise<void> => {
        const current = ++request
        loading.value = true
        try {
            const response = await getGcveFacets(props.field, search, props.vendors)
            if (current !== request) return
            const found = (response?.data?.items ?? []) as Array<{ value: string; count: number }>
            const chosen = props.modelValue.filter((value) => !found.some((entry) => entry.value === value))
            items.value = [
                ...chosen.map((value) => ({ title: value, value })),
                ...found.map((entry) => ({
                    title: t('gcve.facet_count', { value: entry.value, count: formatNumber(entry.count) }),
                    value: entry.value
                }))
            ]
        } catch (error) {
            console.error('Error loading GCVE facets:', error)
        } finally {
            if (current === request) loading.value = false
        }
    }

    const onSearch = (search: string | null): void => {
        clearTimeout(timer)
        timer = setTimeout(() => void load(search || ''), 300)
    }
</script>
