<template>
    <v-container
        id="selector_analyze"
        fluid
        class="pa-0"
    >
        <ContentSkeleton
            v-if="!dataLoaded && collections.length === 0"
            :compact="currentCard === CardCompact"
            variant="report"
            :hide-actions="disableActions"
        />
        <div class="analyze-list">
            <component
                :is="currentCard"
                v-for="collection in collections"
                :key="collection.id"
                :card="collection"
                :disable-actions="disableActions"
                :multi-select-active="multiSelectActive"
                :show-remove-action="showRemoveAction"
                :preselected="preselected(collection.id)"
                @delete-item="handleDelete"
                @selection-change="handleSelectionChange(collection.id, $event)"
                @show-detail="showDetail"
                @edit="showDetail"
            />
        </div>
        <div
            v-intersect="infiniteScrolling"
            class="mt-4"
            style="min-height: 100px; display: flex; align-items: center; justify-content: center"
        >
            <div
                v-if="!dataLoaded && collections.length > 0"
                class="text-center text-grey"
            >
                <v-progress-circular
                    indeterminate
                    size="small"
                />
                <p class="text-caption mt-2">
                    {{ t('common.loading_more') }}
                </p>
            </div>
            <div
                v-else-if="collections.length > 0"
                class="text-caption text-grey"
            >
                {{ t('common.end_of_list') }}
            </div>
        </div>

        <!-- Empty State -->
        <v-row
            v-if="dataLoaded && collections.length === 0"
            justify="center"
            class="my-8"
        >
            <v-col
                cols="12"
                md="6"
                class="text-center"
            >
                <v-icon
                    size="64"
                    color="grey"
                >
                    {{ ICONS.FILE_TABLE_OUTLINE }}
                </v-icon>
                <p class="text-h6 text-grey mt-4">
                    {{ t('analyze.no_items') }}
                </p>
            </v-col>
        </v-row>
    </v-container>
</template>

<script setup lang="ts">
    import { ref, watch, onMounted, onUnmounted, computed } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useRoute } from 'vue-router'
    import { ICONS } from '@/config/ui-constants'
    import { useAnalyzeStore } from '@/stores/analyze'
    import CardAnalyze from './CardAnalyze.vue'
    import ContentSkeleton from '@/components/common/ContentSkeleton.vue'
    import CardCompact from '@/components/common/CardCompact.vue'
    import { tagFilterQuery, type TagFilterState } from '@/api/tags'
    import { useSseResync } from '@/composables/useSseResync'
    import { getAnalyzeGroupName } from '@/utils/analyze-routing'

    type ReportItem = {
        id: string | number
        report_item_type_id?: string | number
        report_type_name?: string
        [key: string]: unknown
    }

    type FilterState = TagFilterState & {
        search: string
        range: string
        completed: boolean | string
        sort: string
        report_item_type_id?: number | null
        compact_mode?: boolean
    }

    const props = withDefaults(
        defineProps<{
            showRemoveAction?: boolean
            disableActions?: boolean
            remoteReports?: boolean
            selection?: Array<{ id: string | number }>
            cardItem?: string
            // Only reports of this shipped type (its system_key), e.g. 'cvd'; none: every report.
            reportTypeKey?: string | null
            // Only reports of this report type (picked in the Analyze sidebar); null: every type.
            reportItemTypeId?: number | null
        }>(),
        {
            showRemoveAction: false,
            disableActions: false,
            remoteReports: false,
            selection: () => [],
            cardItem: '',
            reportTypeKey: null,
            reportItemTypeId: null
        }
    )

    const emit = defineEmits(['new-data-loaded', 'show-report-item-detail', 'show-remote-report-item-detail', 'update-showing-count'])

    const { t } = useI18n()
    const route = useRoute()
    const analyzeStore = useAnalyzeStore()

    const collections = ref<ReportItem[]>([])
    const dataLoaded = ref(false)
    let updateSequence = 0
    const filter = ref<FilterState>({
        search: '',
        range: 'ALL',
        completed: 'ALL',
        sort: 'DATE_DESC',
        // From the start, so the first load already lists only the sidebar's report type.
        report_item_type_id: props.reportItemTypeId
    })

    const currentCard = computed(() => {
        if (props.cardItem === 'CardCompact') {
            return CardCompact
        }
        if (props.cardItem === 'CardAnalyze') {
            return CardAnalyze
        }
        return filter.value.compact_mode ? CardCompact : CardAnalyze
    })

    const multiSelectActive = computed(() => analyzeStore.getMultiSelectReport)

    const preselected = (itemId: string | number): boolean => props.selection.some((item) => item.id === itemId)

    const showDetail = (item: ReportItem): void => {
        if (item['remote_user'] !== null && item['remote_user'] !== undefined) {
            emit('show-remote-report-item-detail', item)
            return
        }
        emit('show-report-item-detail', item)
    }

    const infiniteScrolling = (isIntersecting: boolean): void => {
        const totalCount = analyzeStore.getReportItems.total_count || 0
        // Don't attempt to load more when there are no items to load
        if (totalCount === 0) {
            return
        }
        if (dataLoaded.value && isIntersecting && collections.value.length < totalCount) {
            updateData(true, false)
        }
    }

    const updateData = async (append = false, reloadAll = false): Promise<void> => {
        const requestId = ++updateSequence
        dataLoaded.value = false

        const totalCount = analyzeStore.getReportItems.total_count || 0
        if (append && totalCount > 0 && collections.value.length >= totalCount) {
            dataLoaded.value = true
            return
        }

        let offset = collections.value.length
        let limit = 20
        if (reloadAll) {
            offset = 0
            if (collections.value.length > limit) {
                limit = collections.value.length
            }
        } else if (append === false) {
            offset = 0
        }

        const group = props.remoteReports
            ? typeof analyzeStore.getCurrentReportItemGroup === 'string'
                ? analyzeStore.getCurrentReportItemGroup
                : ''
            : getAnalyzeGroupName(route)

        try {
            // Load the report items list and the report-item-type catalog in
            // parallel, since the type enrichment below only needs both results.
            await Promise.all([
                analyzeStore.loadReportItems({
                    group: group,
                    filter: filter.value,
                    offset: offset,
                    limit: limit,
                    ...(props.reportTypeKey ? { type: props.reportTypeKey } : {})
                }),
                analyzeStore.loadReportItemTypes({})
            ])

            if (requestId !== updateSequence) {
                return
            }

            const reportTypes = Array.isArray(analyzeStore.getReportItemTypes.items)
                ? (analyzeStore.getReportItemTypes.items as ReportItem[])
                : []
            const newItems = Array.isArray(analyzeStore.getReportItems.items) ? (analyzeStore.getReportItems.items as ReportItem[]) : []

            if (Array.isArray(newItems) && Array.isArray(reportTypes)) {
                for (let i = 0; i < newItems.length; i++) {
                    const item = newItems[i]
                    if (!item) {
                        continue
                    }
                    const reportType = reportTypes.find((x) => x.id == item.report_item_type_id)
                    if (reportType) {
                        item.report_type_name = String(reportType['title'] || t('workflow.entity_types.report_item'))
                    } else {
                        item.report_type_name = t('workflow.entity_types.report_item')
                    }
                }
            }

            // Directly assign or concat - Vue will detect removed items and animate them
            if (append) {
                const existingIds = new Set(collections.value.map((item) => String(item.id)))
                collections.value = collections.value.concat(newItems.filter((item) => !existingIds.has(String(item.id))))
            } else {
                collections.value = newItems
            }

            const totalCount = analyzeStore.getReportItems.total_count || 0
            emit('new-data-loaded', totalCount)
            emit('update-showing-count', collections.value.length)
        } catch (error) {
            console.error('Error loading report items:', error)
        } finally {
            if (requestId === updateSequence) {
                dataLoaded.value = true
            }
        }
    }

    const handleSelectionChange = (itemId: string | number, isSelected: boolean): void => {
        // Get the full item from collections
        const item = collections.value.find((c) => c.id === itemId)
        if (item) {
            if (isSelected) {
                analyzeStore.selectReport({ id: itemId, item: item })
            } else {
                analyzeStore.deselectReport({ id: itemId })
            }
        }
    }

    const updateFilter = (newFilter: FilterState): void => {
        const oldFilter = filter.value
        const dataFilterChanged =
            oldFilter.search !== newFilter.search ||
            oldFilter.range !== newFilter.range ||
            oldFilter.completed !== newFilter.completed ||
            oldFilter.sort !== newFilter.sort ||
            (oldFilter.report_item_type_id ?? null) !== (newFilter.report_item_type_id ?? null) ||
            tagFilterQuery(oldFilter) !== tagFilterQuery(newFilter)

        filter.value = newFilter
        if (dataFilterChanged) {
            updateData(false, false)
        }
    }

    watch(
        () => route.params['scope'],
        () => {
            updateData(false, false)
        }
    )

    watch(
        () => props.reportTypeKey,
        () => {
            updateData(false, false)
        }
    )

    // A report type picked in the sidebar. The toolbar's filter brings it too: whichever arrives
    // first reloads, the other finds the filter already narrowed.
    watch(
        () => props.reportItemTypeId,
        (reportItemTypeId) => {
            if ((filter.value.report_item_type_id ?? null) === (reportItemTypeId ?? null)) return
            filter.value = { ...filter.value, report_item_type_id: reportItemTypeId }
            updateData(false, false)
        }
    )

    const handleReportItemUpdate = (): void => {
        updateData(false, true)
    }

    const handleReportItemsUpdate = (): void => {
        updateData(false, true)
    }

    useSseResync(() => updateData(false, true))

    onMounted(() => {
        updateData(false, false)
        window.addEventListener('report-item-updated', handleReportItemUpdate as EventListener)
        window.addEventListener('report-items-updated', handleReportItemsUpdate as EventListener)
    })

    onUnmounted(() => {
        window.removeEventListener('report-item-updated', handleReportItemUpdate as EventListener)
        window.removeEventListener('report-items-updated', handleReportItemsUpdate as EventListener)
    })

    const handleDelete = async (): Promise<void> => {
        // Reload current view after successful deletion
        // The animation will trigger when the deleted item is missing from the new data
        await updateData(false, true)
    }

    defineExpose({
        updateData,
        updateFilter
    })
</script>

<style scoped>
    #selector_analyze {
        width: 100%;
        max-width: none;
        padding: 0 !important;
    }

    .analyze-list {
        display: grid;
        width: 100%;
        gap: 0;
    }
</style>
