<template>
    <v-container
        fluid
        class="py-2 px-0"
    >
        <EditableEntityTable
            v-model="rows"
            v-model:dialog="dialog"
            managed
            list-toolbar
            :title="t('attribute_extraction.title')"
            :headers="headers"
            :default-item="defaultRule"
            :add-title="t('attribute_extraction.add')"
            add-button-label="attribute_extraction.add"
            :edit-title="t('attribute_extraction.edit')"
            :allow-add="canCreate"
            :allow-edit="canUpdate"
            :allow-delete="canDelete"
            :row-actions-disabled="rulesBusy"
            :save-disabled="rulesBusy"
            :loading="loading"
            :saving="saving"
            dialog-max-width="800"
            :no-data-text="t('attribute_extraction.none')"
            @save="onSave"
            @delete="onDelete"
        >
            <template #item.enabled="{ item }">
                <v-switch
                    :model-value="asRule(item).enabled"
                    :aria-label="asRule(item).name"
                    :disabled="!canToggle || asRule(item).id == null"
                    :loading="togglingRule === asRule(item).id"
                    color="primary"
                    density="compact"
                    hide-details
                    @update:model-value="(enabled) => toggleRuleEnabled(asRule(item), enabled === true)"
                />
            </template>

            <template #item.pattern="{ item }">
                <code class="pattern-cell">{{ asRule(item).pattern }}</code>
            </template>

            <template #item.osint_source_groups="{ item }">
                <span v-if="!asRule(item).osint_source_groups?.length">{{ t('attribute_extraction.all_sources') }}</span>
                <v-chip
                    v-for="groupId in asRule(item).osint_source_groups"
                    v-else
                    :key="groupId"
                    size="x-small"
                    class="me-1"
                >
                    {{ groupName(groupId) }}
                </v-chip>
            </template>

            <template #form="{ item }">
                <v-alert
                    v-if="dialogError"
                    type="error"
                    density="compact"
                    class="mb-4"
                >
                    {{ dialogError }}
                </v-alert>
                <v-text-field
                    v-model="asRule(item).name"
                    :label="t('attribute_extraction.name')"
                    variant="outlined"
                    density="comfortable"
                    :rules="[requiredRule]"
                />
                <v-text-field
                    v-model="asRule(item).attribute_key"
                    :label="t('attribute_extraction.attribute_key')"
                    :hint="t('attribute_extraction.attribute_key_hint')"
                    persistent-hint
                    variant="outlined"
                    density="comfortable"
                    class="mb-3"
                    :rules="[requiredRule]"
                />
                <v-text-field
                    v-model="asRule(item).pattern"
                    :label="t('attribute_extraction.pattern')"
                    :hint="t('attribute_extraction.pattern_hint')"
                    persistent-hint
                    variant="outlined"
                    density="comfortable"
                    class="mb-3 pattern-field"
                    :rules="[requiredRule]"
                />
                <v-row>
                    <v-col cols="6">
                        <v-text-field
                            v-model.number="asRule(item).capture_group"
                            type="number"
                            min="0"
                            :label="t('attribute_extraction.capture_group')"
                            :hint="t('attribute_extraction.capture_group_hint')"
                            persistent-hint
                            variant="outlined"
                            density="comfortable"
                        />
                    </v-col>
                    <v-col cols="6">
                        <v-text-field
                            v-model.number="asRule(item).max_matches"
                            type="number"
                            min="1"
                            :label="t('attribute_extraction.max_matches')"
                            :hint="t('attribute_extraction.max_matches_hint')"
                            persistent-hint
                            variant="outlined"
                            density="comfortable"
                        />
                    </v-col>
                </v-row>
                <v-autocomplete
                    v-model="asRule(item).osint_source_groups"
                    :items="groupOptions"
                    item-title="title"
                    item-value="value"
                    :label="t('attribute_extraction.source_groups')"
                    :hint="t('attribute_extraction.source_groups_hint')"
                    persistent-hint
                    multiple
                    chips
                    closable-chips
                    clear-on-select
                    variant="outlined"
                    density="comfortable"
                    class="mt-3"
                    :return-object="false"
                />
                <v-textarea
                    v-model="asRule(item).description"
                    :label="t('attribute_extraction.description')"
                    variant="outlined"
                    density="comfortable"
                    rows="2"
                    class="mt-3"
                />
                <v-switch
                    v-model="asRule(item).enabled"
                    :label="t('attribute_extraction.enabled')"
                    color="primary"
                    density="compact"
                    hide-details
                />
            </template>
        </EditableEntityTable>

        <v-alert
            v-if="errorMessage"
            type="error"
            density="compact"
            class="mt-4"
        >
            {{ errorMessage }}
        </v-alert>

        <ConfirmationDialog
            v-model="deleteDialog"
            :message="isolateAuto(ruleToDelete?.name)"
            @confirm="confirmDelete"
        />
    </v-container>
</template>

<script setup lang="ts">
    import { computed, onMounted, ref, watch } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useConfigStore } from '@/stores/config'
    import { createNewAttributeExtractionRule, deleteAttributeExtractionRule, updateAttributeExtractionRule } from '@/api/config'
    import EditableEntityTable from '@/components/common/EditableEntityTable.vue'
    import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
    import { useAuth } from '@/composables/useAuth'
    import { useOptimisticToggle } from '@/composables/useOptimisticToggle'

    type GroupRef = { id: string }

    type ExtractionRule = {
        id?: number
        name: string
        attribute_key: string
        pattern: string
        description: string
        enabled: boolean
        capture_group: number
        max_matches: number
        osint_source_groups: string[]
        [key: string]: unknown
    }

    const { t } = useI18n()
    const configStore = useConfigStore()
    const { checkPermission } = useAuth()

    const canCreate = computed(() => checkPermission('CONFIG_ATTRIBUTE_EXTRACTION_CREATE'))
    const canUpdate = computed(() => checkPermission('CONFIG_ATTRIBUTE_EXTRACTION_UPDATE'))
    const canDelete = computed(() => checkPermission('CONFIG_ATTRIBUTE_EXTRACTION_DELETE'))

    const rows = ref<ExtractionRule[]>([])
    const loading = ref(false)
    const saving = ref(false)
    const dialog = ref(false)
    const errorMessage = ref('')
    // Shown inside the dialog: a failed save keeps it open, and an alert on the page behind the
    // modal would go unseen.
    const dialogError = ref('')
    // The table deletes on a single click, and a rule is live configuration every collector runs.
    const deleteDialog = ref(false)
    const deleting = ref(false)
    const ruleToDelete = ref<ExtractionRule | null>(null)

    const { busyId: togglingRule, toggle } = useOptimisticToggle()
    const rulesBusy = computed(() => loading.value || deleting.value || togglingRule.value !== null)
    const canToggle = computed(() => canUpdate.value && !rulesBusy.value && !saving.value)

    const FIRST_STRONG_ISOLATE = '\u2068'
    const POP_DIRECTIONAL_ISOLATE = '\u2069'
    const isolateAuto = (value: unknown): string =>
        value == null || value === '' ? '' : `${FIRST_STRONG_ISOLATE}${String(value)}${POP_DIRECTIONAL_ISOLATE}`

    watch(dialog, (open) => {
        if (open) dialogError.value = ''
    })

    // The API explains a rejection in `error`, e.g. which part of a pattern does not compile.
    // An invalid pattern also comes back as the bare engine message in `pattern_error`, which is
    // placed in a translated sentence; the engine's own wording has no translation.
    const apiErrorMessage = (error: unknown): string => {
        const data = (error as { response?: { data?: { error?: string; pattern_error?: string } } })?.response?.data
        if (data?.pattern_error) return t('attribute_extraction.invalid_pattern', { error: data.pattern_error })
        return data?.error || String(error)
    }

    const headers = computed(() => [
        { title: t('attribute_extraction.enabled'), key: 'enabled', sortable: false, width: '90px' },
        { title: t('attribute_extraction.name'), key: 'name' },
        { title: t('attribute_extraction.attribute_key'), key: 'attribute_key' },
        { title: t('attribute_extraction.pattern'), key: 'pattern', sortable: false },
        { title: t('attribute_extraction.source_groups'), key: 'osint_source_groups', sortable: false },
        { title: t('common.actions'), key: 'actions', sortable: false, align: 'end' as const, width: '110px' }
    ])

    const asRule = (item: unknown): ExtractionRule => item as ExtractionRule

    const defaultRule = (): ExtractionRule => ({
        name: '',
        attribute_key: '',
        pattern: '',
        description: '',
        enabled: true,
        capture_group: 0,
        max_matches: 100,
        osint_source_groups: []
    })

    const groupOptions = computed(() =>
        (configStore.osintSourceGroups?.items ?? []).map((group: Record<string, unknown>) => ({
            title: String(group['name'] ?? group['id']),
            value: String(group['id'])
        }))
    )

    const groupName = (id: string): string => groupOptions.value.find((option) => option.value === id)?.title ?? id

    const requiredRule = (value: unknown): boolean | string => (value ? true : t('attribute_extraction.required'))

    // Patterns are validated by the server only: they are Python regular expressions, and a
    // browser RegExp rejects valid Python syntax such as (?P<name>...) and inline flags (?i).

    const loadRules = async (): Promise<void> => {
        await configStore.loadAttributeExtractionRules({ search: '' })
        rows.value = ((configStore.attributeExtractionRules?.items ?? []) as Record<string, unknown>[]).map(fromApi)
    }

    const loadData = async (): Promise<void> => {
        loading.value = true
        errorMessage.value = ''
        try {
            await loadRules()
            await configStore.loadOSINTSourceGroups({ search: '' })
        } catch (error) {
            errorMessage.value = apiErrorMessage(error)
        } finally {
            loading.value = false
        }
    }

    // The component works in plain group ids; the API speaks objects.
    const toPayload = (rule: ExtractionRule): Record<string, unknown> => ({
        ...rule,
        osint_source_groups: (rule.osint_source_groups ?? []).map((id) => ({ id }))
    })

    const fromApi = (rule: Record<string, unknown>): ExtractionRule => ({
        ...(rule as unknown as ExtractionRule),
        osint_source_groups: ((rule['osint_source_groups'] as GroupRef[] | undefined) ?? []).map((group) => String(group.id))
    })

    const toggleRuleEnabled = async (item: ExtractionRule, enabled: boolean): Promise<void> => {
        const { id } = item
        if (!canToggle.value || id == null) return
        errorMessage.value = ''
        await toggle(item as ExtractionRule & { id: number }, enabled, {
            save: (value) => updateAttributeExtractionRule(toPayload({ ...item, enabled: value })),
            reload: () =>
                loadRules().catch((error: unknown) => {
                    errorMessage.value = apiErrorMessage(error)
                }),
            onError: (error) => {
                errorMessage.value = apiErrorMessage(error)
            }
        })
    }

    const onSave = async (item: ExtractionRule, { isNew }: { isNew: boolean }): Promise<void> => {
        saving.value = true
        dialogError.value = ''
        try {
            const payload = toPayload(item)
            if (isNew) {
                await createNewAttributeExtractionRule(payload)
            } else {
                await updateAttributeExtractionRule(payload)
            }
            await loadData()
            dialog.value = false
        } catch (error) {
            dialogError.value = apiErrorMessage(error)
        } finally {
            saving.value = false
        }
    }

    const onDelete = (item: ExtractionRule): void => {
        ruleToDelete.value = item
        deleteDialog.value = true
    }

    const confirmDelete = async (): Promise<void> => {
        if (!ruleToDelete.value) return
        deleting.value = true
        errorMessage.value = ''
        try {
            await deleteAttributeExtractionRule(ruleToDelete.value)
            await loadData()
        } catch (error) {
            errorMessage.value = apiErrorMessage(error)
        } finally {
            deleting.value = false
            ruleToDelete.value = null
        }
    }

    onMounted(loadData)
</script>

<style scoped>
    .pattern-cell {
        display: block;
        min-inline-size: 15rem;
        font-size: 0.8rem;
        word-break: break-all;
    }
    .pattern-field :deep(input) {
        font-family: monospace;
    }
</style>
