import { describe, it, expect } from 'vitest'
import { mountWithPlugins } from '../helpers/mount-helpers'
import DeleteConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'

// Stub VDialog to render inline (avoids teleport/overlay issues in happy-dom)
const VDialogStub = {
    name: 'VDialog',
    props: ['modelValue'],
    template: '<div class="v-dialog-stub"><slot /></div>',
    emits: ['update:modelValue']
}

function mountDialog(props = {}, options = {}) {
    return mountWithPlugins(DeleteConfirmationDialog, {
        props: { modelValue: true, message: 'Delete this?', ...props },
        global: {
            stubs: { VDialog: VDialogStub },
            ...(options.global || {})
        },
        ...options
    })
}

describe('DeleteConfirmationDialog', () => {
    // ── Rendering ─────────────────────────────────
    describe('rendering', () => {
        it('should render dialog content when modelValue is true', async () => {
            const wrapper = mountDialog({ message: 'Are you sure?' })

            expect(wrapper.text()).toContain('Are you sure?')
        })
    })

    // ── Confirm Action ────────────────────────────
    describe('confirm', () => {
        it('should emit confirm when confirm button is clicked', async () => {
            const wrapper = mountDialog()
            await wrapper.vm.$nextTick()

            const confirmBtn = wrapper.findAll('button').find((button) => button.text() === 'Delete')
            await confirmBtn.trigger('click')
            await wrapper.vm.$nextTick()

            expect(wrapper.emitted('confirm')).toBeDefined()
        })
    })

    // ── Cancel / Close ────────────────────────────
    describe('cancel', () => {
        it('should emit update:modelValue false when cancel button is clicked', async () => {
            // Start with modelValue false, then set to true so watcher syncs isOpen
            const wrapper = mountDialog({ modelValue: false })
            await wrapper.setProps({ modelValue: true })
            await wrapper.vm.$nextTick()

            const cancelBtn = wrapper.findAll('button').find((button) => button.text() === 'Cancel')
            await cancelBtn.trigger('click')
            await wrapper.vm.$nextTick()

            const updates = wrapper.emitted('update:modelValue')
            expect(updates).toBeDefined()
            expect(updates[updates.length - 1]).toEqual([false])
        })
    })

    // ── Slot Content ──────────────────────────────
    describe('slot', () => {
        it('should render slot content', async () => {
            const wrapper = mountDialog({}, { slots: { default: '<strong>Custom delete warning</strong>' } })
            await wrapper.vm.$nextTick()

            expect(wrapper.html()).toContain('Custom delete warning')
        })
    })
})
