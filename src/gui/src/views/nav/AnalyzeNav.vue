<template>
    <NavSkeleton v-if="loading" />
    <!-- The report types on top, the sources (local, remote groups) at the bottom: the list shows
         the reports of the type picked from the source picked. -->
    <div
        v-else
        class="analyze-navigation"
    >
        <GroupNavList
            :groups="typeLinks"
            :active-id="activeTypeId"
            title-key="nav_menu.report_types"
            data-test="analyze-nav-types"
            @select="onSelect"
        />
        <GroupNavList
            :groups="sourceLinks"
            :active-id="activeSourceId"
            title-key="analyze.source"
            class="analyze-navigation__sources"
            data-test="analyze-nav-sources"
            @select="onSelect"
        />
    </div>
</template>

<script setup lang="ts">
    import { computed, ref, onMounted } from 'vue'
    import { useRouter, useRoute } from 'vue-router'
    import { getAllReportItemGroups, getAllReportItemTypes } from '@/api/analyze'
    import GroupNavList from '@/components/common/GroupNavList.vue'
    import NavSkeleton from '@/components/common/NavSkeleton.vue'
    import { ICONS } from '@/config/ui-constants'
    import { type GroupNavItem } from '@/types/routing'
    import {
        LOCAL_ANALYZE_SCOPE,
        analyzeScope,
        createAnalyzePath,
        createRemoteAnalyzePath,
        getAnalyzeGroupName,
        routeReportTypeId
    } from '@/utils/analyze-routing'

    type ReportType = { id: number; title?: string; icon?: string | null; enabled?: boolean }

    const ALL = 'all'

    const router = useRouter()
    const route = useRoute()

    const loading = ref(true)
    const reportTypes = ref<ReportType[]>([])
    const groups = ref<string[]>([])

    const scope = computed(() => analyzeScope(route))
    const typeId = computed(() => routeReportTypeId(route))

    // Highlight the report type of the current /analyze/:scope/:reportTypeId route, All without one,
    // and its source: local, or the remote group's name.
    const activeTypeId = computed(() => (typeId.value ? String(typeId.value) : ALL))
    const activeSourceId = computed(() => (scope.value === LOCAL_ANALYZE_SCOPE ? LOCAL_ANALYZE_SCOPE : getAnalyzeGroupName(route)))

    // Each list keeps what the other one picked.
    const typeLinks = computed<GroupNavItem[]>(() => [
        { id: ALL, icon: ICONS.FOLDER_MULTIPLE, title: 'analyze.all_reports', translate: true, route: createAnalyzePath(scope.value) },
        ...reportTypes.value.map((reportType) => ({
            id: String(reportType.id),
            icon: reportType.icon || ICONS.FILE_TABLE_OUTLINE,
            title: reportType.title || '',
            translate: false,
            route: createAnalyzePath(scope.value, reportType.id)
        }))
    ])

    const sourceLinks = computed<GroupNavItem[]>(() => [
        {
            id: LOCAL_ANALYZE_SCOPE,
            icon: 'mdi-home-circle-outline',
            title: 'nav_menu.local',
            translate: true,
            route: createAnalyzePath(LOCAL_ANALYZE_SCOPE, typeId.value)
        },
        ...groups.value.map((groupName) => ({
            id: groupName,
            icon: 'mdi-arrow-down-bold-circle-outline',
            title: groupName,
            translate: false,
            route: createRemoteAnalyzePath(groupName, typeId.value)
        }))
    ])

    const onSelect = (link: { route?: string }): void => {
        if (link.route) router.push(link.route)
    }

    const itemsOf = <T,>(response: unknown): T[] => {
        const items = (response as { data?: { items?: unknown } } | undefined)?.data?.items
        return Array.isArray(items) ? (items as T[]) : []
    }

    onMounted(async () => {
        try {
            const [typesResponse, groupsResponse] = await Promise.all([getAllReportItemTypes(), getAllReportItemGroups()])
            // Only the types reports are written with: one switched off is left out (its reports stay under All).
            reportTypes.value = itemsOf<ReportType>(typesResponse).filter((reportType) => reportType.enabled !== false)
            const groupNames = (groupsResponse as { data?: unknown } | undefined)?.data
            groups.value = Array.isArray(groupNames) ? groupNames.filter((group) => group != null).map((group) => String(group)) : []

            // A report type the user may no longer see (deleted, switched off, or its ACL changed): list them all.
            if (typeId.value && !reportTypes.value.some((reportType) => reportType.id === typeId.value)) {
                router.replace(createAnalyzePath(scope.value))
            }
        } catch (error) {
            console.error('Error loading the report types and report item groups:', error)
        } finally {
            loading.value = false
        }
    })
</script>

<style scoped>
    /* The sources sit at the bottom of the rail; one shadow for both lists. */
    .analyze-navigation {
        display: flex;
        flex-direction: column;
        min-height: 100%;
        background-color: var(--color-drawer-bg);
        background-image: var(--v-drawer-gradient, none);
        box-shadow: 2px 0 7px rgba(20, 42, 68, 0.08);
        &:dir(rtl) {
            box-shadow: -2px 0 7px rgba(20, 42, 68, 0.08);
        }
    }

    .analyze-navigation > .group-navigation.v-list {
        box-shadow: none;
        background-image: none;
    }

    .analyze-navigation__sources {
        margin-top: auto;
        padding-top: 0.5rem !important;
    }
</style>
