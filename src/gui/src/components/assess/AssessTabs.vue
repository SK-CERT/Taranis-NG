<template>
    <v-tabs
        v-if="gcveShown"
        :model-value="active"
        density="compact"
        color="primary"
        class="assess-tabs"
        data-test="assess-tabs"
    >
        <v-tab
            value="news"
            :to="{ name: 'assess', params: { groupId: 'all' } }"
            data-test="assess-tab-news"
        >
            <v-icon start>mdi-newspaper-variant-outline</v-icon>
            {{ t('nav_menu.newsitems') }}
        </v-tab>
        <v-tab
            value="gcve"
            :to="{ name: 'assess-gcve' }"
            data-test="assess-tab-gcve"
        >
            <v-icon start>mdi-shield-bug-outline</v-icon>
            {{ t('gcve.tab') }}
            <v-badge
                v-if="unread > 0"
                :content="unreadLabel"
                color="primary"
                inline
                :title="t('assess.unread_count', { count: formatNumber(unread) })"
                data-test="assess-tab-gcve-unread"
            />
        </v-tab>
    </v-tabs>
</template>

<script setup lang="ts">
    import { computed, onMounted, onUnmounted, ref } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { getGcveStatus } from '@/api/gcve'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'

    /**
     * Switches Assess between the news items and the GCVE vulnerabilities. The tab bar only
     * appears once the GCVE data provider is enabled (or vulnerabilities are stored), so an
     * instance without the feed keeps the Assess it had.
     */
    const props = defineProps<{ active: 'news' | 'gcve' }>()

    const { t } = useI18n()
    const { formatNumber } = useLocaleFormatters()
    const enabled = ref(false)
    const unread = ref(0)
    const gcveShown = computed(() => enabled.value || props.active === 'gcve')
    const unreadLabel = computed(() =>
        unread.value < 1000
            ? formatNumber(unread.value)
            : `${formatNumber(unread.value / 1000, { maximumFractionDigits: unread.value < 10000 ? 1 : 0 })}k`
    )

    let request = 0
    const load = async (): Promise<void> => {
        const current = ++request
        try {
            const response = await getGcveStatus()
            if (current !== request) return
            enabled.value = Boolean(response?.data?.enabled)
            unread.value = Number(response?.data?.unread || 0)
        } catch {
            // Without the status the tab bar stays as it is; Assess works without it.
        }
    }

    // Reading or syncing announces itself; coalesce a burst into one reload.
    let timer: ReturnType<typeof setTimeout> | undefined
    const onUpdated = (): void => {
        if (timer) return
        timer = setTimeout(() => {
            timer = undefined
            void load()
        }, 500)
    }

    onMounted(() => {
        window.addEventListener('gcve-items-updated', onUpdated)
        void load()
    })
    onUnmounted(() => {
        clearTimeout(timer)
        window.removeEventListener('gcve-items-updated', onUpdated)
    })
</script>

<style scoped>
    .assess-tabs {
        margin: 0 0.8rem;
    }
</style>
