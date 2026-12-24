import { ref, computed, nextTick, Ref, ComputedRef, onMounted, onUnmounted } from 'vue'
import { useSettingsStore } from '@/stores/settings'
import { useConfigStore } from '@/stores/config'
import { useAssessStore } from '@/stores/assess'
import { Settings, HotkeyAction, type SettingEntry, type SettingKey, type HotkeyActionType } from '@/types/settings'
import { Action, type ActionKey } from '@/types/actions'
import { type GroupNavItem } from '@/types/routing'
import type { Router } from 'vue-router'

// Input types that do not accept typed characters, so a shortcut may still fire
// while one has focus. Everything else - text, password, email, number, search,
// tel, url, date... - swallows the keystroke. The list is deliberately of what
// is *safe* rather than of what types: an input type nobody thought of must not
// silently leak keystrokes into the shortcut handler, which is how a password
// field came to trigger shortcuts (users could not type Shift+J into one).
const NON_TYPING_INPUT_TYPES = new Set(['button', 'checkbox', 'color', 'file', 'hidden', 'image', 'radio', 'range', 'reset', 'submit'])

/**
 * Tell whether the element being typed into should swallow keyboard shortcuts.
 *
 * Exported for the unit tests; the composable reads `document.activeElement`.
 */
export function isTypingTarget(element: Element | null): boolean {
    if (!element) return false

    if (element.tagName === 'INPUT') {
        return !NON_TYPING_INPUT_TYPES.has((element as HTMLInputElement).type)
    }
    if (element.tagName === 'TEXTAREA' || element.tagName === 'SELECT') return true

    // Covers rich text editors (Tiptap's .ProseMirror among them), including a
    // focused descendant of a contenteditable container.
    return (element as HTMLElement).isContentEditable === true
}

// The news item detail is itself a v-dialog, and the shortcuts are built around it:
// Escape / ArrowLeft / h close it, r / i / u / Delete... act on the item it shows. So it
// is the one dialog that leaves them on. NewsItemDetailDialog.vue carries this class.
const DETAIL_DIALOG_CLASS = 'news-item-detail-dialog'

// What scrolls in the open detail: the article body of a source or version tab, or the whole
// attributes / info / comments tab. Every tab stays in the DOM, so only the active one counts.
const DETAIL_SCROLL_SELECTOR = '.pane--active[data-detail-scroll], .pane--active [data-detail-scroll]'

// Shortcuts that act on the news items list only (source groups, the selection, grouping).
const GCVE_IGNORED_KEYS = new Set<HotkeyActionType>([
    HotkeyAction.SOURCE_GROUP_UP,
    HotkeyAction.SOURCE_GROUP_DOWN,
    HotkeyAction.SELECTION,
    HotkeyAction.GROUP,
    HotkeyAction.UNGROUP,
    HotkeyAction.AGGREGATE_OPEN,
    HotkeyAction.DELETE_ITEM
])

// About what the browser scrolls for one press of an arrow key.
const DETAIL_SCROLL_STEP = 40

/**
 * Tell whether a dialog other than the news item detail is open, so shortcuts must not
 * fire behind it - including one opened on top of the detail, such as a delete
 * confirmation. Tooltips, menus and other overlays are not dialogs and do not count.
 *
 * Exported for the unit tests; the composable checks the live document.
 */
export function isBlockingDialogOpen(): boolean {
    return document.querySelector(`.v-overlay--active.v-dialog:not(.${DETAIL_DIALOG_CLASS})`) !== null
}

function getOpenDetailDialog(): HTMLElement | null {
    return document.querySelector<HTMLElement>(`.v-overlay--active.v-dialog.${DETAIL_DIALOG_CLASS}`)
}

function clickAction(container: HTMLElement | null, action: ActionKey): void {
    const button = container?.querySelector<HTMLElement>(`[data-action="${action}"]`)
    if (!button) {
        console.warn(`[Keyboard] Action not found: ${action}`)
        return
    }
    button.click()
}

interface Shortcut {
    key: string
    alias: HotkeyActionType
}

interface CardInfo {
    element: HTMLElement
    // data_id: string
}

// After the keyboard moves the current card, the list scrolls smoothly under a mouse that has not
// moved; the pointer events that brings must not take the current card back.
const HOVER_PAUSE_AFTER_KEYBOARD_MS = 400

interface KeyboardState {
    target: string
    pos: number
    /** The current card's element, to find it again after the list re-renders around it. */
    currentElement: HTMLElement | null
    /** And its data-id, for when the element itself was re-rendered. */
    currentId: string | null
    use_focus: boolean
    cardItems: CardInfo[]
    shortcuts: Shortcut[]
    keyActionEnabled: boolean
    dialogCloseCallback: (() => void) | null
    reloadCallback: (() => void) | null
}

// What the Analyze and Publish lists answer to: moving through the cards and opening one. The rest
// (read, important, groups...) belongs to Assess.
const NAVIGATION_ALIASES = new Set<HotkeyActionType>([
    HotkeyAction.COLLECTION_UP_1,
    HotkeyAction.COLLECTION_UP_2,
    HotkeyAction.COLLECTION_DOWN_1,
    HotkeyAction.COLLECTION_DOWN_2,
    HotkeyAction.HOME,
    HotkeyAction.END,
    HotkeyAction.SHOW_ITEM_1,
    HotkeyAction.SHOW_ITEM_2,
    HotkeyAction.SHOW_ITEM_3
])

type KeyboardOptions = {
    /** The list whose `.card-item`s the keys move through. */
    listSelector?: string
    /**
     * Only move through the cards and open one: for lists that render on their own schedule
     * (Analyze, Publish), which are read again on each key and hover instead of being told.
     */
    navigationOnly?: boolean
}

export function useKeyboard(
    targetId: string,
    router: Router | null,
    { listSelector = '.card-list', navigationOnly = false }: KeyboardOptions = {}
) {
    // Resolved here, not when the module loads: a view importing this before Pinia is set up
    // (a route table, a test) must not fail.
    const settingsStore = useSettingsStore()
    const configStore = useConfigStore()
    const assessStore = useAssessStore()

    // ============ STATE ============
    const state = ref<KeyboardState>({
        target: targetId,
        pos: 0,
        currentElement: null,
        currentId: null,
        use_focus: false,
        cardItems: [],
        shortcuts: [],
        keyActionEnabled: true,
        dialogCloseCallback: null,
        reloadCallback: null
    })

    // ============ COMPUTED ============
    const currentCard = computed(() => {
        if (state.value.pos >= 0 && state.value.pos < state.value.cardItems.length) {
            return state.value.cardItems[state.value.pos]
        }
        return null
    })

    // ============ METHODS ============
    function getCurrentCardElement(): HTMLElement | null {
        return currentCard.value?.element || null
    }

    function updateCardsFocus(): void {
        // console.log('[Keyboard] updateCardsFocus')
        // Remove focus from all cards
        state.value.cardItems.forEach((card) => {
            card.element.removeAttribute('data-focused')
        })
        updateCardFocus()
    }

    /** Remember which card is current, so a re-render that moves it does not move the position. */
    function rememberCurrent(): void {
        const card = getCurrentCardElement()
        state.value.currentElement = card
        state.value.currentId = card?.getAttribute('data-id') ?? null
    }

    let lastKeyboardMove = 0
    let lastPointer: { x: number; y: number } | null = null

    /**
     * Make the card under the mouse the current one, so shortcuts act on it and arrows continue
     * from it. It stays current when the mouse leaves. Nothing scrolls, and the focus moves only
     * if it already was on a card - never out of a field being typed in.
     */
    function onPointerMove(event: PointerEvent): void {
        if (!state.value.keyActionEnabled) return
        // A tap on a touch screen emulates the mouse; only a real mouse hovers.
        if (event.pointerType && event.pointerType !== 'mouse') return
        // A list scrolled by the keyboard moves cards under a mouse that has not moved.
        if (lastPointer && lastPointer.x === event.clientX && lastPointer.y === event.clientY) return
        lastPointer = { x: event.clientX, y: event.clientY }
        if (Date.now() - lastKeyboardMove < HOVER_PAUSE_AFTER_KEYBOARD_MS) return
        if (isBlockingDialogOpen() || getOpenDetailDialog()) return

        const target = event.target as Element | null
        if (!target || target.closest('.v-overlay')) return
        const card = target.closest<HTMLElement>(`${listSelector} .card-item`)
        if (!card || (state.value.use_focus && card === getCurrentCardElement())) return
        if (navigationOnly) reindexElements()
        let position = state.value.cardItems.findIndex((item) => item.element === card)
        if (position === -1) {
            reindexElements()
            position = state.value.cardItems.findIndex((item) => item.element === card)
            if (position === -1) return
        }
        const focusWasOnCard = document.activeElement?.classList.contains('card-item') === true
        state.value.pos = position
        state.value.use_focus = true
        rememberCurrent()
        state.value.cardItems.forEach((item) => item.element.removeAttribute('data-focused'))
        card.setAttribute('data-focused', 'true')
        if (focusWasOnCard) card.focus({ preventScroll: true })
    }

    /**
     * Focus the current card. Focusing scrolls it into view, unless ``preventScroll``: a refresh
     * in the background must not move the view, which the user may have scrolled far from it.
     */
    function updateCardFocus(preventScroll = false): void {
        if (state.value.use_focus) {
            const card = getCurrentCardElement()
            if (!card) {
                return
            }
            // console.log('[Keyboard] updateCardFocus:', String(state.value.pos))
            card.setAttribute('data-focused', 'true') // not used yet, but can be used for styling
            card.focus({ preventScroll })
        }
    }

    function scrollToTop(): void {
        const container = document.querySelector<HTMLElement>('.view-content')
        if (!container) {
            console.warn('[Keyboard] Scroll container not found')
            return
        }
        // console.log('[Keyboard] scrollToTop before:', container.scrollTop)
        container.scrollTo({ top: 0, behavior: 'instant' })
    }

    function scrollToCard(): void {
        const card = getCurrentCardElement()
        const container = document.querySelector<HTMLElement>('.view-content')
        if (!card || !container) {
            console.warn('[Keyboard] Scroll container or card not found')
            return
        }

        const offset = card.offsetHeight + 20
        const cardTop = card.getBoundingClientRect().top - container.getBoundingClientRect().top
        const target = Math.max(0, container.scrollTop + cardTop - offset)

        // console.log('[Keyboard] scrollToCard', { current: container.scrollTop, target, offset })
        container.scrollTo({ top: target, behavior: 'smooth' })
    }

    function setPosition(newPos: number): void {
        if (state.value.cardItems.length === 0) {
            console.warn('[Keyboard] setPosition: No card items available')
            return
        }
        // Clamp position within valid range
        state.value.pos = Math.max(0, Math.min(newPos, state.value.cardItems.length - 1))
        // console.log(`[Keyboard] Position changed: ${state.value.pos} (total: ${state.value.cardItems.length})`)

        // Ensure focus flag is set
        if (!state.value.use_focus) {
            state.value.use_focus = true
        }
        rememberCurrent()
        lastKeyboardMove = Date.now()
        // Update focus and scroll
        updateCardsFocus()
        scrollToCard()
    }

    function setCurrentCard(id: string | number): void {
        const position = state.value.cardItems.findIndex((card) => card.element.getAttribute('data-id') === String(id))
        if (position === -1) {
            console.warn('[Keyboard] setCurrentCard: Card with ID %s not found', id)
            return
        }
        // console.log('[Keyboard] setCurrentCard: %s', id)
        state.value.pos = position
        state.value.use_focus = true
        rememberCurrent()
    }

    function moveUp(): void {
        if (state.value.pos > 0) {
            setPosition(state.value.pos - 1)
        }
    }

    function moveDown(): void {
        if (state.value.pos < state.value.cardItems.length - 1) {
            setPosition(state.value.pos + 1)
        }
    }

    function moveToStart(): void {
        setPosition(0)
    }

    function moveToEnd(): void {
        setPosition(state.value.cardItems.length - 1)
    }

    function resetPosition(): void {
        // console.log(`[Keyboard] resetPosition 0`)
        state.value.pos = 0
        state.value.use_focus = false
        state.value.currentElement = null
        state.value.currentId = null
    }

    function getKeyAlias(event: KeyboardEvent): HotkeyActionType | null {
        // Don't process events with Ctrl or Alt keys
        if (event.ctrlKey || event.altKey) {
            return null
        }
        // Find matching shortcut by key
        for (const shortcut of state.value.shortcuts) {
            if (shortcut.key === event.key) {
                return shortcut.alias
            }
        }
        return null
    }

    function reindexElements(): void {
        const elements = document.querySelectorAll<HTMLElement>(`${listSelector} .card-item`)
        state.value.cardItems = Array.from(elements).map((element) => ({
            element
        }))
    }

    /**
     * After cards came, went or moved above it, find the current card again - the same element if
     * it is still there, else the card with its id - so shortcuts keep acting on the card shown as
     * current instead of on whatever now sits at its old index.
     */
    function followCurrentCard(): void {
        const { currentElement, currentId } = state.value
        if (!currentElement && !currentId) return
        let position = currentElement ? state.value.cardItems.findIndex((item) => item.element === currentElement) : -1
        if (position === -1 && currentId) {
            position = state.value.cardItems.findIndex((item) => item.element.getAttribute('data-id') === currentId)
        }
        if (position !== -1) {
            state.value.pos = position
            rememberCurrent()
        } else if (state.value.pos >= state.value.cardItems.length) {
            state.value.pos = Math.max(0, state.value.cardItems.length - 1)
        }
    }

    function reindexCardItems(mode: string): void {
        if (!state.value.keyActionEnabled) return

        reindexElements()
        // console.log(`[Keyboard] Reindexed ${state.value.cardItems.length} cards, (${mode})`)
        switch (mode) {
            case 'reset':
            case 'reload':
                resetPosition()
                scrollToTop()
                break

            default: // refresh, append
                followCurrentCard()
                // A refresh runs in the background (after an autosave, a star, a server event), so
                // it must not pull focus out of a field the user is typing in, or out of any dialog.
                // It gives the current card back only the focus the refresh took away - not that of
                // the star just clicked on another card - and never scrolls to it.
                if (!isInputFieldFocused() && !document.querySelector('.v-overlay--active.v-dialog') && focusWasLost()) {
                    updateCardFocus(true)
                }
                break
        }
    }

    // Nothing has the focus: none was given, or what had it was re-rendered away.
    function focusWasLost(): boolean {
        const active = document.activeElement
        return !active || active === document.body
    }

    function isInputFieldFocused(): boolean {
        return isTypingTarget(document.activeElement)
    }

    function groupPosition(direction: boolean): void {
        const groups = configStore.osintSourceGroupsForAssess as GroupNavItem[]
        const activeGroupId = assessStore.getCurrentGroup
        // console.log(`[Keyboard] groupPosition`, activeGroupId)
        let index: number
        for (index = 0; index < groups.length; index++) {
            if (String(groups[index]?.id) === activeGroupId) {
                break
            }
        }
        if (direction) {
            if (index < groups.length) {
                index++
            }
        } else {
            if (index > 0) {
                index--
            }
        }
        const group = groups[index]
        if (group) {
            router?.push(`/assess/group/${group.id}`)
        }
    }

    function triggerCardAction(action: ActionKey): void {
        if (assessStore.getMultiSelect) return
        // console.log(`[Keyboard] triggerCardAction: ${action}`)
        clickAction(getCurrentCardElement(), action)
    }

    function triggerToolbarAction(action: ActionKey): void {
        if (!assessStore.getMultiSelect) return
        // console.log(`[Keyboard] triggerToolbarAction: ${action}`)
        const button = document.querySelector<HTMLElement>(`[data-multi-action="${action}"]`)
        if (!button) {
            console.warn(`[Keyboard] Toolbar action not found: ${action}`)
            return
        }
        button.click()
    }

    function triggerAction(action: ActionKey): void {
        if (assessStore.getMultiSelect) {
            triggerToolbarAction(action)
        } else {
            triggerCardAction(action)
        }
    }

    function closeDetail(): void {
        if (state.value.dialogCloseCallback) {
            state.value.dialogCloseCallback()
        }
        updateCardFocus()
    }

    function scrollDetail(dialog: HTMLElement, top: number, repeat: boolean): void {
        // A held key repeats faster than a smooth scroll runs, so the repeats jump.
        dialog.querySelector<HTMLElement>(DETAIL_SCROLL_SELECTOR)?.scrollBy({ top, behavior: repeat ? 'instant' : 'smooth' })
    }

    function scrollDetailToEdge(dialog: HTMLElement, end: boolean): void {
        const scroller = dialog.querySelector<HTMLElement>(DETAIL_SCROLL_SELECTOR)
        scroller?.scrollTo({ top: end ? scroller.scrollHeight : 0, behavior: 'smooth' })
    }

    /**
     * The shortcuts while the news item detail is open. They act on the item it shows, through
     * the dialog's own buttons so the dialog reflects the change, and the navigation keys scroll
     * it. Everything aimed at the list behind - moving along it, selecting, grouping, switching
     * source groups, searching - stays off: the user cannot see it happen.
     */
    function detailKeyAction(event: KeyboardEvent, keyAlias: HotkeyActionType, dialog: HTMLElement): void {
        switch (keyAlias) {
            case HotkeyAction.COLLECTION_UP_1:
            case HotkeyAction.COLLECTION_UP_2:
                event.preventDefault()
                scrollDetail(dialog, -DETAIL_SCROLL_STEP, event.repeat)
                break

            case HotkeyAction.COLLECTION_DOWN_1:
            case HotkeyAction.COLLECTION_DOWN_2:
                event.preventDefault()
                scrollDetail(dialog, DETAIL_SCROLL_STEP, event.repeat)
                break

            case HotkeyAction.HOME:
                event.preventDefault()
                scrollDetailToEdge(dialog, false)
                break

            case HotkeyAction.END:
                event.preventDefault()
                scrollDetailToEdge(dialog, true)
                break

            case HotkeyAction.CLOSE_ITEM_1:
            case HotkeyAction.CLOSE_ITEM_2:
            case HotkeyAction.CLOSE_ITEM_3:
                closeDetail()
                break

            case HotkeyAction.READ_ITEM:
                clickAction(dialog, Action.READ)
                break

            case HotkeyAction.IMPORTANT_ITEM:
                clickAction(dialog, Action.IMPORTANT)
                break

            case HotkeyAction.LIKE_ITEM:
                clickAction(dialog, Action.LIKE)
                break

            case HotkeyAction.UNLIKE_ITEM:
                clickAction(dialog, Action.DISLIKE)
                break

            case HotkeyAction.DELETE_ITEM:
                clickAction(dialog, Action.DELETE)
                break

            case HotkeyAction.UNGROUP:
                clickAction(dialog, Action.UNGROUP)
                break

            case HotkeyAction.NEW_PRODUCT:
                clickAction(dialog, Action.CREATE_REPORT)
                break

            case HotkeyAction.OPEN_ITEM_SOURCE:
                clickAction(dialog, Action.OPEN)
                break

            default:
                break
        }
    }

    function keyAction(event: KeyboardEvent): void {
        // Don't process if hotkeys are disabled
        if (!state.value.keyActionEnabled) return

        if (isBlockingDialogOpen()) return

        // console.debug("Key:", event.key, ", class:", document.activeElement?.className, ", activeElement:", document.activeElement);

        const searchField = document.getElementById('search') as HTMLInputElement | null
        // Don't process if input is focused
        if (isInputFieldFocused()) {
            if (event.key === 'Escape') {
                // Pressing Esc in the search field removes the focus
                if (searchField && document.activeElement == searchField) {
                    searchField.blur()
                    updateCardFocus()
                }
            }
            return
        }

        const keyAlias = getKeyAlias(event)
        if (!keyAlias) return
        if (navigationOnly && !NAVIGATION_ALIASES.has(keyAlias)) return
        // The cards in the page change as a list scrolls (Assess renders only those near the
        // screen), not only when it reloads: read them again before acting.
        reindexElements()
        followCurrentCard()
        if (navigationOnly && state.value.cardItems.length === 0) return

        const detailDialog = getOpenDetailDialog()
        if (detailDialog) {
            detailKeyAction(event, keyAlias, detailDialog)
            return
        }

        //console.info(`[Keyboard] keyAction: ${keyAlias}`)

        // The GCVE tab has neither source groups nor a multi-select of news items.
        if (state.value.target === 'gcve' && GCVE_IGNORED_KEYS.has(keyAlias)) return

        // just initialize focus on first keypress, ignore for source_group keys
        if (
            !state.value.use_focus &&
            state.value.cardItems.length > 0 &&
            keyAlias !== HotkeyAction.SOURCE_GROUP_UP &&
            keyAlias !== HotkeyAction.SOURCE_GROUP_DOWN &&
            keyAlias !== HotkeyAction.OPEN_SEARCH
        ) {
            state.value.use_focus = true
            rememberCurrent()
            updateCardsFocus()
            scrollToCard()
            return
        }

        // Handle navigation shortcuts
        switch (keyAlias) {
            case HotkeyAction.COLLECTION_UP_1:
            case HotkeyAction.COLLECTION_UP_2:
                event.preventDefault()
                moveUp()
                break

            case HotkeyAction.COLLECTION_DOWN_1:
            case HotkeyAction.COLLECTION_DOWN_2:
                event.preventDefault()
                moveDown()
                break

            case HotkeyAction.HOME:
                event.preventDefault()
                moveToStart()
                break

            case HotkeyAction.END:
                event.preventDefault()
                moveToEnd()
                break

            case HotkeyAction.SHOW_ITEM_1:
            case HotkeyAction.SHOW_ITEM_2:
            case HotkeyAction.SHOW_ITEM_3:
                getCurrentCardElement()?.click()
                break

            case HotkeyAction.CLOSE_ITEM_1:
            case HotkeyAction.CLOSE_ITEM_2:
            case HotkeyAction.CLOSE_ITEM_3:
                closeDetail()
                break

            case HotkeyAction.READ_ITEM:
                triggerAction(Action.READ)
                break

            case HotkeyAction.IMPORTANT_ITEM:
                triggerAction(Action.IMPORTANT)
                break

            case HotkeyAction.LIKE_ITEM:
                triggerAction(Action.LIKE)
                break

            case HotkeyAction.UNLIKE_ITEM:
                triggerAction(Action.DISLIKE)
                break

            case HotkeyAction.DELETE_ITEM:
                triggerAction(Action.DELETE)
                break

            case HotkeyAction.UNGROUP:
                triggerAction(Action.UNGROUP)
                break

            case HotkeyAction.GROUP:
                triggerToolbarAction(Action.GROUP) // not exists on card, only on toolbar
                break

            case HotkeyAction.NEW_PRODUCT:
                triggerAction(Action.CREATE_REPORT)
                break

            case HotkeyAction.OPEN_ITEM_SOURCE:
                triggerCardAction(Action.OPEN) // not exists on toolbar, only on card
                break

            case HotkeyAction.SOURCE_GROUP_UP:
                groupPosition(false)
                break

            case HotkeyAction.SOURCE_GROUP_DOWN:
                groupPosition(true)
                break

            case HotkeyAction.OPEN_SEARCH:
                event.preventDefault()
                searchField?.focus()
                break

            case HotkeyAction.SELECTION: {
                const id = String(getCurrentCardElement()?.getAttribute('data-id'))
                if (!id) {
                    console.warn('[Keyboard] selection: missing card id')
                    break
                }
                if (assessStore.getMultiSelect) {
                    if (assessStore.isSelectedById(id)) {
                        if (assessStore.getNumberOfSelected() === 1) {
                            assessStore.multiSelect(false)
                        } else {
                            assessStore.deselectById(id)
                        }
                    } else {
                        assessStore.selectById(id)
                    }
                } else {
                    assessStore.multiSelect(true)
                    assessStore.selectById(id)
                }
                break
            }

            case HotkeyAction.AGGREGATE_OPEN:
                triggerCardAction(Action.AGGREGATE_OPEN) // not exists on toolbar, only on card
                break

            case HotkeyAction.RELOAD:
                if (state.value.reloadCallback) {
                    state.value.reloadCallback()
                }
                break

            default:
                break
        }
    }

    function setDetailDialogCloseCallback(callback: (() => void) | null): void {
        state.value.dialogCloseCallback = callback
    }

    function setReloadCallback(callback: (() => void) | null): void {
        state.value.reloadCallback = callback
    }

    function onInit(): void {
        state.value.keyActionEnabled = settingsStore.getSettingBoolean(Settings.HOTKEYS, false)

        // Initialize keyboard shortcuts from settings
        state.value.shortcuts = settingsStore.getProfileHotkeys || []
    }

    return {
        // State
        state: computed(() => state.value),
        pos: computed(() => state.value.pos),
        cardCount: computed(() => state.value.cardItems.length),
        currentCard: computed(() => currentCard.value),

        onInit,
        keyAction,
        setDetailDialogCloseCallback,
        setReloadCallback,
        reindexCardItems,
        setCurrentCard,
        onPointerMove
    }
}

/**
 * Keyboard and hover for a list of cards outside Assess (Analyze, Publish): the arrow keys and
 * their shortcuts move through the cards, Enter opens one, and the card under the mouse is the
 * current one. Wired to the window for as long as the calling component is mounted.
 */
export function useListKeyboard(listSelector: string): ReturnType<typeof useKeyboard> {
    // No router: the group shortcuts, the only ones that navigate, are Assess's.
    const keyboard = useKeyboard(listSelector, null, { listSelector, navigationOnly: true })
    const onKeyDown = (event: KeyboardEvent): void => keyboard.keyAction(event)
    onMounted(() => {
        keyboard.onInit()
        window.addEventListener('keydown', onKeyDown)
        window.addEventListener('pointermove', keyboard.onPointerMove, { passive: true })
    })
    onUnmounted(() => {
        window.removeEventListener('keydown', onKeyDown)
        window.removeEventListener('pointermove', keyboard.onPointerMove)
    })
    return keyboard
}

export default useKeyboard
