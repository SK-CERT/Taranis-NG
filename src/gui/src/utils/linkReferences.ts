/**
 * Stable link references.
 *
 * Text cites a link by the link's stable key, written as a token such as `[#k3f9a2]`. The key
 * travels with its link - for a report it is kept in the LINK value's `value_description`, for a
 * product in the link's `key` - so inserting, moving or deleting links never changes what a
 * citation points at. Core renders the tokens to `[n]` numbers for presenters and public web; the
 * numbers shown in the editor are those of the links being edited. Either way a link is numbered
 * when the text first cites it, so the text reads [1], [2], [3]...; the links no text cites follow.
 */

export const LINK_KEY_LENGTH = 6
const LINK_KEY_ALPHABET = 'abcdefghijklmnopqrstuvwxyz0123456789'
const LINK_KEY_PATTERN = '[a-z0-9]{4,12}'
const LINK_KEY_RE = new RegExp(`^${LINK_KEY_PATTERN}$`)

/** Matches one citation token; the key is group 1. Global, so reset lastIndex or use matchAll. */
export const LINK_TOKEN_RE = new RegExp(`\\[#(${LINK_KEY_PATTERN})\\]`, 'g')

/** Attribute types whose text may cite links. */
export const CITING_TYPES: readonly string[] = ['STRING', 'TEXT', 'RICH_TEXT']

/** A link as the editors keep it: the same shape as a report attribute value. */
export type LinkValue = {
    value?: unknown
    value_description?: unknown
    locked?: boolean
    [key: string]: unknown
}

/** A link from elsewhere (e.g. a report in a product) that citing copies into the form's own links. */
export type ExternalLink = {
    key: string | null
    url: string
}

/** A link that text can cite, with the number it shows as. */
export type CitableLink = {
    key: string
    url: string
    number: number
}

export const isLinkKey = (value: unknown): value is string => typeof value === 'string' && LINK_KEY_RE.test(value)

export const linkToken = (key: string): string => `[#${key}]`

/** Return a random link key that is not in `taken`. */
export const generateLinkKey = (taken: Iterable<string> = []): string => {
    const used = new Set(taken)
    const bytes = new Uint8Array(LINK_KEY_LENGTH)
    for (;;) {
        window.crypto.getRandomValues(bytes)
        const key = Array.from(bytes, (byte) => LINK_KEY_ALPHABET[byte % LINK_KEY_ALPHABET.length]).join('')
        if (!used.has(key)) {
            return key
        }
    }
}

/** Only an explicit http(s) URL counts as a link - never javascript: or data: URLs. */
export const isHttpUrl = (value: unknown): value is string => {
    if (typeof value !== 'string') {
        return false
    }
    const trimmed = value.trim()
    if (!/^https?:\/\//i.test(trimmed)) {
        return false
    }
    try {
        const url = new URL(trimmed)
        return url.protocol === 'http:' || url.protocol === 'https:'
    } catch {
        return false
    }
}

/** An http(s) URL in running text: it ends at whitespace, quotes and angle brackets. */
const URL_IN_TEXT_RE = /https?:\/\/[^\s<>"'`]+/gi

/** Characters that end a sentence or close a wrapper rather than belong to the URL before them. */
const URL_TRAILING_PUNCTUATION = '.,;:!?]>"\''

/** Strip what follows a URL in text: punctuation, and a ")" the URL does not open itself. */
const trimUrlEnd = (url: string): string => {
    let end = url.length
    for (;;) {
        const last = url[end - 1]
        if (last === undefined) break
        if (URL_TRAILING_PUNCTUATION.includes(last)) {
            end--
        } else if (last === ')' && (url.slice(0, end).match(/\(/g) ?? []).length < (url.slice(0, end).match(/\)/g) ?? []).length) {
            end--
        } else {
            break
        }
    }
    return url.slice(0, end)
}

/**
 * The links in pasted text. Lines that hold http(s) URLs give those URLs, so list bullets,
 * numbering, <…>, Markdown links and "Source: …" prefixes fall away, and so do lines without a
 * URL, such as a "References" heading. Text without any URL gives its lines as they are. Blank
 * lines and repeats are left out.
 */
export const parseLinkList = (text: string): string[] => {
    const lines = text
        .split(/\r\n|\r|\n/)
        .map((line) => line.trim())
        .filter(Boolean)
    const urls = lines.flatMap((line) => Array.from(line.matchAll(URL_IN_TEXT_RE), (match) => trimUrlEnd(match[0])).filter(isHttpUrl))
    return [...new Set(urls.length > 0 ? urls : lines)]
}

/** Links pasted into a link list: the first fill the rows `fill`, the rest become new rows at `insertAt`. */
export type LinkPaste = {
    fill: number[]
    insertAt: number
    urls: string[]
}

/** The URL of a link: a LINK value is the URL, a CVD Report's REFERENCE an object holding it. */
const urlOf = (link: LinkValue): string => {
    if (typeof link.value !== 'string') return ''
    const value = link.value.trim()
    if (!value.startsWith('{')) return value
    try {
        const parsed: unknown = JSON.parse(value)
        const url = parsed && typeof parsed === 'object' ? (parsed as { url?: unknown }).url : undefined
        return typeof url === 'string' ? url.trim() : ''
    } catch {
        return ''
    }
}

/**
 * Number links the way core numbers them: in the order `texts` (read in order) first cite them,
 * then the links no text cites in list order. Links without URL are skipped, and equal URLs
 * share a number. The links come back in list order.
 */
export const numberLinks = (links: Iterable<LinkValue>, texts: Iterable<unknown> = []): CitableLink[] => {
    const listed: Array<{ key: string; url: string }> = []
    const urlByKey = new Map<string, string>()
    for (const link of links) {
        const url = urlOf(link)
        if (!url || !isLinkKey(link.value_description)) {
            continue
        }
        listed.push({ key: link.value_description, url })
        if (!urlByKey.has(link.value_description)) {
            urlByKey.set(link.value_description, url)
        }
    }
    const numberByUrl = new Map<string, number>()
    const numberOf = (url: string): number => {
        let number = numberByUrl.get(url)
        if (number === undefined) {
            number = numberByUrl.size + 1
            numberByUrl.set(url, number)
        }
        return number
    }
    for (const text of texts) {
        for (const key of citedKeys(text)) {
            const url = urlByKey.get(key)
            if (url !== undefined) {
                numberOf(url)
            }
        }
    }
    return listed.map(({ key, url }) => ({ key, url, number: numberOf(url) }))
}

/** The keys cited in `text`, in order, repeats included. */
export const citedKeys = (text: unknown): string[] =>
    typeof text === 'string' ? Array.from(text.matchAll(LINK_TOKEN_RE), (match) => match[1] as string) : []

/** A citation token at the end of a text. */
const TOKEN_AT_END_RE = new RegExp(`\\[#${LINK_KEY_PATTERN}\\]$`)

/** The longest citation token: "[#", the longest key and "]". */
export const LINK_TOKEN_MAX_LENGTH = 15

/**
 * Whether a citation inserted after `before` needs a space first: after a word it does, as in
 * "Fixed upstream [#k3f9a2]"; at the start, after whitespace and right after another citation
 * ("[#k3f9a2][#p0q1r2]", shown as [1][2]) it does not.
 */
export const needsCitationSpacer = (before: string): boolean => before !== '' && !/\s$/.test(before) && !TOKEN_AT_END_RE.test(before)

/** Insert `token` in place of the selection `start`..`end` and return the text and the caret after it. */
export const insertAtCaret = (text: string, token: string, start?: number | null, end?: number | null) => {
    const from = Math.min(Math.max(start ?? text.length, 0), text.length)
    const to = Math.min(Math.max(end ?? from, from), text.length)
    const before = text.slice(0, from)
    const spacer = needsCitationSpacer(before) ? ' ' : ''
    const inserted = `${spacer}${token}`
    return { text: `${before}${inserted}${text.slice(to)}`, caret: from + inserted.length }
}

export type ReferenceSegment = { text: string } | { key: string; link: CitableLink | undefined }

/** Split `text` into plain runs and citations, for rendering without v-html. */
export const splitReferences = (text: unknown, resolve: (key: string) => CitableLink | undefined): ReferenceSegment[] => {
    if (typeof text !== 'string' || !text) {
        return []
    }
    const segments: ReferenceSegment[] = []
    let last = 0
    for (const match of text.matchAll(LINK_TOKEN_RE)) {
        const index = match.index ?? 0
        if (index > last) {
            segments.push({ text: text.slice(last, index) })
        }
        const key = match[1] as string
        segments.push({ key, link: resolve(key) })
        last = index + match[0].length
    }
    if (last < text.length) {
        segments.push({ text: text.slice(last) })
    }
    return segments
}

/** A compact label for a URL: host and path, without scheme and trailing slash. */
export const shortUrl = (url: string): string => url.replace(/^https?:\/\/(www\.)?/i, '').replace(/\/$/, '')
