<template>
    <!-- news-item-detail-dialog: the Assess keyboard shortcuts stay on while it is open and act
         on its buttons, as in the news item detail (composables/useKeyboard.ts). -->
    <v-dialog
        v-model="isOpen"
        class="news-item-detail-dialog gcve-detail-dialog"
        max-width="90vw"
        max-height="90vh"
    >
        <v-card class="detail-card">
            <v-toolbar
                color="primary"
                class="flex-fixed"
            >
                <v-btn
                    icon
                    :title="t('common.close')"
                    @click="isOpen = false"
                >
                    <v-icon>mdi-close-circle</v-icon>
                </v-btn>
                <v-toolbar-title class="truncate">
                    <bdi dir="ltr">{{ item?.canonical_id }}</bdi>
                    <span class="ms-3 text-body-medium">
                        <bdi dir="auto">{{ item?.title }}</bdi>
                    </span>
                </v-toolbar-title>
                <v-spacer />
                <AssessItemActions
                    v-if="item"
                    :item="actionItem"
                    :disabled="actionsDisabled"
                    size="small"
                    variant="text"
                    icon-size="small"
                    show-counts
                    :show-delete="false"
                    :open-title="t('gcve.open_on_web')"
                    show-create-report
                    create-report-disabled
                    :create-report-title="t('gcve.analysis_later')"
                    @action="(action: ActionKey) => item && emit('action', action, item)"
                />
            </v-toolbar>

            <v-tabs
                v-model="activeTab"
                density="compact"
                show-arrows
                class="flex-fixed"
            >
                <v-tab value="overview">{{ t('gcve.tabs.overview') }}</v-tab>
                <v-tab value="timeline">{{ t('gcve.tabs.timeline') }}</v-tab>
                <v-tab
                    value="vex"
                    :title="t('gcve.full_name.vex')"
                    >{{ t('gcve.tabs.vex') }}</v-tab
                >
                <v-tab value="comments">{{ t('assess.comments') }}</v-tab>
            </v-tabs>

            <div class="bg-surface tab-content">
                <!-- Overview: laid out like the vulnerability page of the GCVE instance -->
                <div
                    class="pane tab-pane"
                    data-detail-scroll
                    :class="{ 'pane--active': activeTab === 'overview' }"
                    data-test="gcve-overview"
                >
                    <v-progress-linear
                        v-if="loadingDetail"
                        indeterminate
                        class="mb-4"
                    />
                    <v-alert
                        v-if="detailError"
                        type="warning"
                        variant="tonal"
                        class="mb-4"
                    >
                        {{ t('gcve.download_failed') }}
                    </v-alert>
                    <v-alert
                        v-if="recordDetail?.downloaded"
                        type="info"
                        variant="tonal"
                        density="compact"
                        class="mb-4"
                    >
                        {{ t('gcve.downloaded_again') }}
                    </v-alert>

                    <template v-if="view">
                        <div class="gcve-heading">
                            <div class="text-headline-small">
                                <bdi dir="ltr">{{ view.canonical_id }}</bdi>
                                <span
                                    v-if="view.gcve0_id"
                                    class="text-body-large text-grey ms-2"
                                    ><bdi dir="ltr">({{ view.gcve0_id }})</bdi></span
                                >
                                <v-chip
                                    v-if="view.state && view.state !== 'PUBLISHED'"
                                    size="small"
                                    color="grey"
                                    variant="flat"
                                    class="ms-2"
                                >
                                    {{ t(`gcve.states.${view.state}`) }}
                                </v-chip>
                            </div>
                            <div class="text-body-medium text-grey">
                                <i18n-t
                                    scope="global"
                                    keypath="gcve.from_source"
                                    tag="span"
                                >
                                    <template #source
                                        ><bdi
                                            dir="ltr"
                                            :title="view.source_gna?.full_name"
                                            >{{ sourceLabel(view.source, view.source_gna) }}</bdi
                                        ></template
                                    >
                                </i18n-t>
                                <i18n-t
                                    v-if="view.published"
                                    scope="global"
                                    keypath="card_item.published_at"
                                    tag="span"
                                    class="ms-3"
                                >
                                    <template #date
                                        ><bdi dir="auto">{{ formatDateTime(view.published) }}</bdi></template
                                    >
                                </i18n-t>
                                <i18n-t
                                    v-if="view.updated"
                                    scope="global"
                                    keypath="gcve.updated_at"
                                    tag="span"
                                    class="ms-3"
                                >
                                    <template #date
                                        ><bdi dir="auto">{{ formatDateTime(view.updated) }}</bdi></template
                                    >
                                </i18n-t>
                            </div>
                        </div>

                        <div class="d-flex flex-wrap align-center ga-2 my-3">
                            <GcveScores :item="scoreItem" />
                            <v-chip
                                v-if="vlai?.available && vlai.severity"
                                size="small"
                                :color="vlaiColor"
                                variant="flat"
                                :title="t('gcve.vlai_tooltip', { model: vlai.model || '' })"
                                data-test="gcve-vlai"
                            >
                                {{
                                    t('gcve.vlai_value', {
                                        severity: vlai.severity,
                                        confidence: formatNumber(Number(vlai.confidence || 0), { style: 'percent', maximumFractionDigits: 0 })
                                    })
                                }}
                            </v-chip>
                        </div>

                        <section
                            v-if="view.title"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">{{ t('assess.title') }}</h3>
                            <p class="text-title-medium">
                                <bdi dir="auto">{{ view.title }}</bdi>
                            </p>
                        </section>

                        <section
                            v-if="view.description"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">{{ t('gcve.sections.summary') }}</h3>
                            <p class="gcve-pre">
                                <bdi dir="auto">{{ view.description }}</bdi>
                            </p>
                        </section>

                        <section
                            v-if="cvssMetrics.length > 0"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">{{ t('gcve.sections.severity') }}</h3>
                            <div
                                v-for="(metric, index) in cvssMetrics"
                                :key="index"
                                class="gcve-metric"
                            >
                                <span
                                    class="gcve-metric__score"
                                    :style="{
                                        backgroundColor: severityColor(metric.severity, metric.score),
                                        color: severityTextColor(metric.severity, metric.score)
                                    }"
                                >
                                    {{
                                        metric.score === null
                                            ? t('gcve.unscored')
                                            : formatNumber(metric.score, { minimumFractionDigits: 1, maximumFractionDigits: 1 })
                                    }}
                                </span>
                                <span
                                    class="text-label-large"
                                    :title="t('gcve.full_name.cvss')"
                                    >{{ t('gcve.cvss_version', { version: metric.version }) }}</span
                                >
                                <code
                                    v-if="metric.vector"
                                    class="gcve-metric__vector"
                                    dir="ltr"
                                    >{{ metric.vector }}</code
                                >
                                <span class="text-grey text-body-small">
                                    {{ t(`gcve.metric_source.${metric.source}`)
                                    }}<template v-if="metric.provider">
                                        · <bdi dir="auto">{{ metric.provider }}</bdi></template
                                    >
                                </span>
                            </div>
                        </section>

                        <section
                            v-if="ssvc"
                            class="gcve-section"
                        >
                            <h3
                                class="gcve-section__title"
                                :title="t('gcve.full_name.ssvc')"
                            >
                                {{ t('gcve.sections.ssvc') }}
                            </h3>
                            <div class="d-flex flex-wrap ga-2">
                                <v-chip
                                    v-if="ssvc.exploitation"
                                    size="small"
                                    :color="ssvcExploitationColor(ssvc.exploitation)"
                                    variant="tonal"
                                >
                                    {{ t('gcve.ssvc.exploitation_label') }}: {{ ssvcValueLabel(t, 'exploitation', ssvc.exploitation) }}
                                </v-chip>
                                <v-chip
                                    v-if="ssvc.automatable"
                                    size="small"
                                    variant="tonal"
                                >
                                    {{ t('gcve.ssvc.automatable_label') }}: {{ ssvcValueLabel(t, 'automatable', ssvc.automatable) }}
                                </v-chip>
                                <v-chip
                                    v-if="ssvc.technical_impact"
                                    size="small"
                                    variant="tonal"
                                >
                                    {{ t('gcve.ssvc.technical_impact_label') }}:
                                    {{ ssvcValueLabel(t, 'technical_impact', ssvc.technical_impact) }}
                                </v-chip>
                            </div>
                            <div class="text-body-small text-grey mt-1">
                                <bdi dir="auto">{{
                                    [ssvc.role, ssvc.provider, ssvc.version ? `v${ssvc.version}` : ''].filter(Boolean).join(' · ')
                                }}</bdi>
                                <template v-if="ssvc.timestamp">
                                    · {{ t('gcve.decision_recorded', { date: formatDateTime(ssvc.timestamp) }) }}
                                </template>
                            </div>
                        </section>

                        <section
                            v-if="cwes.length > 0"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">{{ t('gcve.sections.cwe') }}</h3>
                            <div
                                v-for="cwe in cwes"
                                :key="cwe.id"
                            >
                                <a
                                    v-if="cweUrl(cwe.id)"
                                    :href="cweUrl(cwe.id) ?? undefined"
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    ><bdi dir="ltr">{{ cwe.id }}</bdi></a
                                >
                                <span v-if="cwe.name">
                                    - <bdi dir="auto">{{ cwe.name }}</bdi></span
                                >
                            </div>
                        </section>

                        <section
                            v-if="view.assigner"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">{{ t('gcve.sections.assigner') }}</h3>
                            <bdi dir="auto">{{ view.assigner }}</bdi>
                        </section>

                        <section
                            v-if="products.length > 0"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">{{ t('gcve.sections.products', { count: formatNumber(products.length) }) }}</h3>
                            <v-table density="compact">
                                <thead>
                                    <tr>
                                        <th>{{ t('gcve.filter.vendor') }}</th>
                                        <th>{{ t('gcve.filter.product') }}</th>
                                        <th>{{ t('gcve.versions') }}</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <tr
                                        v-for="(product, index) in products"
                                        :key="index"
                                    >
                                        <td>
                                            <bdi dir="auto">{{ product.vendor }}</bdi>
                                        </td>
                                        <td>
                                            <bdi dir="auto">{{ product.product }}</bdi>
                                        </td>
                                        <td>
                                            <div
                                                v-for="(version, versionIndex) in product.versions"
                                                :key="versionIndex"
                                                class="text-body-small"
                                            >
                                                {{ versionText(version) }}
                                            </div>
                                        </td>
                                    </tr>
                                </tbody>
                            </v-table>
                        </section>

                        <section
                            v-if="solutions.length > 0"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">{{ t('gcve.sections.solutions') }}</h3>
                            <p
                                v-for="(solution, index) in solutions"
                                :key="index"
                                class="gcve-pre"
                            >
                                <bdi dir="auto">{{ solution }}</bdi>
                            </p>
                        </section>

                        <section
                            v-if="references.length > 0"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">
                                {{ t('gcve.sections.references', { count: formatNumber(references.length) }) }}
                            </h3>
                            <div
                                v-for="reference in references"
                                :key="reference.url"
                                class="gcve-reference"
                            >
                                <a
                                    v-if="isHttpUrl(reference.url)"
                                    :href="reference.url"
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    ><bdi dir="ltr">{{ reference.url }}</bdi></a
                                >
                                <bdi
                                    v-else
                                    dir="ltr"
                                    >{{ reference.url }}</bdi
                                >
                                <v-chip
                                    v-for="tag in reference.tags"
                                    :key="tag"
                                    size="x-small"
                                    variant="outlined"
                                    class="ms-1"
                                    ><bdi dir="ltr">{{ tag }}</bdi></v-chip
                                >
                            </div>
                        </section>

                        <section
                            v-if="credits.length > 0"
                            class="gcve-section"
                        >
                            <h3 class="gcve-section__title">{{ t('gcve.sections.credits') }}</h3>
                            <div
                                v-for="(credit, index) in credits"
                                :key="index"
                            >
                                <bdi dir="auto">{{ credit.value }}</bdi>
                                <span
                                    v-if="credit.type"
                                    class="text-grey"
                                >
                                    (<bdi dir="ltr">{{ credit.type }}</bdi
                                    >)</span
                                >
                            </div>
                        </section>

                        <section class="gcve-section">
                            <h3 class="gcve-section__title">{{ t('gcve.sections.other_ids') }}</h3>
                            <div class="d-flex flex-wrap ga-1">
                                <v-chip
                                    v-if="related?.euvd"
                                    size="small"
                                    color="primary"
                                    variant="tonal"
                                    :href="isHttpUrl(related.euvd.url) ? (related.euvd.url ?? '') : ''"
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    :title="t('gcve.euvd_tooltip')"
                                    data-test="gcve-euvd"
                                >
                                    <bdi dir="ltr">{{ related.euvd.id }}</bdi>
                                </v-chip>
                                <v-chip
                                    v-for="other in otherIds"
                                    :key="other.id"
                                    size="small"
                                    variant="outlined"
                                    :href="isHttpUrl(other.url) ? (other.url ?? '') : ''"
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    :title="
                                        [other.related ? t('gcve.related_record') : t('gcve.same_vulnerability'), other.gna?.full_name]
                                            .filter(Boolean)
                                            .join('\n')
                                    "
                                >
                                    <v-icon
                                        v-if="other.related"
                                        start
                                        >mdi-link-variant</v-icon
                                    >
                                    <bdi dir="ltr">{{ other.id }}</bdi>
                                </v-chip>
                                <span
                                    v-if="otherIds.length === 0 && !related?.euvd"
                                    class="text-grey"
                                    >{{ t('gcve.no_other_ids') }}</span
                                >
                            </div>
                            <v-progress-linear
                                v-if="parts.related.loading"
                                indeterminate
                                class="mt-2"
                            />
                            <div
                                v-if="related?.groups.length"
                                class="mt-3"
                                data-test="gcve-related"
                            >
                                <h4 class="gcve-section__title">{{ t('gcve.related_records') }}</h4>
                                <div
                                    v-for="group in related.groups"
                                    :key="group.source"
                                    class="gcve-related-group"
                                >
                                    <span class="gcve-related-group__source text-body-small text-grey">
                                        <bdi dir="ltr">{{ group.source }}</bdi> ({{ formatNumber(group.ids.length) }})
                                    </span>
                                    <v-chip
                                        v-for="entry in shownIds(group)"
                                        :key="entry.id"
                                        size="x-small"
                                        variant="outlined"
                                        :href="isHttpUrl(entry.url) ? (entry.url ?? '') : ''"
                                        target="_blank"
                                        rel="noopener noreferrer"
                                    >
                                        <bdi dir="ltr">{{ entry.id }}</bdi>
                                    </v-chip>
                                    <v-btn
                                        v-if="group.ids.length > RELATED_SHOWN && !unfolded.has(group.source)"
                                        size="x-small"
                                        variant="text"
                                        color="primary"
                                        @click="unfold(group.source)"
                                    >
                                        {{ t('gcve.show_all', { count: formatNumber(group.ids.length) }) }}
                                    </v-btn>
                                </div>
                            </div>
                            <a
                                v-if="isHttpUrl(view.web_url)"
                                :href="view.web_url ?? undefined"
                                target="_blank"
                                rel="noopener noreferrer"
                                class="d-inline-block mt-2"
                            >
                                <v-icon
                                    size="small"
                                    class="me-1"
                                    >mdi-open-in-new</v-icon
                                >
                                {{ t('gcve.all_related_on_web') }}
                            </a>
                        </section>
                    </template>
                </div>

                <!-- Timeline -->
                <div
                    class="pane tab-pane"
                    data-detail-scroll
                    :class="{ 'pane--active': activeTab === 'timeline' }"
                    data-test="gcve-timeline"
                >
                    <v-progress-linear
                        v-if="parts.timeline.loading"
                        indeterminate
                    />
                    <v-alert
                        v-if="parts.timeline.error"
                        type="warning"
                        variant="tonal"
                    >
                        {{ t('gcve.download_failed') }}
                    </v-alert>
                    <template v-if="timeline">
                        <div class="d-flex align-center flex-wrap ga-3 mb-2">
                            <v-switch
                                v-model="showMinor"
                                :label="t('gcve.timeline_minor')"
                                color="primary"
                                density="compact"
                                hide-details
                            />
                            <span class="text-body-small text-grey">
                                {{ t('gcve.timeline_total', { count: formatNumber(timeline.total) }) }}
                            </span>
                        </div>
                        <v-timeline
                            v-if="timelineEvents.length > 0"
                            class="gcve-timeline"
                            density="compact"
                            side="end"
                        >
                            <v-timeline-item
                                v-for="(event, index) in timelineEvents"
                                :key="index"
                                :dot-color="eventColor(event)"
                                size="x-small"
                            >
                                <div class="d-flex flex-wrap align-baseline ga-2">
                                    <strong class="text-body-medium">{{ eventDate(event) }}</strong>
                                    <span>{{ eventLabel(event) }}</span>
                                    <span class="text-body-small text-grey">
                                        <bdi dir="auto">{{ event.record }}</bdi><template v-if="event.source && event.kind !== 'sighting'">
                                            · <bdi dir="auto">{{ event.source }}</bdi></template
                                        >
                                    </span>
                                    <a
                                        v-if="isHttpUrl(event.url)"
                                        :href="event.url"
                                        target="_blank"
                                        rel="noopener noreferrer"
                                        class="text-body-small"
                                        >{{ t('common.open') }}</a
                                    >
                                </div>
                            </v-timeline-item>
                        </v-timeline>
                        <div
                            v-else
                            class="text-center text-grey"
                        >
                            {{ t('common.no_data') }}
                        </div>
                        <div
                            v-if="timeline.truncated"
                            class="text-body-small text-grey mt-2"
                        >
                            {{ t('gcve.timeline_truncated') }}
                        </div>
                    </template>
                </div>

                <!-- VEX -->
                <div
                    class="pane tab-pane"
                    data-detail-scroll
                    :class="{ 'pane--active': activeTab === 'vex' }"
                    data-test="gcve-vex-tab"
                >
                    <v-progress-linear
                        v-if="parts.vex.loading"
                        indeterminate
                    />
                    <v-alert
                        v-if="parts.vex.error"
                        type="warning"
                        variant="tonal"
                    >
                        {{ t('gcve.download_failed') }}
                    </v-alert>
                    <div
                        v-if="vexStatements && vexStatements.length === 0"
                        class="text-center text-grey"
                    >
                        {{ t('gcve.no_vex') }}
                    </div>
                    <v-card
                        v-for="(statement, index) in vexStatements ?? []"
                        :key="index"
                        variant="outlined"
                        class="mb-3"
                    >
                        <v-card-title class="d-flex flex-wrap align-center ga-2 text-title-medium">
                            <bdi dir="auto">{{ statement.source || statement.vendor }}</bdi>
                            <span
                                v-if="statement.severity"
                                class="gcve-vex-badge"
                                :style="{ borderColor: vexSeverityColor(statement.severity), color: vexSeverityColor(statement.severity) }"
                                ><bdi dir="auto">{{ statement.severity }}</bdi></span
                            >
                        </v-card-title>
                        <v-card-text>
                            <div
                                v-if="statement.title"
                                class="mb-2"
                            >
                                <bdi dir="auto">{{ statement.title }}</bdi>
                            </div>
                            <div class="d-flex flex-wrap ga-2 mb-2">
                                <v-chip
                                    v-for="(count, status) in statement.product_status"
                                    :key="status"
                                    size="small"
                                    variant="tonal"
                                    :color="status === 'known_affected' ? 'error' : status === 'fixed' ? 'success' : ''"
                                >
                                    {{ t(`gcve.vex_status.${status}`, { count: formatNumber(count) }) }}
                                </v-chip>
                            </div>
                            <div class="text-body-small text-grey mb-2">
                                <template v-if="statement.status">{{ t('gcve.vex_document_status', { status: statement.status }) }}</template>
                                <template v-if="statement.current_release_date">
                                    · {{ t('gcve.updated_at', { date: formatDateTime(statement.current_release_date) }) }}</template
                                >
                            </div>
                            <p
                                v-for="(note, noteIndex) in statement.notes"
                                :key="noteIndex"
                                class="gcve-pre text-body-medium"
                            >
                                <strong v-if="note.title"
                                    ><bdi dir="auto">{{ note.title }}</bdi
                                    >:
                                </strong>
                                <bdi dir="auto">{{ note.text }}</bdi>
                            </p>
                            <a
                                v-if="isHttpUrl(statement.url)"
                                :href="statement.url ?? undefined"
                                target="_blank"
                                rel="noopener noreferrer"
                                >{{ t('gcve.vex_document') }}</a
                            >
                        </v-card-text>
                    </v-card>
                </div>

                <!-- Comments -->
                <div
                    class="pane tab-pane"
                    data-detail-scroll
                    :class="{ 'pane--active': activeTab === 'comments' }"
                >
                    <RichTextEditor
                        v-model="commentText"
                        :readonly="!canModify"
                        @update:model-value="scheduleCommentSave"
                        @blur="flushCommentSave"
                    />
                    <div class="text-caption text-grey mt-2">{{ t('assess.auto_save_changes') }}</div>
                </div>
            </div>
        </v-card>
    </v-dialog>
</template>

<script setup lang="ts">
    import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'
    import { useI18n } from 'vue-i18n'
    import AssessItemActions from '@/components/assess/AssessItemActions.vue'
    import RichTextEditor from '@/components/common/RichTextEditor.vue'
    import GcveScores from '@/components/gcve/GcveScores.vue'
    import {
        cweUrl,
        isHttpUrl,
        severityColor,
        severityTextColor,
        sourceLabel,
        ssvcExploitationColor,
        ssvcValueLabel,
        vexSeverityColor
    } from '@/components/gcve/gcve-format'
    import { getGcvePart, getGcveVulnerability, type GcveGna, type GcveListItem, type GcvePart } from '@/api/gcve'
    import { useAuth } from '@/composables/useAuth'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import { PERMISSIONS } from '@/services/auth/permissions'
    import type { ActionKey } from '@/types/actions'

    type Metric = {
        version: string
        score: number | null
        severity: string | null
        vector: string | null
        source: string
        provider: string | null
    }
    type Ssvc = {
        exploitation?: string | null
        automatable?: string | null
        technical_impact?: string | null
        role?: string | null
        provider?: string | null
        timestamp?: string | null
        version?: string | null
    }
    type Product = { vendor: string | null; product: string; versions: Array<Record<string, string>> }
    type OtherId = { id: string; url: string | null; related?: boolean; gna?: GcveGna | null }
    type Detail = {
        canonical_id: string
        gcve0_id: string | null
        source: string | null
        state: string | null
        title: string | null
        description: string | null
        published: string | null
        updated: string | null
        assigner: string | null
        cvss_metrics: Metric[]
        ssvc: Ssvc | null
        cwes: Array<{ id: string; name: string | null }>
        products: Product[]
        references: Array<{ url: string; tags: string[] }>
        solutions: string[]
        credits: Array<{ type: string | null; value: string }>
        other_ids: OtherId[]
        web_url: string | null
        source_gna?: GcveGna | null
        downloaded?: boolean
        [key: string]: unknown
    }
    type TimelineEvent = {
        timestamp: string
        date_only?: boolean
        kind: string
        label: string
        source?: string
        record?: string
        url?: string
        count?: number
        minor?: boolean
        exploited?: boolean
    }
    type Timeline = { events: TimelineEvent[]; total: number; truncated: boolean }
    type VexStatement = {
        vendor?: string | null
        source?: string | null
        title?: string | null
        severity?: string | null
        status?: string | null
        url?: string | null
        current_release_date?: string | null
        product_status: Record<string, number>
        notes: Array<{ title?: string | null; text: string }>
    }
    type Vlai = { available: boolean; severity?: string; confidence?: number; model?: string }
    type RelatedGroup = { source: string; ids: Array<{ id: string; url: string | null }> }
    type Related = { euvd: { id: string; url: string | null } | null; groups: RelatedGroup[] }
    type PartState = { loading: boolean; error: boolean; data: unknown; loadedFor: number | null }
    type TabValue = 'overview' | 'timeline' | 'vex' | 'comments'

    const props = withDefaults(
        defineProps<{
            modelValue?: boolean
            item?: GcveListItem | null
            actionsDisabled?: boolean
        }>(),
        { modelValue: false, item: null, actionsDisabled: false }
    )
    const emit = defineEmits<{
        (e: 'update:modelValue', value: boolean): void
        (e: 'action', action: ActionKey, item: GcveListItem): void
        (e: 'comment', item: GcveListItem, comments: string): void
    }>()

    const { t } = useI18n()
    const { formatDate, formatDateTime, formatNumber } = useLocaleFormatters()
    const { checkPermission } = useAuth()

    const isOpen = ref(false)
    const activeTab = ref<TabValue>('overview')
    const detail = ref<Detail | null>(null)
    const detailError = ref(false)
    const loadingDetail = ref(false)
    const showMinor = ref(false)
    const commentText = ref('')
    const savedComment = ref('')
    let loadedId: number | null = null

    const emptyPart = (): PartState => ({ loading: false, error: false, data: null, loadedFor: null })
    const parts = reactive<Record<'timeline' | 'vex' | 'vlai' | 'related', PartState>>({
        timeline: emptyPart(),
        vex: emptyPart(),
        vlai: emptyPart(),
        related: emptyPart()
    })
    const PART_PATH: Record<keyof typeof parts, GcvePart> = {
        timeline: 'timeline',
        vex: 'vex',
        vlai: 'vlai',
        related: 'related'
    }

    const canModify = computed(() => checkPermission(PERMISSIONS.ASSESS_UPDATE))
    const actionItem = computed(() =>
        props.item ? { ...props.item, title: props.item.title ?? props.item.canonical_id, link: props.item.web_url || '' } : {}
    )

    // A vulnerability whose records are gone gets a detail with nothing of a record in it (the
    // server still adds its KEV fields): that is no detail to show.
    const recordDetail = computed<Detail | null>(() => (detail.value?.canonical_id ? detail.value : null))

    // What the list knows is shown at once; the detail fills in the rest once loaded.
    const view = computed<Detail | null>(() => {
        if (recordDetail.value) return recordDetail.value
        if (!props.item) return null
        return {
            canonical_id: props.item.canonical_id,
            gcve0_id: props.item.gcve0_id,
            source: props.item.source,
            state: props.item.state,
            title: props.item.title,
            description: props.item.description,
            published: props.item.published,
            updated: props.item.updated,
            assigner: props.item.assigner,
            cvss_metrics: [],
            ssvc: null,
            cwes: (props.item.cwe_ids || []).map((id) => ({ id, name: null })),
            products: [],
            references: [],
            solutions: [],
            credits: [],
            other_ids: [],
            web_url: props.item.web_url
        }
    })
    // The scores come from the list item, which also carries what the KEV catalogs say.
    const scoreItem = computed(() => props.item ?? {})
    const cvssMetrics = computed(() => view.value?.cvss_metrics ?? [])
    const ssvc = computed(() => view.value?.ssvc ?? null)
    const cwes = computed(() => view.value?.cwes ?? [])
    const products = computed(() => view.value?.products ?? [])
    const references = computed(() => view.value?.references ?? [])
    const solutions = computed(() => view.value?.solutions ?? [])
    const credits = computed(() => view.value?.credits ?? [])
    const otherIds = computed(() => view.value?.other_ids ?? [])

    const timeline = computed(() => parts.timeline.data as Timeline | null)
    const timelineEvents = computed(() => (timeline.value?.events ?? []).filter((event) => showMinor.value || !event.minor))
    const vexStatements = computed(() => (parts.vex.data as { statements: VexStatement[] } | null)?.statements ?? null)
    const vlai = computed(() => parts.vlai.data as Vlai | null)

    // Related records (RHSA, ALSA, ...) by source, and the EUVD entry; long groups start folded.
    const RELATED_SHOWN = 12
    const related = computed(() => parts.related.data as Related | null)
    const unfolded = ref<Set<string>>(new Set())
    const shownIds = (group: RelatedGroup): RelatedGroup['ids'] =>
        unfolded.value.has(group.source) ? group.ids : group.ids.slice(0, RELATED_SHOWN)
    const unfold = (source: string): void => {
        unfolded.value = new Set([...unfolded.value, source])
    }
    const vlaiColor = computed(() => {
        const severity = (vlai.value?.severity || '').toLowerCase()
        if (severity === 'critical' || severity === 'high') return 'error'
        if (severity === 'medium') return 'warning'
        return 'success'
    })

    const versionText = (version: Record<string, string>): string => {
        const status = version['status'] ? t(`gcve.version_status.${version['status']}`) : ''
        let range = version['version'] || ''
        // "*" as the upper bound means no upper bound.
        if (version['lessThan'] === '*' || version['lessThanOrEqual'] === '*') range = t('gcve.version_from', { from: range || '0' })
        else if (version['lessThan']) range = t('gcve.version_less_than', { from: range || '0', to: version['lessThan'] })
        else if (version['lessThanOrEqual']) range = t('gcve.version_up_to', { from: range || '0', to: version['lessThanOrEqual'] })
        return status ? t('gcve.version_entry', { status, range }) : range
    }

    const eventDate = (event: TimelineEvent): string => (event.date_only ? formatDate(event.timestamp) : formatDateTime(event.timestamp))
    const eventLabel = (event: TimelineEvent): string => {
        if (event.kind === 'sighting' && event.count) return t('gcve.sightings_seen', { count: formatNumber(event.count) })
        return event.label
    }
    const eventColor = (event: TimelineEvent): string => {
        if (event.kind === 'kev') return 'error'
        if (event.kind === 'sighting') return event.label === 'Seen' ? 'grey' : 'warning'
        if (event.kind === 'milestone') return event.minor ? 'blue-grey' : 'primary'
        return 'grey-lighten-1'
    }

    const loadPart = async (name: keyof typeof parts): Promise<void> => {
        const id = props.item?.id
        if (!id || parts[name].loadedFor === id || parts[name].loading) return
        const state = parts[name]
        state.loading = true
        state.error = false
        try {
            const response = await getGcvePart(id, PART_PATH[name])
            if (props.item?.id !== id) return
            state.data = response?.data ?? null
            state.loadedFor = id
        } catch {
            if (props.item?.id === id) state.error = true
        } finally {
            state.loading = false
        }
    }

    const loadDetail = async (): Promise<void> => {
        const id = props.item?.id
        if (!id) return
        loadingDetail.value = true
        detailError.value = false
        try {
            const response = await getGcveVulnerability(id)
            if (props.item?.id !== id) return
            detail.value = (response?.data?.detail as Detail | null) ?? null
            detailError.value = Boolean(response?.data?.error)
        } catch {
            if (props.item?.id === id) detailError.value = true
        } finally {
            loadingDetail.value = false
        }
        void loadPart('vlai')
        void loadPart('related')
    }

    const reset = (): void => {
        detail.value = null
        detailError.value = false
        showMinor.value = false
        for (const name of Object.keys(parts) as Array<keyof typeof parts>) Object.assign(parts[name], emptyPart())
        unfolded.value = new Set()
    }

    watch(
        () => props.modelValue,
        (value) => {
            isOpen.value = value
        },
        { immediate: true }
    )

    watch(isOpen, (value) => {
        if (!value) flushCommentSave()
        emit('update:modelValue', value)
    })

    watch(
        () => [props.item, isOpen.value] as const,
        ([item, open]) => {
            if (!item) return
            const switched = loadedId !== item.id
            if (switched) {
                flushCommentSave()
                reset()
                activeTab.value = 'overview'
            }
            const comments = item.comments || ''
            if (switched || commentText.value === savedComment.value) commentText.value = comments
            savedComment.value = comments
            if (open && (switched || detail.value === null)) {
                loadedId = item.id
                void loadDetail()
            }
        },
        { immediate: true }
    )

    watch(activeTab, (tab) => {
        if (tab === 'timeline') void loadPart('timeline')
        if (tab === 'vex') void loadPart('vex')
    })

    // ---- Comment auto-save, as in the news item detail ----
    const COMMENT_SAVE_DELAY_MS = 2000
    let commentTimer: ReturnType<typeof setTimeout> | null = null
    let commentItem: GcveListItem | null = null

    const flushCommentSave = (): void => {
        const target = commentItem
        if (commentTimer) clearTimeout(commentTimer)
        commentTimer = null
        commentItem = null
        if (!target || commentText.value === savedComment.value) return
        savedComment.value = commentText.value
        emit('comment', target, commentText.value)
    }

    const scheduleCommentSave = (): void => {
        if (!canModify.value || !props.item) return
        commentItem = props.item
        if (commentTimer) clearTimeout(commentTimer)
        commentTimer = setTimeout(flushCommentSave, COMMENT_SAVE_DELAY_MS)
    }

    onBeforeUnmount(flushCommentSave)
</script>

<style scoped>
    .detail-card {
        display: flex;
        flex-direction: column;
        min-height: 300px;
        max-height: 90vh;
    }

    .flex-fixed {
        flex: 0 0 auto;
    }

    .tab-content {
        display: grid;
        grid-template-rows: minmax(0, 1fr);
        flex: 0 1 auto;
        min-height: 0;
        overflow: hidden;
    }

    .pane {
        grid-area: 1 / 1;
        min-height: 0;
    }

    .pane:not(.pane--active) {
        visibility: hidden;
    }

    .tab-pane {
        padding: 24px;
        overflow-y: auto;
    }

    .truncate {
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
        max-width: 60vw;
    }

    .gcve-section {
        margin-bottom: 1.25rem;
    }

    .gcve-section__title {
        margin-bottom: 0.35rem;
        color: rgb(var(--v-theme-on-surface));
        font-size: 0.8rem;
        font-weight: 700;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        opacity: 0.7;
    }

    .gcve-pre {
        white-space: pre-line;
    }

    .gcve-metric {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 10px;
        margin-bottom: 6px;
    }

    .gcve-metric__score {
        min-width: 2.8rem;
        padding: 2px 8px;
        border-radius: 4px;
        font-weight: 700;
        text-align: center;
    }

    .gcve-metric__vector {
        font-size: 0.8rem;
        word-break: break-all;
    }

    /* Vuetify spaces timeline events 24px apart; a vulnerability has dozens of them. */
    /* The pane is as tall as the tallest tab and v-timeline fills it (height: 100%), so with few
       events its rows would stretch apart. Size it to its events instead. */
    .gcve-timeline.v-timeline--vertical {
        row-gap: 0;
        height: auto;
        align-content: start;
    }

    .gcve-timeline :deep(.v-timeline-item .v-timeline-item__body),
    .gcve-timeline :deep(.v-timeline-item .v-timeline-divider) {
        padding-block: 3px;
    }

    .gcve-timeline :deep(.v-timeline-item__body) {
        align-self: center;
        padding-inline-start: 12px;
    }

    .gcve-related-group {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 4px;
        margin-bottom: 6px;
    }

    .gcve-related-group__source {
        min-width: 9rem;
    }

    .gcve-reference {
        margin-bottom: 2px;
        word-break: break-all;
    }

    .gcve-vex-badge {
        padding: 0 8px;
        border: 1px solid;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
    }
</style>
