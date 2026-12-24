<template>
    <BaseCard
        :multi-select-active="false"
        :show-selection-checkbox="false"
        card-class="review-list__row gcve-card"
        :class="{ 'read-item': card.read }"
        :card-id="card.id"
        :style="{ '--gcve-severity': stripeColor }"
        @card-click="emit('show-detail', card)"
    >
        <template #content>
            <div class="gcve-card__meta text-label-medium text-grey mb-2">
                <span class="gcve-card__ids">
                    <v-chip
                        size="x-small"
                        :color="kindColor(card.kind)"
                        variant="flat"
                        label
                        class="me-2"
                        :title="
                            [t('gcve.kind_tooltip', { source: sourceLabel(card.source, card.source_gna) }), card.source_gna?.full_name]
                                .filter(Boolean)
                                .join('\n')
                        "
                    >
                        {{ card.kind }}
                    </v-chip>
                    <strong class="text-high-emphasis gcve-card__id"
                        ><bdi dir="ltr">{{ card.canonical_id }}</bdi></strong
                    >
                    <span
                        v-if="card.gcve0_id"
                        class="ms-2"
                        ><bdi dir="ltr">{{ card.gcve0_id }}</bdi></span
                    >
                    <v-chip
                        v-if="card.other_ids.length > 0"
                        size="x-small"
                        variant="outlined"
                        class="ms-2"
                        :title="card.other_ids.join(', ')"
                    >
                        {{ t('gcve.other_ids_chip', { count: formatNumber(card.other_ids.length) }) }}
                    </v-chip>
                    <v-chip
                        v-if="card.state && card.state !== 'PUBLISHED'"
                        size="x-small"
                        color="grey"
                        variant="flat"
                        class="ms-2"
                    >
                        {{ t(`gcve.states.${card.state}`) }}
                    </v-chip>
                </span>
                <v-spacer />
                <i18n-t
                    v-if="card.published"
                    scope="global"
                    keypath="card_item.published_at"
                    tag="span"
                >
                    <template #date
                        ><bdi dir="auto">{{ formatDateTime(card.published) }}</bdi></template
                    >
                </i18n-t>
                <i18n-t
                    v-if="card.updated"
                    scope="global"
                    keypath="gcve.updated_at"
                    tag="span"
                    class="ms-4"
                >
                    <template #date
                        ><bdi dir="auto">{{ formatDateTime(card.updated) }}</bdi></template
                    >
                </i18n-t>
            </div>

            <span class="text-title-large mb-2 d-block">
                <bdi dir="auto">{{ card.title || card.canonical_id }}</bdi>
            </span>

            <p class="text-body-medium text-grey mb-3 gcve-card__description">
                <bdi dir="auto">{{ card.description }}</bdi>
            </p>

            <div class="gcve-card__footer">
                <GcveScores :item="card" />

                <span
                    v-if="productsLabel"
                    class="gcve-card__products text-body-small"
                    :title="productsTitle"
                >
                    <v-icon
                        size="small"
                        class="me-1"
                        >mdi-package-variant-closed</v-icon
                    >
                    <bdi dir="auto">{{ productsLabel }}</bdi>
                </span>

                <v-icon
                    v-if="hasComments"
                    color="orange"
                    size="small"
                    :title="t('assess.comments')"
                >
                    mdi-comment
                </v-icon>

                <v-spacer />

                <AssessItemActions
                    :item="actionItem"
                    size="small"
                    variant="text"
                    icon-size="default"
                    :show-counts="true"
                    :show-delete="false"
                    :open-title="t('gcve.open_on_web')"
                    show-create-report
                    create-report-disabled
                    :create-report-title="t('gcve.analysis_later')"
                    @action="(action: ActionKey) => emit('action', action, card)"
                />
            </div>
        </template>
    </BaseCard>
</template>

<script setup lang="ts">
    import { computed } from 'vue'
    import { useI18n } from 'vue-i18n'
    import BaseCard from '@/components/common/BaseCard.vue'
    import AssessItemActions from '@/components/assess/AssessItemActions.vue'
    import GcveScores from '@/components/gcve/GcveScores.vue'
    import { kindColor, severityColor, sourceLabel } from '@/components/gcve/gcve-format'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import type { GcveListItem } from '@/api/gcve'
    import type { ActionKey } from '@/types/actions'

    const props = defineProps<{ card: GcveListItem }>()
    const emit = defineEmits<{
        (e: 'show-detail', card: GcveListItem): void
        (e: 'action', action: ActionKey, card: GcveListItem): void
    }>()

    const { t } = useI18n()
    const { formatDateTime, formatNumber, formatList } = useLocaleFormatters()

    const stripeColor = computed(() =>
        props.card.cvss_score === null || props.card.cvss_score === undefined
            ? 'transparent'
            : severityColor(props.card.cvss_severity, props.card.cvss_score)
    )

    // The actions open the vulnerability's page on the GCVE instance.
    const actionItem = computed(() => ({ ...props.card, title: props.card.title ?? props.card.canonical_id, link: props.card.web_url || '' }))

    const productName = (entry: { vendor: string | null; product: string }): string =>
        entry.vendor && entry.vendor.toLowerCase() !== entry.product.toLowerCase()
            ? t('gcve.vendor_product', { vendor: entry.vendor, product: entry.product })
            : entry.product

    const productsLabel = computed(() => {
        const shown = props.card.products.slice(0, 2).map(productName)
        if (shown.length === 0) return ''
        const more = props.card.products_count - shown.length
        const list = formatList(shown)
        return more > 0 ? t('gcve.products_more', { products: list, count: formatNumber(more) }) : list
    })

    const productsTitle = computed(() => props.card.products.map(productName).join('\n'))

    // An emptied comment is stored as an empty text: the editor sends no markup without content.
    const hasComments = computed(() => Boolean(props.card.comments))
</script>

<style scoped>
    /* The card itself is rendered by BaseCard, so it is reached through :deep(). */
    :deep(.gcve-card) {
        border-inline-start: 4px solid var(--gcve-severity, transparent) !important;
    }

    .read-item {
        opacity: 0.7;
    }

    .read-item:hover {
        opacity: 1;
    }

    .gcve-card__meta {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 4px;
    }

    .gcve-card__ids {
        display: inline-flex;
        flex-wrap: wrap;
        align-items: center;
    }

    .gcve-card__id {
        font-family: var(--font-mono, monospace);
    }

    .gcve-card__description {
        display: -webkit-box;
        overflow: hidden;
        -webkit-box-orient: vertical;
        -webkit-line-clamp: 3;
        line-clamp: 3;
        white-space: pre-line;
    }

    .gcve-card__footer {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 10px;
    }

    .gcve-card__products {
        display: inline-flex;
        align-items: center;
        max-width: 28rem;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        opacity: 0.85;
    }
</style>
