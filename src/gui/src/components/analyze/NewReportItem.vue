<template>
    <v-row>
        <v-btn
            v-if="showButton && canCreate"
            color="primary"
            variant="elevated"
            @click="addEmptyReportItem"
        >
            <v-icon start> mdi-plus </v-icon>
            <span>{{ t('common.add_btn') }}</span>
        </v-btn>

        <v-dialog
            v-model="visible"
            fullscreen
            persistent
            @keydown.esc.stop="cancel"
        >
            <v-dialog
                v-model="showCloseConfirmation"
                max-width="500px"
                persistent
            >
                <v-card>
                    <v-card-title class="text-h5">
                        {{ t('confirm_close.title') }}
                    </v-card-title>
                    <v-card-text>{{ t('report_item.confirm_close.message') }}</v-card-text>
                    <v-card-actions>
                        <v-spacer />
                        <v-btn
                            color="primary"
                            variant="elevated"
                            class="confirm-btn"
                            @click="showCloseConfirmation = false"
                        >
                            {{ t('confirm_close.continue') }}
                        </v-btn>
                        <v-btn
                            color="success"
                            variant="elevated"
                            class="confirm-btn"
                            @click="saveAndClose"
                        >
                            {{ t('confirm_close.save_and_close') }}
                        </v-btn>
                        <v-btn
                            color="error"
                            variant="elevated"
                            class="confirm-btn"
                            @click="confirmClose"
                        >
                            {{ t('confirm_close.close') }}
                        </v-btn>
                    </v-card-actions>
                </v-card>
            </v-dialog>

            <v-dialog
                v-model="showConflict"
                max-width="720px"
                persistent
            >
                <v-card>
                    <v-card-title class="text-h5">
                        {{ t('report_item.conflict.title') }}
                    </v-card-title>
                    <v-card-text>
                        <i18n-t
                            v-if="conflictTimeDisplay"
                            scope="global"
                            keypath="report_item.conflict.message"
                            tag="p"
                            class="mb-4"
                        >
                            <template #user>
                                <bdi dir="auto">{{ conflictUser }}</bdi>
                            </template>
                            <template #time>
                                <bdi :dir="conflictTimeDisplay.direction">{{ conflictTimeDisplay.text }}</bdi>
                            </template>
                        </i18n-t>
                        <p
                            v-else
                            class="mb-4"
                        >
                            {{ t('report_item.conflict.message_unknown_time') }}
                        </p>
                        <div class="mb-3">
                            <div class="text-caption text-medium-emphasis">{{ t('report_item.conflict.theirs') }}</div>
                            <div class="conflict-value">
                                <bdi dir="auto">{{ conflictText(conflict?.theirs) }}</bdi>
                            </div>
                        </div>
                        <div>
                            <div class="text-caption text-medium-emphasis">{{ t('report_item.conflict.mine') }}</div>
                            <div class="conflict-value">
                                <bdi dir="auto">{{ conflictText(conflict?.mine) }}</bdi>
                            </div>
                        </div>
                    </v-card-text>
                    <v-card-actions>
                        <v-spacer />
                        <v-btn
                            color="primary"
                            variant="elevated"
                            class="confirm-btn"
                            @click="resolveConflict('theirs')"
                        >
                            {{ t('report_item.conflict.take_theirs') }}
                        </v-btn>
                        <v-btn
                            color="error"
                            variant="elevated"
                            class="confirm-btn"
                            @click="resolveConflict('mine')"
                        >
                            {{ t('report_item.conflict.keep_mine') }}
                        </v-btn>
                    </v-card-actions>
                </v-card>
            </v-dialog>

            <v-overlay
                v-model="overlay"
                contained
                class="align-center justify-center"
                z-index="50000"
            >
                <v-progress-circular
                    indeterminate
                    size="64"
                />
            </v-overlay>

            <v-card
                class="d-flex flex-column bg-background"
                style="height: 100vh"
            >
                <v-toolbar
                    color="primary"
                    dark
                    class="report-toolbar"
                    data-dialog="report-item"
                >
                    <v-btn
                        icon
                        data-btn="cancel"
                        @click="cancel"
                    >
                        <v-icon>mdi-close-circle</v-icon>
                    </v-btn>

                    <v-toolbar-title>
                        <span v-if="!edit">{{ t('report_item.add_new') }}</span>
                        <span v-else-if="readOnly">{{ t('report_item.read') }}</span>
                        <span v-else>{{ t('report_item.edit') }}</span>
                    </v-toolbar-title>

                    <div class="report-toolbar__controls">
                        <v-btn
                            icon
                            variant="text"
                            :aria-label="t('report_item.side_by_side')"
                            :aria-pressed="verticalView"
                            @click="verticalView = !verticalView"
                        >
                            <v-icon
                                icon="mdi-view-split-vertical"
                                :class="{ 'opacity-60': !verticalView }"
                            />
                            <v-tooltip
                                activator="parent"
                                :text="t('report_item.side_by_side')"
                                location="bottom"
                            />
                        </v-btn>

                        <ContentLanguageSelect
                            :model-value="report_language"
                            :label="t('report_item.translation.source_language')"
                            :disabled="!canModify || readOnly || isCvd"
                            class="report-toolbar__language"
                            data-test="report-source-language"
                            @update:model-value="changeSourceLanguage"
                        />

                        <StateSelector
                            v-if="available_states.length > 0"
                            v-model="report_item.state_id"
                            :available-states="available_states"
                            :label="t('report_item.state')"
                            :disabled="!canModify"
                            class="report-toolbar__state"
                            @update:model-value="saveReportItem('state_id')"
                        />

                        <v-btn
                            v-if="!edit"
                            variant="text"
                            @click="addReportItem"
                        >
                            <v-icon start> mdi-content-save </v-icon>
                            <span>{{ t('common.save') }}</span>
                        </v-btn>
                    </div>
                </v-toolbar>

                <div
                    ref="reportPanes"
                    class="report-panes"
                >
                    <div
                        :id="reportPaneId"
                        class="report-panes__form"
                    >
                        <!-- Languages: the report's own (chosen in the toolbar), and its report type's variants -->
                        <div
                            v-if="edit && variantLanguages.length > 0"
                            class="d-flex align-center flex-wrap ga-2 px-4 pt-2"
                            :class="{ 'pe-2': verticalView }"
                            data-test="report-languages"
                        >
                            <v-tabs
                                v-model="active_language"
                                density="compact"
                                data-test="report-language-tabs"
                            >
                                <v-tab value="source">{{ sourceTabLabel }}</v-tab>
                                <v-tab
                                    v-for="language in variantLanguages"
                                    :key="language"
                                    :value="language"
                                    :disabled="!report_language"
                                >
                                    <TranslationStatusIcon
                                        entity-type="report_item"
                                        :status="tabStatuses[language]"
                                        class="me-1"
                                    />
                                    {{ languageName(language) }}
                                </v-tab>
                            </v-tabs>
                            <v-spacer />
                            <v-btn
                                v-if="canTranslate"
                                color="primary"
                                variant="tonal"
                                prepend-icon="mdi-translate"
                                :loading="translation_job.running"
                                :disabled="translation_job.running"
                                data-test="translate-report"
                                @click="translateLanguages(variantLanguages)"
                            >
                                {{ t('report_item.translation.translate_report') }}
                            </v-btn>
                        </div>
                        <div
                            v-if="translation_job.running"
                            class="px-4 pt-2"
                            :class="{ 'pe-2': verticalView }"
                            data-test="translation-progress"
                        >
                            <v-progress-linear
                                :model-value="translation_job.total ? (100 * translation_job.done) / translation_job.total : 0"
                                color="primary"
                                height="6"
                                rounded
                            />
                            <span class="text-caption">{{
                                t('report_item.translation.progress', { done: translation_job.done, total: translation_job.total })
                            }}</span>
                        </div>

                        <ReportItemTranslation
                            v-if="edit && active_language !== 'source' && report_language && report_item.id"
                            :key="active_language"
                            :class="{ 'pe-2': verticalView }"
                            :report-item-id="report_item.id"
                            :language="active_language"
                            :title="report_item.title"
                            :title-prefix="report_item.title_prefix"
                            :title-translations="translations[active_language] ?? {}"
                            :attribute-groups="attribute_groups"
                            :report-type="selected_type"
                            :locks="report_locks"
                            :can-modify="canModify && !readOnly"
                            :modify="modify"
                            :can-translate="canTranslate"
                            :busy="translation_job.running"
                            :revision="translation_revision"
                            :spellcheck="spellcheck"
                            @translate-language="(language: string) => translateLanguages([language])"
                            @translations-updated="applyTranslations"
                        />
                        <v-form
                            v-show="active_language === 'source'"
                            ref="formRef"
                            class="pa-4"
                            :class="{ 'pe-2': verticalView }"
                            @submit.prevent="addReportItem"
                        >
                            <v-row>
                                <v-col
                                    cols="4"
                                    class="pe-3"
                                >
                                    <v-combobox
                                        v-model="selected_type"
                                        dir="auto"
                                        :disabled="edit"
                                        :items="edit ? report_types : enabledReportTypes"
                                        item-title="title"
                                        :label="t('report_item.report_type')"
                                        :rules="[(v) => !!v || t('error.required')]"
                                        return-object
                                        @update:model-value="reportSelected"
                                    />
                                    <!-- A CVD Report is published as a GCVE record (GNA number) or a CVE record (CNA account)
                                         of its organization: its author's. -->
                                    <v-alert
                                        v-if="isCvd && !edit && cvdStatus && !cvdOrganizations.length"
                                        type="warning"
                                        variant="tonal"
                                        density="compact"
                                        class="mt-1"
                                        data-test="report-item-cvd-unset"
                                    >
                                        {{ t('gna.cvd_unset_report') }}
                                    </v-alert>
                                    <v-select
                                        v-if="isCvd && canPickCvdOrganization"
                                        v-model="cvd_organization_id"
                                        :items="cvdOrganizationItems"
                                        :label="t('gna.organization.report_organization')"
                                        :hint="t('gna.organization.report_organization_hint')"
                                        persistent-hint
                                        :rules="[(v) => v != null || t('error.required')]"
                                        variant="outlined"
                                        density="compact"
                                        class="mt-2"
                                        data-test="report-item-cvd-organization"
                                        @update:model-value="cvdOrganizationChanged"
                                    />
                                    <v-chip
                                        v-else-if="isCvd && edit && cvd_organization"
                                        size="small"
                                        variant="tonal"
                                        prepend-icon="mdi-office-building"
                                        class="mt-1 me-1"
                                        data-test="report-item-cvd-organization-chip"
                                    >
                                        <bdi dir="auto">{{ cvd_organization.name }}</bdi>
                                        <v-tooltip
                                            activator="parent"
                                            :text="t('gna.organization.report_organization_hint')"
                                        />
                                    </v-chip>
                                    <!-- A CVD Report's GCVE identifier, given when it was created. -->
                                    <v-chip
                                        v-if="gcve_id"
                                        size="small"
                                        color="primary"
                                        variant="tonal"
                                        prepend-icon="mdi-identifier"
                                        class="mt-1"
                                        data-test="report-item-gcve-id"
                                        @click="copyGcveId"
                                    >
                                        {{ gcve_id }}
                                        <v-tooltip
                                            activator="parent"
                                            :text="t('gna.copy_gcve_id')"
                                        />
                                    </v-chip>
                                    <!-- Its CVE ID, reserved through the CVE Services account, and where its record stands. -->
                                    <div
                                        v-if="isCvd && edit && (cve_status || canReserveCve)"
                                        class="d-flex align-center flex-wrap ga-1 mt-1"
                                        data-test="report-item-cve"
                                    >
                                        <v-chip
                                            v-if="cve_status"
                                            size="small"
                                            :color="cveColor"
                                            variant="tonal"
                                            prepend-icon="mdi-shield-star-outline"
                                            data-test="report-item-cve-id"
                                        >
                                            <bdi dir="ltr">{{ cve_status.cve_id }}</bdi>&nbsp;·&nbsp;{{ t('gna.cve.state.' + cveStateKey) }}
                                            <v-tooltip
                                                activator="parent"
                                                :text="cve_status.last_error || cve_status.rejected_reason || ''"
                                            />
                                        </v-chip>
                                        <v-btn
                                            v-if="canReserveCve"
                                            size="small"
                                            variant="tonal"
                                            prepend-icon="mdi-plus"
                                            :loading="cve_busy"
                                            data-test="report-item-reserve-cve"
                                            @click="reserveCve"
                                        >
                                            {{ t('gna.cve.reserve') }}
                                        </v-btn>
                                        <v-btn
                                            v-if="canRejectCve"
                                            size="small"
                                            variant="text"
                                            color="error"
                                            :disabled="cve_busy"
                                            data-test="report-item-reject-cve"
                                            @click="openRejectCve"
                                        >
                                            {{ t('gna.cve.reject') }}
                                        </v-btn>
                                    </div>
                                    <!-- An existing CVE's published record fills the report's empty fields. -->
                                    <v-btn
                                        v-if="canFillFromCve"
                                        size="small"
                                        variant="tonal"
                                        prepend-icon="mdi-database-import-outline"
                                        class="mt-1"
                                        data-test="report-item-cvd-fill"
                                        @click="openCvdFill"
                                    >
                                        {{ t('report_item.cvd_fill.button') }}
                                    </v-btn>
                                </v-col>
                                <v-col
                                    cols="4"
                                    class="pe-3"
                                >
                                    <v-text-field
                                        v-model="report_item.title_prefix"
                                        dir="auto"
                                        :label="t('report_item.title_prefix')"
                                        :disabled="field_locks.title_prefix || !canModify"
                                        :class="getLockedStyle('title_prefix')"
                                        :spellcheck="spellcheck"
                                        @focus="onFocus('title_prefix')"
                                        @blur="saveReportItem('title_prefix')"
                                        @keyup="onKeyUp('title_prefix')"
                                    />
                                </v-col>
                                <v-col
                                    cols="4"
                                    class="pe-3"
                                >
                                    <v-text-field
                                        v-model="report_item.title"
                                        dir="auto"
                                        :label="t('report_item.title')"
                                        :disabled="field_locks.title || !canModify"
                                        :class="getLockedStyle('title')"
                                        :rules="[(v) => !!v || t('error.required')]"
                                        :spellcheck="spellcheck"
                                        @focus="onFocus('title')"
                                        @blur="saveReportItem('title')"
                                        @keyup="onKeyUp('title')"
                                    />
                                </v-col>
                            </v-row>

                            <v-row v-if="tagsStore.adminTags('report_item').length > 0">
                                <v-col
                                    cols="12"
                                    class="pe-3"
                                >
                                    <TagPicker
                                        entity-type="report_item"
                                        :model-value="report_tags"
                                        :disabled="!canModify || readOnly"
                                        @update:model-value="changeTags"
                                    />
                                </v-col>
                            </v-row>

                            <!-- News items and remote reports: one block, so that empty selectors
                                 leave no gaps between the header and the attributes. -->
                            <div class="report-sources">
                                <div v-if="canModify">
                                    <v-btn
                                        :prepend-icon="ICONS.PLUS"
                                        color="primary"
                                        variant="flat"
                                        @click="newsItemSelectorRef?.openSelector()"
                                    >
                                        {{ t('assess.add_news_item') }}
                                    </v-btn>
                                </div>

                                <NewsItemSelector
                                    v-if="!verticalView"
                                    ref="newsItemSelectorRef"
                                    :attach="false"
                                    :values="news_item_aggregates"
                                    :modify="modify"
                                    :report-item-id="report_item.id"
                                    :edit="edit"
                                    :vertical-view="false"
                                    @items-changed="updateNewsItemAggregates"
                                />

                                <RemoteReportItemSelector
                                    class="pa-0"
                                    :values="remote_report_items"
                                    :modify="modify"
                                    :edit="edit"
                                    :report-item-id="report_item.id"
                                    @remote-report-items-changed="updateRemoteAttributes"
                                />
                            </div>

                            <!-- Required fields still empty: a reminder, nothing is blocked. -->
                            <v-alert
                                v-if="canModify && !readOnly && missingRequired.length > 0"
                                type="warning"
                                variant="tonal"
                                density="compact"
                                class="mb-3"
                                data-test="report-item-required-missing"
                            >
                                <span class="me-2">{{ t('report_item.required_missing') }}</span>
                                <v-chip
                                    v-for="field in missingRequired"
                                    :key="field.id"
                                    size="small"
                                    variant="outlined"
                                    class="me-1 my-1"
                                    data-test="report-item-required-missing-field"
                                    @click="scrollToField(field.id)"
                                >
                                    <bdi dir="auto">{{ field.title }}</bdi>
                                </v-chip>
                            </v-alert>

                            <!-- Attribute Groups -->
                            <v-row>
                                <v-col
                                    cols="12"
                                    class="pa-0 ma-0"
                                >
                                    <v-expansion-panels
                                        v-for="(attribute_group, i) in attribute_groups"
                                        :key="attribute_group.id"
                                        v-model="expandPanelGroups"
                                        multiple
                                        class="mb-1"
                                    >
                                        <v-expansion-panel class="group-panel">
                                            <v-expansion-panel-title
                                                static
                                                class="text-primary text-body-1 text-uppercase"
                                            >
                                                <bdi dir="auto">{{ attribute_group.title }}</bdi>
                                            </v-expansion-panel-title>
                                            <v-expansion-panel-text>
                                                <v-expansion-panels
                                                    v-model="expand_group_items[i].values"
                                                    multiple
                                                    class="items"
                                                >
                                                    <v-expansion-panel
                                                        v-for="attribute_item in attribute_group.attribute_group_items"
                                                        v-show="!hiddenCvdField(attribute_item)"
                                                        :key="attribute_item.attribute_group_item.id"
                                                        :class="[
                                                            'item-panel',
                                                            {
                                                                'item-panel--half': isHalfWidth(attribute_item),
                                                                'item-panel--missing': missingRequiredIds.has(
                                                                    attribute_item.attribute_group_item.id
                                                                )
                                                            }
                                                        ]"
                                                        :data-field-id="attribute_item.attribute_group_item.id"
                                                        :hide-actions="isLabelOnlyAttribute(attribute_item)"
                                                        :readonly="isLabelOnlyAttribute(attribute_item)"
                                                    >
                                                        <v-expansion-panel-title
                                                            static
                                                            class="font-weight-bold text-primary rounded-0"
                                                        >
                                                            <div class="d-flex align-center w-100">
                                                                <span class="text-truncate"
                                                                    ><bdi dir="auto">{{
                                                                        attribute_item.attribute_group_item.title
                                                                    }}</bdi></span
                                                                >
                                                                <template v-if="isRequiredField(attribute_item.attribute_group_item)">
                                                                    <span
                                                                        class="required-mark"
                                                                        aria-hidden="true"
                                                                        data-test="report-item-required-mark"
                                                                        >*
                                                                        <v-tooltip
                                                                            activator="parent"
                                                                            :text="t('error.required')"
                                                                        />
                                                                    </span>
                                                                    <span class="d-sr-only">{{ t('error.required') }}</span>
                                                                </template>
                                                                <!-- Only the GCVE record carries it (x_gcve); a CVE record does not. -->
                                                                <v-chip
                                                                    v-if="isGcveOnlyField(attribute_item)"
                                                                    size="x-small"
                                                                    variant="tonal"
                                                                    color="primary"
                                                                    class="ms-2 flex-shrink-0"
                                                                    data-test="report-item-gcve-only"
                                                                    >{{ GCVE_LABEL }}
                                                                    <v-tooltip
                                                                        activator="parent"
                                                                        :text="t('gna.field_gcve_only')"
                                                                    />
                                                                </v-chip>
                                                                <v-tooltip
                                                                    v-if="attribute_item.attribute_group_item.description"
                                                                    location="top"
                                                                >
                                                                    <bdi dir="auto">{{
                                                                        attribute_item.attribute_group_item.description
                                                                    }}</bdi>
                                                                    <template #activator="{ props: tooltipProps }">
                                                                        <v-icon
                                                                            v-bind="tooltipProps"
                                                                            class="ms-2"
                                                                            color="outline"
                                                                            size="small"
                                                                            @click.stop
                                                                        >
                                                                            {{ ICONS.INFORMATION_OUTLINE }}
                                                                        </v-icon>
                                                                    </template>
                                                                </v-tooltip>
                                                            </div>
                                                        </v-expansion-panel-title>
                                                        <v-expansion-panel-text v-if="!isLabelOnlyAttribute(attribute_item)">
                                                            <v-row align="center">
                                                                <v-col>
                                                                    <AttributeContainer
                                                                        :attribute-item="attribute_item"
                                                                        :edit="edit"
                                                                        :modify="modify"
                                                                        :report-item-id="report_item.id"
                                                                        :read-only="readOnly"
                                                                    />
                                                                </v-col>
                                                                <v-col
                                                                    class="d-flex justify-end"
                                                                    cols="auto"
                                                                >
                                                                    <v-btn
                                                                        v-if="!!attribute_item.attribute_group_item.ai_provider_id"
                                                                        variant="text"
                                                                        size="small"
                                                                        :aria-label="t('report_item.tooltip.auto_generate')"
                                                                        @click="autoGenerate(attribute_item.attribute_group_item.id)"
                                                                    >
                                                                        <v-icon>
                                                                            {{
                                                                                autoGenerateIcon[attribute_item.attribute_group_item.id] ||
                                                                                'mdi-creation'
                                                                            }}
                                                                        </v-icon>
                                                                        <v-tooltip
                                                                            activator="parent"
                                                                            :text="t('report_item.tooltip.auto_generate')"
                                                                        />
                                                                    </v-btn>
                                                                </v-col>
                                                            </v-row>
                                                        </v-expansion-panel-text>
                                                    </v-expansion-panel>
                                                </v-expansion-panels>
                                            </v-expansion-panel-text>
                                        </v-expansion-panel>
                                    </v-expansion-panels>
                                </v-col>
                            </v-row>

                            <v-row class="pt-2">
                                <v-col cols="12">
                                    <v-alert
                                        v-if="show_validation_error"
                                        density="compact"
                                        type="error"
                                        variant="tonal"
                                    >
                                        {{ t('error.validation') }}
                                    </v-alert>
                                    <v-alert
                                        v-if="show_error"
                                        density="compact"
                                        type="error"
                                        variant="tonal"
                                        data-test="report-item-error"
                                    >
                                        {{ error_message || t('report_item.error') }}
                                    </v-alert>
                                </v-col>
                            </v-row>
                        </v-form>
                    </div>

                    <div
                        v-if="verticalView"
                        ref="paneDivider"
                        class="report-panes__divider"
                        role="separator"
                        tabindex="0"
                        aria-orientation="vertical"
                        :aria-controls="reportPaneId"
                        :aria-label="t('report_item.side_by_side')"
                        :aria-valuemin="REPORT_PANE_SPLIT_MIN"
                        :aria-valuemax="REPORT_PANE_SPLIT_MAX"
                        @pointerdown="startPaneResize"
                        @pointermove="movePaneResize"
                        @pointerup="finishPaneResize"
                        @pointercancel="cancelPaneResize"
                        @lostpointercapture="cancelPaneResize"
                        @keydown="resizePanesWithKeyboard"
                    />

                    <div
                        v-if="verticalView"
                        class="taranis-ng-vertical-view"
                    >
                        <NewsItemSelector
                            ref="newsItemSelectorRef"
                            attach=".taranis-ng-vertical-view"
                            :values="news_item_aggregates"
                            :modify="modify"
                            :report-item-id="report_item.id"
                            :edit="edit"
                            :vertical-view="true"
                            @items-changed="updateNewsItemAggregates"
                        />
                    </div>
                </div>
            </v-card>
        </v-dialog>

        <!-- Rejecting a CVE ID tells CVE Services why; the reason is part of the rejected record. -->
        <v-dialog
            v-model="reject_cve_dialog"
            max-width="560"
        >
            <v-card data-test="report-item-reject-cve-dialog">
                <v-card-title>{{ t('gna.cve.reject_title', { id: cve_status?.cve_id ?? '' }) }}</v-card-title>
                <v-card-text>
                    <p class="text-body-2 text-medium-emphasis mb-3">
                        {{ cve_status?.state === 'PUBLISHED' ? t('gna.cve.reject_published_hint') : t('gna.cve.reject_reserved_hint') }}
                    </p>
                    <v-textarea
                        v-model="reject_cve_reason"
                        :label="t('gna.cve.reject_reason')"
                        rows="3"
                        auto-grow
                        variant="outlined"
                        dir="auto"
                        data-test="report-item-reject-cve-reason"
                    />
                </v-card-text>
                <v-card-actions>
                    <v-spacer />
                    <v-btn
                        variant="text"
                        @click="reject_cve_dialog = false"
                    >
                        {{ t('common.cancel') }}
                    </v-btn>
                    <v-btn
                        color="error"
                        variant="flat"
                        :disabled="!reject_cve_reason.trim()"
                        :loading="cve_busy"
                        data-test="report-item-reject-cve-confirm"
                        @click="rejectCve"
                    >
                        {{ t('gna.cve.reject') }}
                    </v-btn>
                </v-card-actions>
            </v-card>
        </v-dialog>

        <!-- Filling a CVD Report from a CVE's published record: only the fields that hold nothing. -->
        <v-dialog
            v-model="cvd_fill_dialog"
            max-width="560"
        >
            <v-card data-test="report-item-cvd-fill-dialog">
                <v-card-title>{{ t('report_item.cvd_fill.title') }}</v-card-title>
                <v-card-text>
                    <p class="text-body-2 text-medium-emphasis mb-3">{{ t('report_item.cvd_fill.hint') }}</p>
                    <v-text-field
                        v-model="cvd_fill_cve"
                        :label="t('report_item.cvd_fill.cve')"
                        :readonly="!!cvdFieldCve"
                        :hint="cvdFieldCve ? t('report_item.cvd_fill.cve_held') : ''"
                        persistent-hint
                        placeholder="CVE-2026-1234"
                        variant="outlined"
                        density="compact"
                        dir="ltr"
                        data-test="report-item-cvd-fill-cve"
                        @keyup.enter="fillFromCve"
                    />
                </v-card-text>
                <v-card-actions>
                    <v-spacer />
                    <v-btn
                        variant="text"
                        @click="cvd_fill_dialog = false"
                    >
                        {{ t('common.cancel') }}
                    </v-btn>
                    <v-btn
                        color="primary"
                        variant="flat"
                        :disabled="!cvdFillCveValid"
                        :loading="cvd_fill_busy"
                        data-test="report-item-cvd-fill-confirm"
                        @click="fillFromCve"
                    >
                        {{ t('report_item.cvd_fill.action') }}
                    </v-btn>
                </v-card-actions>
            </v-card>
        </v-dialog>
    </v-row>
</template>

<script setup lang="ts">
    import type { AxiosError } from 'axios'
    import { ref, computed, watch, watchEffect, onMounted, onUnmounted, reactive, toRaw, useId } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useRoute, useRouter } from 'vue-router'
    import { useLocale } from 'vuetify'
    import { useAuth } from '@/composables/useAuth'
    import { ICONS } from '@/config/ui-constants'
    import { useAnalyzeStore } from '@/stores/analyze'
    import { useSettingsStore } from '@/stores/settings'
    import { REPORT_PANE_SPLIT_MAX, REPORT_PANE_SPLIT_MIN, useUserStore } from '@/stores/user'
    import { Settings } from '@/types/settings'

    import {
        createNewReportItem,
        updateReportItem,
        lockReportItem,
        unlockReportItem,
        holdLockReportItem,
        getReportItem,
        getReportItemData,
        getReportItemLocks,
        aiGenerate,
        translateReportItem,
        setReportItemTags,
        uploadAttachment,
        getCvdStatus,
        reserveCveId,
        rejectCveId,
        getCveRecordCvd,
        fillCvdFromCve
    } from '@/api/analyze'
    import { getEntityTypeStates } from '@/api/state'
    import { cveColor as cveColorOf, cveStateKey as cveStateKeyOf, type CveStatus } from '@/utils/cveStatus'
    import AttributeContainer from '@/components/common/attribute/AttributeContainer.vue'
    import { halfWidthItemIds } from '@/utils/attributeLayout'
    import { emptyRequiredFields, hasContent, isRequiredField } from '@/utils/requiredFields'
    import {
        attributeWriteMark,
        attributeWritesPending,
        attributeWritesSince,
        isLabelOnly
    } from '@/components/common/attribute/useAttributes'
    import NewsItemSelector from '@/components/analyze/NewsItemSelector.vue'
    import RemoteReportItemSelector from '@/components/analyze/RemoteReportItemSelector.vue'
    import ReportItemTranslation from '@/components/analyze/ReportItemTranslation.vue'
    import type { TranslationStateValue } from '@/components/analyze/TranslationState.vue'
    import { TRANSLATABLE_TYPES, useContentLanguages } from '@/composables/useContentLanguages'
    import StateSelector from '@/components/common/StateSelector.vue'
    import ContentLanguageSelect from '@/components/common/ContentLanguageSelect.vue'
    import TagPicker from '@/components/common/tags/TagPicker.vue'
    import TranslationStatusIcon from '@/components/common/tags/TranslationStatusIcon.vue'
    import { useTagsStore } from '@/stores/tags'
    import { translationStatus, type TranslationField } from '@/utils/translationStatus'
    import { useLocaleFormatters } from '@/composables/useLocaleFormatters'
    import { createLinkReferences, provideLinkReferences } from '@/composables/useLinkReferences'
    import { isRemoteAnalyzeRoute } from '@/utils/analyze-routing'
    import { CITING_TYPES, generateLinkKey, isHttpUrl, numberLinks } from '@/utils/linkReferences'

    type FormRef = {
        resetValidation?: () => void
        validate?: () => Promise<{ valid: boolean }>
    }

    /** Report-level fields that are saved on their own, outside the attribute machinery. */
    type ReportField = 'title' | 'title_prefix' | 'state_id'

    /**
     * A save the backend refused because the value had changed since it was loaded. Raised by
     * useAttributes, which supplies the two ways out - nothing is stored until one is picked.
     */
    type ConflictDetail = {
        reportItemId: number | null
        attributeId: number
        mine: unknown
        theirs: unknown
        user?: string | null
        lastUpdated?: string | null
        keepMine: () => Promise<void>
        takeTheirs: () => void
    }

    const props = defineProps({
        showButton: {
            type: Boolean,
            default: true
        },
        readOnly: {
            type: Boolean,
            default: false
        }
    })

    const emit = defineEmits(['data-updated'])

    const { t, te } = useI18n()
    const route = useRoute()
    const router = useRouter()
    const { checkPermission, getUserId } = useAuth()
    const analyzeStore = useAnalyzeStore()
    const settingsStore = useSettingsStore()
    const userStore = useUserStore()
    const { formatDateTime } = useLocaleFormatters()
    const { languageName, defaultContentLanguage } = useContentLanguages()

    // Refs
    const formRef = ref<FormRef | null>(null)
    const newsItemSelectorRef = ref<any>(null)

    // Dialog state
    const visible = ref<boolean>(false)
    const edit = ref<boolean>(false)
    const modify = ref<boolean>(true)
    const overlay = ref<boolean>(false)
    const showCloseConfirmation = ref<boolean>(false)
    const show_validation_error = ref<boolean>(false)
    const show_error = ref<boolean>(false)
    // What core said when it refused to create the report (e.g. no GNA number for a CVD Report).
    const error_message = ref<string>('')
    // A CVD Report's GCVE identifier (see core's shared.gcve).
    const gcve_id = ref<string | null>(null)
    // Where a CVD Report's CVE record stands at CVE Services (core's cve_status), and the actions on it.
    const cve_status = ref<CveStatus | null>(null)
    const cve_busy = ref(false)
    const reject_cve_dialog = ref(false)
    const reject_cve_reason = ref('')
    // Where the user's CVD Reports can be published: their organizations with a GNA number (GCVE) or a
    // CVE Services account (CVE). A CVD Report belongs to one of them (``organization_id``).
    type CvdOrganization = { id: number; name: string; gna_id: number | null; gna_configured: boolean; cna_configured: boolean }
    const cvdStatus = ref<{ organizations: CvdOrganization[]; gna_configured: boolean; cna_configured: boolean } | null>(null)
    const cvd_organization_id = ref<number | null>(null)
    // The report's organization as core describes it (cvd_organization).
    const cvd_organization = ref<CvdOrganization | null>(null)
    const key_timeout = ref<any>(null)
    const resync_timer = ref<ReturnType<typeof setTimeout> | null>(null)
    const initialFormState = ref<string | null>(null)

    // Data
    const report_types = ref<any[]>([])
    const selected_type = ref<any>(null)
    const attribute_groups = ref<any[]>([])
    const news_item_aggregates = ref<any[]>([])
    const remote_report_items = ref<any[]>([])
    const available_states = ref<any[]>([])
    const expand_group_items = ref<any[]>([])
    const autoGenerateIcon = reactive<Record<string | number, string>>({})
    const autoGenerateIconTimer = reactive<Record<string | number, ReturnType<typeof setTimeout> | null>>({})

    const field_locks = reactive({
        title_prefix: false,
        title: false
    })

    // Last value known to be stored server-side for the report-level fields, so a save
    // that would not change anything can be skipped (see saveReportItem).
    const field_baseline = reactive<Record<ReportField, unknown>>({
        title: '',
        title_prefix: '',
        state_id: null
    })
    const focused_field = ref<ReportField | null>(null)
    const showConflict = ref<boolean>(false)
    const conflict = ref<ConflictDetail | null>(null)
    // Several saves can be refused at once (fields edited quickly on an out-of-date copy): each
    // is asked about in turn, none is dropped.
    const conflictQueue: ConflictDetail[] = []

    // Languages: the report's own (null while not set), its translated names per language, and
    // the open tab. Translated attribute values live on each value as `translations`.
    type TranslationsJson = {
        translations: Record<string, Record<string, TranslationStateValue>>
        attributes: Record<string, Record<string, TranslationStateValue>>
    }
    const report_language = ref<string | null>(null)
    const translations = ref<Record<string, Record<string, TranslationStateValue>>>({})
    // The tags people put on the report.
    const report_tags = ref<number[]>([])
    const tagsStore = useTagsStore()
    const active_language = ref<string>('source')
    // Bumped whenever translations were replaced from the server, so the open tab refills.
    const translation_revision = ref<number>(0)
    const report_locks = ref<Record<string, { user_id?: number }>>({})
    const translation_job = reactive({ running: false, done: 0, total: 0 })

    const report_item = reactive<any>({
        id: null,
        uuid: null,
        title: '',
        title_prefix: '',
        report_item_type_id: null,
        state_id: null,
        news_item_aggregates: [],
        remote_report_items: [],
        attributes: []
    })

    // Computed
    const canCreate = computed<boolean>(() => {
        return checkPermission('ANALYZE_CREATE') && !isRemoteAnalyzeRoute(route)
    })

    const canModify = computed<boolean>(() => {
        return edit.value === false || (checkPermission('ANALYZE_UPDATE') && modify.value === true)
    })

    const expandPanelGroups = computed(() => {
        return Array.from(Array(attribute_groups.value.length).keys())
    })

    const spellcheck = computed(() => settingsStore.getSettingBoolean(Settings.SPELLCHECK, true))

    // The shipped CVD Report type (shared.gcve): written in English, and given a GCVE identifier
    // when it is created - which core refuses while the GNA number is not set.
    const CVD_TYPE_KEY = 'cvd'
    const CVD_LANGUAGE = 'en'
    // The only record type a CVE record is published for (shared.gcve.CVE_RECORD_TYPE).
    const CVE_RECORD_TYPE = 'advisory'
    // The Record type the form holds; advisory, its default, while it holds none.
    function cvdFormRecordType(): string {
        for (const group of attribute_groups.value) {
            for (const item of group.attribute_group_items) {
                if (String(item.attribute_group_item.title ?? '').toLowerCase() !== 'record type') continue
                const held = item.values.find(
                    (value: { remote?: boolean; value?: unknown }) => value.remote !== true && String(value.value ?? '').trim()
                )
                return held ? String(held.value).trim() : CVE_RECORD_TYPE
            }
        }
        return CVE_RECORD_TYPE
    }
    const isCvd = computed<boolean>(() => selected_type.value?.system_key === CVD_TYPE_KEY)
    watch(isCvd, async (cvd) => {
        if (!cvd || cvdStatus.value) return
        try {
            const response = (await getCvdStatus()) as {
                data?: { organizations?: CvdOrganization[]; gna_configured: boolean; cna_configured: boolean }
            }
            cvdStatus.value = response.data ? { ...response.data, organizations: response.data.organizations ?? [] } : null
        } catch {
            cvdStatus.value = null
        }
        // Written by the author's only organization that can publish it, unless they pick one.
        const [only, ...others] = cvdOrganizations.value
        if (!edit.value && cvd_organization_id.value == null && only && !others.length) {
            cvd_organization_id.value = only.id
        }
    })
    const cvdOrganizations = computed<CvdOrganization[]>(() => cvdStatus.value?.organizations ?? [])
    const cvdOrganizationItems = computed(() =>
        cvdOrganizations.value.map((organization) => ({
            title: organization.gna_id ? `${organization.name} (GNA ${organization.gna_id})` : organization.name,
            value: organization.id
        }))
    )
    // Picked when written by a member of several; changed later only while it holds no GCVE or CVE ID.
    const canPickCvdOrganization = computed<boolean>(() => {
        if (cvdOrganizations.value.length < 2) return false
        if (!edit.value) return true
        return (
            canModify.value &&
            !props.readOnly &&
            !gcve_id.value &&
            (!cve_status.value || cve_status.value.state === 'REJECTED') &&
            cvdOrganizations.value.some((organization) => organization.id === cvd_organization_id.value)
        )
    })
    const cvdOrganizationChanged = (organizationId: number | null): void => {
        if (!edit.value || !report_item.id || organizationId == null) return
        updateReportItem(report_item.id, { update: true, organization_id: organizationId })
            .then((response: { data?: { cvd_organization?: CvdOrganization } }) => {
                cvd_organization.value = response?.data?.cvd_organization ?? cvd_organization.value
            })
            .catch(() => {})
    }
    const cveStateKey = computed(() => cveStateKeyOf(cve_status.value))
    const cveColor = computed(() => cveColorOf(cve_status.value))
    // A CVE record describes a vulnerability: only an advisory gets a CVE ID (core refuses the rest).
    const canReserveCve = computed<boolean>(
        () =>
            canModify.value &&
            !props.readOnly &&
            !!cvd_organization.value?.cna_configured &&
            cvdFormRecordType() === CVE_RECORD_TYPE &&
            (!cve_status.value || cve_status.value.state === 'REJECTED')
    )
    const canRejectCve = computed<boolean>(
        () =>
            canModify.value &&
            !props.readOnly &&
            !!cvd_organization.value?.cna_configured &&
            !!cve_status.value &&
            cve_status.value.state !== 'REJECTED'
    )

    // The report type's languages other than the report's own; all of them while it is not set.
    const variantLanguages = computed<string[]>(() =>
        ((selected_type.value?.languages as string[] | undefined) ?? []).filter((language) => language !== report_language.value)
    )
    // Core marks a translation outdated against the original it had when it sent it. Each one
    // remembers that original, and goes outdated as soon as the original here differs, as core
    // will once the change is saved; the tabs and the language form show it without a reload.
    const checkedTranslations = new WeakMap<object, { original: string; outdated: boolean }>()
    const recheckTranslation = (row: TranslationStateValue | undefined, current: unknown, checkedAgainst: unknown): void => {
        if (!row) return
        let checked = checkedTranslations.get(toRaw(row))
        if (!checked) {
            checked = { original: String(checkedAgainst ?? ''), outdated: !!row.outdated }
            checkedTranslations.set(toRaw(row), checked)
        }
        const outdated = checked.outdated || String(current ?? '') !== checked.original
        if (row.outdated !== outdated) row.outdated = outdated
    }
    watchEffect(() => {
        for (const rows of Object.values(translations.value)) {
            // A name being typed is not what core checked; the one last saved is.
            for (const field of ['title', 'title_prefix'] as const) {
                recheckTranslation(rows?.[field], report_item[field], field_baseline[field])
            }
        }
        for (const group of attribute_groups.value) {
            for (const item of group.attribute_group_items) {
                for (const value of item.values) {
                    if (value.remote) continue
                    const rows = (value.translations ?? {}) as Record<string, TranslationStateValue>
                    for (const row of Object.values(rows)) recheckTranslation(row, value.value, value.value)
                }
            }
        }
    })

    // The translation status of each variant tab, from the translations this dialog holds
    // (the rule core uses for the lists: src/core/managers/translation_status.py).
    const tabStatuses = computed<Record<string, string>>(() => {
        const statuses: Record<string, string> = {}
        for (const language of variantLanguages.value) {
            const fields: TranslationField[] = []
            for (const field of ['title', 'title_prefix'] as const) {
                if (report_item[field]) fields.push({ original: report_item[field], row: translations.value[language]?.[field] })
            }
            for (const group of attribute_groups.value) {
                for (const item of group.attribute_group_items) {
                    const definition = item.attribute_group_item
                    if (!definition?.translate || !TRANSLATABLE_TYPES.includes(definition.attribute?.type)) continue
                    for (const value of item.values) {
                        if (!value.remote && value.value) fields.push({ original: value.value, row: value.translations?.[language] })
                    }
                }
            }
            statuses[language] = translationStatus(fields)
        }
        return statuses
    })
    const canTranslate = computed<boolean>(
        () => canModify.value && !props.readOnly && !!report_language.value && !!selected_type.value?.translation_ai_provider_id
    )
    const sourceTabLabel = computed<string>(() =>
        report_language.value
            ? t('report_item.translation.source_tab', { language: languageName(report_language.value) })
            : t('report_item.translation.source_not_set')
    )

    // Link citations: the text attributes can cite the report's LINK values (and a CVD Report's
    // references), numbered as the texts, read in form order, first cite them.
    const attributeItemsOf = (types: readonly string[]) =>
        attribute_groups.value.flatMap((group) =>
            (group.attribute_group_items || []).filter((item) => types.includes(item.attribute_group_item?.attribute?.type))
        )
    const citingTexts = computed(() => attributeItemsOf(CITING_TYPES).flatMap((item) => (item.values || []).map((value) => value.value)))
    const reportLinks = computed(() =>
        numberLinks(
            attributeItemsOf(['LINK', 'REFERENCE']).flatMap((item) => item.values || []),
            citingTexts.value
        )
    )
    const newsItemLinks = computed(() => {
        const links = news_item_aggregates.value.flatMap((aggregate) =>
            (aggregate?.news_items || []).map((newsItem) => String(newsItem?.news_item_data?.link ?? '').trim())
        )
        return [...new Set(links.filter((link) => isHttpUrl(link)))]
    })
    provideLinkReferences(createLinkReferences(reportLinks, citingTexts, newsItemLinks))

    const verticalView = computed<boolean>({
        get: () => userStore.verticalView,
        set: (value) => userStore.setVerticalView(value)
    })

    const reportPaneId = useId()
    const reportPanes = ref<HTMLElement | null>(null)
    const paneDivider = ref<HTMLElement | null>(null)
    const { isRtl } = useLocale()
    const splitDrag = ref<{ pointerId: number; startX: number; startSplit: number; width: number; split: number } | null>(null)
    const paneSplit = computed(() => splitDrag.value?.split ?? userStore.reportPaneSplit)
    const clampPaneSplit = (value: number) => Math.min(REPORT_PANE_SPLIT_MAX, Math.max(REPORT_PANE_SPLIT_MIN, Math.round(value * 10) / 10))

    // Keep drag updates out of the card's render effect, which also renders the whole report form.
    watchEffect(() => {
        const panes = reportPanes.value
        if (!panes) return
        const divider = paneDivider.value
        if (!divider) {
            panes.style.gridTemplateColumns = ''
            return
        }
        const split = paneSplit.value
        panes.style.gridTemplateColumns = `minmax(0, ${split}fr) 8px minmax(0, ${100 - split}fr)`
        divider.setAttribute('aria-valuenow', String(split))
    })

    watch([verticalView, visible], ([splitEnabled, open]) => {
        if (!splitEnabled || !open) splitDrag.value = null
    })

    function startPaneResize(event: PointerEvent): void {
        if (event.button !== 0 || splitDrag.value) return

        const divider = event.currentTarget as HTMLElement
        const width = (divider.parentElement?.clientWidth ?? 0) - divider.offsetWidth
        if (width <= 0) return

        divider.setPointerCapture(event.pointerId)
        splitDrag.value = { pointerId: event.pointerId, startX: event.clientX, startSplit: paneSplit.value, width, split: paneSplit.value }
    }

    function movePaneResize(event: PointerEvent): void {
        const drag = splitDrag.value
        if (drag?.pointerId !== event.pointerId) return

        const delta = event.clientX - drag.startX
        const change = (delta / drag.width) * 100
        drag.split = clampPaneSplit(drag.startSplit + (isRtl.value ? -change : change))
    }

    function finishPaneResize(event: PointerEvent): void {
        if (splitDrag.value?.pointerId !== event.pointerId) return

        userStore.setReportPaneSplit(splitDrag.value.split)
        splitDrag.value = null
    }

    function cancelPaneResize(event: PointerEvent): void {
        if (splitDrag.value?.pointerId === event.pointerId) splitDrag.value = null
    }

    function resizePanesWithKeyboard(event: KeyboardEvent): void {
        if (splitDrag.value) return

        const step = isRtl.value ? -5 : 5
        switch (event.key) {
            case 'ArrowLeft':
                userStore.setReportPaneSplit(clampPaneSplit(paneSplit.value - step))
                break
            case 'ArrowRight':
                userStore.setReportPaneSplit(clampPaneSplit(paneSplit.value + step))
                break
            case 'Home':
                userStore.setReportPaneSplit(REPORT_PANE_SPLIT_MIN)
                break
            case 'End':
                userStore.setReportPaneSplit(REPORT_PANE_SPLIT_MAX)
                break
            default:
                return
        }
        event.preventDefault()
    }

    // Methods
    const initializeNewReportItem = (newsItemAggregates = []) => {
        visible.value = true
        modify.value = true
        edit.value = false
        overlay.value = false
        show_error.value = false
        error_message.value = ''
        gcve_id.value = null
        cve_status.value = null
        cvd_organization_id.value = null
        cvd_organization.value = null
        field_locks.title = false
        field_locks.title_prefix = false
        selected_type.value = null
        attribute_groups.value = []
        news_item_aggregates.value = newsItemAggregates
        remote_report_items.value = []
        report_item.id = null
        report_item.uuid = null
        report_item.title = ''
        report_item.title_prefix = ''
        report_item.report_item_type_id = null
        resetLanguages()
        selectDefaultState()
        focused_field.value = null
        field_baseline.title = report_item.title
        field_baseline.title_prefix = report_item.title_prefix
        field_baseline.state_id = report_item.state_id
        resetValidation()
        resetAutoGenerate()
        initialFormState.value = snapshotForm()
    }

    const addEmptyReportItem = () => {
        initializeNewReportItem([])
    }

    const reportSelected = () => {
        attribute_groups.value = []
        expand_group_items.value = []
        if (isCvd.value) report_language.value = CVD_LANGUAGE

        if (!selected_type.value?.attribute_groups) return

        for (let i = 0; i < selected_type.value.attribute_groups.length; i++) {
            const group: {
                id: unknown
                title: unknown
                attribute_group_items: Array<{ attribute_group_item: unknown; values: unknown[] }>
            } = {
                id: selected_type.value.attribute_groups[i].id,
                title: selected_type.value.attribute_groups[i].title,
                attribute_group_items: []
            }

            for (let j = 0; j < selected_type.value.attribute_groups[i].attribute_group_items.length; j++) {
                group.attribute_group_items.push({
                    attribute_group_item: selected_type.value.attribute_groups[i].attribute_group_items[j],
                    values: []
                })
            }

            attribute_groups.value.push(group)
            expand_group_items.value.push({
                values: Array.from(Array(group.attribute_group_items.length).keys())
            })
        }
    }

    const cancel = () => {
        if (!edit.value && hasUnsavedChanges()) {
            showCloseConfirmation.value = true
            return
        }
        closeDialog()
    }

    const confirmClose = () => {
        showCloseConfirmation.value = false
        closeDialog()
    }

    const saveAndClose = async () => {
        showCloseConfirmation.value = false
        await addReportItem()
    }

    const closeDialog = () => {
        setTimeout(() => {
            resetValidation()
            showCloseConfirmation.value = false
            visible.value = false
        }, 150)
    }

    const addReportItem = async () => {
        if (!formRef.value?.validate) return false
        const { valid } = await formRef.value.validate()
        if (!valid) {
            show_validation_error.value = true
            return false
        }

        show_validation_error.value = false
        show_error.value = false
        error_message.value = ''
        overlay.value = true

        report_item.report_item_type_id = selected_type.value.id
        report_item.news_item_aggregates = news_item_aggregates.value.map((item) => ({ id: item.id }))
        report_item.remote_report_items = remote_report_items.value.map((item) => ({ id: item.id }))

        // Collect attribute values
        report_item.attributes = []
        for (let i = 0; i < attribute_groups.value.length; i++) {
            for (let j = 0; j < attribute_groups.value[i].attribute_group_items.length; j++) {
                for (let k = 0; k < attribute_groups.value[i].attribute_group_items[j].values.length; k++) {
                    let value = attribute_groups.value[i].attribute_group_items[j].values[k].value
                    const value_description = attribute_groups.value[i].attribute_group_items[j].values[k].value_description
                    const attrType = attribute_groups.value[i].attribute_group_items[j].attribute_group_item.attribute.type

                    if (attrType === 'CPE') {
                        value = value.replaceAll('*', '%')
                    } else if (attrType === 'BOOLEAN') {
                        value = value === true ? 'true' : 'false'
                    } else if (typeof value === 'number') {
                        // A number field holds a number (v-model.number); the server stores text,
                        // and refused the whole new report over it.
                        value = String(value)
                    }

                    if (attrType !== 'ATTACHMENT') {
                        report_item.attributes.push({
                            id: -1,
                            value: value,
                            value_description: value_description,
                            attribute_group_item_id: attribute_groups.value[i].attribute_group_items[j].attribute_group_item.id
                        })
                    }
                }
            }
        }

        try {
            if (!report_item.id) {
                const response = await createNewReportItem({
                    ...report_item,
                    language: report_language.value,
                    tag_ids: report_tags.value,
                    ...(isCvd.value ? { organization_id: cvd_organization_id.value } : {})
                })
                report_item.id = response.data
            }

            const attachmentsUploaded = await uploadPendingAttachments(report_item.id)
            if (!attachmentsUploaded) {
                show_error.value = true
                overlay.value = false
                return false
            }

            overlay.value = false
            closeDialog()
            emit('data-updated')
            router.push('/analyze')
            return true
        } catch (error) {
            console.error('Error creating report item:', error)
            const reason = (error as { response?: { data?: { error?: unknown } } })?.response?.data?.error
            error_message.value = typeof reason === 'string' ? reason : ''
            show_error.value = true
            overlay.value = false
            return false
        }
    }

    const uploadPendingAttachments = async (reportItemId: number): Promise<boolean> => {
        let allUploaded = true

        for (const group of attribute_groups.value) {
            for (const attributeItem of group.attribute_group_items) {
                if (attributeItem.attribute_group_item.attribute.type !== 'ATTACHMENT') continue

                for (const value of attributeItem.values) {
                    if (!(value.file instanceof File)) continue

                    value.uploading = true
                    value.uploadError = false
                    try {
                        const response = await uploadAttachment(
                            reportItemId,
                            attributeItem.attribute_group_item.id,
                            value.file,
                            value.binary_description || ''
                        )
                        value.id = Number(response.data.attribute_id)
                        delete value.file
                        value.uploading = false
                    } catch (error) {
                        console.error('Failed to upload report attachment:', error)
                        value.uploading = false
                        value.uploadError = true
                        allUploaded = false
                    }
                }
            }
        }

        return allUploaded
    }

    const saveReportItem = (field_id: ReportField) => {
        if (!edit.value) return

        // These fields save on blur (state on change), so without comparing against what
        // was loaded, simply clicking into the title and out again re-sends this tab's
        // copy - overwriting a newer title from another user if this tab missed it.
        if (focused_field.value === field_id) {
            focused_field.value = null
        }

        if (field_baseline[field_id] === report_item[field_id]) {
            unlockReportItem(report_item.id, { field_id }).catch(() => {})
            return
        }

        const data: {
            update: boolean
            title?: string
            title_prefix?: string
            state_id?: number | string
        } = { update: true }
        if (field_id === 'title') {
            data.title = report_item.title
        } else if (field_id === 'title_prefix') {
            data.title_prefix = report_item.title_prefix
        } else if (field_id === 'state_id') {
            data.state_id = report_item.state_id
        }

        field_baseline[field_id] = report_item[field_id]
        updateReportItem(report_item.id, data).catch(() => {})
        unlockReportItem(report_item.id, { field_id }).catch(() => {})
    }

    const resetValidation = () => {
        show_validation_error.value = false
        if (formRef.value?.resetValidation) {
            formRef.value.resetValidation()
        }
    }

    const getLockedStyle = (field_id) => {
        return field_locks[field_id] === true ? 'locked-style' : ''
    }

    /**
     * Whether a lock reported by the backend belongs to somebody else. Our own locks are
     * skipped - reopening a report item we are still editing must not disable its fields.
     */
    const lockedByOthers = (lock?: { user_id?: number } | null): boolean => {
        return !!lock && lock.user_id !== getUserId()
    }

    const onFocus = (field_id) => {
        focused_field.value = field_id
        field_baseline[field_id] = report_item[field_id]
        if (edit.value === true) {
            lockReportItem(report_item.id, { field_id }).catch(() => {})
        }
    }

    /**
     * Apply a value another user just saved, unless the local user is typing into that
     * very field with unsaved changes - in that case their text stays and their own save
     * decides what happens.
     */
    const applyRemoteField = (field_id: ReportField, value: unknown) => {
        if (focused_field.value === field_id && field_baseline[field_id] !== report_item[field_id]) {
            return
        }
        report_item[field_id] = value
        field_baseline[field_id] = value
    }

    const onKeyUp = (field_id) => {
        if (edit.value === true) {
            clearTimeout(key_timeout.value)
            key_timeout.value = setTimeout(() => {
                holdLockReportItem(report_item.id, { field_id }).catch(() => {})
            }, 1000)
        }
    }

    const attributeValuesFromData = (groupItem, data, locksData) => {
        const values: any[] = []
        const attributeType = groupItem.attribute.type

        for (const attribute of data.attributes || []) {
            if (attribute.attribute_group_item_id !== groupItem.id) continue

            let value = attribute.value
            if (attributeType === 'CPE') {
                value = value.replaceAll('%', '*')
            } else if (attributeType === 'BOOLEAN') {
                value = value === 'true'
            }

            values.push({
                id: attribute.id,
                index: values.length,
                value,
                value_description: attribute.value_description,
                binary_mime_type: attribute.binary_mime_type,
                binary_size: attribute.binary_size,
                binary_description: attribute.binary_description,
                last_updated: attribute.last_updated,
                user: attribute.user,
                version: attribute.version ?? 1,
                locked: lockedByOthers(locksData[attribute.id]),
                remote: false,
                translations: attribute.translations ?? {}
            })
        }

        for (const remoteItem of data.remote_report_items || []) {
            for (const attribute of remoteItem.attributes || []) {
                if (attribute.attribute_group_item_title !== groupItem.title) continue

                let value = attribute.value
                if (attributeType === 'CPE') {
                    value = value.replaceAll('%', '*')
                } else if (attributeType === 'BOOLEAN') {
                    value = value === 'true'
                }

                values.push({
                    id: attribute.id,
                    index: values.length,
                    value,
                    value_description: attribute.value_description,
                    last_updated: attribute.last_updated,
                    binary_mime_type: attribute.binary_mime_type,
                    binary_size: attribute.binary_size,
                    binary_description: attribute.binary_description,
                    user: { name: remoteItem.remote_user },
                    remote_report_item_id: remoteItem.id,
                    locked: false,
                    remote: true
                })
            }
        }

        return values
    }

    const showDetail = async (report_item_data, rebuild = true) => {
        const writeMark = attributeWriteMark()
        try {
            const [response, locksResponse] = await Promise.all([getReportItem(report_item_data.id), getReportItemLocks(report_item_data.id)])

            const data = response.data
            const locks_data = locksResponse.data

            // A background refresh must not switch the dialog to another report.
            if (!rebuild && data.id !== report_item.id) return
            // Nor show what it read before a write that began meanwhile: it tries again later.
            if (!rebuild && (resyncWouldInterrupt() || attributeWritesSince(writeMark))) {
                resync_timer.value = setTimeout(requestResync, 3000)
                return
            }

            // Rebuild when explicitly requested or when the report type changed.
            const rebuildForm = rebuild || data.report_item_type_id !== report_item.report_item_type_id

            if (rebuildForm) {
                initialFormState.value = null
                resetAutoGenerate()

                selected_type.value = null
                attribute_groups.value = []

                report_item.id = data.id
                report_item.uuid = data.uuid
                report_item.title = data.title
                report_item.title_prefix = data.title_prefix
                report_item.state_id = data.state_id
                report_item.report_item_type_id = data.report_item_type_id

                focused_field.value = null

                field_baseline.title = data.title
                field_baseline.title_prefix = data.title_prefix
                field_baseline.state_id = data.state_id
            } else {
                // Refresh report metadata without rebuilding the form.
                report_item.uuid = data.uuid

                applyRemoteField('title', data.title)
                applyRemoteField('title_prefix', data.title_prefix)
                applyRemoteField('state_id', data.state_id)
            }

            gcve_id.value = data.gcve_id ?? null
            cve_status.value = data.cve_status ?? null
            cvd_organization_id.value = data.organization_id ?? null
            cvd_organization.value = data.cvd_organization ?? null
            // Saved as soon as they change, so a refresh takes them as they are.
            report_language.value = data.language ?? null
            translations.value = data.translations ?? {}
            report_tags.value = data.tags ?? []

            edit.value = true
            overlay.value = false
            show_error.value = false

            // Preserve the current mode during resync unless explicitly supplied.
            modify.value = report_item_data.modify !== undefined ? report_item_data.modify : rebuildForm ? true : modify.value

            field_locks.title = lockedByOthers(locks_data.title)
            field_locks.title_prefix = lockedByOthers(locks_data.title_prefix)
            report_locks.value = locks_data || {}

            // Refresh related data while preserving array identity during resync.
            if (rebuildForm) {
                news_item_aggregates.value = data.news_item_aggregates || []
                remote_report_items.value = data.remote_report_items || []
            } else {
                news_item_aggregates.value.splice(0, news_item_aggregates.value.length, ...(data.news_item_aggregates || []))

                remote_report_items.value.splice(0, remote_report_items.value.length, ...(data.remote_report_items || []))
            }

            if (!report_types.value || !report_types.value.length) {
                await loadReportTypes()
            }

            const matchingType = report_types.value.find((type) => type.id === data.report_item_type_id)

            if (matchingType && (rebuildForm || selected_type.value?.id !== matchingType.id)) {
                selected_type.value = matchingType
            }

            if (rebuildForm && selected_type.value) {
                expand_group_items.value = selected_type.value.attribute_groups.map((group) => ({
                    values: Array.from(Array(group.attribute_group_items.length).keys())
                }))
            }

            visible.value = true

            const refreshedGroups: any[] = []

            for (const groupDefinition of selected_type.value?.attribute_groups || []) {
                const currentGroup = rebuildForm ? undefined : attribute_groups.value.find((group) => group.id === groupDefinition.id)

                const group = currentGroup || {
                    id: groupDefinition.id,
                    title: groupDefinition.title,
                    attribute_group_items: []
                }

                group.title = groupDefinition.title

                const refreshedItems = groupDefinition.attribute_group_items.map((groupItem) => {
                    const currentItem = currentGroup?.attribute_group_items.find((item) => item.attribute_group_item.id === groupItem.id)

                    const values = attributeValuesFromData(groupItem, data, locks_data)

                    if (currentItem) {
                        // Preserve the existing item and values array.
                        // Attribute definitions are fixed, so no identity merge
                        // is required for individual value objects.
                        currentItem.attribute_group_item = groupItem

                        currentItem.values.splice(0, currentItem.values.length, ...values)

                        return currentItem
                    }

                    return {
                        attribute_group_item: groupItem,
                        values
                    }
                })

                // Preserve the group's attribute_group_items array.
                group.attribute_group_items.splice(0, group.attribute_group_items.length, ...refreshedItems)

                refreshedGroups.push(group)
            }

            // Preserve the top-level attribute_groups array.
            attribute_groups.value.splice(0, attribute_groups.value.length, ...refreshedGroups)

            if (active_language.value !== 'source' && !variantLanguages.value.includes(active_language.value)) {
                active_language.value = 'source'
            }
            // The language tab re-syncs in place; a name being edited there is kept.
            translation_revision.value++
        } catch (error) {
            console.error('Error loading report item detail:', error)
            show_error.value = true
        }
    }

    const updateRemoteAttributes = () => {
        for (let i = 0; i < attribute_groups.value.length; i++) {
            for (let j = 0; j < attribute_groups.value[i].attribute_group_items.length; j++) {
                // Remove existing remote attributes
                for (let k = attribute_groups.value[i].attribute_group_items[j].values.length - 1; k >= 0; k--) {
                    if (attribute_groups.value[i].attribute_group_items[j].values[k].remote === true) {
                        attribute_groups.value[i].attribute_group_items[j].values.splice(k, 1)
                    }
                }

                // Add new remote attributes
                for (let l = 0; l < remote_report_items.value.length; l++) {
                    for (let k = 0; k < remote_report_items.value[l].attributes.length; k++) {
                        if (
                            remote_report_items.value[l].attributes[k].attribute_group_item_title ===
                            attribute_groups.value[i].attribute_group_items[j].attribute_group_item.title
                        ) {
                            let value = remote_report_items.value[l].attributes[k].value
                            const attrType = attribute_groups.value[i].attribute_group_items[j].attribute_group_item.attribute.type

                            if (attrType === 'CPE') {
                                value = value.replaceAll('%', '*')
                            } else if (attrType === 'BOOLEAN') {
                                value = value === 'true'
                            }

                            attribute_groups.value[i].attribute_group_items[j].values.push({
                                id: remote_report_items.value[l].attributes[k].id,
                                index: attribute_groups.value[i].attribute_group_items[j].values.length,
                                value: value,
                                value_description: remote_report_items.value[l].attributes[k].value_description,
                                last_updated: remote_report_items.value[l].attributes[k].last_updated,
                                binary_mime_type: remote_report_items.value[l].attributes[k].binary_mime_type,
                                binary_size: remote_report_items.value[l].attributes[k].binary_size,
                                binary_description: remote_report_items.value[l].attributes[k].binary_description,
                                user: { name: remote_report_items.value[l].remote_user },
                                locked: false,
                                remote: true
                            })
                        }
                    }
                }
            }
        }
    }

    // ---- languages ---------------------------------------------------------------------
    // A new report: written in the user's default language unless they pick another one.
    const resetLanguages = () => {
        report_language.value = defaultContentLanguage.value
        translations.value = {}
        report_tags.value = []
        active_language.value = 'source'
        report_locks.value = {}
        translation_job.running = false
        translation_job.done = 0
        translation_job.total = 0
    }

    const notifyServerError = (error: unknown) => {
        // Core names the reason (no provider, the provider's TLP limit, a language in use ...).
        const message = (error as AxiosError<{ error?: string }>)?.response?.data?.error
        window.dispatchEvent(
            new CustomEvent('notification', {
                detail: message ? { type: 'error', message } : { type: 'error', loc: 'common.error_saving' }
            })
        )
    }

    // Put translations fetched from the server in place: names here, values on each value.
    const applyTranslations = (data: TranslationsJson) => {
        translations.value = data.translations ?? {}
        for (const group of attribute_groups.value) {
            for (const item of group.attribute_group_items) {
                for (const value of item.values) {
                    if (value.remote) continue
                    value.translations = data.attributes?.[String(value.id)] ?? {}
                }
            }
        }
        translation_revision.value++
    }

    const refreshTranslations = async () => {
        if (!report_item.id) return
        try {
            const response = await getReportItem(report_item.id)
            report_language.value = response.data.language ?? null
            const attributes: TranslationsJson['attributes'] = {}
            for (const attribute of response.data.attributes ?? []) {
                attributes[String(attribute.id)] = attribute.translations ?? {}
            }
            applyTranslations({ translations: response.data.translations ?? {}, attributes })
        } catch (error) {
            console.error('Error refreshing translations:', error)
        }
    }

    // A saved report stores its tags right away; a new one sends them when it is created.
    const changeTags = async (tagIds: number[]) => {
        const previous = report_tags.value
        report_tags.value = tagIds
        if (!report_item.id) return
        try {
            const response = await setReportItemTags(report_item.id, tagIds)
            report_tags.value = response.data?.tags ?? tagIds
        } catch (error) {
            report_tags.value = previous
            notifyServerError(error)
        }
    }

    const changeSourceLanguage = async (language: string | null) => {
        if (!language || language === report_language.value) return
        if (!report_item.id) {
            // Not saved yet: the language goes with the new report.
            report_language.value = language
            return
        }
        const previous = report_language.value
        report_language.value = language
        try {
            await updateReportItem(report_item.id, { update: true, source_language: language })
        } catch (error) {
            report_language.value = previous
            notifyServerError(error)
        }
    }

    const translateLanguages = async (languages: string[]) => {
        if (!report_item.id || translation_job.running) return
        try {
            const response = await translateReportItem(report_item.id, { languages })
            if (response.status === 202) {
                translation_job.running = true
                translation_job.done = 0
                translation_job.total = languages.length
            }
        } catch (error) {
            notifyServerError(error)
        }
    }

    type TranslationProgress = {
        report_item_id?: number
        done?: number
        total?: number
    }

    const translationProgressEvent = (event: Event) => {
        const data = (event as CustomEvent<TranslationProgress>).detail
        if (!edit.value || data?.report_item_id !== report_item.id) return
        translation_job.running = true
        translation_job.done = data.done ?? translation_job.done
        translation_job.total = data.total ?? translation_job.total
    }

    type TranslationResult = { failed?: Record<string, string>; skipped_locked?: string[]; skipped_manual?: string[] }

    // A background translation finished (the event names no user): refill and say how it went.
    const translationFinished = (results: TranslationResult[] | undefined) => {
        translation_job.running = false
        if (!results) return
        const failed = results.reduce((count, result) => count + Object.keys(result.failed ?? {}).length, 0)
        const skipped = results.reduce((count, result) => count + (result.skipped_locked?.length ?? 0), 0)
        if (failed > 0 || skipped > 0) {
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'warning', loc: 'report_item.translation.finished_with_problems', params: { failed, skipped } }
                })
            )
        } else {
            window.dispatchEvent(new CustomEvent('notification', { detail: { type: 'success', loc: 'report_item.translation.finished' } }))
        }
    }

    const updateNewsItemAggregates = (items) => {
        news_item_aggregates.value = Array.isArray(items) ? [...items] : []
    }

    // Two neighbouring compact attributes (dates, CVE, CWE) share a row; one on its own does not.
    const halfWidthItems = computed(() => halfWidthItemIds(attribute_groups.value))
    const isHalfWidth = (attributeItem) => halfWidthItems.value.has(attributeItem?.attribute_group_item?.id)

    // Required fields (min occurrence 1 or more) without the values they need, in form order.
    const missingRequired = computed(() => emptyRequiredFields(attribute_groups.value))
    const missingRequiredIds = computed(() => new Set(missingRequired.value.map((field) => field.id)))
    const scrollToField = (fieldId) => {
        document.querySelector(`[data-field-id="${fieldId}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    }

    // Label-only attributes hold no values, so the panel shows its title and nothing else.
    const isLabelOnlyAttribute = (attributeItem) => {
        return isLabelOnly(attributeItem?.attribute_group_item)
    }

    // AI generation
    const autoGenerate = async (attribute_group_item_id) => {
        if (!autoGenerateIcon[attribute_group_item_id]) {
            autoGenerateIcon[attribute_group_item_id] = 'mdi-creation'
        }
        if (autoGenerateIcon[attribute_group_item_id] && autoGenerateIcon[attribute_group_item_id].startsWith('mdi-timer-sand')) {
            return
        }

        setAutoGenerateIcon(attribute_group_item_id, 'wait')
        const news_item_aggregate_ids = news_item_aggregates.value.map((item) => item.id)

        try {
            const response = await aiGenerate(attribute_group_item_id, news_item_aggregate_ids, aiContext())
            if (response.data.message) {
                if (setAttributeGroupItemValue(attribute_group_item_id, response.data.message)) {
                    setAutoGenerateIcon(attribute_group_item_id, '')
                    return
                }
            } else {
                setAttributeGroupItemValue(attribute_group_item_id, JSON.stringify(response.data))
            }
            setAutoGenerateIcon(attribute_group_item_id, 'error')
        } catch (error) {
            const axiosError = error as AxiosError
            const fallbackMessage = error instanceof Error ? error.message : t('error.server_error')
            setAttributeGroupItemValue(attribute_group_item_id, JSON.stringify(axiosError.response?.data ?? fallbackMessage))
            setAutoGenerateIcon(attribute_group_item_id, 'error')
        }
    }

    // What core needs to apply the AI provider's TLP limit: the saved report, or for one still
    // being written the values of its TLP fields (nothing when its type has none).
    const aiContext = (): { report_item_id?: number; tlp?: string[] } => {
        if (edit.value && report_item.id) return { report_item_id: report_item.id }
        const tlpItems = attribute_groups.value.flatMap((group) =>
            group.attribute_group_items.filter((item) => item.attribute_group_item?.attribute?.type === 'TLP')
        )
        if (tlpItems.length === 0) return {}
        return { tlp: tlpItems.flatMap((item) => item.values.map((value) => String(value.value ?? ''))) }
    }

    const setAttributeGroupItemValue = (attribute_group_item_id, value) => {
        for (let i = 0; i < attribute_groups.value.length; i++) {
            for (let j = 0; j < attribute_groups.value[i].attribute_group_items.length; j++) {
                const item = attribute_groups.value[i].attribute_group_items[j]
                if (item.attribute_group_item.id === attribute_group_item_id) {
                    if (item.values.length > 0) {
                        item.values[0].value = value
                    }
                    return true
                }
            }
        }
        return false
    }

    const setAutoGenerateIcon = (attribute_group_item_id, state) => {
        if (autoGenerateIconTimer[attribute_group_item_id]) {
            const timer = autoGenerateIconTimer[attribute_group_item_id]
            if (timer) {
                clearTimeout(timer)
            }
            autoGenerateIconTimer[attribute_group_item_id] = null
        }
        if (state === 'wait') {
            const ico = autoGenerateIcon[attribute_group_item_id]
            if (ico === 'mdi-timer-sand') {
                autoGenerateIcon[attribute_group_item_id] = 'mdi-timer-sand-complete'
            } else if (ico === 'mdi-timer-sand-complete') {
                autoGenerateIcon[attribute_group_item_id] = 'mdi-timer-sand-paused'
            } else {
                autoGenerateIcon[attribute_group_item_id] = 'mdi-timer-sand'
            }
            autoGenerateIconTimer[attribute_group_item_id] = setTimeout(() => {
                setAutoGenerateIcon(attribute_group_item_id, state)
            }, 500)
        } else if (state === 'error') {
            autoGenerateIcon[attribute_group_item_id] = 'mdi-exclamation-thick'
        } else {
            autoGenerateIcon[attribute_group_item_id] = 'mdi-creation'
        }
    }

    const resetAutoGenerate = () => {
        Object.keys(autoGenerateIcon).forEach((key) => delete autoGenerateIcon[key])
        Object.keys(autoGenerateIconTimer).forEach((key) => {
            const timer = autoGenerateIconTimer[key]
            if (timer) {
                clearTimeout(timer)
            }
            delete autoGenerateIconTimer[key]
        })
    }

    const loadAvailableStates = async () => {
        try {
            const response = await getEntityTypeStates('report_item')
            available_states.value = response.data.states || []
        } catch (error) {
            console.error('Failed to load available states for REPORT:', error)
            available_states.value = []
        }
    }

    const selectDefaultState = () => {
        if (!available_states.value || !available_states.value.length) return
        const defaultState = available_states.value.find((state) => state.is_default)
        if (defaultState) {
            report_item.state_id = defaultState.id
        }
    }

    // A report type that is switched off is not offered for a new report; one already written keeps it.
    const enabledReportTypes = computed(() => report_types.value.filter((type) => type.enabled !== false))

    type CveResponse = { data?: { cve_status?: CveStatus | null } }
    type ApiErrorResponse = { response?: { data?: { error?: string } } }
    const notifyCveError = (error: unknown): void => {
        const message = (error as ApiErrorResponse)?.response?.data?.error
        const detail = message ? { type: 'error', message } : { type: 'error', loc: 'gna.cve.failed' }
        window.dispatchEvent(new CustomEvent('notification', { detail }))
    }

    // Reserve a CVE ID now (to share it before disclosure); it lands in the report's CVE field.
    const reserveCve = async (): Promise<void> => {
        if (!report_item.id) return
        cve_busy.value = true
        try {
            const response = (await reserveCveId(report_item.id)) as CveResponse
            cve_status.value = response.data?.cve_status ?? null
            await showDetail({ id: report_item.id }, false)
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'success', loc: 'gna.cve.reserved', params: { id: cve_status.value?.cve_id ?? '' } }
                })
            )
        } catch (error) {
            notifyCveError(error)
        } finally {
            cve_busy.value = false
        }
    }

    const openRejectCve = (): void => {
        reject_cve_reason.value = ''
        reject_cve_dialog.value = true
    }

    // Reject the CVE ID at CVE Services, with the reason given; the CVE field is freed.
    const rejectCve = async (): Promise<void> => {
        if (!report_item.id || !reject_cve_reason.value.trim()) return
        cve_busy.value = true
        try {
            const response = (await rejectCveId(report_item.id, reject_cve_reason.value.trim())) as CveResponse
            cve_status.value = response.data?.cve_status ?? null
            reject_cve_dialog.value = false
            await showDetail({ id: report_item.id }, false)
            window.dispatchEvent(new CustomEvent('notification', { detail: { type: 'success', loc: 'gna.cve.rejected' } }))
        } catch (error) {
            notifyCveError(error)
        } finally {
            cve_busy.value = false
        }
    }

    // Filling a CVD Report from a CVE's published record (core's managers.cve_import): a field that
    // holds something stays as it is. A report being written is filled here, a saved one by core.
    const CVE_ID_PATTERN = /^CVE-[0-9]{4}-[0-9]{4,19}$/i
    const CVE_FIELD_KEY = 'cve'
    // Values of these types carry a citation key in value_description.
    const LINK_ATTRIBUTE_TYPES = new Set(['LINK', 'REFERENCE'])
    type ImportedValue = { value: string; value_description: string | null }
    type CvdImport = { cve_id: string; title: string | null; fields: Record<string, ImportedValue[]>; skipped: string[] }
    type CvdFillResult = { filled: string[]; kept: string[]; skipped: string[] }
    type FormValue = { id?: number; index?: number; value?: unknown; value_description?: unknown; remote?: boolean; [key: string]: unknown }
    const cvd_fill_dialog = ref(false)
    const cvd_fill_cve = ref('')
    const cvd_fill_busy = ref(false)
    // The key a CVD field is known by (shared.gcve's CvdField.key).
    const fieldKey = (title: unknown): string =>
        String(title ?? '')
            .toLowerCase()
            .replaceAll(' ', '_')
    const ownValues = (item: { values: FormValue[] }): FormValue[] => item.values.filter((value) => value.remote !== true)
    // The CVE the report's CVE field holds; a report holding one is filled from that one.
    const cvdFieldCve = computed<string>(() => {
        for (const group of attribute_groups.value) {
            for (const item of group.attribute_group_items) {
                if (fieldKey(item.attribute_group_item.title) !== CVE_FIELD_KEY) continue
                const held = ownValues(item).find((value) => String(value.value ?? '').trim())
                if (held) return String(held.value).trim()
            }
        }
        return ''
    })
    const canFillFromCve = computed<boolean>(() => isCvd.value && canModify.value && !props.readOnly)

    // Fields only the GCVE record carries (its x_gcve): shown when the report's organization has a
    // GNA, marked as GCVE-only; a CVE record has no such fields of its own.
    const GCVE_ONLY_FIELDS = new Set(['record_type', 'related_records'])
    // The name of the record format, not a word to translate.
    const GCVE_LABEL = 'GCVE'
    const cvdTarget = computed<CvdOrganization | null>(() =>
        edit.value
            ? cvd_organization.value
            : (cvdOrganizations.value.find((organization) => organization.id === cvd_organization_id.value) ?? null)
    )
    const cvdPublishesGcve = computed<boolean>(() => cvdTarget.value?.gna_configured ?? true)
    const isGcveOnlyField = (item: { attribute_group_item: { title?: unknown } }): boolean =>
        isCvd.value && GCVE_ONLY_FIELDS.has(fieldKey(item.attribute_group_item.title))
    // The record type also decides whether the report can be a CVE record (an advisory only). While
    // it says something else it stays in sight, or nothing would tell an organization without a GNA
    // what stands in the way of its CVE ID.
    const blocksCveRecord = (item: { attribute_group_item: { title?: unknown } }): boolean =>
        fieldKey(item.attribute_group_item.title) === 'record_type' && cvdFormRecordType() !== CVE_RECORD_TYPE
    const hiddenCvdField = (item: { attribute_group_item: { title?: unknown } }): boolean =>
        isGcveOnlyField(item) && !cvdPublishesGcve.value && !blocksCveRecord(item)
    const cvdFillCveValid = computed<boolean>(() => CVE_ID_PATTERN.test(cvd_fill_cve.value.trim()))
    const openCvdFill = (): void => {
        cvd_fill_cve.value = cvdFieldCve.value
        cvd_fill_dialog.value = true
    }

    // The citation keys the report's links already use, so a new reference gets one of its own.
    const takenLinkKeys = (): string[] =>
        attribute_groups.value.flatMap((group) =>
            group.attribute_group_items
                .filter((item: any) => LINK_ATTRIBUTE_TYPES.has(item.attribute_group_item.attribute?.type))
                .flatMap((item: any) => item.values.map((value: FormValue) => String(value.value_description ?? '')).filter(Boolean))
        )

    // A report being written: its empty fields take the record's values, in the empty values they
    // start with first, then in new ones; an empty title takes the record's.
    const fillLocally = (imported: CvdImport): CvdFillResult => {
        const filled: string[] = []
        const kept: string[] = []
        for (const group of attribute_groups.value) {
            for (const item of group.attribute_group_items) {
                const definition = item.attribute_group_item
                const incoming = imported.fields[fieldKey(definition.title)]
                if (!incoming?.length) continue
                const type = definition.attribute?.type
                const own = ownValues(item)
                if (own.some((value) => hasContent(value as never, type))) {
                    kept.push(definition.title)
                    continue
                }
                const empty = [...own]
                for (const entry of incoming) {
                    const isLink = LINK_ATTRIBUTE_TYPES.has(type)
                    const target = empty.shift()
                    if (target) {
                        target.value = entry.value
                        target.value_description = entry.value_description ?? (isLink ? target.value_description : '') ?? ''
                    } else {
                        item.values.push({
                            id: -1,
                            index: item.values.length,
                            value: entry.value,
                            value_description: entry.value_description ?? (isLink ? generateLinkKey(takenLinkKeys()) : ''),
                            user: null
                        })
                    }
                }
                filled.push(definition.title)
            }
        }
        if (imported.title && !String(report_item.title ?? '').trim()) {
            report_item.title = imported.title
            // The title is a field like the others: filled, it is listed (core lists it too).
            filled.unshift(t('report_item.title'))
        }
        return { filled, kept, skipped: imported.skipped ?? [] }
    }

    const notifyFilled = (cveId: string, result: CvdFillResult): void => {
        const params = { cve: cveId, filled: result.filled.length, kept: result.kept.length, skipped: result.skipped.length }
        const loc = !result.filled.length
            ? 'report_item.cvd_fill.nothing'
            : result.skipped.length
              ? 'report_item.cvd_fill.done_skipped'
              : 'report_item.cvd_fill.done'
        const type = result.filled.length ? (result.skipped.length ? 'warning' : 'success') : 'info'
        window.dispatchEvent(new CustomEvent('notification', { detail: { type, loc, params } }))
    }

    const fillFromCve = async (): Promise<void> => {
        if (!cvdFillCveValid.value || cvd_fill_busy.value) return
        const cveId = cvd_fill_cve.value.trim().toUpperCase()
        cvd_fill_busy.value = true
        try {
            if (edit.value && report_item.id) {
                const response = (await fillCvdFromCve(report_item.id, cveId)) as { data: CvdFillResult }
                cvd_fill_dialog.value = false
                // Confirmed with Enter, the focus is still in the dialog's own field while it closes,
                // and a reload waits for a focused field to be left (resyncWouldInterrupt): the form
                // then showed nothing new for three seconds. That field is done with.
                const focused = document.activeElement
                if (focused instanceof HTMLElement) focused.blur()
                await showDetail({ id: report_item.id }, false)
                notifyFilled(cveId, response.data)
            } else {
                const response = (await getCveRecordCvd(cveId)) as { data: CvdImport }
                cvd_fill_dialog.value = false
                notifyFilled(cveId, fillLocally(response.data))
            }
        } catch (error) {
            const message = (error as ApiErrorResponse)?.response?.data?.error
            const detail = message ? { type: 'error', message } : { type: 'error', loc: 'report_item.cvd_fill.failed' }
            window.dispatchEvent(new CustomEvent('notification', { detail }))
        } finally {
            cvd_fill_busy.value = false
        }
    }

    const copyGcveId = async () => {
        if (!gcve_id.value) return
        try {
            await navigator.clipboard.writeText(gcve_id.value)
            window.dispatchEvent(new CustomEvent('notification', { detail: { type: 'success', loc: 'gna.gcve_id_copied' } }))
        } catch (error) {
            console.error('Could not copy the GCVE identifier:', error)
        }
    }

    const loadReportTypes = async () => {
        await analyzeStore.loadReportItemTypes({ search: '' })
        const types = analyzeStore.getReportItemTypes
        report_types.value = types?.items || []
    }

    const snapshotForm = () => {
        return JSON.stringify({
            report_item: { ...report_item },
            selected_type: selected_type.value,
            news_item_aggregates: news_item_aggregates.value,
            remote_report_items: remote_report_items.value
        })
    }

    const hasUnsavedChanges = () => {
        if (initialFormState.value !== null) {
            return snapshotForm() !== initialFormState.value
        }
        return false
    }

    // SSE event handlers for collaborative editing
    const reportItemLocked = (data) => {
        if (edit.value === true && report_item.id === data.report_item_id) {
            if (data.user_id !== getUserId()) {
                field_locks[data.field_id] = true
            }
        }
    }

    const reportItemUnlocked = (data) => {
        if (edit.value === true && report_item.id === data.report_item_id) {
            if (data.user_id !== getUserId()) {
                field_locks[data.field_id] = false
            }
        }
    }

    const reportItemUpdated = async (data_info) => {
        if (edit.value === true && report_item.id === data_info.report_item_id) {
            if (data_info.translated) {
                // AI translations were stored. A background job's event names no user.
                if (data_info.user_id === undefined) translationFinished(data_info.results)
                if (data_info.user_id !== getUserId()) await refreshTranslations()
                return
            }
            if (data_info.tags !== undefined) {
                if (data_info.user_id !== getUserId()) report_tags.value = data_info.tags
                return
            }
            // Translated fields are kept up to date by the language tab itself.
            if (data_info.language) return
            if (data_info.user_id !== getUserId()) {
                if (data_info.source_language !== undefined) {
                    await refreshTranslations()
                    return
                }
                try {
                    const response = await getReportItemData(report_item.id, data_info)
                    const data = response.data
                    // Attribute values are applied by useAttributes, which knows the per-type
                    // value conversions and leaves a field alone while the user types in it.
                    if (data.title !== undefined) {
                        applyRemoteField('title', data.title)
                    } else if (data.title_prefix !== undefined) {
                        applyRemoteField('title_prefix', data.title_prefix)
                    } else if (data.state_id !== undefined) {
                        applyRemoteField('state_id', data.state_id)
                    }
                } catch (error) {
                    console.error('Error updating report item from SSE:', error)
                }
            }
        }
    }

    const reportItemLockedEvent = (event) => {
        reportItemLocked(event.detail)
    }

    const reportItemUnlockedEvent = (event) => {
        reportItemUnlocked(event.detail)
    }

    const reportItemUpdatedEvent = (event) => {
        reportItemUpdated(event.detail)
    }

    const conflictText = (value: unknown): string => {
        if (value === null || value === undefined || value === '') {
            return t('report_item.conflict.empty')
        }
        if (typeof value === 'boolean') {
            return value ? t('common.yes') : t('common.no')
        }
        return String(value)
    }

    const conflictUser = computed<string>(() => conflict.value?.user || t('report_item.conflict.unknown_user'))

    const conflictTimeDisplay = computed<{ text: string; direction: 'ltr' | 'auto' } | null>(() => {
        const rawValue = conflict.value?.lastUpdated
        if (!rawValue) return null

        const formattedValue = formatDateTime(rawValue)
        return formattedValue ? { text: formattedValue, direction: 'auto' } : { text: rawValue, direction: 'auto' }
    })

    const showNextConflict = () => {
        const next = conflictQueue.shift() ?? null
        conflict.value = next
        showConflict.value = next !== null
    }

    const reportItemConflictEvent = (event: Event) => {
        const detail = (event as CustomEvent<ConflictDetail>).detail
        if (!detail || detail.reportItemId !== report_item.id) return
        // A newer refusal of the same value replaces the one still waiting.
        const waiting = conflictQueue.findIndex((queued) => queued.attributeId === detail.attributeId)
        if (waiting !== -1) {
            conflictQueue.splice(waiting, 1, detail)
        } else if (conflict.value && conflict.value.attributeId === detail.attributeId) {
            conflict.value = detail
        } else {
            conflictQueue.push(detail)
        }
        if (!conflict.value) showNextConflict()
    }

    const resolveConflict = async (choice: 'mine' | 'theirs') => {
        const pending = conflict.value
        showNextConflict()
        if (!pending) return

        if (choice === 'mine') {
            await pending.keepMine()
        } else {
            pending.takeTheirs()
        }
    }

    /**
     * Re-read the open report item after the live stream was down: updates published in the
     * meantime are not replayed, so without this the dialog would keep showing stale values
     * and save them back over newer ones. Deferred while a field is focused, or a value is still
     * being added, saved or removed, so the refresh neither overwrites text that is still being
     * edited nor shows a value from before a write it then lists twice or brings back.
     */
    const resyncWouldInterrupt = (): boolean => {
        const active = document.activeElement as HTMLElement | null
        const isEditingField = !!active && (active.tagName === 'INPUT' || active.tagName === 'TEXTAREA' || active.isContentEditable)
        // Reloading would also invalidate the value a pending conflict is about, so wait for
        // the user to finish typing or to resolve the conflict first.
        return isEditingField || showConflict.value || attributeWritesPending()
    }

    const requestResync = () => {
        if (resync_timer.value) {
            clearTimeout(resync_timer.value)
            resync_timer.value = null
        }

        if (!visible.value || !edit.value || !report_item.id) return

        if (resyncWouldInterrupt()) {
            resync_timer.value = setTimeout(requestResync, 3000)
            return
        }
        showDetail({ id: report_item.id, modify: modify.value }, false)
    }

    // Watchers
    watch(visible, (val) => {
        if (val) {
            document.documentElement.style.overflow = 'hidden'
        } else {
            document.documentElement.style.overflow = 'auto'
        }
    })

    // Lifecycle
    onMounted(async () => {
        loadAvailableStates()
        void tagsStore.load('report_item')
        await loadReportTypes()

        window.addEventListener('report-item-locked', reportItemLockedEvent)
        window.addEventListener('report-item-unlocked', reportItemUnlockedEvent)
        window.addEventListener('report-item-updated', reportItemUpdatedEvent)
        window.addEventListener('report-item-conflict', reportItemConflictEvent)
        window.addEventListener('report-item-translation-progress', translationProgressEvent)
        window.addEventListener('sse-resync', requestResync)
    })

    onUnmounted(() => {
        if (resync_timer.value) {
            clearTimeout(resync_timer.value)
            resync_timer.value = null
        }
        window.removeEventListener('report-item-locked', reportItemLockedEvent)
        window.removeEventListener('report-item-unlocked', reportItemUnlockedEvent)
        window.removeEventListener('report-item-updated', reportItemUpdatedEvent)
        window.removeEventListener('report-item-conflict', reportItemConflictEvent)
        window.removeEventListener('report-item-translation-progress', translationProgressEvent)
        window.removeEventListener('sse-resync', requestResync)
    })

    // Expose for parent components
    defineExpose({
        openDialog: (newsItemAggregates) => {
            initializeNewReportItem(newsItemAggregates || [])
        },
        showDetail,
        initializeNewReportItem
    })
</script>

<style scoped>
    .report-toolbar__controls {
        display: flex;
        align-items: center;
        gap: 16px;
        margin-inline-end: 16px;
    }

    .report-toolbar__language {
        width: clamp(120px, 18vw, 220px);
    }

    .report-toolbar__state {
        width: clamp(224px, 20vw, 260px);
    }

    @media (max-width: 680px) {
        .report-toolbar :deep(.v-toolbar__content) {
            height: auto !important;
            flex-wrap: wrap;
            row-gap: 4px;
            padding-block: 4px 8px;
        }

        .report-toolbar__controls {
            flex: 1 1 100%;
            flex-wrap: wrap;
            justify-content: flex-end;
            gap: 8px;
            margin-inline: 8px;
        }
    }

    .report-panes {
        display: grid;
        grid-template-columns: minmax(0, 1fr);
        grid-template-rows: minmax(0, 1fr);
        flex: 1 1 0;
        min-height: 0;
    }

    .report-panes__form {
        overflow: auto;
    }

    .report-panes__divider {
        --divider-inset: 16px;
        --divider-grip-height: 32px;
        --divider-line: linear-gradient(rgba(var(--v-theme-on-surface), 0.22) 0 0);
        display: grid;
        place-items: center;
        cursor: ew-resize;
        touch-action: none;
        user-select: none;
        background-image: var(--divider-line), var(--divider-line);
        background-position:
            center top var(--divider-inset),
            center bottom var(--divider-inset);
        background-size: 1px max(0px, calc(50% - var(--divider-grip-height) / 2 - 2 * var(--divider-inset)));
        background-repeat: no-repeat;
    }

    .report-panes__divider::before {
        width: 4px;
        height: var(--divider-grip-height);
        border-radius: 2px;
        background-color: rgba(var(--v-theme-on-surface), 0.45);
        content: '';
    }

    .report-panes__divider:hover::before,
    .report-panes__divider:focus-visible::before,
    .report-panes__divider:active::before {
        background-color: rgb(var(--v-theme-primary));
    }

    .report-panes__divider:focus-visible {
        outline: 2px solid rgb(var(--v-theme-primary));
        outline-offset: -2px;
    }

    .taranis-ng-vertical-view {
        position: relative;
    }

    .locked-style :deep(input) {
        color: grey !important;
        font-style: italic;
    }

    /* Let the panel list wrap so compact attributes can pair up two-per-row.
       8px gap; each half-panel is 50% minus half the gap. */
    .items {
        gap: 8px;
        align-items: flex-start;
        justify-content: flex-start;
    }

    /* The 8px gap is the only space between the attributes: an open panel's own margins
       would add 16px above and below it. */
    .items.v-expansion-panels > :deep(.v-expansion-panel.v-expansion-panel--active) {
        margin-top: 0;
        margin-bottom: 0;
    }

    .required-mark {
        margin-inline-start: 4px;
        color: rgb(var(--v-theme-error));
    }

    /* A required field still empty: its frame in the error colour. */
    .items.v-expansion-panels > :deep(.item-panel--missing.v-expansion-panel) {
        border-color: rgb(var(--v-theme-error)) !important;
    }

    .item-panel--half {
        flex: 1 1 calc(50% - 4px);
        max-width: calc(50% - 4px);
        border-radius: 4px;
    }

    .report-sources {
        display: flex;
        flex-direction: column;
        gap: 8px;
        margin: 8px 0 12px;
    }

    /* Compact panels: a title row of 44px, and little padding around the values. */
    .group-panel > :deep(.v-expansion-panel-title) {
        min-height: 48px;
        padding: 12px 16px;
    }

    .group-panel > :deep(.v-expansion-panel-text > .v-expansion-panel-text__wrapper) {
        padding: 8px 12px 12px;
    }

    .item-panel > :deep(.v-expansion-panel-title) {
        min-height: 44px;
        padding: 8px 16px;
    }

    .item-panel > :deep(.v-expansion-panel-text > .v-expansion-panel-text__wrapper) {
        padding: 8px 16px 12px;
    }

    :deep(.v-expansion-panel-title) {
        background-color: rgb(var(--v-theme-surface-variant));
    }

    :deep(.v-expansion-panel) {
        border: 1px solid rgb(var(--v-theme-outline)) !important;
    }

    /* Keep the unsaved-changes dialog button labels white regardless of theme on-* colors. */
    /* Both sides of a conflict are shown verbatim, including line breaks, and long values
       scroll inside their own box instead of stretching the dialog. */
    .conflict-value {
        white-space: pre-wrap;
        word-break: break-word;
        max-height: 12rem;
        overflow-y: auto;
        padding: 0.5rem;
        border: 1px solid rgb(var(--v-theme-outline));
        border-radius: 4px;
        background-color: rgb(var(--v-theme-surface-variant));
    }

    .confirm-btn,
    .confirm-btn :deep(.v-btn__content) {
        color: #fff !important;
    }
</style>
