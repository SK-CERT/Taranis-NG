import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mountWithPlugins } from '../helpers/mount-helpers'
import NewsItemAttribute from '@/components/assess/NewsItemAttribute.vue'

const apiMocks = vi.hoisted(() => ({ downloadAttachment: vi.fn() }))

vi.mock('@/api/analyze', () => ({ downloadAttachment: apiMocks.downloadAttachment }))

const mountAttribute = (attribute: Record<string, unknown>) =>
    mountWithPlugins(NewsItemAttribute, {
        props: {
            attribute: { id: 7, key: 'مفتاح attribute', value: 'قيمة value', binary_mime_type: '', ...attribute },
            newsItemData: { id: 42 }
        }
    })

describe('NewsItemAttribute direction-safe rendering', () => {
    beforeEach(() => {
        vi.clearAllMocks()
    })

    it('uses logical spacing and isolates directly rendered text', () => {
        const wrapper = mountAttribute({})
        const isolatedText = wrapper.findAll('bdi[dir="auto"]')
        const keyContainer = wrapper.find('bdi[dir="auto"]').element.parentElement

        expect(isolatedText.map((value) => value.text())).toEqual(['مفتاح attribute', 'قيمة value'])
        // pe-* is padding-inline-end, so the gap follows the reading direction.
        expect(keyContainer?.classList.contains('pe-6')).toBe(true)
        expect(keyContainer?.style.marginRight).toBe('')
    })

    it('renders an attribute without a mime type as text, not as a file to download', () => {
        // Older manually extracted attributes were stored with a null mime type.
        const wrapper = mountAttribute({ binary_mime_type: null })

        expect(wrapper.findAll('bdi[dir="auto"]').map((value) => value.text())).toEqual(['مفتاح attribute', 'قيمة value'])
        expect(wrapper.find('.mdi-cloud-download').exists()).toBe(false)
        expect(wrapper.find('[data-test="news-item-attribute-copy"]').exists()).toBe(true)
    })

    it('preserves the binary download target and isolates its displayed value', async () => {
        const wrapper = mountAttribute({ binary_mime_type: 'application/pdf', value: 'تقرير report.pdf' })

        expect(wrapper.findAll('bdi[dir="auto"]').map((value) => value.text())).toEqual(['مفتاح attribute', 'تقرير report.pdf'])
        expect(wrapper.find('.mdi-cloud-download').exists()).toBe(true)
        await wrapper.find('button').trigger('click')

        expect(apiMocks.downloadAttachment).toHaveBeenCalledOnce()
        expect(apiMocks.downloadAttachment).toHaveBeenCalledWith('/assess/news-item-data/42/attributes/7/file', undefined)
    })
})
