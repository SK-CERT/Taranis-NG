<template>
    <v-dialog
        v-model="isOpen"
        :max-width="maxWidth"
        :aria-labelledby="titleId"
        :aria-describedby="message || $slots['default'] || $slots['details'] ? messageId : undefined"
        @keydown.stop="handleDialogKeydown"
        @after-enter="focusCancelButton"
    >
        <v-card rounded="lg">
            <div class="confirmation-body">
                <v-avatar
                    color="error"
                    :variant="isDeleteConfirmation ? 'text' : 'tonal'"
                    rounded="lg"
                    size="44"
                    aria-hidden="true"
                >
                    <v-icon :icon="icon" />
                </v-avatar>
                <v-card-title
                    :id="titleId"
                    tag="h2"
                    class="confirmation-title"
                >
                    {{ t(titleKey) }}
                </v-card-title>
                <div
                    v-if="message || $slots['default'] || $slots['details']"
                    :id="messageId"
                    class="confirmation-content text-body-2"
                >
                    <div
                        v-if="message || $slots['default']"
                        class="confirmation-message"
                        :class="{ 'text-center': isDeleteConfirmation }"
                    >
                        <slot>{{ message }}</slot>
                    </div>
                    <slot name="details" />
                </div>
            </div>
            <v-card-actions class="confirmation-actions">
                <v-btn
                    ref="cancelButton"
                    variant="text"
                    @click="isOpen = false"
                >
                    {{ t('common.cancel') }}
                </v-btn>
                <v-btn
                    ref="deleteButton"
                    color="error"
                    variant="text"
                    @click="confirmDelete"
                >
                    {{ t(confirmLabelKey) }}
                </v-btn>
            </v-card-actions>
        </v-card>
    </v-dialog>
</template>

<script setup lang="ts">
    import { computed, ref, useId } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { ICONS } from '@/config/ui-constants'

    const props = withDefaults(
        defineProps<{
            modelValue?: boolean
            message?: string
            titleKey?: string
            confirmLabelKey?: string
            maxWidth?: string | undefined
            icon?: string
        }>(),
        {
            modelValue: false,
            message: '',
            titleKey: 'common.messagebox.delete',
            confirmLabelKey: 'common.delete',
            maxWidth: '400px',
            icon: ICONS.ALERT_CIRCLE
        }
    )

    const emit = defineEmits(['update:modelValue', 'confirm'])

    const { t } = useI18n()
    const titleId = useId()
    const messageId = useId()
    const isDeleteConfirmation = computed(() => props.confirmLabelKey === 'common.delete')

    const isOpen = computed({
        get: () => props.modelValue,
        set: (value: boolean) => emit('update:modelValue', value)
    })

    const cancelButton = ref<{ $el: HTMLElement } | null>(null)
    const deleteButton = ref<{ $el: HTMLElement } | null>(null)

    const focusButton = (button: HTMLElement | undefined): void => {
        button?.focus({ focusVisible: true })
    }

    const focusCancelButton = (): void => {
        focusButton(cancelButton.value?.$el)
    }

    const handleDialogKeydown = (event: KeyboardEvent): void => {
        if (event.key === 'ArrowLeft') {
            event.preventDefault()
            focusCancelButton()
        } else if (event.key === 'ArrowRight') {
            event.preventDefault()
            focusButton(deleteButton.value?.$el)
        } else if (event.key === 'Escape') {
            event.preventDefault()
            isOpen.value = false
        }
    }

    const confirmDelete = (): void => {
        emit('confirm')
        isOpen.value = false
    }
</script>

<style scoped>
    .confirmation-body {
        display: grid;
        grid-template-columns: auto minmax(0, 1fr);
        align-items: center;
        gap: 16px 14px;
        padding: 24px;
    }

    .confirmation-title {
        margin: 0;
        padding: 0;
        font-size: 1.125rem;
        font-weight: 650;
        line-height: 1.4;
        white-space: normal;
        overflow-wrap: anywhere;
    }

    .confirmation-content {
        grid-column: 1 / -1;
        overflow-wrap: anywhere;
    }

    .confirmation-message {
        padding: 8px 12px;
        border-radius: 6px;
        background: rgba(var(--v-theme-on-surface), 0.05);
    }

    .confirmation-actions {
        flex-wrap: wrap;
        justify-content: flex-end;
        gap: 8px;
        padding: 12px 24px;
        border-block-start: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
    }
</style>
