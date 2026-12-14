<template>
    <div
        class="rich-text-editor"
        :class="{ 'rich-text-editor--readonly': readonly }"
    >
        <!-- mousedown.prevent keeps the focus (and the selection) in the text while a button is used -->
        <div
            v-if="editor && !readonly"
            class="rich-text-editor__toolbar"
            role="toolbar"
            :aria-label="t('rich_text_editor.toolbar')"
            @mousedown.prevent
        >
            <template
                v-for="(group, groupIndex) in toolGroups"
                :key="groupIndex"
            >
                <v-divider
                    v-if="groupIndex > 0"
                    vertical
                    class="mx-1 my-1"
                />
                <template
                    v-for="tool in group"
                    :key="tool.name"
                >
                    <!-- Before the link menu, not a v-else after it: vue-tsc 3.3.12 loses the v-for
                         variable in whatever follows a component with a scoped slot. -->
                    <v-btn
                        v-if="tool.name !== 'link'"
                        icon
                        :aria-label="t(tool.label)"
                        :active="isActive(tool)"
                        :disabled="!isEnabled(tool)"
                        :data-test="`rich-text-${tool.name}`"
                        size="small"
                        variant="text"
                        density="comfortable"
                        @click="tool.run?.()"
                    >
                        <v-icon :icon="tool.icon" />
                        <v-tooltip
                            activator="parent"
                            :text="t(tool.label)"
                            :disabled="!t(tool.label)"
                        />
                    </v-btn>
                    <v-menu
                        v-else
                        v-model="linkMenu"
                        :close-on-content-click="false"
                        location="bottom start"
                    >
                        <template #activator="{ props: menuProps }">
                            <v-btn
                                v-bind="menuProps"
                                icon
                                :aria-label="t(tool.label)"
                                :active="isActive(tool)"
                                :data-test="`rich-text-${tool.name}`"
                                size="small"
                                variant="text"
                                density="comfortable"
                            >
                                <v-icon :icon="tool.icon" />
                                <v-tooltip
                                    activator="parent"
                                    :text="t(tool.label)"
                                    :disabled="!t(tool.label)"
                                />
                            </v-btn>
                        </template>
                        <v-card min-width="320">
                            <v-card-text class="pb-0">
                                <v-text-field
                                    v-model="linkUrl"
                                    :label="t('rich_text_editor.link_url')"
                                    :error-messages="linkError"
                                    :spellcheck="false"
                                    placeholder="https://"
                                    density="compact"
                                    variant="outlined"
                                    hide-details="auto"
                                    autofocus
                                    data-test="rich-text-link-url"
                                    @keydown.enter.prevent="applyLink"
                                >
                                    <template #append-inner>
                                        <v-btn
                                            icon
                                            :aria-label="t('rich_text_editor.open_link')"
                                            :disabled="!normalizeLink(linkUrl)"
                                            size="x-small"
                                            variant="text"
                                            data-test="rich-text-link-open"
                                            @click="openLink(normalizeLink(linkUrl))"
                                        >
                                            <v-icon icon="mdi-open-in-new" />
                                            <v-tooltip
                                                activator="parent"
                                                :text="t('rich_text_editor.open_link')"
                                                :disabled="!t('rich_text_editor.open_link')"
                                            />
                                        </v-btn>
                                    </template>
                                </v-text-field>
                            </v-card-text>
                            <v-card-actions>
                                <v-btn
                                    v-if="editor.isActive('link')"
                                    data-test="rich-text-link-remove"
                                    @click="removeLink"
                                >
                                    {{ t('rich_text_editor.remove_link') }}
                                </v-btn>
                                <v-spacer />
                                <v-btn @click="linkMenu = false">
                                    {{ t('common.cancel') }}
                                </v-btn>
                                <v-btn
                                    color="primary"
                                    variant="flat"
                                    data-test="rich-text-link-apply"
                                    @click="applyLink"
                                >
                                    {{ t('rich_text_editor.apply_link') }}
                                </v-btn>
                            </v-card-actions>
                        </v-card>
                    </v-menu>
                </template>
            </template>
            <template v-if="$slots['toolbar-append']">
                <v-divider
                    vertical
                    class="mx-1 my-1"
                />
                <slot name="toolbar-append" />
            </template>
        </div>
        <div
            class="rich-text-editor__content"
            :style="contentStyle"
        >
            <v-tooltip
                v-model="hintOpen"
                v-bind="hintTarget ? { target: hintTarget } : {}"
                :text="hintText"
            >
                <template #activator="{ props: activator }">
                    <EditorContent
                        v-if="editor"
                        :editor="editor"
                        class="rich-text-editor__document"
                        @mouseover="showHint($event, activator['onMouseenter'])"
                        @mouseout="hideHint($event, activator['onMouseleave'])"
                        @focusin="showHint($event, activator['onFocus'])"
                        @focusout="hideHint($event, activator['onBlur'])"
                    />
                </template>
            </v-tooltip>
        </div>
    </div>
</template>

<script setup lang="ts">
    import { computed, ref, shallowRef, watch } from 'vue'
    import { useI18n } from 'vue-i18n'
    import { EditorContent, Extension, useEditor } from '@tiptap/vue-3'
    import { DOMSerializer } from '@tiptap/pm/model'
    import { Plugin, PluginKey } from '@tiptap/pm/state'
    import { Decoration, DecorationSet } from '@tiptap/pm/view'
    import StarterKit from '@tiptap/starter-kit'
    import { Placeholder } from '@tiptap/extensions'
    import { useSpellcheck } from '@/composables/useSpellcheck'
    import { LINK_TOKEN_MAX_LENGTH, LINK_TOKEN_RE, needsCitationSpacer } from '@/utils/linkReferences'

    type Tool = {
        name: string
        icon: string
        label: string
        run?: () => void
        active?: () => boolean
        enabled?: () => boolean
    }

    const props = withDefaults(
        defineProps<{
            modelValue?: string | null
            readonly?: boolean
            placeholder?: string
            height?: string
            /** With a minimum height the editor grows with its text instead (up to maxHeight, then scrolls). */
            minHeight?: string | null
            maxHeight?: string | null
            /** Links that citations in the text resolve to; null leaves citations unmarked. */
            citations?: Map<string, { url: string }> | null
        }>(),
        {
            modelValue: '',
            readonly: false,
            placeholder: '',
            height: '250px',
            minHeight: null,
            maxHeight: null,
            citations: null
        }
    )

    const contentStyle = computed(() =>
        props.minHeight ? { minHeight: props.minHeight, maxHeight: props.maxHeight ?? undefined } : { height: props.height }
    )

    const emit = defineEmits<{
        (e: 'update:modelValue', value: string): void
        (e: 'focus', event: FocusEvent): void
        (e: 'blur', event: FocusEvent): void
    }>()

    const { t } = useI18n()
    const spellcheck = useSpellcheck()

    // Links are limited to what sanitizeRichTextHtml lets through when the text is displayed.
    const SAFE_LINK = /^(?:https?:\/\/|mailto:)\S+$/i
    const HAS_SCHEME = /^[a-z][a-z0-9+.-]*:/i

    // Quill (the previous editor) stored every space as &nbsp;, which stops the text from ever
    // wrapping. Ordinary spaces render the same, so clean that up as the text is loaded.
    const prepareContent = (html: string | null | undefined): string => (html || '').replace(/&nbsp;|\u00a0/g, ' ')

    const toModelValue = (instance: { isEmpty: boolean; getHTML: () => string }): string => (instance.isEmpty ? '' : instance.getHTML())

    const contentAttributes = (): Record<string, string> => ({ spellcheck: String(spellcheck.value) })

    /** Open a link in a new tab, if it is one the displayed text would allow. */
    const openLink = (href: string | null | undefined): void => {
        if (href && SAFE_LINK.test(href)) {
            window.open(href, '_blank', 'noopener,noreferrer')
        }
    }

    const modifierKey = /Mac|iPhone|iPad/.test(navigator.userAgent) ? '⌘' : 'Ctrl'
    const hintTarget = shallowRef<HTMLElement>()
    const hintOpen = ref(false)
    const hintText = computed(() => {
        const target = hintTarget.value
        if (!target) return ''
        if (target.dataset['citationTooltip']) return target.dataset['citationTooltip']
        const label = target.dataset['linkTooltip'] || ''
        if (props.readonly) return label
        const shortcut = t('rich_text_editor.open_link_hint', { key: modifierKey })
        return label ? `${label} (${shortcut})` : shortcut
    })
    watch(hintText, (text) => {
        if (!text) hintOpen.value = false
    })

    const findHintTarget = (node: MouseEvent['target']): HTMLElement | null =>
        node instanceof Element ? node.closest<HTMLElement>('a[href], [data-citation-tooltip]') : null

    type HintEvent = MouseEvent | FocusEvent
    type HintHandler = ((event: HintEvent) => void) | undefined

    // The editor creates its links and citations outside Vue. Use a single tooltip and
    // forward activator events only when crossing a link's or citation's boundary.
    const showHint = (event: HintEvent, activate: HintHandler): void => {
        const target = findHintTarget(event.target)
        if (!target || target === findHintTarget(event.relatedTarget)) return
        hintTarget.value = target
        if (hintText.value) activate?.(event)
    }

    const hideHint = (event: HintEvent, deactivate: HintHandler): void => {
        const target = findHintTarget(event.target)
        if (!target || target === findHintTarget(event.relatedTarget)) return
        deactivate?.(event)
    }

    /**
     * Follow links with Ctrl/Cmd+click when editing so a plain click can place the cursor.
     * In read-only text a plain click opens the link.
     */
    const LinkOpening = Extension.create({
        name: 'linkOpening',
        addProseMirrorPlugins() {
            return [
                new Plugin({
                    key: new PluginKey('linkOpening'),
                    props: {
                        markViews: {
                            link: (mark, view, inline) => {
                                const spec = mark.type.spec.toDOM?.(mark, inline) ?? ['a', 0]
                                const rendered = DOMSerializer.renderSpec(view.dom.ownerDocument, spec)
                                const label = rendered.dom.getAttribute('title')
                                if (label !== null) {
                                    // Keep the label in the saved document and use it in the editor's Vuetify tooltip.
                                    rendered.dom.removeAttribute('title')
                                    rendered.dom.dataset['linkTooltip'] = label
                                }
                                return rendered
                            }
                        },
                        handleDOMEvents: {
                            click: (view, event) => {
                                const link = (event.target as Element | null)?.closest('a[href]')
                                if (event.button !== 0 || !link || !view.dom.contains(link)) {
                                    return false
                                }
                                if (view.editable && !event.ctrlKey && !event.metaKey) {
                                    return false
                                }
                                event.preventDefault()
                                openLink(link.getAttribute('href'))
                                return true
                            }
                        }
                    }
                })
            ]
        }
    })

    /**
     * Mark link citations ("[#k3f9a2]"): the tooltip shows the URL of the cited link. A citation of a
     * link that no longer exists is flagged.
     */
    const CitationMarks = Extension.create({
        name: 'citationMarks',
        addProseMirrorPlugins() {
            return [
                new Plugin({
                    key: new PluginKey('citationMarks'),
                    props: {
                        decorations: (state) => {
                            const citations = props.citations
                            if (!citations) {
                                return null
                            }
                            const marks: Decoration[] = []
                            state.doc.descendants((node, pos) => {
                                if (!node.isText || !node.text) {
                                    return
                                }
                                for (const match of node.text.matchAll(LINK_TOKEN_RE)) {
                                    const from = pos + (match.index ?? 0)
                                    const to = from + match[0].length
                                    const link = citations.get(match[1] as string)
                                    marks.push(
                                        Decoration.inline(from, to, {
                                            'class': link ? 'rich-text-citation' : 'rich-text-citation rich-text-citation--missing',
                                            'data-citation-tooltip': link ? link.url : t('links.missing_hint')
                                        })
                                    )
                                }
                            })
                            return DecorationSet.create(state.doc, marks)
                        }
                    }
                })
            ]
        }
    })

    // The last value this editor emitted or loaded, so its own echo is not taken for a change.
    let knownValue = props.modelValue || ''

    const editor = useEditor({
        content: prepareContent(props.modelValue),
        editable: !props.readonly,
        extensions: [
            StarterKit.configure({
                heading: { levels: [1, 2, 3] },
                // A rule would not survive sanitizeRichTextHtml, and the trailing node appends an
                // empty paragraph to loaded content the user has not touched.
                horizontalRule: false,
                trailingNode: false,
                link: {
                    openOnClick: false,
                    autolink: true,
                    defaultProtocol: 'https'
                }
            }),
            Placeholder.configure({ placeholder: () => props.placeholder }),
            LinkOpening,
            CitationMarks
        ],
        editorProps: { attributes: contentAttributes() },
        // The editor is only created on mount, so pick up a value that changed before then.
        onCreate: () => syncFromModel(),
        onUpdate: ({ editor: instance }) => {
            knownValue = toModelValue(instance)
            emit('update:modelValue', knownValue)
        },
        onFocus: ({ event }) => emit('focus', event),
        onBlur: ({ event }) => {
            emit('blur', event)
            syncFromModel()
        }
    })

    /**
     * Load a value the parent changed. Never while the editor has focus: the parent's value can be
     * a refresh that is older than what the user has typed since. It is applied on blur instead.
     */
    const syncFromModel = (): void => {
        const instance = editor.value
        const value = props.modelValue || ''
        if (!instance || instance.isFocused || value === knownValue) {
            return
        }
        knownValue = value
        instance.commands.setContent(prepareContent(value), { emitUpdate: false })
    }

    watch(() => props.modelValue, syncFromModel)

    watch(
        () => props.readonly,
        (readonly) => editor.value?.setEditable(!readonly, false)
    )

    watch(spellcheck, () => editor.value?.setOptions({ editorProps: { attributes: contentAttributes() } }))

    // Decorations are only recomputed on a transaction; an empty one redraws them for new links.
    watch(
        () => props.citations,
        () => {
            const instance = editor.value
            if (instance && !instance.isDestroyed) {
                instance.view.dispatch(instance.state.tr.setMeta('citationMarks', true))
            }
        }
    )

    /**
     * Insert plain text at the cursor (or in place of the selection), separated from a preceding
     * word by a space - as a citation follows the word it supports - but not from a citation
     * right before it (see needsCitationSpacer).
     */
    const insertText = (text: string): void => {
        const instance = editor.value
        if (!instance || props.readonly) {
            return
        }
        // The end of the paragraph's text up to the cursor: long enough to hold a whole citation.
        const { $from } = instance.state.selection
        const offset = $from.parentOffset
        const before = $from.parent.textBetween(Math.max(0, offset - LINK_TOKEN_MAX_LENGTH), offset, '\n', '\n')
        const spacer = needsCitationSpacer(before) ? ' ' : ''
        instance
            .chain()
            .focus()
            .insertContent({ type: 'text', text: `${spacer}${text}` })
            .run()
    }

    defineExpose({ insertText })

    // ---- Toolbar ----
    const chain = () => editor.value!.chain().focus()

    const toolGroups: Tool[][] = [
        [
            {
                name: 'bold',
                icon: 'mdi-format-bold',
                label: 'rich_text_editor.bold',
                run: () => chain().toggleBold().run(),
                active: () => editor.value!.isActive('bold')
            },
            {
                name: 'italic',
                icon: 'mdi-format-italic',
                label: 'rich_text_editor.italic',
                run: () => chain().toggleItalic().run(),
                active: () => editor.value!.isActive('italic')
            },
            {
                name: 'underline',
                icon: 'mdi-format-underline',
                label: 'rich_text_editor.underline',
                run: () => chain().toggleUnderline().run(),
                active: () => editor.value!.isActive('underline')
            },
            {
                name: 'strike',
                icon: 'mdi-format-strikethrough-variant',
                label: 'rich_text_editor.strike',
                run: () => chain().toggleStrike().run(),
                active: () => editor.value!.isActive('strike')
            }
        ],
        ([1, 2, 3] as const).map((level) => ({
            name: `heading-${level}`,
            icon: `mdi-format-header-${level}`,
            label: `rich_text_editor.heading_${level}`,
            run: () => chain().toggleHeading({ level }).run(),
            active: () => editor.value!.isActive('heading', { level })
        })),
        [
            {
                name: 'bullet-list',
                icon: 'mdi-format-list-bulleted',
                label: 'rich_text_editor.bullet_list',
                run: () => chain().toggleBulletList().run(),
                active: () => editor.value!.isActive('bulletList')
            },
            {
                name: 'ordered-list',
                icon: 'mdi-format-list-numbered',
                label: 'rich_text_editor.ordered_list',
                run: () => chain().toggleOrderedList().run(),
                active: () => editor.value!.isActive('orderedList')
            },
            {
                name: 'blockquote',
                icon: 'mdi-format-quote-close',
                label: 'rich_text_editor.blockquote',
                run: () => chain().toggleBlockquote().run(),
                active: () => editor.value!.isActive('blockquote')
            },
            {
                name: 'code-block',
                icon: 'mdi-code-braces',
                label: 'rich_text_editor.code_block',
                run: () => chain().toggleCodeBlock().run(),
                active: () => editor.value!.isActive('codeBlock')
            },
            {
                // Opens the link menu (see the template) rather than running a command.
                name: 'link',
                icon: 'mdi-link-variant',
                label: 'rich_text_editor.link',
                active: () => editor.value!.isActive('link')
            }
        ],
        [
            {
                name: 'clear',
                icon: 'mdi-format-clear',
                label: 'rich_text_editor.clear_formatting',
                run: () => chain().unsetAllMarks().clearNodes().run()
            },
            {
                name: 'undo',
                icon: 'mdi-undo',
                label: 'rich_text_editor.undo',
                run: () => chain().undo().run(),
                enabled: () => editor.value!.can().undo()
            },
            {
                name: 'redo',
                icon: 'mdi-redo',
                label: 'rich_text_editor.redo',
                run: () => chain().redo().run(),
                enabled: () => editor.value!.can().redo()
            }
        ]
    ]

    const isActive = (tool: Tool): boolean => tool.active?.() ?? false
    const isEnabled = (tool: Tool): boolean => tool.enabled?.() ?? true

    // ---- Link menu ----
    const linkMenu = ref(false)
    const linkUrl = ref('')
    const linkError = ref('')

    watch(linkMenu, (open) => {
        if (open && editor.value) {
            linkUrl.value = (editor.value.getAttributes('link')['href'] as string | undefined) || ''
            linkError.value = ''
        }
    })

    /** The URL to link to, with https:// assumed for a bare host, or null when it is not allowed. */
    const normalizeLink = (raw: string): string | null => {
        const url = raw.trim()
        const candidate = HAS_SCHEME.test(url) ? url : `https://${url}`
        return url && SAFE_LINK.test(candidate) ? candidate : null
    }

    const applyLink = (): void => {
        const href = normalizeLink(linkUrl.value)
        if (!href) {
            linkError.value = t('rich_text_editor.link_invalid')
            return
        }
        const instance = editor.value!
        if (instance.state.selection.empty && !instance.isActive('link')) {
            // Nothing selected to turn into a link: insert the address itself.
            chain()
                .insertContent({ type: 'text', text: href, marks: [{ type: 'link', attrs: { href } }] })
                .run()
        } else {
            chain().extendMarkRange('link').setLink({ href }).run()
        }
        linkMenu.value = false
    }

    const removeLink = (): void => {
        chain().extendMarkRange('link').unsetLink().run()
        linkMenu.value = false
    }
</script>

<style scoped>
    .rich-text-editor {
        border: thin solid rgba(var(--v-border-color), var(--v-border-opacity));
        border-radius: 4px;
        background: rgb(var(--v-theme-surface));
        color: rgb(var(--v-theme-on-surface));
    }

    .rich-text-editor:focus-within:not(.rich-text-editor--readonly) {
        border-color: rgb(var(--v-theme-primary));
    }

    .rich-text-editor__toolbar {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        gap: 2px;
        padding: 4px;
        border-bottom: thin solid rgba(var(--v-border-color), var(--v-border-opacity));
    }

    .rich-text-editor__content {
        overflow-y: auto;
        font-size: 16px;
    }

    /* Fill the scroll area, so a click anywhere in it lands in the text. */
    .rich-text-editor__document {
        display: flex;
        flex-direction: column;
        min-height: 100%;
    }

    .rich-text-editor__content :deep(.ProseMirror) {
        flex: 1;
        padding: 12px 16px;
        outline: none;
        overflow-wrap: anywhere;
    }

    /* Even spacing between the blocks, and none inside lists and quotes. */
    .rich-text-editor__content :deep(.ProseMirror :is(p, h1, h2, h3, ul, ol, blockquote, pre)) {
        margin: 0;
    }

    .rich-text-editor__content :deep(.ProseMirror > :is(p, h1, h2, h3, ul, ol, blockquote, pre) + *) {
        margin-top: 0.75em;
    }

    .rich-text-editor__content :deep(.ProseMirror ul),
    .rich-text-editor__content :deep(.ProseMirror ol) {
        padding-inline-start: 1.5em;
    }

    .rich-text-editor__content :deep(.ProseMirror blockquote) {
        padding-inline-start: 1em;
        border-inline-start: 3px solid rgba(var(--v-border-color), var(--v-border-opacity));
        color: rgba(var(--v-theme-on-surface), var(--v-medium-emphasis-opacity));
    }

    .rich-text-editor__content :deep(.ProseMirror pre) {
        padding: 8px 12px;
        border-radius: 4px;
        background: rgba(var(--v-theme-on-surface), 0.06);
        font-family: monospace;
        white-space: pre-wrap;
    }

    .rich-text-editor__content :deep(.ProseMirror a) {
        color: rgb(var(--v-theme-primary));
    }

    .rich-text-editor__content :deep(.rich-text-citation) {
        color: rgba(var(--v-theme-on-surface), var(--v-medium-emphasis-opacity));
        font-size: 0.85em;
    }

    .rich-text-editor__content :deep(.rich-text-citation--missing) {
        color: rgb(var(--v-theme-error));
        text-decoration: line-through;
    }

    .rich-text-editor__content :deep(.ProseMirror p.is-editor-empty:first-child::before) {
        content: attr(data-placeholder);
        float: inline-start;
        height: 0;
        pointer-events: none;
        color: rgba(var(--v-theme-on-surface), var(--v-disabled-opacity));
    }
</style>
