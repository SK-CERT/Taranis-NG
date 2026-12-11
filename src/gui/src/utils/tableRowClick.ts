const ROW_CONTROLS = [
    'a[href]',
    'button',
    'input',
    'label',
    'select',
    'textarea',
    '[contenteditable="true"]',
    '[role="button"]',
    '[role="checkbox"]',
    '[role="combobox"]',
    '[role="link"]',
    '[role="switch"]',
    '[data-no-row-edit]',
    '.v-chip--link',
    '.v-input',
    '.action-button__inactive',
    '.config-table__actions'
].join(', ')

/** Treat row clicks as edit shortcuts while preserving controls and text selection. */
export function shouldOpenOnRowClick(event: MouseEvent): boolean {
    const target = event.target
    if (event.defaultPrevented || !(target instanceof Element) || target.closest(ROW_CONTROLS)) return false

    const selection = target.ownerDocument.getSelection()
    return !selection || selection.isCollapsed || !selection.containsNode(target, true)
}
