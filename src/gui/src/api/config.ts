import ApiService from '@/services/api_service'

export function reloadDictionaries(type) {
    return ApiService.get('/config/reload-enum-dictionaries/' + type)
}

export function getAllAttributes(filter) {
    return ApiService.get('/config/attributes?search=' + filter.search)
}

export function createNewAttribute(attribute) {
    return ApiService.post('/config/attributes', attribute)
}

export function updateAttribute(attribute) {
    return ApiService.put('/config/attributes/' + attribute.id, attribute)
}

export function deleteAttribute(attribute) {
    return ApiService.delete('/config/attributes/' + attribute.id)
}

export function getAttributeEnums(filter) {
    return ApiService.get(
        '/config/attributes/' + filter.attribute_id + '/enums?search=' + filter.search + '&offset=' + filter.offset + '&limit=' + filter.limit
    )
}

export function addAttributeEnum(attribute_id, data) {
    return ApiService.post('/config/attributes/' + attribute_id + '/enums', data)
}

export function updateAttributeEnum(attribute_id, enum_id, data) {
    return ApiService.put('/config/attributes/' + attribute_id + '/enums/' + enum_id, data)
}

// The languages an attribute's constants are translated into: those of the report types using it.
export function getAttributeLanguages(attribute_id: number) {
    return ApiService.get('/config/attributes/' + attribute_id + '/languages')
}

// Translates up to a batch of constants still missing `language`; `remaining` says how many are left.
export function translateAttributeEnums(
    attribute_id: number,
    data: { language: string; ai_provider_id: number; source_language: string | null }
) {
    return ApiService.post('/config/attributes/' + attribute_id + '/enums/translate', data)
}

export function deleteAttributeEnum(attribute_id, attribute_enum_id) {
    return ApiService.delete('/config/attributes/' + attribute_id + '/enums/' + attribute_enum_id)
}

export function getAllAiProviders(filter) {
    return ApiService.get('/config/aiproviders?search=' + filter.search)
}

export function createNewAiProvider(ai_provider) {
    return ApiService.post('/config/aiproviders', ai_provider)
}

export function updateAiProvider(ai_provider) {
    return ApiService.put('/config/aiprovider/' + ai_provider.id, ai_provider)
}

export function deleteAiProvider(ai_provider) {
    return ApiService.delete('/config/aiprovider/' + ai_provider.id)
}

export function getAllAttributeExtractionRules(filter) {
    return ApiService.get('/config/attribute-extraction-rules?search=' + filter.search)
}

export function createNewAttributeExtractionRule(rule) {
    return ApiService.post('/config/attribute-extraction-rules', rule)
}

export function updateAttributeExtractionRule(rule) {
    return ApiService.put('/config/attribute-extraction-rules/' + rule.id, rule)
}

export function deleteAttributeExtractionRule(rule) {
    return ApiService.delete('/config/attribute-extraction-rules/' + rule.id)
}

export function getAllAuthProviders(filter) {
    return ApiService.get('/config/auth-providers?search=' + filter.search)
}

export function createNewAuthProvider(auth_provider) {
    return ApiService.post('/config/auth-providers', auth_provider)
}

export function updateAuthProvider(auth_provider) {
    return ApiService.put('/config/auth-providers/' + auth_provider.id, auth_provider)
}

export function deleteAuthProvider(auth_provider) {
    return ApiService.delete('/config/auth-providers/' + auth_provider.id)
}

export function importSamlMetadata(payload) {
    return ApiService.post('/config/auth-providers/saml/import-metadata', payload)
}

export function generateSamlKeypair(sp_entity_id) {
    return ApiService.post('/config/auth-providers/saml/generate-keypair', { sp_entity_id })
}

export function verifySamlFederation(payload) {
    return ApiService.post('/config/auth-providers/saml/verify-federation', payload)
}

export function verifyOauthProvider(payload) {
    return ApiService.post('/config/auth-providers/oauth/verify', payload)
}

export function getSecuritySettings() {
    return ApiService.get('/config/security')
}

export function updateSecuritySettings(settings) {
    return ApiService.put('/config/security', settings)
}

export function getTraefikSettings() {
    return ApiService.get('/config/traefik')
}

export function updateTraefikSettings(settings) {
    return ApiService.put('/config/traefik', settings)
}

export function getTraefikCertificates() {
    return ApiService.get('/config/traefik/certificates')
}

export function getNotificationSettings() {
    return ApiService.get('/config/notifications')
}

export function saveNotificationEvents(events) {
    return ApiService.put('/config/notifications/events', { events })
}

export function saveNotificationChannel(kind, payload) {
    return ApiService.put('/config/notifications/channels/' + encodeURIComponent(kind), payload)
}

export function testNotificationChannel(kind, payload) {
    return ApiService.post('/config/notifications/channels/' + encodeURIComponent(kind) + '/test', payload)
}

// An organization's GCVE and CVE publishing: its GNA, its CVE Services account (the API key is
// write-only) and the webs publishing its records.
export function getOrganizationGcve(organizationId) {
    return ApiService.get(`/config/organizations/${organizationId}/gcve`)
}

export function saveOrganizationGcve(organizationId, settings) {
    return ApiService.put(`/config/organizations/${organizationId}/gcve`, settings)
}

// Checks the GNA against the gcve.eu directory, and asks the endpoints of the webs publishing it.
export function checkOrganizationGcve(organizationId) {
    return ApiService.post(`/config/organizations/${organizationId}/gcve/check`, {})
}

export function testOrganizationCveServices(organizationId, account) {
    return ApiService.post(`/config/organizations/${organizationId}/cve-services/test`, account)
}

export function getNotificationOutbox(status, limit = 100) {
    const query = new URLSearchParams({ limit: String(limit) })
    if (status) query.set('status', status)
    return ApiService.get('/config/notifications/outbox?' + query.toString())
}

export function retryNotification(id) {
    return ApiService.post('/config/notifications/outbox/' + id + '/retry', {})
}

export function updateUserStatus(user_id, status) {
    return ApiService.put('/config/users/' + user_id + '/status', { status: status })
}

export function getAllApiKeys(filter: { search?: string; user_id?: number | null } = {}) {
    const query = new URLSearchParams()
    if (filter.search) query.set('search', filter.search)
    if (filter.user_id) query.set('user_id', String(filter.user_id))
    const suffix = query.toString()
    return ApiService.get('/config/api-keys' + (suffix ? '?' + suffix : ''))
}

export function getApiKeyPermissions(user_id: number) {
    return ApiService.get('/config/api-keys/permissions?user_id=' + encodeURIComponent(String(user_id)))
}

export function createApiKey(api_key) {
    return ApiService.post('/config/api-keys', api_key)
}

export function updateApiKey(id: number, changes) {
    return ApiService.put('/config/api-keys/' + id, changes)
}

export function deleteApiKey(id: number) {
    return ApiService.delete('/config/api-keys/' + id)
}

export function resetUserMfa(user_id, options) {
    const body = options ? { reset_totp: !!options.reset_totp, reset_passkeys: !!options.reset_passkeys } : {}
    return ApiService.post('/config/users/' + user_id + '/reset-mfa', body)
}

export function getAllDataProviders(filter) {
    return ApiService.get('/config/data-providers?search=' + filter.search)
}

export function createNewDataProvider(data_provider) {
    return ApiService.post('/config/data-providers', data_provider)
}

export function updateDataProvider(data_provider) {
    return ApiService.put('/config/data-provider/' + data_provider.id, data_provider)
}

export function deleteDataProvider(data_provider) {
    return ApiService.delete('/config/data-provider/' + data_provider.id)
}

export function getAllReportItemTypes(filter) {
    return ApiService.get('/config/report-item-types?search=' + filter.search)
}

export function createNewReportItemType(report_item_type) {
    return ApiService.post('/config/report-item-types', report_item_type)
}

export function deleteReportItemType(report_item_type) {
    return ApiService.delete('/config/report-item-types/' + report_item_type.id)
}

export function updateReportItemType(report_item_type) {
    return ApiService.put('/config/report-item-types/' + report_item_type.id, report_item_type)
}

export function setReportItemTypeEnabled(reportType: { id: string | number }, enabled: boolean) {
    // The list's switch has its own endpoint: the full PUT rewrites the whole type, and refuses
    // a shipped one (the CVD Report), which can only be switched.
    return ApiService.put(`/config/report-item-types/${reportType.id}/enabled`, { enabled })
}

export function exportReportTypes(data: { selection: Array<string | number> }) {
    // Keep the response observable by the caller so the UI can report failures
    // instead of treating a failed download as a successful export.
    return ApiService.post('/config/export-report-types', data, { responseType: 'blob' })
}

export function importReportTypes(form_data) {
    return ApiService.upload('/config/import-report-types', form_data)
}

// Translates labels of a report type being edited; nothing is stored until the type is saved.
// A saved type's `report_item_type_id` adds its own glossary entries to the instance's.
export function translateReportItemTypeLabels(data: {
    texts: Record<string, string>
    source_language: string | null
    target_language: string
    ai_provider_id: number | null
    report_item_type_id?: number | null
}) {
    return ApiService.post('/config/report-item-types/translate-labels', data)
}

export function getAllProductFormats(filter) {
    return ApiService.get('/config/product-formats?search=' + filter.search)
}

export function createNewProductFormat(product_format) {
    return ApiService.post('/config/product-formats', product_format)
}

export function deleteProductFormat(product_format) {
    return ApiService.delete('/config/product-formats/' + product_format.id)
}

export function updateProductFormat(product_format) {
    return ApiService.put('/config/product-formats/' + product_format.id, product_format)
}

export function getAllProductPresets(filter) {
    return ApiService.get('/config/product-presets?search=' + encodeURIComponent(filter.search ?? ''))
}

/** The formats, channels and public webs a product preset can be made of. */
export function getProductPresetOptions() {
    return ApiService.get('/config/product-presets/options')
}

export function createProductPreset(productPreset) {
    return ApiService.post('/config/product-presets', productPreset)
}

export function updateProductPreset(productPreset) {
    return ApiService.put('/config/product-presets/' + productPreset.id, productPreset)
}

export function setProductPresetEnabled(productPreset: { id: string | number }, enabled: boolean) {
    // The list's switch has its own endpoint: the full PUT rewrites deliveries and webs, and
    // refuses a shipped preset (GCVE Advisory, CVE Record), which can only be switched.
    return ApiService.put(`/config/product-presets/${productPreset.id}/enabled`, { enabled })
}

export function deleteProductPreset(productPreset) {
    return ApiService.delete('/config/product-presets/' + productPreset.id)
}

export function getAllPermissions(filter) {
    return ApiService.get('/config/permissions?search=' + filter.search)
}

export function getAllExternalPermissions(filter) {
    return ApiService.get('/config/external-permissions?search=' + filter.search)
}

export function getAllRoles(filter) {
    return ApiService.get('/config/roles?search=' + filter.search)
}

export function createNewRole(role) {
    return ApiService.post('/config/roles', role)
}

export function updateRole(role) {
    return ApiService.put('/config/roles/' + role.id, role)
}

export function deleteRole(role) {
    return ApiService.delete('/config/roles/' + role.id)
}

export function getAllACLEntries(filter) {
    return ApiService.get('/config/acls?search=' + filter.search)
}

export function createNewACLEntry(acl) {
    return ApiService.post('/config/acls', acl)
}

export function updateACLEntry(acl) {
    return ApiService.put('/config/acls/' + acl.id, acl)
}

export function deleteACLEntry(acl) {
    return ApiService.delete('/config/acls/' + acl.id)
}

export function getAllOrganizations(filter) {
    return ApiService.get('/config/organizations?search=' + filter.search)
}

export function createNewOrganization(organization) {
    return ApiService.post('/config/organizations', organization)
}

export function updateOrganization(organization) {
    return ApiService.put('/config/organizations/' + organization.id, organization)
}

export function deleteOrganization(organization) {
    return ApiService.delete('/config/organizations/' + organization.id)
}

export function getAllUsers(filter) {
    return ApiService.get('/config/users?search=' + filter.search)
}

export function createNewUser(user) {
    return ApiService.post('/config/users', user)
}

export function updateUser(user) {
    return ApiService.put('/config/users/' + user.id, user)
}

export function deleteUser(user) {
    return ApiService.delete('/config/users/' + user.id)
}

export function getAllExternalUsers(filter) {
    return ApiService.get('/config/external-users?search=' + filter.search)
}

/** Every user of the asset administrator's organizations (an asset group's allowed users), not only external ones. */
export function getOrganizationMembers(filter) {
    return ApiService.get('/config/external-users?members=1&search=' + encodeURIComponent(filter.search ?? ''))
}

export function createNewExternalUser(user) {
    return ApiService.post('/config/external-users', user)
}

export function updateExternalUser(user) {
    return ApiService.put('/config/external-users/' + user.id, user)
}

export function deleteExternalUser(user) {
    return ApiService.delete('/config/external-users/' + user.id)
}

export function getAllSettings(filter) {
    return ApiService.get('/config/settings?search=' + filter.search)
}

export function updateSetting(setting, is_global_setting) {
    if (is_global_setting) {
        return ApiService.put('/config/settings/' + setting.id, setting)
    } else {
        return ApiService.put('/config/user-settings/' + setting.id, setting)
    }
}

export function getAllWordLists(filter) {
    return ApiService.get('/config/word-lists?search=' + filter.search)
}

export function createNewWordList(word_list) {
    return ApiService.post('/config/word-lists', word_list)
}

export function updateWordList(word_list) {
    return ApiService.put('/config/word-lists/' + word_list.id, word_list)
}

export function deleteWordList(word_list) {
    return ApiService.delete('/config/word-lists/' + word_list.id)
}

export function getAllRemoteAccesses(filter) {
    return ApiService.get('/config/remote-accesses?search=' + filter.search)
}

export function createNewRemoteAccess(remote_access) {
    return ApiService.post('/config/remote-accesses', remote_access)
}

export function updateRemoteAccess(remote_access) {
    return ApiService.put('/config/remote-accesses/' + remote_access.id, remote_access)
}

export function deleteRemoteAccess(remote_access) {
    return ApiService.delete('/config/remote-accesses/' + remote_access.id)
}

export function getAllRemoteNodes(filter) {
    return ApiService.get('/config/remote-nodes?search=' + filter.search)
}

export function createNewRemoteNode(remote_node) {
    return ApiService.post('/config/remote-nodes', remote_node)
}

export function updateRemoteNode(remote_node) {
    return ApiService.put('/config/remote-nodes/' + remote_node.id, remote_node)
}

export function setRemoteNodeEnabled(node: { id: string | number }, enabled: boolean) {
    return ApiService.put(`/config/remote-nodes/${node.id}/enabled`, { enabled })
}

export function deleteRemoteNode(remote_node) {
    return ApiService.delete('/config/remote-nodes/' + remote_node.id)
}

export function connectRemoteNode(remote_node) {
    return ApiService.get('/config/remote-nodes/' + remote_node.id + '/connect')
}

// -- Public-web nodes and their webs (branded feeds) --------------------------

export function getAllPublicWebNodes(filter) {
    return ApiService.get('/config/public-web-nodes?search=' + (filter?.search || ''))
}

export function createNewPublicWebNode(node) {
    return ApiService.post('/config/public-web-nodes', node)
}

export function updatePublicWebNode(node) {
    return ApiService.put('/config/public-web-nodes/' + node.id, node)
}

export function deletePublicWebNode(node) {
    return ApiService.delete('/config/public-web-nodes/' + node.id)
}

/** Ask the node to drop its cache now; resolves once it has, rejects with the node's error. */
export function resetPublicWebNodeCache(nodeId: number) {
    return ApiService.post('/config/public-web-nodes/' + nodeId + '/reset-cache', {})
}

export function getPublicWebs(nodeId, filter: { search?: string } = {}) {
    return ApiService.get('/config/public-web-nodes/' + nodeId + '/webs?search=' + (filter.search || ''))
}

export function createNewPublicWeb(nodeId, web) {
    return ApiService.post('/config/public-web-nodes/' + nodeId + '/webs', web)
}

export function updatePublicWeb(nodeId, web) {
    return ApiService.put('/config/public-web-nodes/' + nodeId + '/webs/' + web.id, web)
}

export function deletePublicWeb(nodeId, web) {
    return ApiService.delete('/config/public-web-nodes/' + nodeId + '/webs/' + web.id)
}

export function getPublicWebImage(nodeId, webId, kind) {
    return ApiService.get('/config/public-web-nodes/' + nodeId + '/webs/' + webId + '/images/' + kind, { responseType: 'blob' })
}

export function uploadPublicWebImage(nodeId, webId, kind, formData) {
    return ApiService.upload('/config/public-web-nodes/' + nodeId + '/webs/' + webId + '/images/' + kind, formData)
}

export function deletePublicWebImage(nodeId, webId, kind) {
    return ApiService.delete('/config/public-web-nodes/' + nodeId + '/webs/' + webId + '/images/' + kind)
}

export function getAllPublicWebTemplates(filter: { search?: string } = {}) {
    return ApiService.get('/config/public-web-templates?search=' + (filter.search || ''))
}

export function createPublicWebTemplate(template) {
    return ApiService.post('/config/public-web-templates', template)
}

export function updatePublicWebTemplate(template) {
    return ApiService.put('/config/public-web-templates/' + template.id, template)
}

export function deletePublicWebTemplate(template) {
    return ApiService.delete('/config/public-web-templates/' + template.id)
}

/** What a template preview can show: every web (and whether its node can render), and the products for the chosen web. */
export function getPublicWebTemplatePreviewOptions(query: {
    product_preset_id?: number | null
    report_item_type_id?: number | null
    /** A built-in template's name: the products it shows in. */
    builtin?: string | null
    web_id?: number | null
    public_web_ids?: number[]
}) {
    const params = new URLSearchParams()
    if (query.product_preset_id != null) params.set('product_preset_id', String(query.product_preset_id))
    if (query.report_item_type_id != null) params.set('report_item_type_id', String(query.report_item_type_id))
    if (query.builtin) params.set('builtin', query.builtin)
    if (query.web_id != null) params.set('web_id', String(query.web_id))
    if (query.public_web_ids?.length) params.set('public_web_ids', query.public_web_ids.join(','))
    return ApiService.get('/config/public-web-templates/preview?' + params.toString())
}

/** Render a report template that is not saved yet, or a built-in one, through the web's public-web node. */
export function previewPublicWebTemplate(payload: Record<string, unknown>) {
    return ApiService.post('/config/public-web-templates/preview', payload)
}

/** The built-in report templates (read-only), by the name `extends` and `import` use, and whether each is on. */
export function getBuiltinPublicWebTemplates() {
    return ApiService.get('/config/public-web-templates/builtin')
}

/** Switch a built-in report template on or off; the base layout and the macros cannot be. */
export function setBuiltinPublicWebTemplateEnabled(name: string, enabled: boolean) {
    return ApiService.put('/config/public-web-templates/builtin', { name, enabled })
}

export function testPublicWebEmail(nodeId, payload) {
    return ApiService.post('/config/public-web-nodes/' + nodeId + '/webs/test-email', payload)
}

export function getAllCollectorsNodes(filter) {
    return ApiService.get('/config/collectors-nodes?search=' + filter.search)
}

export function createNewCollectorsNode(node) {
    return ApiService.post('/config/collectors-nodes', node)
}

export function updateCollectorsNode(node) {
    return ApiService.put('/config/collectors-nodes/' + node.id, node)
}

export function deleteCollectorsNode(node) {
    return ApiService.delete('/config/collectors-nodes/' + node.id)
}

export function getAllOSINTSources(filter) {
    return ApiService.get('/config/osint-sources?search=' + filter.search)
}

export function createNewOSINTSource(source) {
    return ApiService.post('/config/osint-sources', source)
}

export function updateOSINTSource(source) {
    return ApiService.put('/config/osint-sources/' + source.id, source)
}

export function deleteOSINTSource(source) {
    return ApiService.delete('/config/osint-sources/' + source.id)
}

export function collectOSINTSourceNow(source: { id: string }) {
    // Answers as soon as the collector takes the work; a real run takes minutes.
    return ApiService.post(`/config/osint-sources/${source.id}/collect`, {})
}

export function setOSINTSourceEnabled(source: { id: string }, enabled: boolean) {
    // A dedicated endpoint, not the full-object PUT: that one also rewrites parameter values and
    // reassigns groups from its payload, which a switch must never do.
    return ApiService.put(`/config/osint-sources/${source.id}/enabled`, { enabled })
}

export function importOSINTSources(form_data) {
    return ApiService.upload('/config/import-osint-sources', form_data)
}

export function exportOSINTSources(data) {
    // Keep the response observable by the caller so the UI can report failures
    // instead of treating a failed download as a successful export.
    return ApiService.post('/config/export-osint-sources', data, { responseType: 'blob' })
}

export function getAllOSINTSourceGroups(filter) {
    return ApiService.get('/config/osint-source-groups?search=' + filter.search)
}

export function createNewOSINTSourceGroup(group) {
    return ApiService.post('/config/osint-source-groups', group)
}

export function updateOSINTSourceGroup(group) {
    return ApiService.put('/config/osint-source-groups/' + group.id, group)
}

export function deleteOSINTSourceGroup(group) {
    return ApiService.delete('/config/osint-source-groups/' + group.id)
}

export function getAllPresentersNodes(filter) {
    return ApiService.get('/config/presenters-nodes?search=' + filter.search)
}

export function createNewPresentersNode(node) {
    return ApiService.post('/config/presenters-nodes', node)
}

export function updatePresentersNode(node) {
    return ApiService.put('/config/presenters-nodes/' + node.id, node)
}

export function deletePresentersNode(node) {
    return ApiService.delete('/config/presenters-nodes/' + node.id)
}

export function getAllPublishersNodes(filter) {
    return ApiService.get('/config/publishers-nodes?search=' + filter.search)
}

export function createNewPublishersNode(node) {
    return ApiService.post('/config/publishers-nodes', node)
}

export function updatePublishersNode(node) {
    return ApiService.put('/config/publishers-nodes/' + node.id, node)
}

export function deletePublishersNode(node) {
    return ApiService.delete('/config/publishers-nodes/' + node.id)
}

export function getAllPublishingChannels(filter) {
    return ApiService.get('/config/publishing-channels?search=' + filter.search)
}

export function createNewPublishingChannel(channel) {
    return ApiService.post('/config/publishing-channels', channel)
}

export function updatePublishingChannel(node) {
    return ApiService.put('/config/publishing-channels/' + node.id, node)
}

export function deletePublishingChannel(node) {
    return ApiService.delete('/config/publishing-channels/' + node.id)
}

export function getAllBotsNodes(filter) {
    return ApiService.get('/config/bots-nodes?search=' + filter.search)
}

export function createNewBotsNode(node) {
    return ApiService.post('/config/bots-nodes', node)
}

export function updateBotsNode(node) {
    return ApiService.put('/config/bots-nodes/' + node.id, node)
}

export function deleteBotsNode(node) {
    return ApiService.delete('/config/bots-nodes/' + node.id)
}

export function getAllBotPresets(filter) {
    return ApiService.get('/config/bots-presets?search=' + filter.search)
}

export function createNewBotPreset(preset) {
    return ApiService.post('/config/bots-presets', preset)
}

export function updateBotPreset(node) {
    return ApiService.put('/config/bots-presets/' + node.id, node)
}

export function deleteBotPreset(node) {
    return ApiService.delete('/config/bots-presets/' + node.id)
}

export function getAllStateDefinitions(filter) {
    return ApiService.get('/config/state-definitions?search=' + filter.search)
}

export function createNewStateDefinition(state_definition) {
    return ApiService.post('/config/state-definitions', state_definition)
}

export function updateStateDefinition(state_definition) {
    return ApiService.put('/config/state-definitions/' + state_definition.id, state_definition)
}

export function deleteStateDefinition(state_definition) {
    return ApiService.delete('/config/state-definitions/' + state_definition.id)
}

export function getAllStateEntityTypes(filter) {
    let params = ''
    if (filter && filter.entity_type) {
        params = '?entity_type=' + filter.entity_type
    }
    return ApiService.get('/config/state-entity-types' + params)
}

export function createNewStateEntityType(association) {
    return ApiService.post('/config/state-entity-types', association)
}

export function updateStateEntityType(association) {
    return ApiService.put('/config/state-entity-types/' + association.id, association)
}

export function deleteStateEntityType(association) {
    return ApiService.delete('/config/state-entity-types/' + association.id)
}

// Tags: admin tags and the built-in ones (Configuration › Workflow › Tags)
export function getAllTags(search = '') {
    return ApiService.get('/config/tags?search=' + encodeURIComponent(search))
}

export function createTag(tag) {
    return ApiService.post('/config/tags', tag)
}

export function updateTag(tag) {
    return ApiService.put('/config/tags/' + tag.id, tag)
}

export function deleteTag(tag) {
    return ApiService.delete('/config/tags/' + tag.id)
}

// Which tags reports and products use (Configuration › Workflow › Tag Workflow)
export function getAllTagEntityTypes(entityType = '') {
    return ApiService.get('/config/tag-entity-types' + (entityType ? '?entity_type=' + encodeURIComponent(entityType) : ''))
}

export function createTagEntityType(link) {
    return ApiService.post('/config/tag-entity-types', link)
}

export function updateTagEntityType(link) {
    return ApiService.put('/config/tag-entity-types/' + link.id, link)
}

export function deleteTagEntityType(link) {
    return ApiService.delete('/config/tag-entity-types/' + link.id)
}

// AI translation glossary: the instance's entries, or a report type's own (Configuration › Reports)
export type GlossaryEntryInput = { terms: Record<string, string>; keep: boolean; note: string }

export function getGlossary(reportItemTypeId: number | null = null) {
    return ApiService.get('/config/glossary' + (reportItemTypeId ? '?report_item_type_id=' + reportItemTypeId : ''))
}

export function createGlossaryEntry(entry: GlossaryEntryInput & { report_item_type_id: number | null }) {
    return ApiService.post('/config/glossary', entry)
}

export function updateGlossaryEntry(id: number, entry: GlossaryEntryInput) {
    return ApiService.put('/config/glossary/' + id, entry)
}

export function deleteGlossaryEntry(id: number) {
    return ApiService.delete('/config/glossary/' + id)
}
