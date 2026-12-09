<template>
    <v-dialog
        v-model="dialog"
        max-width="800"
        persistent
        scrollable
        @keydown.esc.stop="requestClose"
        @after-leave="resetForm"
    >
        <template #activator="{ props: activatorProps }">
            <AddNewButton
                :show="canCreate"
                v-bind="activatorProps"
                @click="openCreateDialog"
            />
        </template>

        <v-card>
            <DialogToolbar
                :title="isEdit ? t('bots.presets.edit') : t('bots.presets.add_new')"
                :saving="saving"
                :save-disabled="!selectedBot"
                :show-save="canSave"
                @cancel="requestClose"
                @save="saveAndClose"
            />

            <v-card-text>
                <v-form
                    ref="formRef"
                    :disabled="!canSave"
                    validate-on="submit"
                    @submit.prevent="saveAndClose"
                >
                    <v-select
                        v-model="selectedNode"
                        :items="nodes"
                        item-title="name"
                        item-value="id"
                        return-object
                        :label="t('bots.presets.node')"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :disabled="saving || loadingNodes"
                        :loading="loadingNodes"
                        :rules="[(v) => !!v || t('error.required')]"
                    />

                    <v-select
                        v-if="selectedNode"
                        v-model="selectedBot"
                        :items="selectedNode.bots || []"
                        item-title="name"
                        item-value="id"
                        return-object
                        :label="t('bots.presets.bot')"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :disabled="saving"
                        :rules="[(v) => !!v || t('error.required')]"
                    />

                    <v-text-field
                        v-if="selectedBot"
                        v-model="localItem.name"
                        :spellcheck="spellcheck"
                        :label="t('bots.presets.name')"
                        variant="outlined"
                        density="comfortable"
                        class="mb-3"
                        :rules="[(v) => !!v || t('error.required')]"
                        :disabled="saving"
                    />

                    <v-textarea
                        v-if="selectedBot"
                        v-model="localItem.description"
                        :spellcheck="spellcheck"
                        :label="t('bots.presets.description')"
                        variant="outlined"
                        density="comfortable"
                        rows="3"
                        class="mb-3"
                        :disabled="saving"
                    />

                    <!-- Dynamic Parameter Fields -->
                    <div v-if="selectedBot && selectedBot.parameters && selectedBot.parameters.length > 0">
                        <v-divider class="my-4" />
                        <h3 class="text-subtitle-1 mb-3">
                            {{ t('bots.presets.parameters') }}
                        </h3>

                        <div
                            v-for="(param, index) in selectedBot.parameters"
                            :key="param.key || index"
                            class="mb-3"
                        >
                            <v-text-field
                                v-model="parameterValues[index]"
                                :spellcheck="false"
                                :label="param.name || ''"
                                :type="isSecretParameter(param.key) ? 'password' : 'text'"
                                variant="outlined"
                                density="comfortable"
                                :disabled="saving"
                                :placeholder="secretPlaceholder(param.key, param.default_value)"
                                :persistent-placeholder="storedSecrets.has(String(param.key))"
                                :rules="dynamicParameterRules(param, t('error.required'))"
                            >
                                <template
                                    v-if="param.description || removable(param)"
                                    #append-inner
                                >
                                    <StoredSecretToggle
                                        v-if="removable(param)"
                                        :removing="isRemoved(param.key)"
                                        @toggle="toggleStoredSecret(param.key, index)"
                                    />
                                    <v-tooltip
                                        v-if="param.description"
                                        :text="param.description"
                                        :open-delay="150"
                                    >
                                        <template #activator="{ props: tooltipProps }">
                                            <v-icon
                                                v-bind="tooltipProps"
                                                :aria-label="param.description"
                                                color="primary"
                                                >mdi-help-circle</v-icon
                                            >
                                        </template>
                                    </v-tooltip>
                                </template>
                            </v-text-field>
                        </div>
                    </div>

                    <v-alert
                        v-if="showValidationError"
                        type="error"
                        density="compact"
                        class="mb-3"
                    >
                        {{ t('error.validation') }}
                    </v-alert>

                    <v-alert
                        v-if="showError"
                        type="error"
                        density="compact"
                        class="mb-3"
                    >
                        {{ t('bots.presets.error') }}
                    </v-alert>
                </v-form>
            </v-card-text>
        </v-card>

        <UnsavedChangesDialog
            v-model="confirmVisible"
            @continue="continueEditing"
            @save="saveAndClose"
            @discard="discardAndClose"
        />
    </v-dialog>
</template>

<script setup lang="ts">
    import { ref, computed, watch, onMounted } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useSpellcheck } from '@/composables/useSpellcheck'
    import AddNewButton from '@/components/common/buttons/AddNewButton.vue'
    import DialogToolbar from '@/components/common/dialogs/DialogToolbar.vue'
    import UnsavedChangesDialog from '@/components/common/dialogs/UnsavedChangesDialog.vue'
    import { useUnsavedChanges } from '@/composables/useUnsavedChanges'
    import { useAuth } from '@/composables/useAuth'
    import { createNewBotPreset, updateBotPreset, getAllBotsNodes } from '@/api/config'
    import { dynamicParameterRules } from '@/utils/dynamicParameterValidation'
    import { isSecretParameter, storedSecretKeys } from '@/utils/secretParameters'
    import { useStoredSecretRemoval } from '@/composables/useStoredSecretRemoval'
    import StoredSecretToggle from '@/components/common/StoredSecretToggle.vue'

    type PresetParameter = {
        id?: string | number
        key?: string
        name?: string
        description?: string
        default_value?: string
        required?: boolean
        [key: string]: unknown
    }

    type Bot = {
        id: string | number
        name?: string
        parameters?: PresetParameter[]
        [key: string]: unknown
    }

    type BotsNode = {
        id: string | number
        name?: string
        bots?: Bot[]
        [key: string]: unknown
    }

    type BotPresetParameterValue = {
        value?: string
        parameter?: PresetParameter
        [key: string]: unknown
    }

    type BotPresetItem = {
        id: string | number | null
        name: string
        description: string
        bot_id: string | number | null
        parameter_values: BotPresetParameterValue[]
        [key: string]: unknown
    }

    type FormValidationResult = {
        valid: boolean
    }

    const props = withDefaults(
        defineProps<{
            modelValue?: boolean
            editItem?: Record<string, unknown> | null
        }>(),
        {
            modelValue: false,
            editItem: null
        }
    )

    const emit = defineEmits<{
        (e: 'update:modelValue', value: boolean): void
        (e: 'saved'): void
    }>()

    const { t } = useI18n()
    const spellcheck = useSpellcheck()
    const { checkPermission } = useAuth()

    const dialog = ref(false)
    const formRef = ref<any>(null)
    const saving = ref(false)
    const loadingNodes = ref(false)
    const showValidationError = ref(false)
    const showError = ref(false)

    const nodes = ref<BotsNode[]>([])
    const selectedNode = ref<BotsNode | null>(null)
    const selectedBot = ref<Bot | null>(null)
    const parameterValues = ref<string[]>([])

    const defaultItem: BotPresetItem = {
        // Empty string (not null): backend requires a string id even on create (ignored), null fails validation.
        id: '',
        name: '',
        description: '',
        bot_id: null,
        parameter_values: []
    }

    const localItem = ref<BotPresetItem>({ ...defaultItem })
    // Credentials the record has stored: core sends them empty, and saving them empty keeps them.
    const storedSecrets = computed(() => storedSecretKeys(localItem.value.parameter_values as Parameters<typeof storedSecretKeys>[0]))

    // A stored credential can be removed (on save) unless the parameter must have a value.
    const { removed: removedSecrets, isRemoved, toggleRemoved, removalFlag } = useStoredSecretRemoval(storedSecrets)
    const removable = (param: { key?: unknown; required?: boolean | null }): boolean =>
        storedSecrets.value.has(String(param.key)) && param.required !== true
    const toggleStoredSecret = (key: unknown, index: number): void => {
        if (toggleRemoved(key)) parameterValues.value[index] = ''
    }
    const secretPlaceholder = (key: unknown, fallback: unknown): string => {
        if (isRemoved(key)) return t('common.stored_secret_removed')
        return storedSecrets.value.has(String(key)) ? t('common.stored_secret') : String(fallback ?? '')
    }

    const isEdit = computed(() => !!localItem.value.id)
    const canCreate = computed(() => checkPermission('CONFIG_BOT_PRESET_CREATE'))
    const canSave = computed(() => checkPermission(isEdit.value ? 'CONFIG_BOT_PRESET_UPDATE' : 'CONFIG_BOT_PRESET_CREATE'))

    // Watch for edit item changes
    watch(
        () => props.editItem,
        (newVal) => {
            if (newVal) {
                const incoming = newVal as Partial<BotPresetItem> & {
                    bot_id?: string | number | null
                    parameter_values?: BotPresetParameterValue[]
                }

                localItem.value = { ...defaultItem, ...incoming }

                // Find and set the node and bot
                for (const node of nodes.value) {
                    const bot = node.bots?.find((b) => b.id === incoming.bot_id)
                    if (bot) {
                        selectedNode.value = node
                        selectedBot.value = bot as Bot

                        // Map parameter values
                        parameterValues.value =
                            bot.parameters?.map((param) => {
                                const paramValue = incoming.parameter_values?.find((pv) => pv.parameter?.id === param.id)
                                return String(paramValue?.value ?? param.default_value ?? '')
                            }) || []
                        break
                    }
                }

                dialog.value = true
            }
        },
        { immediate: true, deep: true }
    )

    // Watch dialog state
    watch(dialog, (newVal) => {
        if (newVal) {
            // Snapshot the freshly-loaded form as the clean baseline for dirty-tracking.
            capture()
        }
        emit('update:modelValue', newVal)
    })

    // Watch selected bot to initialize parameter values
    watch(selectedBot, (newBot: Bot | null) => {
        if (!newBot || !newBot.parameters) {
            parameterValues.value = []
            return
        }
        if (!isEdit.value) {
            parameterValues.value = newBot.parameters.map((param) => String(param.default_value ?? ''))
            return
        }
        // Edit mode: the operator is moving the preset to a different bot
        // (possibly on a different bots node). Rebuild the parameter scaffold
        // from the target bot's parameter set and carry over values whose
        // parameter.key matches the previously-selected bot's parameters.
        const carried: Record<string, string> = {}
        for (const pv of localItem.value.parameter_values ?? []) {
            if (pv.parameter?.key) {
                carried[pv.parameter.key] = String(pv.value ?? '')
            }
        }
        parameterValues.value = newBot.parameters.map((param) => {
            const carriedValue = param.key ? carried[param.key] : undefined
            return carriedValue ?? String(param.default_value ?? '')
        })
    })

    // Load bots nodes on mount
    onMounted(async () => {
        await loadNodes()
    })

    const openCreateDialog = (): void => {
        localItem.value = { ...defaultItem }
        showValidationError.value = false
        showError.value = false

        // Re-select the first node/bot on every open. resetForm() (called on close) nulls
        // these, so without re-seeding here the second+ open shows ONLY the Bots Node field
        // (the bot select / parameter fields are gated behind v-if="selectedNode/selectedBot").
        selectedNode.value = nodes.value[0] ?? null
        selectedBot.value = selectedNode.value?.bots?.[0] ?? null
        // Initialize parameter values synchronously from the freshly-selected bot's defaults
        // rather than in the deferred selectedBot watcher. The watcher is queued AFTER the
        // dialog watcher (which calls capture() to snapshot the dirty-tracking baseline) because
        // dialog=true is mutated first, so leaving this to the async watcher would snapshot
        // params:[] while the live state becomes the bot's defaults — every subsequent
        // create-open would spuriously report unsaved changes.
        parameterValues.value = selectedBot.value?.parameters?.map((param) => String(param.default_value ?? '')) || []
    }

    const loadNodes = async (): Promise<void> => {
        loadingNodes.value = true
        try {
            const response = (await getAllBotsNodes({ search: '' })) as { items?: BotsNode[]; data?: { items?: BotsNode[] } }
            nodes.value = response.items || response.data?.items || []

            // Auto-select first node and bot if available
            if (!isEdit.value && nodes.value.length > 0) {
                const firstNode = nodes.value[0]
                if (!firstNode) {
                    return
                }
                selectedNode.value = firstNode
                const bots = firstNode.bots ?? []
                if (bots.length > 0) {
                    selectedBot.value = bots[0] as Bot
                }
            }
        } catch (error) {
            console.error('Error loading bots nodes:', error)
        } finally {
            loadingNodes.value = false
        }
    }

    const resetForm = (): void => {
        localItem.value = { ...defaultItem }
        selectedNode.value = null
        selectedBot.value = null
        parameterValues.value = []
        showValidationError.value = false
        showError.value = false
        if (formRef.value?.resetValidation) {
            formRef.value.resetValidation()
        }
    }

    const closeDialog = (): void => {
        dialog.value = false
    }

    // Persists the form. Returns true on success so the guard can decide whether to close.
    const persist = async (): Promise<boolean> => {
        if (!canSave.value) return false
        showValidationError.value = false
        showError.value = false

        if (!formRef.value?.validate) {
            return false
        }
        const { valid } = (await formRef.value.validate()) as FormValidationResult

        if (!valid || !selectedBot.value) {
            showValidationError.value = true
            return false
        }

        saving.value = true

        try {
            // Prepare parameter values
            const paramValues =
                selectedBot.value.parameters?.map((param, index) => {
                    const value = String(parameterValues.value[index] ?? param.default_value ?? '')
                    return { value, parameter: param, ...removalFlag(param.key, value) }
                }) || []

            const payload: BotPresetItem = {
                ...localItem.value,
                bot_id: selectedBot.value.id,
                parameter_values: paramValues
            }

            if (isEdit.value) {
                await updateBotPreset(payload)
                window.dispatchEvent(
                    new CustomEvent('notification', {
                        detail: { type: 'success', loc: 'common.updated_successfully' }
                    })
                )
            } else {
                await createNewBotPreset(payload)
                window.dispatchEvent(
                    new CustomEvent('notification', {
                        detail: { type: 'success', loc: 'common.created_successfully' }
                    })
                )
            }

            emit('saved')
            return true
        } catch (error) {
            window.dispatchEvent(
                new CustomEvent('notification', {
                    detail: { type: 'error', loc: 'common.error_saving' }
                })
            )
            showError.value = true
            return false
        } finally {
            saving.value = false
        }
    }

    const { confirmVisible, capture, requestClose, continueEditing, saveAndClose, discardAndClose } = useUnsavedChanges({
        getState: () => ({
            item: localItem.value,
            bot: selectedBot.value?.id ?? null,
            params: parameterValues.value,
            removedSecrets: [...removedSecrets.value]
        }),
        save: persist,
        close: closeDialog
    })
</script>
