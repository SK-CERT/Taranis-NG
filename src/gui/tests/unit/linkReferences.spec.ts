import { describe, expect, it } from 'vitest'
import {
    citedKeys,
    generateLinkKey,
    insertAtCaret,
    isHttpUrl,
    isLinkKey,
    linkToken,
    numberLinks,
    parseLinkList,
    shortUrl,
    splitReferences
} from '@/utils/linkReferences'

const link = (value: string, key: string) => ({ value, value_description: key })

describe('link keys and tokens', () => {
    it('generates valid keys that avoid the taken ones', () => {
        const taken = new Set<string>()
        for (let round = 0; round < 50; round += 1) {
            const key = generateLinkKey(taken)
            expect(isLinkKey(key)).toBe(true)
            expect(taken.has(key)).toBe(false)
            taken.add(key)
        }
    })

    it('writes and finds citation tokens', () => {
        expect(linkToken('k3f9a2')).toBe('[#k3f9a2]')
        expect(citedKeys('See [#aaaaaa], then [#bbbbbb] and [#aaaaaa]; [1] is plain text.')).toEqual(['aaaaaa', 'bbbbbb', 'aaaaaa'])
        expect(citedKeys('[#UPPER1] [#ab] none')).toEqual([])
        expect(citedKeys(null)).toEqual([])
    })
})

describe('numberLinks', () => {
    it('numbers links in order, skipping empty ones and sharing a number for equal URLs', () => {
        const numbered = numberLinks([
            link('https://a.example', 'aaaaaa'),
            link('  ', 'emptyy'),
            link('https://b.example', 'bbbbbb'),
            link(' https://a.example ', 'cccccc'),
            link('https://c.example', 'not a key')
        ])

        expect(numbered).toEqual([
            { key: 'aaaaaa', url: 'https://a.example', number: 1 },
            { key: 'bbbbbb', url: 'https://b.example', number: 2 },
            { key: 'cccccc', url: 'https://a.example', number: 1 }
        ])
    })

    it('numbers the links the texts cite first, in the order they cite them, then the others', () => {
        const links = [link('https://a.example', 'aaaaaa'), link('https://b.example', 'bbbbbb'), link('https://c.example', 'cccccc')]

        const numbered = numberLinks(links, ['Fixed [#cccccc], see [#aaaaaa].', null, '<p>Again [#cccccc] [#gone00]</p>'])

        // In list order, numbered as cited: c first, then a; b, cited nowhere, last.
        expect(numbered).toEqual([
            { key: 'aaaaaa', url: 'https://a.example', number: 2 },
            { key: 'bbbbbb', url: 'https://b.example', number: 3 },
            { key: 'cccccc', url: 'https://c.example', number: 1 }
        ])
    })

    it('gives a cited URL its number for every key it has', () => {
        const numbered = numberLinks(
            [link('https://a.example', 'aaaaaa'), link('https://b.example', 'bbbbbb'), link('https://b.example', 'cccccc')],
            ['See [#cccccc].']
        )

        expect(numbered.map(({ key, number }) => [key, number])).toEqual([
            ['aaaaaa', 2],
            ['bbbbbb', 1],
            ['cccccc', 1]
        ])
    })
})

describe('insertAtCaret', () => {
    it('inserts at the caret, separated from the preceding word', () => {
        expect(insertAtCaret('Fixed upstream.', '[#aaaaaa]', 14, 14)).toEqual({ text: 'Fixed upstream [#aaaaaa].', caret: 24 })
    })

    it('does not add a space after whitespace or at the start', () => {
        expect(insertAtCaret('Fixed ', '[#aaaaaa]', 6, 6).text).toBe('Fixed [#aaaaaa]')
        expect(insertAtCaret('', '[#aaaaaa]').text).toBe('[#aaaaaa]')
    })

    it('puts a citation right after another one without a space', () => {
        expect(insertAtCaret('See [#aaaaaa]', '[#bbbbbb]')).toEqual({ text: 'See [#aaaaaa][#bbbbbb]', caret: 22 })
        expect(insertAtCaret('See [#aaaaaa].', '[#bbbbbb]', 13, 13).text).toBe('See [#aaaaaa][#bbbbbb].')
        // A bracket that only looks like a citation is a word like any other.
        expect(insertAtCaret('See [1]', '[#bbbbbb]').text).toBe('See [1] [#bbbbbb]')
    })

    it('replaces a selection and appends when no caret is known', () => {
        expect(insertAtCaret('See X here', '[#aaaaaa]', 4, 5).text).toBe('See [#aaaaaa] here')
        expect(insertAtCaret('Text', '[#aaaaaa]').text).toBe('Text [#aaaaaa]')
    })
})

describe('splitReferences', () => {
    it('splits text into plain runs and resolved or missing citations', () => {
        const resolve = (key: string) => (key === 'aaaaaa' ? { key, url: 'https://a.example', number: 3 } : undefined)

        expect(splitReferences('Patch [#aaaaaa], see [#gone00].', resolve)).toEqual([
            { text: 'Patch ' },
            { key: 'aaaaaa', link: { key: 'aaaaaa', url: 'https://a.example', number: 3 } },
            { text: ', see ' },
            { key: 'gone00', link: undefined },
            { text: '.' }
        ])
        expect(splitReferences('', resolve)).toEqual([])
    })

    it('shows a report text that cites its second link first as citing [1]', () => {
        const text = 'Fixed [#bbbbbb], see [#aaaaaa].'
        const numbered = numberLinks([link('https://a.example', 'aaaaaa'), link('https://b.example', 'bbbbbb')], [text])
        const resolve = (key: string) => numbered.find((entry) => entry.key === key)

        const numbers = splitReferences(text, resolve).flatMap((segment) => ('link' in segment && segment.link ? [segment.link.number] : []))
        expect(numbers).toEqual([1, 2])
    })
})

describe('URL helpers', () => {
    it('accepts only http(s) URLs', () => {
        expect(isHttpUrl(' https://example.com/x ')).toBe(true)
        expect(isHttpUrl('javascript:alert(1)')).toBe(false)
        expect(isHttpUrl('example.com')).toBe(false)
        expect(isHttpUrl(null)).toBe(false)
    })

    it('shortens a URL to host and path', () => {
        expect(shortUrl('https://www.example.com/a/b/')).toBe('example.com/a/b')
    })
})

describe('parsing a pasted list of links', () => {
    it('takes one link per line, whatever the line endings', () => {
        expect(parseLinkList('https://a.example/1\nhttps://b.example/2\r\nhttps://c.example/3\rhttps://d.example/4')).toEqual([
            'https://a.example/1',
            'https://b.example/2',
            'https://c.example/3',
            'https://d.example/4'
        ])
    })

    it('drops list bullets, numbering, wrappers and labels around the URLs', () => {
        const text = [
            '- https://a.example/x',
            '* <https://b.example/y>',
            '1. [Advisory](https://c.example/z)',
            'Source: https://d.example/q.'
        ].join('\n')

        expect(parseLinkList(text)).toEqual(['https://a.example/x', 'https://b.example/y', 'https://c.example/z', 'https://d.example/q'])
    })

    it('takes every URL of a line', () => {
        expect(parseLinkList('see https://a.example/1, https://b.example/2; and https://c.example/3')).toEqual([
            'https://a.example/1',
            'https://b.example/2',
            'https://c.example/3'
        ])
    })

    it('keeps a parenthesis the URL opens itself, and drops one that only wraps it', () => {
        expect(
            parseLinkList('https://en.wikipedia.org/wiki/Log4Shell_(vulnerability)\n(https://x.example/p)\n"https://y.example/q"')
        ).toEqual(['https://en.wikipedia.org/wiki/Log4Shell_(vulnerability)', 'https://x.example/p', 'https://y.example/q'])
    })

    it('leaves out the lines without a URL when the text has URLs, and repeats', () => {
        expect(parseLinkList('References:\n\nhttps://a.example\n   \nsee below\nhttps://a.example\n- https://b.example\n')).toEqual([
            'https://a.example',
            'https://b.example'
        ])
    })

    it('takes the lines as they are when the text has no URL at all', () => {
        expect(parseLinkList('  www.example.com  \n\nCVE-2026-0001\nwww.example.com')).toEqual(['www.example.com', 'CVE-2026-0001'])
    })
})
