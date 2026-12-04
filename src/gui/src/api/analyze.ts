import ApiService from '@/services/api_service'
import { tagFilterQuery } from '@/api/tags'

function buildFilterQueryString(filter_data) {
    let filter = '?offset=' + encodeURIComponent(filter_data.offset || 0)
    filter += '&limit=' + encodeURIComponent(filter_data.limit || 50)
    filter += '&sort=' + encodeURIComponent(filter_data.filter.sort)

    if (filter_data.filter.search != '') {
        filter += '&search=' + encodeURIComponent(filter_data.filter.search)
    }
    if (filter_data.filter.completed != 'ALL') {
        filter += '&completed=' + encodeURIComponent(filter_data.filter.completed)
    }
    if (filter_data.filter.range != 'ALL') {
        filter += '&range=' + encodeURIComponent(filter_data.filter.range)
    }
    if (filter_data.group) {
        filter += '&group=' + encodeURIComponent(filter_data.group)
    }
    // Only reports of the report type picked in the Analyze sidebar.
    if (filter_data.filter.report_item_type_id) {
        filter += '&report_item_type_id=' + encodeURIComponent(filter_data.filter.report_item_type_id)
    }
    // Only reports of a shipped type (e.g. 'cvd': the GCVE and CVE products take CVD Reports alone).
    if (filter_data.type) {
        filter += '&type=' + encodeURIComponent(filter_data.type)
    }
    filter += tagFilterQuery(filter_data.filter)
    return filter
}

export function getAllReportItemGroups() {
    return ApiService.get('/analyze/report-item-groups')
}

export function getAllReportItems(filter_data) {
    return ApiService.getWithCancel('screenData', '/analyze/report-items' + buildFilterQueryString(filter_data))
}

export async function getAllReportItemsUnpaginated(filter_data) {
    // Get all items with pagination for select all functionality
    const PAGE_SIZE = 200
    let allItems = []
    let hasMore = true
    let totalCount = 0

    filter_data.offset = 0
    filter_data.limit = PAGE_SIZE

    while (hasMore) {
        const filter = buildFilterQueryString(filter_data)
        const response = await ApiService.get('/analyze/report-items' + filter)

        if (response?.data?.items) {
            allItems = allItems.concat(response.data.items)
            totalCount = response.data.total_count || 0

            // Check if we got fewer items than requested, or if we've reached the total
            if (response.data.items.length < PAGE_SIZE || allItems.length >= totalCount) {
                hasMore = false
            } else {
                filter_data.offset += PAGE_SIZE
            }
        } else {
            hasMore = false
        }
    }

    return {
        data: {
            items: allItems,
            total_count: totalCount
        }
    }
}

export function getReportItem(report_item_id) {
    return ApiService.get('/analyze/report-items/' + report_item_id)
}

export function getReportItemData(report_item_id, data) {
    let params = ''
    if (data.update !== undefined) {
        params += '&update=' + encodeURIComponent(data.update)
    }
    if (data.add !== undefined) {
        params += '&add=' + encodeURIComponent(data.add)
    }
    if (data.title !== undefined) {
        params += '&title=' + encodeURIComponent(data.title)
    }
    if (data.title_prefix !== undefined) {
        params += '&title_prefix=' + encodeURIComponent(data.title_prefix)
    }
    if (data.state_id !== undefined) {
        params += '&state_id=' + encodeURIComponent(data.state_id)
    }
    if (data.attribute_id !== undefined) {
        params += '&attribute_id=' + encodeURIComponent(data.attribute_id)
    }
    if (data.completed !== undefined) {
        params += '&completed=' + encodeURIComponent(data.completed)
    }
    // The ids themselves: `for...in` over the array gave its indexes, so another user's view
    // fetched (and showed) whichever news items had ids 0, 1, ... instead of the ones added.
    if (data.aggregate_ids !== undefined) {
        params += '&aggregate_ids=' + encodeURIComponent(Array.from(data.aggregate_ids).join('--'))
    }
    if (data.remote_report_item_ids !== undefined) {
        params += '&remote_report_item_ids=' + encodeURIComponent(Array.from(data.remote_report_item_ids).join('--'))
    }
    // A translated value is read in its language; without it core answers with the source's value
    // and version, and the next save of the translation is refused as a conflict.
    if (data.language) {
        params += '&language=' + encodeURIComponent(data.language)
    }
    if (data.source_language) {
        params += '&source_language=' + encodeURIComponent(data.source_language)
    }

    // Deliberately the first '&' only: it becomes the '?' that opens the query
    // string, and the rest must stay as separators. Not a sanitizer, despite
    // what CodeQL's js/incomplete-sanitization rule makes of it.
    params = params.replace('&', '?')

    return ApiService.get('/analyze/report-items/' + report_item_id + '/data' + params)
}

export function createNewReportItem(data) {
    const payload = {
        uuid: data.uuid || null,
        title: data.title,
        title_prefix: data.title_prefix,
        report_item_type_id: data.report_item_type_id,
        state_id: data.state_id,
        news_item_aggregates: data.news_item_aggregates || [],
        remote_report_items: data.remote_report_items || [],
        attributes: data.attributes || [],
        // The language it is written in; left out, core takes the author's default.
        language: data.language || null,
        tag_ids: data.tag_ids || []
    }

    return ApiService.post('/analyze/report-items', payload)
}

// CVE IDs of CVD Reports, reserved and rejected through the organisation's CVE Services account.
export function reserveCveId(report_item_id: number) {
    return ApiService.post(`/analyze/report-items/${report_item_id}/cve-id`, {})
}

export function rejectCveId(report_item_id: number, reason: string) {
    return ApiService.post(`/analyze/report-items/${report_item_id}/cve-id/reject`, { reason })
}

// A CVE's published record as values of a CVD Report's fields, to fill one being written.
export function getCveRecordCvd(cveId: string) {
    return ApiService.get(`/analyze/cve-records/${encodeURIComponent(cveId)}/cvd`)
}

// Fill the empty fields of a saved CVD Report from a CVE's published record.
export function fillCvdFromCve(report_item_id: number, cveId: string) {
    return ApiService.post(`/analyze/report-items/${report_item_id}/cvd-fill`, { cve_id: cveId })
}

// Whether CVD Reports can be published as GCVE records (GNA number set) and as CVE records (CNA account set).
export function getCvdStatus() {
    return ApiService.get('/analyze/cvd-status')
}

/** Make `tagIds` the report's tags. */
export function setReportItemTags(report_item_id, tagIds) {
    return ApiService.put('/analyze/report-items/' + report_item_id + '/tags', { tag_ids: tagIds })
}

export function deleteReportItem(report_item) {
    return ApiService.delete('/analyze/report-items/' + report_item.id)
}

export function updateReportItem(report_item_id, data) {
    return ApiService.put('/analyze/report-items/' + report_item_id, data)
}

export function getReportItemLocks(report_item_id) {
    return ApiService.get('/analyze/report-items/' + report_item_id + '/field-locks')
}

export function lockReportItem(report_item_id, data) {
    return ApiService.put('/analyze/report-items/' + report_item_id + '/field-locks/' + data.field_id + '/lock', data)
}

export function unlockReportItem(report_item_id, data) {
    return ApiService.put('/analyze/report-items/' + report_item_id + '/field-locks/' + data.field_id + '/unlock', data)
}

export function holdLockReportItem(report_item_id, data) {
    return ApiService.put('/analyze/report-items/' + report_item_id + '/field-locks/' + data.field_id + '/hold', data)
}

export function getAllReportItemTypes() {
    return ApiService.get('/analyze/report-item-types')
}

export function getAttributeEnums(filter) {
    return ApiService.get(
        '/analyze/report-item-attributes/' +
            filter.attribute_id +
            '/enums?search=' +
            filter.search +
            '&offset=' +
            filter.offset +
            '&limit=' +
            filter.limit
    )
}

export function removeAttachment(data) {
    return ApiService.delete('/analyze/report-items/' + data.report_item_id + '/file-attributes/' + data.attribute_id)
}

export function uploadAttachment(report_item_id, attribute_group_item_id, file, description = '') {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('attribute_group_item_id', String(attribute_group_item_id))
    formData.append('description', description)
    return ApiService.upload('/analyze/report-items/' + report_item_id + '/file-attributes', formData)
}

export function updateAttachmentDescription(data) {
    return ApiService.put('/analyze/report-items/' + data.report_item_id + '/file-attributes/' + data.attribute_id, {
        description: data.description
    })
}

// `context` lets core apply the AI provider's TLP limit: the saved report's id, or for a report
// still being written the values of its TLP fields (omitted when its type has none).
export function aiGenerate(attribute_id, news_item_agreggate_ids, context: { report_item_id?: number; tlp?: string[] } = {}) {
    return ApiService.post('/analyze/report-item-attributes/' + attribute_id + '/llm-generate', {
        news_item_agreggate_ids,
        ...context
    })
}

export type TranslateRequest = {
    languages?: string[]
    fields?: string[]
    overwrite_manual?: boolean
}

// Fields of one language answer with the result; anything bigger starts a background job
// (202) whose progress arrives as 'report-item-translation-progress'.
export function translateReportItem(report_item_id: number, data: TranslateRequest) {
    return ApiService.post('/analyze/report-items/' + report_item_id + '/translate', data)
}

// Marks the AI translations of one language as reviewed, keeping their text: the `fields`
// named ("title", "title_prefix", attribute ids), or all of them.
export function reviewReportItemTranslations(report_item_id: number, data: { language: string; fields?: string[] }) {
    return ApiService.post('/analyze/report-items/' + report_item_id + '/translations/review', data)
}

export function getReportItemsByAggregate(aggregate_id) {
    return ApiService.get('/analyze/report-items-by-aggregate/' + aggregate_id)
}

export function downloadAttachment(download_link, optional_file_name) {
    return ApiService.download(download_link, undefined, optional_file_name)
}

export function downloadReportItemAttachment(report_item_id, attribute_id, optional_file_name) {
    return ApiService.download(
        '/analyze/report-items/' + report_item_id + '/file-attributes/' + attribute_id + '/file',
        undefined,
        optional_file_name
    )
}
