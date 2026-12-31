<template>
    <v-container
        fluid
        class="pa-0"
    >
        <div v-intersect="onTopIntersect" />

        <!-- Vulnerabilities synced while the user reads are held back, as in the news items
             list, so the cards being read do not move; the pill brings them in. -->
        <div class="new-items-banner">
            <v-btn
                v-if="pending.length > 0"
                class="new-items-banner__button"
                size="small"
                color="primary"
                variant="flat"
                data-test="gcve-pending"
                @click="showPending"
            >
                <v-icon start>mdi-arrow-up</v-icon>
                {{ t('assess.show_new_items', { count: formatNumber(pending.length) }, pending.length) }}
            </v-btn>
        </div>

        <ContentSkeleton v-if="loading && items.length === 0" />

        <div
            ref="listRef"
            class="card-list gcve-list w-100"
        >
            <CardGcve
                v-for="item in items"
                :key="item.id"
                :card="item"
                @show-detail="showDetail"
                @action="handleAction"
            />
        </div>

        <div
            v-intersect="onIntersect"
            class="mt-4 infinite-scroll-trigger"
        >
            <div
                v-if="loading && items.length > 0"
                class="text-center text-grey"
            >
                <v-progress-circular
                    indeterminate
                    size="small"
                />
                <p class="text-caption mt-2">{{ t('common.loading_more') }}</p>
            </div>
            <div
                v-else-if="items.length > 0 && !hasMore"
                class="text-caption text-grey"
            >
                {{ t('common.end_of_list') }}
            </div>
        </div>

        <v-row
            v-if="!loading && items.length === 0"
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
                    >mdi-shield-bug-outline</v-icon
                >
                <p class="text-h6 text-grey mt-4">{{ t('gcve.no_items') }}</p>
            </v-col>
        </v-row>

        <GcveDetailDialog
            v-model="detailOpen"
            :item="selected"
            :actions-disabled="actionPending"
            @action="handleAction"
            @comment="saveComment"
        />
    </v-container>
</template>

<script setup lang="ts">
    import { computed, onMounted, onUnmounted, ref } from 'vue'
    import { useI18n } from 'vue-i18n'
    import ContentSkeleton from '@/components/common/ContentSkeleton.vue'
    import CardGcve from '@/components/gcve/CardGcve.vue'
    import GcveDetailDialog from '@/components/gcve/GcveDetailDialog.vue'
    import { getGcveVulnerabilities, updateGcveVulnerability, type GcveFilter, type GcveListItem } from '@/api/gcve'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import { useSseResync } from '@/composables/useSseResync'
    import { Action, type ActionKey } from '@/types/actions'
    import { isServerUnreachable } from '@/utils/deleteError'

    type ListPage = { total_count: number; items: GcveListItem[] }
    type LoadMode = 'reset' | 'refresh' | 'append'

    const PAGE_SIZE = 20
    const MAX_PAGE = 200
    const SSE_REFRESH_COALESCE_MS = 400
    const SELF_REFRESH_ECHO_MS = 1000

    const emit = defineEmits<{
        (e: 'new-data-loaded', total: number): void
        (e: 'update-showing-count', count: number): void
        (e: 'card-items-reindex', mode: string): void
        (e: 'show-detail', item: GcveListItem): void
    }>()

    const { t } = useI18n()
    const { formatNumber } = useLocaleFormatters()

    const filter = ref<GcveFilter>({})
    const items = ref<GcveListItem[]>([])
    // Newer vulnerabilities above the rendered window, held back until the user scrolls up.
    const pending = ref<GcveListItem[]>([])
    const total = ref(0)
    const loaded = ref(false)
    const visibleLoads = ref(0)
    const activeLoads = ref(0)
    const loading = computed(() => visibleLoads.value > 0)
    const detailOpen = ref(false)
    const selected = ref<GcveListItem | null>(null)
    const actionPending = ref(false)
    const listRef = ref<HTMLElement | null>(null)
    let sequence = 0
    // The last request for the next page failed or brought nothing new: asking again from where
    // the list stands would only repeat it.
    let appendStuck = false
    let lastSelfRefresh = 0
    let sseTimer: ReturnType<typeof setTimeout> | undefined

    const loadedCount = computed(() => pending.value.length + items.value.length)
    const hasMore = computed(() => loadedCount.value < total.value)

    const notify = (detail: { type: 'success' | 'error'; loc: string }): void => {
        window.dispatchEvent(new CustomEvent('notification', { detail }))
    }

    const sameId = (a: GcveListItem, b: GcveListItem): boolean => a.id === b.id

    /** Fold a fresh first page into the window: newer items are held back, the rest refreshed. */
    const merge = (page: GcveListItem[], complete: boolean): GcveListItem[] => {
        if (items.value.length === 0) {
            pending.value = []
            return page
        }
        const anchor = page.findIndex((item) => items.value.some((current) => sameId(current, item)))
        if (anchor < 0) {
            if (complete) {
                pending.value = []
                return page
            }
            return items.value
        }
        pending.value = page.slice(0, anchor)
        const refreshed = page.slice(anchor)
        if (complete) return refreshed
        const last = refreshed[refreshed.length - 1]
        const cut = last ? items.value.findIndex((current) => sameId(current, last)) : -1
        return cut < 0 ? refreshed : refreshed.concat(items.value.slice(cut + 1))
    }

    const load = async (mode: LoadMode): Promise<void> => {
        const silent = mode === 'refresh'
        let offset = 0
        let limit = PAGE_SIZE
        if (mode === 'append') {
            offset = loadedCount.value
            if (total.value > 0 && offset >= total.value) return
        } else if (mode === 'refresh') {
            limit = Math.min(Math.max(PAGE_SIZE, loadedCount.value), MAX_PAGE)
            lastSelfRefresh = Date.now()
        }
        const request = ++sequence
        activeLoads.value++
        if (!silent) visibleLoads.value++
        try {
            const response = await getGcveVulnerabilities(filter.value, offset, limit)
            if (request !== sequence || !response) return
            const page = (response.data ?? { total_count: 0, items: [] }) as ListPage
            total.value = page.total_count || 0
            const fetched = Array.isArray(page.items) ? page.items : []
            if (mode === 'append') {
                const added = fetched.filter((item) => !items.value.some((current) => sameId(current, item)))
                appendStuck = added.length === 0
                items.value = items.value.concat(added)
            } else if (mode === 'refresh') {
                appendStuck = false
                items.value = merge(fetched, fetched.length >= total.value)
            } else {
                appendStuck = false
                pending.value = []
                items.value = fetched
            }
            if (selected.value) {
                selected.value = items.value.find((item) => sameId(item, selected.value as GcveListItem)) ?? selected.value
            }
            emit('new-data-loaded', total.value)
            emit('update-showing-count', items.value.length)
            emit('card-items-reindex', mode === 'refresh' ? 'refresh' : mode === 'append' ? 'append' : 'reset')
        } catch (error) {
            if (mode === 'append') appendStuck = true
            console.error('Error loading GCVE vulnerabilities:', error)
        } finally {
            activeLoads.value--
            if (!silent) visibleLoads.value--
            loaded.value = true
        }
    }

    const refresh = (): Promise<void> => load('refresh')
    useSseResync(refresh)

    // v-intersect observes the trigger afresh after every render, so it reports again once a page
    // has arrived, and a load in flight is all that must hold the next one back. A pause of half a
    // second used to stand here as well: it dropped the report of a second arrival at the end, or
    // of a page that left the trigger on screen, and the list then stayed where it was.
    const onIntersect = (isIntersecting: boolean): void => {
        if (!isIntersecting) {
            // Coming back to the end is a new attempt.
            appendStuck = false
            return
        }
        if (!loaded.value || activeLoads.value > 0 || !hasMore.value || appendStuck) return
        void load('append')
    }

    const onTopIntersect = (isIntersecting: boolean): void => {
        if (isIntersecting && loaded.value && pending.value.length > 0) {
            items.value = pending.value.concat(items.value)
            pending.value = []
            emit('update-showing-count', items.value.length)
        }
    }

    const showPending = (): void => {
        items.value = pending.value.concat(items.value)
        pending.value = []
        emit('update-showing-count', items.value.length)
        listRef.value?.closest('.view-content')?.scrollTo({ top: 0 })
    }

    const showDetail = (item: GcveListItem): void => {
        emit('show-detail', item)
        selected.value = item
        detailOpen.value = true
    }

    const replaceItem = (updated: GcveListItem): void => {
        items.value = items.value.map((item) => (item.id === updated.id ? { ...item, ...updated } : item))
        if (selected.value?.id === updated.id) selected.value = { ...selected.value, ...updated }
    }

    const change = async (item: GcveListItem, data: Record<string, unknown>): Promise<void> => {
        actionPending.value = true
        try {
            const response = await updateGcveVulnerability(item.id, data)
            if (response?.data) replaceItem(response.data as GcveListItem)
            await refresh()
        } catch (error) {
            console.error('Error updating GCVE vulnerability:', error)
            notify({ type: 'error', loc: isServerUnreachable(error) ? 'error.server_unreachable' : 'gcve.error_updating' })
        } finally {
            actionPending.value = false
        }
    }

    const handleAction = (action: ActionKey, item: GcveListItem): void => {
        switch (action) {
            case Action.READ:
                void change(item, { read: !item.read })
                break
            case Action.IMPORTANT:
                void change(item, { important: !item.important })
                break
            case Action.LIKE:
                void change(item, { vote: 1 })
                break
            case Action.DISLIKE:
                void change(item, { vote: -1 })
                break
            default:
                // Opening on the web is a plain link; creating an analysis comes later.
                break
        }
    }

    const saveComment = (item: GcveListItem, comments: string): void => {
        void change(item, { comments })
    }

    const handleGcveUpdated = (): void => {
        if (sseTimer) return
        sseTimer = setTimeout(() => {
            sseTimer = undefined
            if (Date.now() - lastSelfRefresh < SELF_REFRESH_ECHO_MS) return
            void refresh()
        }, SSE_REFRESH_COALESCE_MS)
    }

    const updateFilter = (next: GcveFilter): void => {
        const changed = JSON.stringify(next) !== JSON.stringify(filter.value)
        filter.value = { ...next }
        if (changed) void load('reset')
    }

    onMounted(() => window.addEventListener('gcve-items-updated', handleGcveUpdated))
    onUnmounted(() => {
        clearTimeout(sseTimer)
        window.removeEventListener('gcve-items-updated', handleGcveUpdated)
    })

    defineExpose({
        updateFilter,
        reload: () => load('reset'),
        closeDetailDialog: () => {
            detailOpen.value = false
        }
    })
</script>

<style scoped>
    .card-list {
        position: relative;
    }

    .infinite-scroll-trigger {
        min-height: 100px;
        display: flex;
        align-items: center;
        justify-content: center;
    }

    .new-items-banner {
        position: sticky;
        top: 0;
        z-index: 5;
        display: flex;
        justify-content: center;
        height: 0;
    }

    .new-items-banner__button {
        position: absolute;
        top: 4px;
    }
</style>
