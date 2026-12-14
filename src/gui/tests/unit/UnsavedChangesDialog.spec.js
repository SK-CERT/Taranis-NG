import { describe, it, expect } from 'vitest'
import { mountWithPlugins } from '../helpers/mount-helpers'
import UnsavedChangesDialog from '@/components/common/dialogs/UnsavedChangesDialog.vue'

// Stub VDialog to render inline (avoids teleport/overlay issues in happy-dom)
const VDialogStub = {
    name: 'VDialog',
    props: ['modelValue'],
    template: '<div class="v-dialog-stub"><slot /></div>',
    emits: ['update:modelValue']
}

function mountDialog(props = {}, attachTo) {
    return mountWithPlugins(UnsavedChangesDialog, {
        attachTo,
        props: { modelValue: true, ...props },
        global: { stubs: { VDialog: VDialogStub } }
    })
}

const buttons = (wrapper) => wrapper.findAllComponents({ name: 'VBtn' })
const buttonByText = (wrapper, label) => buttons(wrapper).find((button) => button.text() === label)

describe('UnsavedChangesDialog', () => {
    // ── Rendering ─────────────────────────────────
    describe('rendering', () => {
        it('renders the title and the default message', () => {
            const wrapper = mountDialog()
            const dialog = wrapper.get('.v-dialog-stub')
            const heading = wrapper.get('h2')
            expect(heading.text()).toBe('Unsaved Changes')
            expect(dialog.attributes('aria-labelledby')).toBe(heading.attributes('id'))
            expect(wrapper.get(`#${dialog.attributes('aria-describedby')}`).text()).toContain('You have unsaved changes')
        })

        it('renders a custom message when provided', () => {
            const wrapper = mountDialog({ message: 'Custom warning text' })
            expect(wrapper.text()).toContain('Custom warning text')
            expect(wrapper.text()).not.toContain('You have unsaved changes')
        })
    })

    // ── Events ────────────────────────────────────
    describe('events', () => {
        it('focuses Continue editing on entry and moves focus between actions with arrow keys', async () => {
            const wrapper = mountDialog({}, document.body)
            const continueButton = buttonByText(wrapper, 'Continue editing')
            const saveButton = buttonByText(wrapper, 'Save and Close')
            const discardButton = buttonByText(wrapper, 'Close without saving')

            try {
                wrapper.getComponent(VDialogStub).vm.$emit('afterEnter')
                expect(document.activeElement).toBe(continueButton.element)

                await continueButton.trigger('keydown', { key: 'ArrowRight' })
                expect(document.activeElement).toBe(saveButton.element)
                await saveButton.trigger('keydown', { key: 'ArrowRight' })
                expect(document.activeElement).toBe(discardButton.element)
                await discardButton.trigger('keydown', { key: 'ArrowLeft' })
                expect(document.activeElement).toBe(saveButton.element)
                await saveButton.trigger('keydown', { key: 'ArrowLeft' })
                expect(document.activeElement).toBe(continueButton.element)
            } finally {
                wrapper.unmount()
            }
        })

        it('emits continue when "Continue editing" is clicked', async () => {
            const wrapper = mountDialog()
            await buttonByText(wrapper, 'Continue editing').trigger('click')
            expect(wrapper.emitted('continue')).toHaveLength(1)
        })

        it('emits save when "Save and Close" is clicked', async () => {
            const wrapper = mountDialog()
            await buttonByText(wrapper, 'Save and Close').trigger('click')
            expect(wrapper.emitted('save')).toHaveLength(1)
        })

        it('emits discard when "Close without saving" is clicked', async () => {
            const wrapper = mountDialog()
            await buttonByText(wrapper, 'Close without saving').trigger('click')
            expect(wrapper.emitted('discard')).toHaveLength(1)
        })
    })
})
