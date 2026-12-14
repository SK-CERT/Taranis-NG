<template>
    <v-dialog
        v-model="isOpen"
        max-width="500px"
        :aria-labelledby="titleId"
        :aria-describedby="messageId"
        persistent
        @keydown.left.stop.prevent="moveActionFocus($event, -1)"
        @keydown.right.stop.prevent="moveActionFocus($event, 1)"
        @after-enter="focusContinueButton"
    >
        <v-card rounded="lg">
            <div class="unsaved-changes-body">
                <v-avatar
                    color="warning"
                    variant="tonal"
                    rounded="lg"
                    size="44"
                    aria-hidden="true"
                >
                    <v-icon :icon="ICONS.ALERT" />
                </v-avatar>
                <v-card-title
                    :id="titleId"
                    tag="h2"
                    class="unsaved-changes-title"
                >
                    {{ t('confirm_close.title') }}
                </v-card-title>
                <p
                    :id="messageId"
                    class="unsaved-changes-message text-body-2 text-medium-emphasis"
                >
                    {{ message || t('confirm_close.message') }}
                </p>
            </div>
            <v-card-actions class="unsaved-changes-actions">
                <v-btn
                    ref="continueButton"
                    color="primary"
                    variant="elevated"
                    @click="emit('continue')"
                >
                    {{ t('confirm_close.continue') }}
                </v-btn>
                <v-btn
                    ref="saveButton"
                    color="success"
                    variant="elevated"
                    @click="emit('save')"
                >
                    {{ t('confirm_close.save_and_close') }}
                </v-btn>
                <v-btn
                    ref="discardButton"
                    color="error"
                    variant="elevated"
                    @click="emit('discard')"
                >
                    {{ t('confirm_close.close') }}
                </v-btn>
            </v-card-actions>
        </v-card>
    </v-dialog>
</template>

<script setup lang="ts">
    import { computed, useId, useTemplateRef } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { useRtl } from 'vuetify'
    import { ICONS } from '@/config/ui-constants'

    const props = withDefaults(
        defineProps<{
            modelValue?: boolean
            /** Optional override for the body text (already translated). */
            message?: string
        }>(),
        {
            modelValue: false,
            message: ''
        }
    )

    const emit = defineEmits<{
        (e: 'update:modelValue', value: boolean): void
        (e: 'continue'): void
        (e: 'save'): void
        (e: 'discard'): void
    }>()

    const { t } = useI18n()
    const { isRtl } = useRtl()
    const titleId = useId()
    const messageId = useId()
    const continueButton = useTemplateRef<{ $el: HTMLElement }>('continueButton')
    const saveButton = useTemplateRef<{ $el: HTMLElement }>('saveButton')
    const discardButton = useTemplateRef<{ $el: HTMLElement }>('discardButton')

    const focusContinueButton = (): void => {
        continueButton.value?.$el.focus({ focusVisible: true })
    }

    const moveActionFocus = (event: KeyboardEvent, direction: number): void => {
        const buttons = [continueButton.value?.$el, saveButton.value?.$el, discardButton.value?.$el]
        const currentIndex = buttons.findIndex((button) => button === event.target)
        const offset = isRtl.value ? -direction : direction
        const nextIndex = currentIndex === -1 ? 0 : Math.max(0, Math.min(currentIndex + offset, buttons.length - 1))
        buttons[nextIndex]?.focus({ focusVisible: true })
    }

    const isOpen = computed<boolean>({
        get: () => props.modelValue,
        set: (value: boolean) => emit('update:modelValue', value)
    })
</script>

<style scoped>
    .unsaved-changes-body {
        display: grid;
        grid-template-columns: auto minmax(0, 1fr);
        align-items: center;
        gap: 16px 14px;
        padding: 24px;
    }

    .unsaved-changes-title {
        margin: 0;
        padding: 0;
        font-size: 1.125rem;
        font-weight: 650;
        line-height: 1.4;
        white-space: normal;
        overflow-wrap: anywhere;
    }

    .unsaved-changes-message {
        grid-column: 1 / -1;
        margin: 0;
        text-align: center;
        overflow-wrap: anywhere;
    }

    .unsaved-changes-actions {
        flex-wrap: wrap;
        justify-content: flex-end;
        padding: 12px 24px;
        border-block-start: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
    }

    .unsaved-changes-actions .v-btn {
        max-width: 100%;
        height: auto;
        min-height: 36px;
        padding-block: 6px;
    }

    .unsaved-changes-actions :deep(.v-btn__content) {
        white-space: normal;
        overflow-wrap: anywhere;
    }

    @media (max-width: 520px) {
        .unsaved-changes-actions {
            display: grid;
            grid-template-columns: minmax(0, 1fr);
        }
    }
</style>
