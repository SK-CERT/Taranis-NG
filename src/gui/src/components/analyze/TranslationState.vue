<template>
    <span
        v-if="state && (state.origin === 'ai' || state.outdated)"
        class="d-inline-flex align-center ga-1"
    >
        <v-chip
            v-if="state.origin === 'ai'"
            size="x-small"
            color="info"
            variant="tonal"
            data-test="translation-ai"
        >
            {{ t('report_item.translation.ai') }}
            <v-tooltip
                activator="parent"
                :text="t('report_item.translation.ai_hint')"
                :open-delay="150"
            />
        </v-chip>
        <v-chip
            v-if="state.outdated"
            size="x-small"
            color="warning"
            variant="tonal"
            data-test="translation-outdated"
        >
            {{ t('report_item.translation.outdated') }}
            <v-tooltip
                activator="parent"
                :text="t('report_item.translation.outdated_hint')"
                :open-delay="150"
            />
        </v-chip>
        <!-- Reviewing an AI translation also checks it against the current source. -->
        <v-tooltip
            v-if="state.origin === 'ai' && reviewable"
            :text="t('report_item.translation.review')"
            :open-delay="150"
        >
            <template #activator="{ props: tooltipProps }">
                <v-btn
                    v-bind="tooltipProps"
                    icon="mdi-check"
                    variant="text"
                    density="compact"
                    size="small"
                    color="success"
                    tabindex="-1"
                    :aria-label="t('report_item.translation.review')"
                    data-test="translation-review"
                    @mousedown.stop
                    @click.stop="emit('review')"
                />
            </template>
        </v-tooltip>
    </span>
</template>

<script setup lang="ts">
    import { useI18n } from 'vue-i18n'

    /**
     * How a translation came about: written by the AI (until somebody edits or reviews it; a reviewed
     * one shows like a person's), and
     * whether its source changed since. With `reviewable`, the AI chip offers to mark it reviewed.
     */
    export type TranslationStateValue = {
        value: string
        origin: 'ai' | 'reviewed' | 'manual'
        version: number
        outdated: boolean
        user?: string | null
        last_updated?: string | null
    }

    defineProps<{
        state?: TranslationStateValue | null | undefined
        reviewable?: boolean
    }>()

    const emit = defineEmits<{ (e: 'review'): void }>()

    const { t } = useI18n()
</script>
