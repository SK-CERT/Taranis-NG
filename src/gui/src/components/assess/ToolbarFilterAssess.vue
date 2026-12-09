<template>
    <BaseToolbarFilter
        ref="baseFilter"
        :title="title"
        :total-count-title="total_count_title"
        :total-count="totalCount"
        :currently-showing-count="currentlyShowingCount"
        :initial-filter="filter"
        :show-day-ranges="true"
        :show-sort="true"
        :show-selected-count="multiSelectActive"
        :selected-count-title="selected_count_title"
        :selected-count="selectedCount"
        :show-add-button="showAddButton"
        :add-button-label="addButtonLabel"
        sort-tooltip-prefix="assess"
        @update-filter="handleFilterUpdate"
        @add-new="emit('add-new')"
    >
        <!-- Add Button Slot -->
        <template #addbutton>
            <slot name="addbutton" />
        </template>

        <!-- Custom Filters: Three-state filters -->
        <template #custom-filters="{ filter }">
            <div style="display: flex; gap: 4px; flex-wrap: wrap">
                <v-chip
                    size="small"
                    :color="filter['read'] === 'ALL' ? 'default' : 'primary'"
                    :variant="filter['read'] === 'ALL' ? 'outlined' : 'flat'"
                    :aria-label="readFilterTooltip"
                    @click="cycleFilter('read')"
                >
                    <v-icon>{{ readFilterIcon }}</v-icon>
                    <v-tooltip
                        activator="parent"
                        :text="readFilterTooltip"
                        :open-delay="150"
                    />
                </v-chip>
                <v-chip
                    size="small"
                    :color="filter['important'] === 'ALL' ? 'default' : 'primary'"
                    :variant="filter['important'] === 'ALL' ? 'outlined' : 'flat'"
                    :aria-label="importantFilterTooltip"
                    @click="cycleFilter('important')"
                >
                    <v-icon>{{ importantFilterIcon }}</v-icon>
                    <v-tooltip
                        activator="parent"
                        :text="importantFilterTooltip"
                        :open-delay="150"
                    />
                </v-chip>
                <v-chip
                    size="small"
                    :color="filter['relevant'] === 'ALL' ? 'default' : 'primary'"
                    :variant="filter['relevant'] === 'ALL' ? 'outlined' : 'flat'"
                    :aria-label="relevantFilterTooltip"
                    @click="cycleFilter('relevant')"
                >
                    <v-icon>{{ relevantFilterIcon }}</v-icon>
                    <v-tooltip
                        activator="parent"
                        :text="relevantFilterTooltip"
                        :open-delay="150"
                    />
                </v-chip>
            </div>
        </template>

        <!-- Sort Buttons: Use default date sort + add relevance sort -->
        <template #sort-buttons="{ filter, toggleDateSort }">
            <!-- Universal date sort button from base -->
            <v-chip
                size="small"
                :color="filter.sort === 'DATE_DESC' || filter.sort === 'DATE_ASC' ? 'primary' : 'default'"
                :variant="filter.sort === 'DATE_DESC' || filter.sort === 'DATE_ASC' ? 'flat' : 'outlined'"
                :aria-label="dateSortTooltip"
                @click="toggleDateSort"
            >
                <v-icon start>mdi-clock</v-icon>
                <v-icon>{{ dateSortIcon }}</v-icon>
                <v-tooltip
                    activator="parent"
                    :text="dateSortTooltip"
                    :open-delay="150"
                />
            </v-chip>
            <!-- Relevance sort button (Assess-specific) -->
            <v-chip
                size="small"
                :color="filter.sort === 'RELEVANCE_DESC' || filter.sort === 'RELEVANCE_ASC' ? 'primary' : 'default'"
                :variant="filter.sort === 'RELEVANCE_DESC' || filter.sort === 'RELEVANCE_ASC' ? 'flat' : 'outlined'"
                :aria-label="relevanceSortTooltip"
                @click="toggleRelevanceSort"
            >
                <v-icon start>mdi-thumb-up</v-icon>
                <v-icon>{{ relevanceSortIcon }}</v-icon>
                <v-tooltip
                    activator="parent"
                    :text="relevanceSortTooltip"
                    :open-delay="150"
                />
            </v-chip>
        </template>
    </BaseToolbarFilter>

    <!-- Additional Row: Selection Group and View Options (hidden in the attach-news-items selector) -->
    <v-toolbar
        v-if="!analyze_selector"
        flat
        color="surface"
        density="compact"
    >
        <ToolbarGroup
            ref="toolbarGroup"
            view="assess"
            :current-filter="filter"
            @update-data="handleUpdateData"
        />

        <v-spacer />

        <!-- Hide Reviews Button -->
        <v-btn
            icon
            size="small"
            :color="hideReviews ? 'primary' : 'default'"
            :aria-label="t('assess.tooltip.hide_review')"
            @click="toggleHideReviews"
        >
            <v-icon>{{ hideReviews ? 'mdi-text-short' : 'mdi-text-long' }}</v-icon>
            <v-tooltip
                activator="parent"
                :text="t('assess.tooltip.hide_review')"
                :open-delay="150"
            />
        </v-btn>

        <!-- Hide Source Links Button -->
        <v-btn
            icon
            size="small"
            :color="hideSourceLinks ? 'primary' : 'default'"
            :aria-label="t('assess.tooltip.hide_source_link')"
            @click="toggleHideSourceLinks"
        >
            <v-icon>{{ hideSourceLinks ? 'mdi-link-off' : 'mdi-link' }}</v-icon>
            <v-tooltip
                activator="parent"
                :text="t('assess.tooltip.hide_source_link')"
                :open-delay="150"
            />
        </v-btn>

        <!-- Highlight Wordlist Button -->
        <v-btn
            icon
            size="small"
            :color="highlightWordlist ? 'primary' : 'default'"
            :aria-label="t('assess.tooltip.highlight_wordlist')"
            @click="toggleHighlightWordlist"
        >
            <v-icon>{{ 'mdi-alphabetical' }}</v-icon>
            <v-tooltip
                activator="parent"
                :text="t('assess.tooltip.highlight_wordlist')"
                :open-delay="150"
            />
        </v-btn>

        <!-- Compact Mode Button -->
        <v-btn
            icon
            size="small"
            :color="compactMode ? 'primary' : 'default'"
            :aria-label="t('assess.tooltip.compact_mode')"
            @click="toggleCompactMode"
        >
            <v-icon>{{ 'mdi-view-headline' }}</v-icon>
            <v-tooltip
                activator="parent"
                :text="t('assess.tooltip.compact_mode')"
                :open-delay="150"
            />
        </v-btn>
    </v-toolbar>
</template>

<script setup lang="ts">
    import { ref, computed, watch, onMounted } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useRoute } from 'vue-router'
    import { useAssessStore } from '@/stores/assess'
    import BaseToolbarFilter from '@/components/common/BaseToolbarFilter.vue'
    import ToolbarGroup from '@/components/common/ToolbarGroup.vue'

    type ThreeStateFilter = 'ALL' | boolean

    const DISPLAY_PREFERENCE_KEYS = {
        hideReviews: 'review-hide',
        hideSourceLinks: 'source-link-hide',
        hideWordlist: 'word-list-hide',
        compactMode: 'taranis.assess.compact-mode'
    } as const

    const readStoredBoolean = (key: string, fallback: boolean): boolean => {
        try {
            const value = localStorage.getItem(key)
            if (value === 'true') return true
            if (value === 'false') return false
        } catch {
            // Storage can be unavailable in privacy-restricted browser contexts.
        }
        return fallback
    }

    const storeBoolean = (key: string, value: boolean): void => {
        try {
            localStorage.setItem(key, String(value))
        } catch {
            // The display control should remain usable even if persistence is unavailable.
        }
    }

    type AssessToolbarFilter = {
        search: string
        range: string
        read: ThreeStateFilter
        important: ThreeStateFilter
        relevant: ThreeStateFilter
        sort: string
        compact_mode?: boolean
        hide_reviews?: boolean
        hide_source_links?: boolean
        highlight_wordlist?: boolean
    }

    const props = withDefaults(
        defineProps<{
            title?: string
            total_count_title?: string
            selected_count_title?: string
            showAddButton?: boolean
            addButtonLabel?: string
            analyze_selector?: boolean
        }>(),
        {
            title: 'nav_menu.newsitems',
            total_count_title: 'assess.total_count',
            selected_count_title: 'toolbar_filter.selected_count',
            showAddButton: false,
            addButtonLabel: 'common.add_btn',
            analyze_selector: false
        }
    )

    const emit = defineEmits(['update-filter', 'update-data-count', 'update-data', 'add-new'])

    const { t } = useI18n()
    const route = useRoute()
    const assessStore = useAssessStore()
    const baseFilter = ref<any>(null)
    const toolbarGroup = ref<any>(null)
    const searchQuery = Array.isArray(route.query['search']) ? route.query['search'][0] : route.query['search']

    // Filter state with three-state values: "ALL", true, false
    const filter = ref<AssessToolbarFilter>({
        search: searchQuery || '',
        range: 'ALL',
        read: false,
        important: 'ALL',
        relevant: 'ALL',
        sort: 'DATE_DESC'
    })

    const compactMode = ref(readStoredBoolean(DISPLAY_PREFERENCE_KEYS.compactMode, false))
    const hideReviews = ref(readStoredBoolean(DISPLAY_PREFERENCE_KEYS.hideReviews, false))
    const hideSourceLinks = ref(readStoredBoolean(DISPLAY_PREFERENCE_KEYS.hideSourceLinks, false))
    // The stored key records the inverse (whether highlighting is hidden); keep that key and meaning.
    const highlightWordlist = ref(!readStoredBoolean(DISPLAY_PREFERENCE_KEYS.hideWordlist, false))
    const totalCount = ref(0)
    const currentlyShowingCount = ref(0)
    const selectedCount = ref(0)

    const multiSelectActive = computed(() => assessStore.getMultiSelect)

    // Filter icons and tooltips
    const readFilterIcon = computed(() => {
        if (filter.value.read === 'ALL') return 'mdi-eye-outline'
        if (filter.value.read === false) return 'mdi-eye-off'
        return 'mdi-eye'
    })

    const readFilterTooltip = computed(() => {
        if (filter.value.read === 'ALL') return t('assess.tooltip.filter_all')
        if (filter.value.read === true) return t('assess.tooltip.filter_read')
        return t('assess.tooltip.filter_unread')
    })

    const importantFilterIcon = computed(() => {
        if (filter.value.important === 'ALL') return 'mdi-star-outline'
        if (filter.value.important === false) return 'mdi-star-off'
        return 'mdi-star'
    })

    const importantFilterTooltip = computed(() => {
        if (filter.value.important === 'ALL') return t('assess.tooltip.filter_all')
        if (filter.value.important === true) return t('assess.tooltip.filter_important')
        return t('assess.tooltip.filter_unimportant')
    })

    const relevantFilterIcon = computed(() => {
        if (filter.value.relevant === 'ALL') return 'mdi-thumbs-up-down-outline'
        if (filter.value.relevant === false) return 'mdi-thumb-down'
        return 'mdi-thumb-up'
    })

    const relevantFilterTooltip = computed(() => {
        if (filter.value.relevant === 'ALL') return t('assess.tooltip.filter_all')
        if (filter.value.relevant === true) return t('assess.tooltip.filter_relevant')
        return t('assess.tooltip.filter_irrelevant')
    })

    const dateSortIcon = computed(() => {
        return filter.value.sort === 'DATE_ASC' ? 'mdi-arrow-up' : 'mdi-arrow-down'
    })

    const dateSortTooltip = computed(() => {
        return filter.value.sort === 'DATE_ASC' ? t('assess.tooltip.sort.date.ascending') : t('assess.tooltip.sort.date.descending')
    })

    const relevanceSortIcon = computed(() => {
        return filter.value.sort === 'RELEVANCE_ASC' ? 'mdi-arrow-up' : 'mdi-arrow-down'
    })

    const relevanceSortTooltip = computed(() => {
        return filter.value.sort === 'RELEVANCE_ASC'
            ? t('assess.tooltip.sort.relevance.ascending')
            : t('assess.tooltip.sort.relevance.descending')
    })

    // Handle filter updates from base component
    const handleFilterUpdate = (updatedFilter: Partial<AssessToolbarFilter>): void => {
        // Merge the base filter updates with our local filter
        filter.value = { ...filter.value, ...updatedFilter }
        emitFilter()
    }

    // Cycle through three states: "ALL" -> true -> false -> "ALL"
    const cycleFilter = (filterType: keyof Pick<AssessToolbarFilter, 'read' | 'important' | 'relevant'>): void => {
        if (filter.value[filterType] === 'ALL') {
            filter.value[filterType] = true
        } else if (filter.value[filterType] === true) {
            filter.value[filterType] = false
        } else {
            filter.value[filterType] = 'ALL'
        }
        emitFilter()
    }

    const toggleRelevanceSort = (): void => {
        if (filter.value.sort === 'RELEVANCE_DESC') {
            filter.value.sort = 'RELEVANCE_ASC'
        } else {
            filter.value.sort = 'RELEVANCE_DESC'
        }
        emitFilter()
    }

    const toggleCompactMode = (): void => {
        compactMode.value = !compactMode.value
        storeBoolean(DISPLAY_PREFERENCE_KEYS.compactMode, compactMode.value)
        emitFilter()
    }

    const toggleHideReviews = (): void => {
        hideReviews.value = !hideReviews.value
        storeBoolean(DISPLAY_PREFERENCE_KEYS.hideReviews, hideReviews.value)
        emitFilter()
    }

    const toggleHideSourceLinks = (): void => {
        hideSourceLinks.value = !hideSourceLinks.value
        storeBoolean(DISPLAY_PREFERENCE_KEYS.hideSourceLinks, hideSourceLinks.value)
        emitFilter()
    }

    const toggleHighlightWordlist = (): void => {
        highlightWordlist.value = !highlightWordlist.value
        storeBoolean(DISPLAY_PREFERENCE_KEYS.hideWordlist, !highlightWordlist.value)
        emitFilter()
    }

    const emitFilter = (): void => {
        emit('update-filter', {
            ...filter.value,
            compact_mode: compactMode.value,
            hide_reviews: hideReviews.value,
            hide_source_links: hideSourceLinks.value,
            highlight_wordlist: highlightWordlist.value
        })
    }

    const updateDataCount = (count: number): void => {
        totalCount.value = count
    }

    const updateSelectedCount = (count: number): void => {
        selectedCount.value = count
    }

    const updateCurrentlyShowingCount = (count: number): void => {
        currentlyShowingCount.value = count
    }

    const handleUpdateData = (): void => {
        emit('update-data')
    }

    // Watch for selection changes
    watch(
        () => assessStore.getSelection,
        (newSelection: unknown[]) => {
            selectedCount.value = newSelection.length
        },
        { deep: true }
    )

    // Apply restored preferences before the user interacts with any filter control.
    onMounted(() => emitFilter())

    // Expose methods for parent component
    defineExpose({
        updateDataCount,
        updateSelectedCount,
        updateCurrentlyShowingCount,
        updateShowingCount: updateCurrentlyShowingCount,
        toolbarGroup
    })
</script>
