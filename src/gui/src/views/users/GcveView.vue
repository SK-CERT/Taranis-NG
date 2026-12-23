<template>
    <ViewLayout integrated-toolbar>
        <template #panel>
            <AssessTabs active="gcve" />
            <ToolbarFilterGcve
                ref="toolbarFilter"
                @update-filter="updateFilter"
            />
        </template>

        <template #content>
            <ContentDataGcve
                ref="contentData"
                @new-data-loaded="newDataLoaded"
                @update-showing-count="updateShowingCount"
                @card-items-reindex="handleCardItemsReindex"
                @show-detail="handleShowDetail"
            />
        </template>
    </ViewLayout>
</template>

<script setup lang="ts">
    import { nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
    import { useRoute, useRouter } from 'vue-router'
    import ViewLayout from '@/components/layouts/ViewLayout.vue'
    import AssessTabs from '@/components/assess/AssessTabs.vue'
    import ToolbarFilterGcve from '@/components/gcve/ToolbarFilterGcve.vue'
    import ContentDataGcve from '@/components/gcve/ContentDataGcve.vue'
    import useKeyboard from '@/composables/useKeyboard'
    import { applyView } from '@/views/users/gcve-views'
    import type { GcveFilter } from '@/api/gcve'

    /** The GCVE vulnerabilities tab of Assess. */
    const route = useRoute()
    const router = useRouter()

    const toolbarFilter = ref<InstanceType<typeof ToolbarFilterGcve> | null>(null)
    const contentData = ref<InstanceType<typeof ContentDataGcve> | null>(null)
    const toolbarState = ref<GcveFilter | null>(null)

    const currentView = (): string | null => {
        const value = route.query['view']
        return (Array.isArray(value) ? value[0] : value) ?? null
    }

    const apply = (): void => {
        if (toolbarState.value) contentData.value?.updateFilter(applyView(toolbarState.value, currentView()))
    }

    const updateFilter = (filter: GcveFilter): void => {
        toolbarState.value = filter
        apply()
    }

    watch(() => route.query['view'], apply)

    const newDataLoaded = (count: number): void => {
        toolbarFilter.value?.updateDataCount(count)
    }
    const updateShowingCount = (count: number): void => {
        toolbarFilter.value?.updateCurrentlyShowingCount(count)
    }

    const keyboard = useKeyboard('gcve', router)
    const handleCardItemsReindex = async (mode: string): Promise<void> => {
        await nextTick()
        keyboard.reindexCardItems(mode)
    }
    const handleShowDetail = (item: { id: number | string }): void => keyboard.setCurrentCard(item.id)
    const handleKeyDown = (event: KeyboardEvent): void => keyboard.keyAction(event)

    onMounted(() => {
        window.addEventListener('keydown', handleKeyDown)
        keyboard.onInit()
        keyboard.setDetailDialogCloseCallback(() => contentData.value?.closeDetailDialog())
        keyboard.setReloadCallback(() => void contentData.value?.reload())
    })

    onUnmounted(() => window.removeEventListener('keydown', handleKeyDown))
</script>
