import { describe, it, expect, afterEach, beforeEach, vi } from 'vitest'
import { computed, defineComponent, h, reactive } from 'vue'
import { setActivePinia, createPinia } from 'pinia'
import { flushPromises } from '@vue/test-utils'
import { mountWithPlugins } from '../helpers/mount-helpers'
import AttributeLink from '@/components/common/attribute/AttributeLink.vue'
import AttributeText from '@/components/common/attribute/AttributeText.vue'
import AttributeContainer from '@/components/common/attribute/AttributeContainer.vue'
import ConfirmationDialog from '@/components/common/dialogs/ConfirmationDialog.vue'
import { createLinkReferences, provideLinkReferences } from '@/composables/useLinkReferences'
import { CITING_TYPES, numberLinks } from '@/utils/linkReferences'
import AuthService from '@/services/auth_service'
import { getReportItemData, updateReportItem } from '@/api/analyze'

vi.mock('@/api/analyze', () => ({
    getReportItemData: vi.fn().mockResolvedValue({ data: {} }),
    holdLockReportItem: vi.fn().mockResolvedValue({}),
    lockReportItem: vi.fn().mockResolvedValue({}),
    unlockReportItem: vi.fn().mockResolvedValue({}),
    updateReportItem: vi.fn().mockResolvedValue({ data: {} })
}))

// Menus render inline, so their items can be clicked without an overlay.
const VMenuStub = {
    name: 'VMenu',
    props: ['disabled'],
    template: '<div class="menu-stub"><slot name="activator" :props="{}" /><slot /></div>'
}

const VDialogStub = {
    name: 'VDialog',
    props: ['modelValue'],
    template: '<div class="dialog-stub"><slot v-if="modelValue" /></div>'
}

const VENDOR = 'https://vendor.example/advisory'
const NVD = 'https://nvd.nist.gov/vuln/detail/CVE-2026-0001'
const NEWS = 'https://news.example/story'

const linkGroup = (overrides = {}) => ({ id: 12, attribute: { type: 'LINK' }, min_occurrence: 0, max_occurrence: 10, ...overrides })
const textGroup = () => ({ id: 10, attribute: { type: 'TEXT' }, min_occurrence: 0, max_occurrence: 1 })

const linkValue = (id, url, key) => ({ id, index: id, value: url, value_description: key, locked: false, user: null })

/**
 * Mounts a report form in miniature: a link attribute and a text attribute sharing one
 * link-references context, as NewReportItem provides it.
 */
function mountForm({ links, text = '', edit = false, newsItemLinks = [], group = {} }) {
    const linkValues = reactive(links)
    const textValues = reactive([{ id: 50, index: 0, value: text, locked: false, user: null }])

    const Form = defineComponent({
        setup() {
            const references = createLinkReferences(
                computed(() => numberLinks(linkValues)),
                computed(() => textValues.map((value) => value.value)),
                computed(() => newsItemLinks)
            )
            provideLinkReferences(references)
            const common = { edit, modify: true, reportItemId: edit ? 42 : null }
            return () =>
                h('div', [
                    h(AttributeLink, { ...common, attributeGroup: linkGroup(group), values: linkValues }),
                    h(AttributeText, { ...common, attributeGroup: textGroup(), values: textValues })
                ])
        }
    })

    const wrapper = mountWithPlugins(Form, { global: { stubs: { VMenu: VMenuStub, VDialog: VDialogStub } } })
    return { wrapper, linkValues, textValues }
}

const pairs = (values) => values.map((value) => [value.value, value.value_description])

describe('AttributeLink', () => {
    beforeEach(() => {
        setActivePinia(createPinia())
        vi.clearAllMocks()
        vi.spyOn(AuthService, 'hasPermission').mockReturnValue(true)
    })

    it('is what AttributeContainer renders for LINK attributes', () => {
        const wrapper = mountWithPlugins(AttributeContainer, {
            props: { attributeItem: { attribute_group_item: linkGroup(), values: [] }, reportItemId: null, readOnly: true }
        })
        expect(wrapper.findComponent(AttributeLink).exists()).toBe(true)
    })

    it('inserts a new link between two links, and every link keeps its key', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')] })

        await wrapper.findAll('[data-test="link-insert"]')[1].trigger('click')
        await flushPromises()

        expect(linkValues).toHaveLength(3)
        expect(pairs(linkValues)[0]).toEqual([VENDOR, 'aaaaaa'])
        expect(linkValues[1].value).toBe('')
        expect(linkValues[1].value_description).toMatch(/^[a-z0-9]{6}$/)
        expect(pairs(linkValues)[2]).toEqual([NVD, 'bbbbbb'])
    })

    it('saves an insertion in edit mode with the key the server gave the new link', async () => {
        vi.mocked(getReportItemData).mockResolvedValueOnce({
            data: { attribute_id: 3, attribute_value: '', attribute_value_description: 'srvkey', attribute_version: 1 }
        })
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')], edit: true })

        await wrapper.findAll('[data-test="link-insert"]')[1].trigger('click')
        await flushPromises()

        expect(pairs(linkValues)).toEqual([
            [VENDOR, 'aaaaaa'],
            ['', 'srvkey'],
            [NVD, 'bbbbbb']
        ])
        const saved = vi
            .mocked(updateReportItem)
            .mock.calls.map(([, data]) => data)
            .filter((data) => data.update)
        expect(saved.map((data) => [data.attribute_id, data.attribute_value, data.value_description])).toEqual([
            [2, '', 'srvkey'],
            [3, NVD, 'bbbbbb']
        ])
    })

    it('moves a link together with its key', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')] })

        await wrapper.find('[data-test="link-row"] [aria-label="Move down"]').trigger('click')
        await flushPromises()

        expect(pairs(linkValues)).toEqual([
            [NVD, 'bbbbbb'],
            [VENDOR, 'aaaaaa']
        ])
    })

    it('asks before deleting a cited link, and deletes an uncited one right away', async () => {
        const { wrapper, linkValues } = mountForm({
            links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')],
            text: 'Fixed upstream [#bbbbbb].'
        })
        expect(wrapper.find('[data-test="link-citations"]').text()).toBe('Cited 1×')

        const deleteButtons = () => wrapper.findAll('[data-test="link-row"] [aria-label="Delete value from this attribute"]')
        await deleteButtons()[1].trigger('click')
        expect(wrapper.findComponent(ConfirmationDialog).props('modelValue')).toBe(true)
        expect(linkValues).toHaveLength(2)

        await deleteButtons()[0].trigger('click')
        await flushPromises()
        expect(pairs(linkValues)).toEqual([[NVD, 'bbbbbb']])
    })

    // Keys are not guaranteed unique in the list (links of attached remote report items, a
    // refresh that catches the server half-way through a reorder), and rows keyed by them left
    // an orphaned row behind that mirrored whatever was typed into another one.
    it('keeps one row per link and edits only that link when two links share a key', async () => {
        const { wrapper, linkValues } = mountForm({
            links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'dupkey'), linkValue(3, NEWS, 'cccccc'), linkValue(4, NVD, 'dupkey')]
        })

        await wrapper.findAll('[data-test="link-insert"]')[1].trigger('click')
        await flushPromises()

        const inputs = () => wrapper.findAll('[data-test="link-row"] input')
        expect(linkValues).toHaveLength(5)
        expect(inputs()).toHaveLength(5)

        await inputs()[1].setValue('https://typed.example/')
        await flushPromises()

        expect(linkValues.map((value) => value.value)).toEqual([VENDOR, 'https://typed.example/', NVD, NEWS, NVD])
        expect(inputs().map((input) => input.element.value)).toEqual(linkValues.map((value) => value.value))
    })

    it('adds a link with the Add value button every attribute has, the link one beside it', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa')], newsItemLinks: [NEWS] })

        const add = wrapper.get('[data-test="link-add"]')
        expect(add.text()).toBe('Add value')
        expect(add.attributes('aria-label')).toBe('Add link')
        expect(add.classes()).toContain('attribute-add-button')
        expect(add.element.parentElement?.querySelector('[data-test="link-from-news-items"]')).not.toBeNull()

        await add.trigger('click')
        await flushPromises()
        expect(linkValues).toHaveLength(2)
    })

    it('adds the links of attached news items, filling an empty row first', async () => {
        const { wrapper, linkValues } = mountForm({
            links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, '', 'bbbbbb')],
            newsItemLinks: [VENDOR, NEWS]
        })

        const offered = wrapper.findAll('[data-test="link-from-news-item"]')
        expect(offered.map((item) => item.text())).toEqual([NEWS])

        await offered[0].trigger('click')
        await flushPromises()
        expect(pairs(linkValues)).toEqual([
            [VENDOR, 'aaaaaa'],
            [NEWS, 'bbbbbb']
        ])
    })
})

describe('pasting a list of links', () => {
    const PASTED = ['https://a.example/1', 'https://b.example/2', 'https://c.example/3']
    let notifications

    const onNotification = (event) => notifications.push(event.detail)

    /** Paste `text` into the input of row `row`; `select` selects its whole text first. */
    const paste = async (wrapper, row, text, { select = false } = {}) => {
        const input = wrapper.findAll('[data-test="link-row"] input')[row].element
        input.focus()
        if (select) input.setSelectionRange(0, input.value.length)
        else input.setSelectionRange(input.value.length, input.value.length)
        const event = new Event('paste', { bubbles: true, cancelable: true })
        event.clipboardData = { getData: (type) => (type === 'text/plain' ? text : '') }
        input.dispatchEvent(event)
        await flushPromises()
        return event
    }

    const isKey = (key) => /^[a-z0-9]{6}$/.test(key)

    /** A fake core: each add gets the next id and a key of its own. */
    const fakeCore = (firstId) => {
        let nextId = firstId
        vi.mocked(updateReportItem).mockImplementation(async (_id, data) => {
            if (!data.add) return { data: {} }
            const id = nextId++
            return { data: { attribute_id: id, attribute_value: '', attribute_value_description: `srv${id}k`, attribute_version: 1 } }
        })
        vi.mocked(getReportItemData).mockImplementation(async (_id, data) => ({ data: data ?? {} }))
    }

    const requests = () =>
        vi
            .mocked(updateReportItem)
            .mock.calls.map(([, data]) =>
                data.add ? ['add'] : data.update ? ['update', data.attribute_id, data.attribute_value, data.value_description] : ['other']
            )

    beforeEach(() => {
        setActivePinia(createPinia())
        vi.clearAllMocks()
        vi.spyOn(AuthService, 'hasPermission').mockReturnValue(true)
        notifications = []
        window.addEventListener('notification', onNotification)
    })

    afterEach(() => {
        window.removeEventListener('notification', onNotification)
        vi.mocked(updateReportItem).mockResolvedValue({ data: {} })
        vi.mocked(getReportItemData).mockResolvedValue({ data: {} })
    })

    it('gives every pasted link a row of its own, starting with the empty row pasted into', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, '', 'aaaaaa')] })

        const event = await paste(wrapper, 0, `${PASTED.join('\n')}\n`)

        expect(event.defaultPrevented).toBe(true)
        expect(linkValues.map((value) => value.value)).toEqual(PASTED)
        expect(linkValues[0].value_description).toBe('aaaaaa')
        const keys = linkValues.map((value) => value.value_description)
        expect(keys.every(isKey)).toBe(true)
        expect(new Set(keys).size).toBe(3)
        expect(wrapper.findAll('[data-test="link-row"] input').map((input) => input.element.value)).toEqual(PASTED)
        expect(notifications).toEqual([])
    })

    it('leaves the paste of a single link to the browser', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, '', 'aaaaaa')] })

        const event = await paste(wrapper, 0, `${VENDOR}\n`)

        expect(event.defaultPrevented).toBe(false)
        expect(linkValues).toHaveLength(1)
    })

    it('keeps the text of a row pasted into and puts the links right after it', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')] })

        await paste(wrapper, 0, PASTED.slice(0, 2).join('\n'))

        expect(linkValues.map((value) => value.value)).toEqual([VENDOR, PASTED[0], PASTED[1], NVD])
        expect(pairs(linkValues)[0]).toEqual([VENDOR, 'aaaaaa'])
        expect(pairs(linkValues)[3]).toEqual([NVD, 'bbbbbb'])
    })

    it('replaces the text of a row that is wholly selected', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')] })

        await paste(wrapper, 0, PASTED.slice(0, 2).join('\n'), { select: true })

        expect(linkValues.map((value) => value.value)).toEqual([PASTED[0], PASTED[1], NVD])
        expect(linkValues[0].value_description).toBe('aaaaaa')
    })

    it('fills the empty rows below first', async () => {
        const { wrapper, linkValues } = mountForm({
            links: [linkValue(1, '', 'aaaaaa'), linkValue(2, '', 'bbbbbb'), linkValue(3, NVD, 'cccccc')]
        })

        await paste(wrapper, 0, PASTED.join('\n'))

        expect(linkValues.map((value) => value.value)).toEqual([...PASTED, NVD])
        expect(linkValues.map((value) => value.value_description).slice(0, 2)).toEqual(['aaaaaa', 'bbbbbb'])
        expect(pairs(linkValues)[3]).toEqual([NVD, 'cccccc'])
    })

    it('skips the links already listed, and says so', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, PASTED[1], 'aaaaaa'), linkValue(2, '', 'bbbbbb')] })

        await paste(wrapper, 1, PASTED.join('\n'))

        expect(linkValues.map((value) => value.value)).toEqual([PASTED[1], PASTED[0], PASTED[2]])
        expect(notifications).toEqual([{ type: 'info', message: 'Already in the list, not added again: 1.' }])
    })

    it('adds no more links than the attribute takes, and says so', async () => {
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa')], group: { max_occurrence: 2 } })

        await paste(wrapper, 0, PASTED.join('\n'))

        expect(linkValues.map((value) => value.value)).toEqual([VENDOR, PASTED[0]])
        expect(notifications).toEqual([{ type: 'info', message: 'Not added, the list is full (at most 2): 2.' }])
    })

    it('saves the links pasted into the last row without moving the others', async () => {
        fakeCore(3)
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, '', 'bbbbbb')], edit: true })

        await paste(wrapper, 1, PASTED.join('\n'))

        expect(pairs(linkValues)).toEqual([
            [VENDOR, 'aaaaaa'],
            [PASTED[0], 'bbbbbb'],
            [PASTED[1], 'srv3k'],
            [PASTED[2], 'srv4k']
        ])
        expect(requests()).toEqual([
            ['update', 2, PASTED[0], 'bbbbbb'],
            ['add'],
            ['add'],
            ['update', 3, PASTED[1], 'srv3k'],
            ['update', 4, PASTED[2], 'srv4k']
        ])
    })

    it('puts links pasted in the middle in place with one pass over the rows below', async () => {
        fakeCore(3)
        const { wrapper, linkValues } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')], edit: true })

        await paste(wrapper, 0, PASTED.slice(0, 2).join('\n'))

        expect(pairs(linkValues)).toEqual([
            [VENDOR, 'aaaaaa'],
            [PASTED[0], 'srv3k'],
            [PASTED[1], 'srv4k'],
            [NVD, 'bbbbbb']
        ])
        expect(linkValues.map((value) => value.id)).toEqual([1, 2, 3, 4])
        expect(requests()).toEqual([
            ['add'],
            ['add'],
            ['update', 2, PASTED[0], 'srv3k'],
            ['update', 3, PASTED[1], 'srv4k'],
            ['update', 4, NVD, 'bbbbbb']
        ])
    })

    it('leaves the new links at the end when somebody else holds a row below', async () => {
        fakeCore(3)
        const { wrapper, linkValues } = mountForm({
            links: [linkValue(1, VENDOR, 'aaaaaa'), { ...linkValue(2, NVD, 'bbbbbb'), locked: true }],
            edit: true
        })

        await paste(wrapper, 0, PASTED.slice(0, 2).join('\n'))

        expect(pairs(linkValues)).toEqual([
            [VENDOR, 'aaaaaa'],
            [NVD, 'bbbbbb'],
            [PASTED[0], 'srv3k'],
            [PASTED[1], 'srv4k']
        ])
        expect(requests().filter(([kind]) => kind === 'update')).toEqual([
            ['update', 3, PASTED[0], 'srv3k'],
            ['update', 4, PASTED[1], 'srv4k']
        ])
    })
})

describe('citing links from text attributes', () => {
    beforeEach(() => {
        setActivePinia(createPinia())
        vi.clearAllMocks()
        vi.spyOn(AuthService, 'hasPermission').mockReturnValue(true)
    })

    it('treats exactly the text types as citing', () => {
        expect([...CITING_TYPES]).toEqual(['STRING', 'TEXT', 'RICH_TEXT'])
    })

    it('inserts a citation token and shows what it resolves to', async () => {
        const { wrapper, textValues } = mountForm({
            links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')],
            text: 'Fixed upstream'
        })

        const offered = wrapper.findAll('[data-test="cite-link"]')
        expect(offered.map((item) => item.text())).toEqual(['vendor.example/advisory', 'nvd.nist.gov/vuln/detail/CVE-2026-0001'])

        await offered[1].trigger('click')
        await flushPromises()

        expect(textValues[0].value).toBe('Fixed upstream [#bbbbbb]')
        expect(wrapper.find('[data-test="reference-chip"]').text()).toBe('[#bbbbbb]nvd.nist.gov/vuln/detail/CVE-2026-0001')
    })

    it('tracks the cited link across adjacent and repeated tags and clears it on blur', async ({ onTestFinished }) => {
        const text = 'See [#aaaaaa][#bbbbbb][#aaaaaa]'
        const { wrapper } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa'), linkValue(2, NVD, 'bbbbbb')], text })
        const field = wrapper.get('textarea')
        const currentLinks = () => wrapper.findAll('[data-test="reference-chip"][aria-current="true"]').map((chip) => chip.attributes('href'))
        const moveCaret = async (position, event) => {
            field.element.setSelectionRange(position, position)
            await field.trigger(event)
        }

        document.body.appendChild(wrapper.element)
        onTestFinished(() => wrapper.unmount())
        field.element.focus()
        await moveCaret(text.indexOf('bbbbbb'), 'click')
        expect(currentLinks()).toEqual([NVD])
        await moveCaret(text.lastIndexOf('aaaaaa'), 'keyup')
        expect(currentLinks()).toEqual([VENDOR])
        await moveCaret(1, 'keyup')
        expect(currentLinks()).toEqual([])
        await moveCaret(text.indexOf('aaaaaa'), 'click')
        expect(currentLinks()).toEqual([VENDOR])
        field.element.blur()
        await flushPromises()
        expect(currentLinks()).toEqual([])
    })

    it('saves an inserted citation in edit mode', async () => {
        const { wrapper } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa')], text: 'See', edit: true })

        await wrapper.find('[data-test="cite-link"]').trigger('click')
        await flushPromises()

        const saved = vi.mocked(updateReportItem).mock.calls.map(([, data]) => data)
        expect(saved).toContainEqual(expect.objectContaining({ update: true, attribute_id: 50, attribute_value: 'See [#aaaaaa]' }))
    })

    it('flags a citation whose link was deleted', () => {
        const { wrapper } = mountForm({ links: [linkValue(1, VENDOR, 'aaaaaa')], text: 'See [#gone00] and [#aaaaaa]' })

        expect(wrapper.find('[data-test="reference-missing"]').text()).toContain('[#gone00]')
        expect(wrapper.findAll('[data-test="reference-chip"]')).toHaveLength(1)
    })
})
