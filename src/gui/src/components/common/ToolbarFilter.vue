<template>
    <v-container
        fluid
        class="config-list-toolbar pa-2"
    >
        <!-- Search and Counts -->
        <v-row
            class="mb-2"
            align="center"
        >
            <v-col
                cols="12"
                md="9"
            >
                <div class="toolbar-filter__controls">
                    <slot name="prepend" />
                    <SearchField
                        v-if="showSearch"
                        :model-value="search"
                        clearable
                        class="toolbar-filter__search"
                        @update:model-value="updateSearch"
                    />
                    <i18n-t
                        scope="global"
                        :keypath="totalCountTitle"
                        :plural="totalCount"
                        tag="div"
                        class="toolbar-filter__metric"
                    >
                        <template #count>
                            <strong>{{ n(totalCount) }}</strong>
                        </template>
                    </i18n-t>
                    <i18n-t
                        v-if="showSelectedCount"
                        scope="global"
                        :keypath="selectedCountTitle"
                        :plural="selectedCount"
                        tag="div"
                        class="toolbar-filter__metric toolbar-filter__metric--selected"
                    >
                        <template #count>
                            <strong>{{ n(selectedCount) }}</strong>
                        </template>
                    </i18n-t>
                    <slot name="filters" />
                </div>
            </v-col>
            <v-col
                cols="12"
                md="3"
                class="text-end"
            >
                <slot name="addbutton" />
            </v-col>
        </v-row>
    </v-container>
</template>

<script setup lang="ts">
    import { onBeforeUnmount } from 'vue'
    import { useI18n } from 'vue-i18n'
    import SearchField from '@/components/common/SearchField.vue'

    type FilterState = {
        search: string
    }

    const props = defineProps({
        showSearch: {
            type: Boolean,
            default: true
        },
        totalCountTitle: {
            type: String,
            default: 'toolbar_filter.total_count'
        },
        totalCount: {
            type: Number,
            default: 0
        },
        showSelectedCount: {
            type: Boolean,
            default: false
        },
        selectedCountTitle: {
            type: String,
            default: 'toolbar_filter.selected_count'
        },
        selectedCount: {
            type: Number,
            default: 0
        }
    })

    const emit = defineEmits<{ 'update-filter': [filter: FilterState] }>()

    const { n } = useI18n()

    const search = defineModel<string>('search', { default: '' })

    // Local tables can filter as the user types. Views that fetch results use the debounced event.
    let searchTimeout: ReturnType<typeof setTimeout> | null = null
    const updateSearch = (value: string | null | undefined): void => {
        search.value = value ?? ''
        if (searchTimeout) clearTimeout(searchTimeout)
        searchTimeout = setTimeout(() => {
            searchTimeout = null
            emit('update-filter', { search: search.value })
        }, 800)
    }

    onBeforeUnmount(() => {
        if (searchTimeout) clearTimeout(searchTimeout)
    })
</script>

<style scoped>
    .config-list-toolbar {
        width: auto;
        background: rgb(var(--v-theme-surface));
    }

    .config-list-toolbar :deep(.v-row) {
        margin: 0;
        min-height: 56px;
    }

    .config-list-toolbar :deep(.v-col) {
        padding: 0.25rem;
    }

    .toolbar-filter__controls {
        display: flex;
        align-items: center;
        gap: 8px 16px;
    }

    .toolbar-filter__search {
        flex: 0 1 auto;
        min-width: min(250px, 100%);
    }

    @media (max-width: 720px) {
        .toolbar-filter__controls {
            flex-wrap: wrap;
        }
    }

    .toolbar-filter__metric {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        color: rgba(var(--v-theme-on-surface), 0.62);
        font-size: 0.75rem;
    }

    .toolbar-filter__metric + .toolbar-filter__metric::before {
        width: 3px;
        height: 3px;
        margin-inline-end: 0.25rem;
        border-radius: 50%;
        background: rgba(var(--v-theme-on-surface), 0.35);
        content: '';
    }

    .toolbar-filter__metric strong {
        color: rgb(var(--v-theme-on-surface));
        font-size: 0.82rem;
    }

    .toolbar-filter__metric--selected strong {
        color: rgb(var(--v-theme-primary));
    }
</style>
