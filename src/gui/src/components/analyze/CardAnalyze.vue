<template>
    <div>
        <BaseCard
            :multi-select-active="multiSelectActive"
            :show-selection-checkbox="!isRemote"
            :preselected="preselected"
            card-class="review-list__row"
            :card-id="card.id"
            @card-click="cardItemClick"
            @selection-change="selectionChanged"
        >
            <!-- Content Slot -->
            <template #content>
                <article class="report-card">
                    <div class="report-card__icon">
                        <v-icon
                            :icon="card.tag || ICONS.FILE_DOCUMENT"
                            size="22"
                        />
                    </div>

                    <div class="report-card__content">
                        <div class="report-card__meta-row">
                            <span class="report-card__type"
                                ><bdi dir="auto">{{ card.report_type_name }}</bdi></span
                            >
                            <span class="report-card__updated">
                                <v-icon
                                    size="14"
                                    aria-hidden="true"
                                    >mdi-clock-outline</v-icon
                                >
                                <i18n-t
                                    scope="global"
                                    :keypath="card.updated_by ? 'analyze.updated_at_by' : 'analyze.updated_at'"
                                >
                                    <template #date>
                                        <bdi :dir="updatedAtDisplay.direction">{{ updatedAtDisplay.text }}</bdi>
                                    </template>
                                    <template #user>
                                        <bdi dir="auto">{{ card.updated_by }}</bdi>
                                    </template>
                                </i18n-t>
                            </span>
                        </div>

                        <h2 class="report-card__title">
                            <i18n-t
                                v-if="displayTitle.title_prefix"
                                scope="global"
                                keypath="analyze.title_with_prefix"
                            >
                                <template #prefix>
                                    <bdi
                                        dir="auto"
                                        class="report-card__prefix"
                                        >{{ displayTitle.title_prefix }}</bdi
                                    >
                                </template>
                                <template #title>
                                    <bdi dir="auto">{{ displayTitle.title }}</bdi>
                                </template>
                            </i18n-t>
                            <bdi
                                v-else
                                dir="auto"
                                >{{ displayTitle.title }}</bdi
                            >
                        </h2>

                        <div class="report-card__details">
                            <!-- A CVD Report's GCVE identifier -->
                            <v-chip
                                v-if="card.gcve_id"
                                variant="tonal"
                                color="primary"
                                size="small"
                                class="report-card__gcve"
                                data-test="card-gcve-id"
                                ><bdi dir="ltr">{{ card.gcve_id }}</bdi></v-chip
                            >
                            <!-- Its CVE ID, and where its record stands at CVE Services -->
                            <v-chip
                                v-if="card.cve_status"
                                variant="tonal"
                                :color="cveColor"
                                size="small"
                                class="report-card__gcve"
                                data-test="card-cve-id"
                                ><bdi dir="ltr">{{ card.cve_status.cve_id }}</bdi
                                >&nbsp;·&nbsp;{{ t('gna.cve.state.' + cveStateKey) }}
                                <v-tooltip
                                    activator="parent"
                                    :text="card.cve_status.last_error || card.cve_status.rejected_reason || t('gna.cve.state.' + cveStateKey)"
                                    :open-delay="150"
                                />
                            </v-chip>
                            <v-chip
                                v-if="card.state"
                                v-bind="card.state.color !== undefined ? { color: card.state.color } : {}"
                                variant="tonal"
                                size="small"
                                class="report-card__state"
                            >
                                <v-icon
                                    start
                                    size="16"
                                    >{{ card.state.icon }}</v-icon
                                >
                                <bdi dir="auto">
                                    {{
                                        $te('workflow.states.' + card.state.display_name)
                                            ? $t('workflow.states.' + card.state.display_name)
                                            : card.state.display_name
                                    }}
                                </bdi>
                                <v-tooltip
                                    activator="parent"
                                    :text="isolateBidi(card.state.description)"
                                    :open-delay="150"
                                />
                            </v-chip>

                            <TagChips
                                entity-type="report_item"
                                :tag-ids="card.tags"
                                :translation-status="card.translation_status"
                            />

                            <span
                                v-if="card.news_items_count"
                                class="report-card__source-count"
                            >
                                <span class="d-sr-only">{{ newsItemsCountMessage }}</span>
                                <v-icon
                                    size="15"
                                    aria-hidden="true"
                                    >mdi-newspaper-variant-outline</v-icon
                                >
                                <span aria-hidden="true">{{ formatNumber(newsItemsCount) }}</span>
                                <v-tooltip
                                    activator="parent"
                                    :text="newsItemsCountMessage"
                                    :open-delay="150"
                                />
                            </span>
                        </div>
                    </div>

                    <div
                        v-if="!disableActions"
                        class="report-card__actions"
                    >
                        <!-- Publish -->
                        <ActionButton
                            v-if="canCreateProduct && !showRemoveAction"
                            action="publish"
                            :title="t('analyze.tooltip.publish_item')"
                            @click.stop="handlePublish"
                        />
                        <!-- Delete -->
                        <ActionButton
                            v-if="canDelete && !showRemoveAction"
                            action="delete"
                            :title="t('analyze.tooltip.delete_item')"
                            @click.stop="showDeleteDialog = true"
                        />
                        <!-- Remove from Group -->
                        <ActionButton
                            v-if="canModify && showRemoveAction"
                            action="remove"
                            :title="t('analyze.tooltip.remove_item')"
                            @click.stop="showRemoveDialog = true"
                        />
                    </div>
                </article>
            </template>
        </BaseCard>

        <!-- Delete Confirmation Dialog -->
        <ConfirmationDialog
            v-model="showDeleteDialog"
            max-width="500px"
            @confirm="handleDelete"
        >
            <bdi dir="auto">{{ displayTitle.title }}</bdi>
        </ConfirmationDialog>

        <!-- Remove Confirmation Dialog -->
        <ConfirmationDialog
            v-model="showRemoveDialog"
            title-key="common.messagebox.remove"
            confirm-label-key="common.remove"
            max-width="500px"
            @confirm="handleRemove"
        >
            <bdi dir="auto">{{ displayTitle.title }}</bdi>
        </ConfirmationDialog>
    </div>
</template>

<script setup lang="ts">
    import { ref, computed } from 'vue'
    import { ICONS } from '@/config/ui-constants'
    import { useI18n } from 'vue-i18n'
    import { useRoute, useRouter } from 'vue-router'
    import { useAnalyzeStore } from '@/stores/analyze'
    import { usePublishStore } from '@/stores/publish'
    import { useAuth } from '@/composables/useAuth'
    import { PERMISSIONS } from '@/services/auth/permissions'
    import { deleteReportItem } from '@/api/analyze'
    import { cveColor as cveColorOf, cveStateKey as cveStateKeyOf, type CveStatus } from '@/utils/cveStatus'
    import BaseCard from '@/components/common/BaseCard.vue'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import { isRemoteAnalyzeRoute } from '@/utils/analyze-routing'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import { notifyDeleteError } from '@/utils/deleteError'
    import { useContentLanguages } from '@/composables/useContentLanguages'
    import TagChips from '@/components/common/tags/TagChips.vue'

    type AnalyzeCard = {
        id: number | string
        title?: string
        title_prefix?: string
        // The report's own language and its name in the others, to show the GUI's language.
        language?: string | null
        title_translations?: Record<string, { title?: string; title_prefix?: string }> | null
        // The tags people put on it, and its translation status per language (built-in tag keys).
        tags?: number[]
        translation_status?: Record<string, string>
        report_type_name?: string
        // A CVD Report's GCVE identifier.
        gcve_id?: string | null
        // Its CVE ID and where its record stands at CVE Services.
        cve_status?: CveStatus | null
        tag?: string
        news_items_count?: number
        last_updated?: string
        updated_by?: string
        modify?: boolean
        access?: boolean
        remote_user?: unknown
        state?: {
            name?: string
            color?: string
            icon?: string
            display_name?: string
            description?: string
        } | null
        [key: string]: any
    }

    const props = withDefaults(
        defineProps<{
            card: AnalyzeCard
            showRemoveAction?: boolean
            disableActions?: boolean
            preselected?: boolean
        }>(),
        {
            showRemoveAction: false,
            disableActions: false,
            preselected: false
        }
    )

    const emit = defineEmits<{
        (e: 'remove-report-item-from-selector', card: AnalyzeCard): void
        (e: 'delete-item', card: AnalyzeCard): void
        (e: 'show-detail', card: AnalyzeCard): void
    }>()

    const { t } = useI18n()
    const cveStateKey = computed(() => cveStateKeyOf(props.card.cve_status))
    const cveColor = computed(() => cveColorOf(props.card.cve_status))
    const { formatDateTime, formatNumber } = useLocaleFormatters()
    const route = useRoute()
    const router = useRouter()
    const analyzeStore = useAnalyzeStore()
    const publishStore = usePublishStore()
    const { checkPermission } = useAuth()
    const { titleOf } = useContentLanguages()
    // The name in the GUI's language, else English, else the report's own.
    const displayTitle = computed(() => titleOf(props.card))
    const isolateBidi = (value?: string): string => (value ? `\u2068${value}\u2069` : '')

    const showDeleteDialog = ref<boolean>(false)
    const showRemoveDialog = ref<boolean>(false)
    const isRemote = computed(() => props.card.remote_user !== null && props.card.remote_user !== undefined)
    const newsItemsCount = computed(() => Number(props.card.news_items_count ?? 0))
    const newsItemsCountMessage = computed(() =>
        t('analyze.news_items_count', { count: formatNumber(newsItemsCount.value) }, newsItemsCount.value)
    )
    const updatedAtDisplay = computed<{ text: string; direction: 'ltr' | 'auto' }>(() => {
        const rawValue = props.card.last_updated == null ? '' : String(props.card.last_updated)
        if (!rawValue) return { text: '', direction: 'auto' }

        const formattedValue = formatDateTime(rawValue)
        return formattedValue ? { text: formattedValue, direction: 'auto' } : { text: rawValue, direction: 'auto' }
    })

    const canModify = computed(() => {
        return !isRemote.value && checkPermission(PERMISSIONS.ANALYZE_UPDATE) && props.card.modify === true
    })

    const canDelete = computed(() => {
        return !isRemote.value && checkPermission(PERMISSIONS.ANALYZE_DELETE) && props.card.modify === true
    })

    const canCreateProduct = computed(() => {
        return !isRemote.value && checkPermission(PERMISSIONS.PUBLISH_CREATE) && !isRemoteAnalyzeRoute(route)
    })

    const multiSelectActive = computed(() => {
        return analyzeStore.getMultiSelectReport
    })

    const itemStatus = computed(() => {
        if (props.card.state) {
            return props.card.state.name
        }
        return 'no_state'
    })

    const selectionChanged = (isSelected: boolean): void => {
        if (isSelected) {
            analyzeStore.selectReport({ id: props.card.id, item: props.card })
        } else {
            analyzeStore.deselectReport({ id: props.card.id, item: props.card })
        }
    }

    const cardItemClick = (_event?: unknown): void => {
        if (checkPermission(PERMISSIONS.ANALYZE_ACCESS) && props.card.access === true) {
            // Emit event to open report item detail dialog
            emit('show-detail', props.card)
        }
    }

    const handleDelete = async (): Promise<void> => {
        showDeleteDialog.value = false
        try {
            await deleteReportItem(props.card)

            // Emit event to parent to remove from list and trigger animation
            emit('delete-item', props.card)

            // Show success notification
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'success', loc: 'common.deleted_successfully' }
                })
            )
        } catch (error: unknown) {
            console.error('Error deleting report item:', error)
            notifyDeleteError(error, { inUse: 'report_item.removed_error' }, true)
        }
    }

    const handleRemove = (): void => {
        showRemoveDialog.value = false
        emit('remove-report-item-from-selector', props.card)
    }

    const handlePublish = (): void => {
        publishStore.pendingNewProduct = [props.card]
        router.push('/publish')
    }
</script>

<style scoped>
    .report-card {
        display: grid;
        grid-template-columns: auto minmax(0, 1fr) auto;
        align-items: center;
        gap: 0.65rem;
        min-width: 0;
    }

    .report-card__icon {
        display: grid;
        width: 38px;
        height: 38px;
        place-items: center;
        flex: 0 0 auto;
        border-radius: 4px;
        color: rgb(var(--v-theme-primary));
        background: linear-gradient(145deg, rgba(var(--v-theme-primary), 0.16), rgba(var(--v-theme-primary), 0.06));
        box-shadow: inset 0 0 0 1px rgba(var(--v-theme-primary), 0.12);
    }

    .report-card__content {
        min-width: 0;
    }

    .report-card__meta-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        min-width: 0;
    }

    .report-card__type {
        overflow: hidden;
        color: rgb(var(--v-theme-primary));
        font-size: 0.7rem;
        font-weight: 800;
        letter-spacing: 0.08em;
        text-overflow: ellipsis;
        text-transform: uppercase;
        white-space: nowrap;
    }

    .report-card__updated {
        display: inline-flex;
        align-items: center;
        gap: 0.3rem;
        flex: 0 1 auto;
        color: rgba(var(--v-theme-on-surface), 0.55);
        font-size: 0.72rem;
        white-space: nowrap;
    }

    .report-card__title {
        margin: 0.15rem 0 0.3rem;
        color: rgb(var(--v-theme-on-surface));
        font-size: clamp(0.95rem, 1.2vw, 1.05rem);
        font-weight: 650;
        letter-spacing: -0.012em;
        line-height: 1.25;
        overflow-wrap: anywhere;
    }

    .report-card__prefix {
        color: rgba(var(--v-theme-on-surface), 0.72);
        font-weight: 500;
    }

    .report-card__details {
        display: flex;
        align-items: center;
        gap: 0.65rem;
        min-height: 22px;
    }

    .report-card__state {
        font-weight: 650;
    }

    .report-card__source-count {
        display: inline-flex;
        align-items: center;
        gap: 0.3rem;
        color: rgba(var(--v-theme-on-surface), 0.58);
        font-size: 0.76rem;
    }

    .report-card__actions {
        display: flex;
        align-items: center;
        gap: 0.15rem;
        padding-inline-start: 0.5rem;
        border-inline-start: 1px solid rgba(var(--v-theme-outline), 0.24);
    }

    .report-card__actions :deep(.v-btn) {
        border-radius: 3px;
    }

    @media (max-width: 760px) {
        .report-card {
            grid-template-columns: auto minmax(0, 1fr);
            align-items: start;
        }

        .report-card__meta-row {
            align-items: flex-start;
            flex-direction: column;
            gap: 0.25rem;
        }

        .report-card__updated {
            white-space: normal;
        }

        .report-card__actions {
            grid-column: 2;
            justify-content: flex-end;
            padding-block-start: 0.35rem;
            padding-inline-start: 0;
            border-inline-start: 0;
            border-top: 1px solid rgba(var(--v-theme-outline), 0.2);
        }
    }

    @media (max-width: 480px) {
        .report-card__icon {
            width: 36px;
            height: 36px;
        }
    }
</style>
