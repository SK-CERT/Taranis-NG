<template>
    <v-container
        fluid
        class="pa-0"
    >
        <div
            class="card-container d-flex align-center"
            :class="{ 'ga-3': multiSelectActive }"
        >
            <!-- Checkbox for multi-select. A shipped item (locked) cannot be selected: the
                 only bulk action is export, and Taranis ships it to every installation. -->
            <div
                v-if="multiSelectActive"
                class="checkbox-column"
                @click.stop
            >
                <v-tooltip
                    :text="card.locked === true ? t('gna.shipped') : undefined"
                    :disabled="card.locked !== true"
                    :open-delay="150"
                >
                    <template #activator="{ props: tooltipProps }">
                        <span
                            v-bind="tooltipProps"
                            class="d-inline-flex"
                        >
                            <v-checkbox
                                v-model="internalSelected"
                                density="compact"
                                hide-details
                                :disabled="card.locked === true"
                                :aria-label="card.locked === true ? t('gna.shipped') : undefined"
                                data-test="card-select"
                                @update:model-value="emitSelectionChange"
                            />
                        </span>
                    </template>
                </v-tooltip>
            </div>

            <!-- Card -->
            <v-hover v-slot="{ isHovering, props: hoverProps }">
                <v-card
                    v-bind="hoverProps"
                    :elevation="isDenseList ? 0 : isHovering ? 12 : 2"
                    class="card-compact flex-grow-1"
                    :class="{
                        'card-compact--review review-list__row card-item': isReviewCard,
                        'card-compact--list': listMode,
                        'card-compact--off': showSwitch && card.enabled === false
                    }"
                    :data-id="isReviewCard ? card?.id : undefined"
                    :tabindex="isReviewCard ? 0 : undefined"
                    @click="handleClick"
                >
                    <v-card-text class="compact-card__body">
                        <!-- Top-aligned so every field label sits at the same height: with
                             align="center" a column whose value is empty (or shorter than its
                             neighbours) gets centred on its own, dropping its label lower than
                             the rest. The icon and the delete button stay centred individually. -->
                        <v-row
                            align="start"
                            class="compact-card__row"
                        >
                            <!-- On/off switch, as the OSINT source list has it (report types and
                                 product presets; a shipped one too, as it is all it allows). Its
                                 clicks stay here rather than opening the card. -->
                            <v-col
                                v-if="showSwitch"
                                cols="auto"
                                class="compact-card__switch align-self-center"
                                @click.stop
                            >
                                <v-tooltip
                                    :text="toggleHint || undefined"
                                    :disabled="!toggleHint"
                                    :open-delay="150"
                                >
                                    <template #activator="{ props: tooltipProps }">
                                        <span
                                            v-bind="tooltipProps"
                                            class="d-inline-flex"
                                        >
                                            <v-switch
                                                :model-value="card.enabled !== false"
                                                color="primary"
                                                density="compact"
                                                hide-details
                                                :disabled="!canToggle || toggling"
                                                :loading="toggling"
                                                :aria-label="typeValue"
                                                data-test="card-enabled"
                                                @update:model-value="(value) => emit('toggle-enabled', card, value === true)"
                                            />
                                        </span>
                                    </template>
                                </v-tooltip>
                            </v-col>

                            <!-- Icon/Tag -->
                            <v-col
                                cols="auto"
                                class="compact-card__icon align-self-center"
                            >
                                <v-icon
                                    :size="isDenseList ? 'small' : 'large'"
                                    color="primary"
                                >
                                    {{ card.tag || ICONS.FILE_DOCUMENT }}
                                </v-icon>
                            </v-col>

                            <!-- Title -->
                            <v-col class="compact-card__primary">
                                <div class="text-label-small text-grey">
                                    <bdi dir="auto">{{ typeLabel }}</bdi>
                                </div>
                                <div class="text-body-large card-field-value">
                                    <bdi dir="auto">
                                        <HighlightedText
                                            :text="typeValue"
                                            :words="highlightWords"
                                            :enabled="highlightWordlist && isReviewCard"
                                        />
                                    </bdi>
                                    <!-- Switched off, where the list has no switch to show it (a shipped
                                         one shows its padlock in the actions) -->
                                    <v-chip
                                        v-if="card.enabled === false && !showSwitch"
                                        size="x-small"
                                        class="ms-2"
                                        data-test="card-disabled"
                                        >{{ t('gna.switched_off') }}</v-chip
                                    >
                                </div>
                            </v-col>

                            <!-- Description/Subtitle (not of products: Publish lists them by title) -->
                            <v-col v-if="!isProductCard && (card.subtitle || card.description || isOsintSource || isModulePreset)">
                                <div class="text-label-small text-grey">
                                    {{ t('card_item.description') }}
                                </div>
                                <div class="text-body-medium card-field-value">
                                    <bdi dir="auto">
                                        <HighlightedText
                                            :text="card.subtitle || card.description || ''"
                                            :words="highlightWords"
                                            :enabled="highlightWordlist && isReviewCard"
                                        />
                                    </bdi>
                                </div>
                            </v-col>

                            <!-- URL (nodes) -->
                            <v-col v-if="card.api_url">
                                <div class="text-label-small text-grey">
                                    {{ t('card_item.url') }}
                                </div>
                                <div class="text-body-medium card-field-value">
                                    <bdi dir="ltr">{{ card.api_url }}</bdi>
                                </div>
                            </v-col>

                            <!-- Last Seen (nodes) -->
                            <v-col v-if="card.last_seen">
                                <div class="text-label-small text-grey">
                                    {{ t('card_item.last_seen') }}
                                </div>
                                <div class="text-body-medium card-field-value">
                                    <bdi dir="ltr">{{ card.last_seen || '' }}</bdi>
                                </div>
                            </v-col>

                            <!-- Last Attempt / Last Collected (OSINT sources) — last_collected is
                                 empty until a source is collected successfully. -->
                            <v-col v-if="isOsintSource">
                                <div class="text-label-small text-grey">
                                    {{ t('card_item.last_attempted') }}
                                </div>
                                <div class="text-body-medium card-field-value">
                                    <bdi dir="ltr">{{ card.last_attempted || '' }}</bdi>
                                </div>
                            </v-col>

                            <v-col v-if="isOsintSource">
                                <div class="text-label-small text-grey">
                                    {{ t('card_item.last_collected') }}
                                </div>
                                <div class="text-body-medium card-field-value">
                                    <bdi dir="ltr">{{ card.last_collected || '' }}</bdi>
                                </div>
                            </v-col>

                            <!-- Last Error (OSINT sources) -->
                            <v-col v-if="isOsintSource">
                                <div class="text-label-small text-grey">
                                    {{ t('card_item.last_error') }}
                                </div>
                                <div class="text-body-medium text-error card-field-value">
                                    <bdi dir="auto">{{ card.last_error_message || '' }}</bdi>
                                </div>
                            </v-col>

                            <v-col
                                v-if="isReviewCard"
                                cols="auto"
                                class="compact-review-meta align-self-center"
                            >
                                <v-chip
                                    v-if="hasWorkflowState && card.state"
                                    :color="card.state.color || 'primary'"
                                    variant="tonal"
                                    size="x-small"
                                >
                                    <v-tooltip
                                        activator="parent"
                                        :text="isolateBidi(card.state.description)"
                                        :disabled="!isolateBidi(card.state.description)"
                                        :open-delay="150"
                                    />
                                    <v-icon
                                        v-if="card.state.icon"
                                        start
                                        size="13"
                                    >
                                        {{ card.state.icon }}
                                    </v-icon>
                                    <bdi dir="auto">{{ stateLabel }}</bdi>
                                </v-chip>

                                <TagChips
                                    v-if="hasWorkflowState"
                                    entity-type="report_item"
                                    :tag-ids="card.tags"
                                    :translation-status="card.translation_status"
                                />

                                <v-chip
                                    v-if="!hasWorkflowState && inProgressReportsCount > 0"
                                    color="orange"
                                    variant="tonal"
                                    size="x-small"
                                    data-test="in-progress-status"
                                >
                                    <v-icon
                                        start
                                        size="13"
                                        >mdi-progress-clock</v-icon
                                    >
                                    <i18n-t
                                        scope="global"
                                        keypath="card_item.in_analyze_count"
                                        :plural="inProgressReportsCount"
                                    >
                                        <template #count>
                                            <strong>{{ n(inProgressReportsCount) }}</strong>
                                        </template>
                                    </i18n-t>
                                </v-chip>

                                <v-chip
                                    v-if="!hasWorkflowState && completedReportsCount > 0"
                                    color="green"
                                    variant="tonal"
                                    size="x-small"
                                    data-test="completed-status"
                                >
                                    <v-icon
                                        start
                                        size="13"
                                        >mdi-check-circle</v-icon
                                    >
                                    <i18n-t
                                        scope="global"
                                        keypath="card_item.analyzed_count"
                                        :plural="completedReportsCount"
                                    >
                                        <template #count>
                                            <strong>{{ n(completedReportsCount) }}</strong>
                                        </template>
                                    </i18n-t>
                                </v-chip>

                                <span
                                    v-if="reviewItemCount > 0"
                                    class="compact-review-count"
                                >
                                    <v-tooltip
                                        activator="parent"
                                        :text="reviewItemCountMessage"
                                        :disabled="!reviewItemCountMessage"
                                        :open-delay="150"
                                    />
                                    <span class="d-sr-only">{{ reviewItemCountMessage }}</span>
                                    <v-icon
                                        size="14"
                                        aria-hidden="true"
                                        >mdi-newspaper-variant-outline</v-icon
                                    >
                                    <span aria-hidden="true">{{ n(reviewItemCount) }}</span>
                                </span>
                            </v-col>

                            <!-- Actions: a shipped item (locked) shows a padlock in place of
                                 delete, as built-in tags and workflow states do, whoever looks. -->
                            <v-col
                                v-if="canDelete || card.locked === true"
                                cols="auto"
                                class="align-self-center"
                            >
                                <ActionButton
                                    v-if="card.locked === true"
                                    action="lock"
                                    :title="t('gna.shipped')"
                                    data-test="card-locked"
                                />
                                <ActionButton
                                    v-else
                                    action="delete"
                                    :disabled="isProtected"
                                    @click.stop="showDeleteDialog"
                                />
                            </v-col>
                        </v-row>
                    </v-card-text>
                </v-card>
            </v-hover>
        </div>

        <!-- Delete confirmation dialog -->
        <ConfirmationDialog
            v-model="deleteDialog"
            :message="isolateBidi(card.title || card.name || '')"
            max-width="400"
            @confirm="handleDelete"
        />
    </v-container>
</template>

<script setup lang="ts">
    import { ref, computed, watch } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useAuth } from '@/composables/useAuth'
    import { useSettingsStore } from '@/stores/settings'
    import type { PermissionKey } from '@/types/permissions'
    import { ICONS } from '@/config/ui-constants'
    import ActionButton from '@/components/common/buttons/ActionButton.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import HighlightedText from '@/components/common/HighlightedText.vue'
    import { collectHighlightWords } from '@/utils/word-list-highlighting'
    import { newsItemSourceName } from '@/utils/newsItemSource'
    import TagChips from '@/components/common/tags/TagChips.vue'

    type CardData = {
        id?: string | number
        // A report type or product preset Taranis ships (locked), and whether it is switched on.
        locked?: boolean
        enabled?: boolean
        title?: string
        title_prefix?: string
        // A report's tags and its translation status per language (built-in tag keys).
        tags?: number[]
        translation_status?: Record<string, string>
        name?: string
        subtitle?: string
        description?: string
        tag?: string
        api_url?: string
        last_seen?: string
        collector_id?: string
        collector?: {
            type?: string
            name?: string
        }
        last_attempted?: string
        last_collected?: string
        last_error_message?: string
        default?: boolean
        presenter_id?: string
        presenter_name?: string
        publisher_id?: string
        bot_id?: string
        item_name?: string
        report_type_name?: string
        product_preset_name?: string | null
        report_items_count?: number
        news_items_count?: number
        in_reports_count?: number
        completed_reports_count?: number
        state?: {
            color?: string
            icon?: string
            name?: string
            display_name?: string
            description?: string
        }
        news_items?: Array<{
            news_item_data?: {
                osint_source_name?: string
                entered_by?: string | null
                source_label?: string | null
                source?: string
                osint_source_type?: string
            }
        }>
    }

    const props = withDefaults(
        defineProps<{
            card: CardData
            deletePermission?: string
            multiSelectActive?: boolean
            preselected?: boolean
            lockDefault?: boolean
            listMode?: boolean
            highlightWordlist?: boolean
            // Set, the card shows an on/off switch for `card.enabled`; it is greyed out for
            // someone without this permission.
            togglePermission?: string
            // What switching off does, shown on the switch.
            toggleHint?: string
            // The switch's change is being saved.
            toggling?: boolean
        }>(),
        {
            togglePermission: '',
            toggleHint: '',
            toggling: false,
            deletePermission: '',
            multiSelectActive: false,
            preselected: false,
            lockDefault: false,
            listMode: false,
            highlightWordlist: false
        }
    )

    const emit = defineEmits(['click', 'delete', 'edit', 'show-detail', 'selection-change', 'toggle-enabled'])

    const { t, te, n } = useI18n()
    const { checkPermission } = useAuth()
    const settingsStore = useSettingsStore()

    const deleteDialog = ref(false)
    const internalSelected = ref<boolean>(props.preselected)
    const isolateBidi = (value?: string): string => (value ? `\u2068${value}\u2069` : '')

    // Watch preselected prop and sync with internalSelected
    watch(
        () => props.preselected,
        (newValue: boolean) => {
            internalSelected.value = newValue
        }
    )

    const showSwitch = computed(() => Boolean(props.togglePermission))
    const canToggle = computed(() => showSwitch.value && checkPermission(props.togglePermission as PermissionKey))

    const canDelete = computed(() => {
        if (!props.deletePermission) return false
        return checkPermission(props.deletePermission as PermissionKey)
    })

    // Protected (default) items cannot be deleted — the backend forbids it (e.g. the default
    // "Uncategorized" OSINT source group). The card stays clickable; the dialog opens read-only.
    // Enabled per view via lock-default.
    // Shipped items (a report type or product preset Taranis ships, see core's shared.gcve) are
    // locked: they cannot be deleted either, only switched off.
    const isProtected = computed(() => (props.lockDefault && props.card?.default === true) || props.card?.locked === true)

    // OSINT source cards always carry a collector_id; for them we always render the
    // description and collection-status columns, with an em-dash
    // fallback when a value is empty.
    const isOsintSource = computed(() => props.card?.collector_id != null)

    // Product format, publishing channel and bot preset cards each carry the id of the module they
    // drive. Like OSINT sources they always render the description column: descriptions are
    // optional on these records, and an empty one would otherwise drop the whole labelled column
    // and leave the card looking unlike its siblings.
    const isModulePreset = computed(() => props.card?.presenter_id != null || props.card?.publisher_id != null || props.card?.bot_id != null)

    // A product in Publish: its description is not shown in the list.
    const isProductCard = computed(() => props.card?.product_preset_name != null)

    const isReviewCard = computed(() => {
        return props.card?.report_type_name != null || props.card?.product_preset_name != null || Array.isArray(props.card?.news_items)
    })
    const highlightWords = computed(() => collectHighlightWords(settingsStore.getProfileWordLists))
    const isDenseList = computed(() => isReviewCard.value || props.listMode)
    const hasWorkflowState = computed(() => props.card?.report_type_name != null || props.card?.product_preset_name != null)
    const reviewItemCount = computed(() =>
        Number(props.card?.report_items_count ?? props.card?.news_items_count ?? props.card?.news_items?.length ?? 0)
    )
    const reviewItemCountMessage = computed(() => {
        const key = props.card?.product_preset_name != null ? 'publish.report_items_count' : 'analyze.news_items_count'
        return t(key, { count: n(reviewItemCount.value) }, reviewItemCount.value)
    })
    const completedReportsCount = computed(() => Number(props.card?.completed_reports_count ?? 0))
    const inProgressReportsCount = computed(() => Math.max(0, Number(props.card?.in_reports_count ?? 0) - completedReportsCount.value))
    const stateLabel = computed(() => {
        const label = props.card?.state?.display_name || props.card?.state?.name || ''
        const key = `workflow.states.${label}`
        return label && te(key) ? t(key) : label
    })

    const typeLabel = computed(() => {
        // Node-type items (collectors/presenters/publishers/bots nodes) carry an api_url.
        if (props.card?.api_url) {
            return t('card_item.node')
        }
        // OSINT source cards label the name column with the source's collector (e.g. "RSS Collector")
        // rather than the generic "Title", so the collection method is visible without opening the card.
        if (isOsintSource.value) {
            return props.card.collector?.name || props.card.collector?.type || t('card_item.title')
        }
        // Same for the module behind a product format (presenter_name) and behind a publisher or
        // bot preset (item_name) — the backend presentation schemas expose the module name only.
        if (props.card?.presenter_name) {
            return props.card.presenter_name
        }
        if (props.card?.item_name) {
            return props.card.item_name
        }
        if (props.card?.report_type_name) {
            return props.card.report_type_name
        }
        if (props.card?.product_preset_name) {
            return props.card.product_preset_name
        }
        const sourceName = newsItemSourceName(props.card?.news_items?.[0]?.news_item_data, t)
        const sourceType = props.card?.news_items?.[0]?.news_item_data?.osint_source_type
        if (sourceName) {
            return sourceType ? `${sourceName} (${sourceType})` : sourceName
        }
        return t('card_item.title')
    })

    const typeValue = computed(() => {
        const value = props.card?.title || props.card?.name || ''
        return props.card?.title_prefix ? `${props.card.title_prefix} — ${value}` : value
    })

    const handleClick = (): void => {
        emit(isReviewCard.value ? 'show-detail' : 'edit', props.card as CardData)
    }

    const showDeleteDialog = (): void => {
        if (!canDelete.value || isProtected.value) return
        deleteDialog.value = true
    }

    const handleDelete = (): void => {
        if (!canDelete.value || isProtected.value) return
        deleteDialog.value = false
        emit('delete', props.card as CardData)
    }

    const emitSelectionChange = (): void => {
        emit('selection-change', internalSelected.value)
    }
</script>

<style scoped>
    /* Reserve one line even when the value is empty, so a card with no description is the
       same height as one with a description and the rows in the list stay even. */
    .card-field-value {
        min-height: 1.25em;
        min-height: 1lh;
    }

    .card-container {
        width: 100%;
        display: flex;
        flex-direction: row;
        align-items: center;
        flex: 1 1 0;
    }

    .checkbox-column {
        flex-shrink: 0;
        display: flex;
        align-items: flex-start;
        padding-top: 12px;
    }

    .card-compact {
        background: var(--review-list-row);
        border: 1px solid rgba(var(--v-theme-outline), 0.26);
        border-radius: 4px;
        cursor: pointer;
        transition: all 0.3s ease;
        flex-grow: 1;
    }

    .card-compact--review,
    .card-compact--list {
        border: 1px solid var(--review-list-border);
        border-inline-width: 0;
        border-radius: 0;
        box-shadow: none;
        transform: none !important;
        transition:
            border-color 0.15s ease,
            background-color 0.15s ease;
    }

    .card-compact--review:hover,
    .card-compact--list:hover {
        background: var(--review-list-row-hover);
    }

    /* Switched off: faded like a switched-off OSINT source, all but the switch itself, and back
       to full on hover so it still reads well. */
    .card-compact--off .compact-card__row > :deep(.v-col:not(.compact-card__switch)) {
        opacity: 0.55;
    }

    .card-compact--off:hover .compact-card__row > :deep(.v-col) {
        opacity: 1;
    }

    .card-compact--review .compact-card__body,
    .card-compact--list .compact-card__body {
        padding: 0.35rem 0.55rem !important;
    }

    .card-compact--review .compact-card__row,
    .card-compact--list .compact-card__row {
        margin: 0;
        align-items: center !important;
    }

    .card-compact--review .compact-card__row > :deep(.v-col),
    .card-compact--list .compact-card__row > :deep(.v-col) {
        min-width: 0;
        padding: 0.15rem 0.35rem;
    }

    .card-compact--review .compact-card__icon,
    .card-compact--list .compact-card__icon {
        padding-inline: 0.25rem 0.45rem !important;
    }

    .card-compact--review .card-field-value,
    .card-compact--list .card-field-value {
        overflow: hidden;
        min-height: 1.2em;
        font-size: 0.84rem;
        line-height: 1.2;
        text-overflow: ellipsis;
        white-space: nowrap;
    }

    .card-compact--review .compact-card__primary .card-field-value,
    .card-compact--list .compact-card__primary .card-field-value {
        color: rgb(var(--v-theme-on-surface));
        font-weight: 650;
    }

    .card-compact--review :deep(.text-label-small),
    .card-compact--list :deep(.text-label-small) {
        font-size: 0.64rem;
        line-height: 1.1;
    }

    .compact-review-meta {
        display: flex;
        align-items: center;
        justify-content: flex-end;
        width: 12rem;
        max-width: 12rem;
        flex: 0 0 12rem;
        gap: 0.3rem;
        white-space: nowrap;
    }

    .compact-review-meta :deep(.v-chip) {
        height: 22px;
        border-radius: 3px;
        font-size: 0.68rem;
        font-weight: 650;
    }

    .compact-review-count {
        display: inline-flex;
        align-items: center;
        gap: 0.2rem;
        color: rgba(var(--v-theme-on-surface), 0.62);
        font-size: 0.72rem;
        font-weight: 650;
    }

    .card-compact--review + * {
        margin-top: 0;
    }
</style>
