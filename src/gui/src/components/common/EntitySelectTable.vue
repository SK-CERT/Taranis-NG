<template>
    <v-card
        variant="outlined"
        class="mt-2 mb-4 table_color"
    >
        <v-card-title class="text-subtitle-1 title_color d-flex align-center">
            <span>{{ title }}</span>
            <v-spacer />
            <SearchField
                v-model="search"
                :width="350"
                :disabled="disabled"
                class="flex-grow-0"
                bg-color="surface"
            />
            <!-- Let callers add an action (e.g. "add new") at the top-right of the table header. -->
            <div
                v-if="$slots['header-append']"
                class="ms-3"
            >
                <slot name="header-append" />
            </div>
        </v-card-title>
        <v-data-table
            v-model="selected"
            :headers="headers"
            :items="items"
            :search="search"
            :loading="loading"
            :items-per-page="-1"
            hide-default-footer
            item-value="id"
            show-select
            density="comfortable"
            :style="disabled ? 'pointer-events: none; opacity: 0.5' : undefined"
        >
            <template #item.name="{ item }">
                <strong>{{ item.name }}</strong>
            </template>
        </v-data-table>
    </v-card>
</template>

<script setup lang="ts">
    import { ref, computed } from 'vue'
    import { useI18n } from 'vue-i18n'
    import SearchField from '@/components/common/SearchField.vue'

    type SelectableEntity = {
        id: string | number
        name?: string
        description?: string
        [key: string]: unknown
    }

    type TableHeader = {
        title: string
        key: string
        sortable?: boolean
        align?: 'start' | 'end' | 'center'
    }

    type IdSelection = Array<string | number>

    const props = withDefaults(
        defineProps<{
            modelValue: IdSelection
            title: string
            items: SelectableEntity[]
            headers: TableHeader[]
            loading?: boolean
            disabled?: boolean
        }>(),
        {
            loading: false,
            disabled: false
        }
    )

    const emit = defineEmits<{
        (e: 'update:modelValue', value: IdSelection): void
    }>()

    const { t } = useI18n()
    const search = ref('')

    const selected = computed<IdSelection>({
        get: () => props.modelValue,
        set: (value) => emit('update:modelValue', value)
    })
</script>

<style scoped>
    .table_color {
        border: 1px solid rgb(var(--v-theme-outline));
        border-radius: 4px;
        background: var(--filter-controls-bg);
    }

    .title_color {
        border-bottom: 1px solid rgb(var(--v-theme-outline));
        color: rgb(var(--v-theme-primary));
        background: var(--filter-controls-bg);
    }
</style>
