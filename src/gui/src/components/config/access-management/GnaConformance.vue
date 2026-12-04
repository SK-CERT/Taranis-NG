<template>
    <!-- What the GNA's conformance document (GCVE-BCP-06) declares about how it is run: a form for
         the governance and the disclosure process, and JSON for anything else. -->
    <div
        class="gna-conformance"
        data-test="organization-gna-conformance-form"
    >
        <div class="text-subtitle-2">{{ t('gna.organization.conformance_title') }}</div>
        <p class="text-body-2 text-medium-emphasis mb-3">
            {{ t('gna.organization.conformance_intro') }}
            <a
                :href="BCP_06_URL"
                target="_blank"
                rel="noopener noreferrer"
                >{{ BCP_06 }}</a
            >
        </p>

        <section
            v-for="section in CONFORMANCE_SECTIONS"
            :key="section"
            class="gna-conformance__section"
            :data-test="`conformance-section-${section}`"
        >
            <div class="gna-conformance__section-title">{{ t(`gna.organization.conformance_sections.${section}`) }}</div>
            <div class="gna-conformance__grid">
                <template
                    v-for="field in fieldsOf(section)"
                    :key="fieldId(field)"
                >
                    <label
                        class="gna-conformance__label"
                        :for="inputId(field)"
                        >{{ t(`gna.organization.conformance_fields.${field.key}`) }}</label
                    >
                    <div
                        class="gna-conformance__control"
                        :data-test="`conformance-${field.key}`"
                    >
                        <!-- Yes or No; neither leaves it unstated. -->
                        <v-btn-toggle
                            v-if="field.kind === 'boolean'"
                            :id="inputId(field)"
                            :model-value="model.values[fieldId(field)] ?? undefined"
                            :disabled="disabled"
                            density="compact"
                            variant="outlined"
                            color="primary"
                            divided
                            @update:model-value="setValue(field, $event ?? null)"
                        >
                            <v-btn
                                :value="true"
                                size="small"
                                >{{ t('common.yes') }}</v-btn
                            >
                            <v-btn
                                :value="false"
                                size="small"
                                >{{ t('common.no') }}</v-btn
                            >
                        </v-btn-toggle>
                        <v-select
                            v-else-if="field.kind === 'choice'"
                            :id="inputId(field)"
                            :model-value="model.values[fieldId(field)] ?? null"
                            :items="choicesOf(field)"
                            :disabled="disabled"
                            clearable
                            variant="outlined"
                            density="compact"
                            hide-details
                            @update:model-value="setValue(field, $event ?? null)"
                        />
                        <v-text-field
                            v-else-if="field.kind === 'days'"
                            :id="inputId(field)"
                            :model-value="model.values[fieldId(field)] ?? ''"
                            :rules="[daysRule]"
                            :disabled="disabled"
                            type="number"
                            min="0"
                            step="1"
                            inputmode="numeric"
                            variant="outlined"
                            density="compact"
                            hide-details="auto"
                            class="gna-conformance__days"
                            @update:model-value="setDays(field, $event)"
                        />
                        <v-text-field
                            v-else
                            :id="inputId(field)"
                            :model-value="model.values[fieldId(field)] ?? ''"
                            :type="field.kind === 'date' ? 'date' : 'url'"
                            :rules="field.kind === 'url' ? [urlRule] : []"
                            :placeholder="field.kind === 'url' ? 'https://' : undefined"
                            :disabled="disabled"
                            :spellcheck="false"
                            variant="outlined"
                            density="compact"
                            hide-details="auto"
                            :class="{ 'gna-conformance__date': field.kind === 'date' }"
                            @update:model-value="setValue(field, String($event ?? '').trim() || null)"
                        />
                    </div>
                </template>
            </div>
        </section>

        <p class="text-body-2 text-medium-emphasis mt-3 mb-2">{{ t('gna.organization.conformance_computed') }}</p>

        <v-expansion-panels
            v-model="advancedOpen"
            variant="accordion"
        >
            <v-expansion-panel
                value="advanced"
                :title="t('gna.organization.conformance_advanced')"
                data-test="organization-gna-conformance-advanced"
            >
                <v-expansion-panel-text>
                    <v-textarea
                        v-model="model.extra"
                        :label="t('gna.organization.conformance')"
                        :hint="t('gna.organization.conformance_hint')"
                        persistent-hint
                        :rules="[jsonRule]"
                        :disabled="disabled"
                        variant="outlined"
                        density="comfortable"
                        class="gna-conformance__json"
                        rows="4"
                        auto-grow
                        :spellcheck="false"
                        data-test="organization-gna-conformance"
                    />
                </v-expansion-panel-text>
            </v-expansion-panel>
        </v-expansion-panels>
    </div>
</template>

<script setup lang="ts">
    import { ref, useId, watch } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { isHttpUrl } from '@/utils/linkReferences'
    import {
        CONFORMANCE_FIELDS,
        CONFORMANCE_SECTIONS,
        fieldId,
        isConformanceJson,
        type ConformanceField,
        type ConformanceForm,
        type ConformanceSection,
        type ConformanceValue
    } from './gnaConformance'

    // The best current practice that defines the conformance document: a name, not text to translate.
    const BCP_06 = 'GCVE-BCP-06'
    const BCP_06_URL = 'https://gcve.eu/bcp/gcve-bcp-06/'

    defineProps<{ disabled?: boolean }>()
    const model = defineModel<ConformanceForm>({ required: true })

    const { t } = useI18n()
    const uid = useId()

    const fieldsOf = (section: ConformanceSection): ConformanceField[] => CONFORMANCE_FIELDS.filter((field) => field.section === section)
    const inputId = (field: ConformanceField): string => `${uid}-${field.key}`

    const choicesOf = (field: ConformanceField) =>
        (field.choices ?? []).map((choice) => ({ title: t(`gna.organization.conformance_choices.${field.key}.${choice}`), value: choice }))

    const setValue = (field: ConformanceField, value: ConformanceValue): void => {
        model.value.values[fieldId(field)] = value
    }

    // A day count is a whole number; anything else typed stays as text for the rule to point out.
    const setDays = (field: ConformanceField, value: unknown): void => {
        const text = String(value ?? '').trim()
        const number = Number(text)
        setValue(field, text === '' ? null : Number.isInteger(number) && number >= 0 ? number : text)
    }

    const daysRule = (value: unknown): true | string => {
        const text = String(value ?? '').trim()
        if (!text) return true
        const number = Number(text)
        return (Number.isInteger(number) && number >= 0) || t('gna.organization.conformance_days_invalid')
    }

    const urlRule = (value: unknown): true | string => {
        const text = String(value ?? '').trim()
        return !text || isHttpUrl(text) || t('gna.organization.conformance_url_invalid')
    }

    const jsonRule = (value: string): true | string => isConformanceJson(value) || t('gna.organization.conformance_invalid')

    // The JSON is open while it holds anything (also after a reload brings some).
    const advancedOpen = ref<string | undefined>(model.value.extra.trim() ? 'advanced' : undefined)
    watch(
        () => model.value.extra,
        (extra, previous) => {
            if (extra.trim() && !previous?.trim()) advancedOpen.value = 'advanced'
        }
    )
</script>

<style scoped>
    .gna-conformance__section + .gna-conformance__section {
        margin-top: 0.75rem;
    }

    .gna-conformance__section-title {
        margin-bottom: 0.35rem;
        color: rgba(var(--v-theme-on-surface), 0.7);
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 0.06em;
        text-transform: uppercase;
    }

    /* A question and its answer per row; one column on narrow screens. */
    .gna-conformance__grid {
        display: grid;
        grid-template-columns: minmax(12rem, 20rem) minmax(0, 1fr);
        align-items: center;
        gap: 0.4rem 1rem;
    }

    .gna-conformance__label {
        font-size: 0.875rem;
    }

    .gna-conformance__control {
        min-width: 0;
    }

    .gna-conformance__control :deep(.v-select),
    .gna-conformance__control :deep(.v-text-field) {
        max-width: 28rem;
    }

    .gna-conformance__days,
    .gna-conformance__date {
        max-width: 12rem !important;
    }

    .gna-conformance__json :deep(textarea) {
        font-family: monospace;
        font-size: 0.85rem;
    }

    @media (max-width: 700px) {
        .gna-conformance__grid {
            grid-template-columns: minmax(0, 1fr);
        }
    }
</style>
