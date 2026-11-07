<template>
    <GroupNavList
        :groups="views"
        :active-id="activeView"
        title-key="gcve.views"
        @select="onSelect"
    />
</template>

<script setup lang="ts">
    import { computed } from 'vue'
    import { useRoute, useRouter } from 'vue-router'
    import GroupNavList from '@/components/common/GroupNavList.vue'
    import { GCVE_VIEWS } from '@/views/users/gcve-views'
    import { type GroupNavItem } from '@/types/routing'

    /** The quick views of the GCVE tab: the same list, narrowed to what most often matters. */
    const route = useRoute()
    const router = useRouter()

    const views = computed<GroupNavItem[]>(() =>
        GCVE_VIEWS.map((view) => ({
            id: view.id,
            icon: view.icon,
            title: `gcve.view.${view.id}`,
            translate: true,
            route: view.id === 'all' ? '/assess/gcve' : `/assess/gcve?view=${view.id}`
        }))
    )

    const activeView = computed(() => {
        const value = route.query['view']
        const id = Array.isArray(value) ? value[0] : value
        return GCVE_VIEWS.some((view) => view.id === id) ? String(id) : 'all'
    })

    const onSelect = (group: GroupNavItem): void => {
        void router.push(group.route)
    }
</script>
