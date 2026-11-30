import Jedison from 'jedison'
import { moveUpIconPath, moveDownIconPath, deleteIconPath } from './icons.js'


export class DjangoAdminTheme extends Jedison.Theme {
    getLegend(config) {
        const control = super.getLegend(config)
        control.legendText.style.marginRight = ''

        return control
    }

    getErrorFeedback(config) {
        const message = document.createElement('div')
        message.className = 'jedi-error-message'
        message.textContent = config.message

        return message
    }

    getNotice({title, text, when, variant}) {
        const notice = document.createElement('div')
        notice.className = 'jedminson-notice'
        notice.dataset.variant = variant
        notice.setAttribute('role', 'note')
        notice.hidden = when !== null

        if (title) {
            const heading = document.createElement('strong')
            heading.textContent = title
            notice.appendChild(heading)
        }

        const body = document.createElement('p')
        body.textContent = text
        notice.appendChild(body)

        return notice
    }

    attachNotice(control, definition, fieldId) {
        const notice = this.getNotice(definition)
        notice.id = fieldId + '-notice'
        notice.classList.add('jedminson-field-notice')
        let anchor = control.noticeAnchor ?? control.input ?? control.fieldset ?? control.childrenSlot
        const description = control.description
        const target = control.input ?? control.fieldset ?? control.container.querySelector(':scope > fieldset')

        if (definition.placement === 'after' && anchor?.parentElement &&
            description?.parentElement === anchor.parentElement &&
            (anchor.compareDocumentPosition(description) & Node.DOCUMENT_POSITION_FOLLOWING)) {
            anchor = description
        }

        if (anchor?.parentElement && control.container.contains(anchor.parentElement)) {
            anchor[definition.placement](notice)
        }

        else if (definition.placement === 'before') {
            control.container.prepend(notice)
        }

        else {
            control.container.appendChild(notice)
        }

        return {notice, target}
    }

    setNoticeVisible({notice, target}, visible) {
        notice.hidden = !visible

        if (!target) {
            return
        }

        const ids = new Set((target.getAttribute('aria-describedby') || '').split(/\s+/).filter(Boolean))

        if (ids.has(notice.id) === visible) {
            return
        }

        if (visible) {
            ids.add(notice.id)
        }

        else {
            ids.delete(notice.id)
        }

        if (ids.size) {
            target.setAttribute('aria-describedby', [...ids].join(' '))
        }

        else {
            target.removeAttribute('aria-describedby')
        }
    }

    getInputControl(config) {
        const control = super.getInputControl(config)
        control.input.classList.add(config.type === 'number' ? 'vIntegerField' : 'vTextField')
        control.input.style.width = ''
        this.row(control)

        return control
    }

    getTextareaControl(config) {
        const control = super.getTextareaControl(config)
        control.input.rows = 5
        this.row(control)

        return control
    }

    getSelectControl(config) {
        const control = super.getSelectControl(config)

        this.row(control)

        return control
    }

    prepareStoredChoice(control, {value, active}) {
        const select = control.input
        select.querySelector('[data-unknown]')?.remove()

        if (active && value !== undefined && value !== '' && ![...select.options].some(option => option.value === String(value))) {
            const option = new Option(String(value) + ' (stored value)', String(value))
            option.dataset.unknown = 'true'
            select.appendChild(option)
        }
    }

    clearInput(control) {
        control.input.value = ''
    }

    getCheckboxControl(config) {
        const control = super.getCheckboxControl(config)
        control.container.classList.add('form-row')
        control.label.classList.add('vCheckboxLabel')
        const row = document.createElement('div')
        row.className = 'flex-container checkbox-row'
        control.input.before(row)
        row.append(control.input, control.label)
        control.noticeAnchor = row
        control.description.classList.add('help')
        control.messages.classList.add('errorlist')

        return control
    }

    row(control) {
        control.container.classList.add('form-row')
        control.description.classList.add('help')
        control.messages.classList.add('errorlist')
        const row = document.createElement('div')
        row.className = 'admin-row'
        const field = document.createElement('div')
        field.className = 'admin-input'
        row.appendChild(control.label)
        field.appendChild(control.messages)

        for (const element of [...control.container.children]) {
            if (element !== control.label && element !== control.messages) {
                field.appendChild(element)
            }
        }

        row.appendChild(field)
        control.container.appendChild(row)
    }

    getObjectControl(config) {
        const control = super.getObjectControl(config)
        control.container.classList.add('admin-object')

        if (config.enableCollapseToggle) {
            control.legend.querySelector('.jedi-editor-legend-left').prepend(control.collapseToggle)
        }

        return control
    }

    getFieldsetControl(config) {
        const childrenSlot = config.title ? this.getChildrenSlot() : this.getFieldset()
        const container = config.title ? document.createElement('div') : childrenSlot
        container.classList.add(...(config.classes || []))
        const control = {container, childrenSlot}

        if (!config.title) {
            childrenSlot.classList.add('jedi-children-slot')

            if (config.root) {
                childrenSlot.classList.add('admin-root-fields', 'module', 'aligned')
            }

            return control
        }

        container.classList.add('admin-fieldset')
        const fieldset = this.getFieldset()
        const heading = document.createElement('h2')
        heading.className = 'fieldset-heading'
        heading.id = config.id + '-heading'
        heading.textContent = config.title
        fieldset.classList.add('module', 'aligned')
        fieldset.setAttribute('aria-labelledby', heading.id)
        container.appendChild(fieldset)

        if (config.enableCollapseToggle) {
            const details = document.createElement('details')
            const summary = document.createElement('summary')
            details.open = !config.startCollapsed
            summary.append(document.createTextNode(' '), heading)
            details.append(summary, childrenSlot)
            fieldset.classList.add('collapse')
            fieldset.appendChild(details)
            control.disclosure = details
        }

        else {
            fieldset.append(heading, childrenSlot)
        }

        return control
    }

    isExpanded(control) {
        return control?.disclosure ? control.disclosure.open : control?.collapse?.style.display !== 'none'
    }

    setExpanded(control, expanded) {
        if (control?.disclosure) {
            control.disclosure.open = expanded
        }

        else if (control?.collapseToggle?.isConnected && this.isExpanded(control) !== expanded) {
            control.collapseToggle.click()
        }
    }

    setObjectLayout(control, enabled) {
        control.container.classList.toggle('admin-layout', enabled)
    }

    setRequired(control, required) {
        (control.label || control.legendText)?.classList.toggle('required', required)
    }

    setArrayItemActions(control, buttons, id) {
        buttons.deleteBtn.id = id + '-delete'
        buttons.moveUpBtn.id = id + '-move-up'
        buttons.moveDownBtn.id = id + '-move-down'
        control.itemButtons = buttons.btnGroup
    }

    setArrayItemHeader(control, {index, title}) {
        control.legend.querySelectorAll(':scope > .jedi-btn-group').forEach(group => group.remove())
        const number = document.createElement('span')
        number.className = 'admin-item-index'
        number.textContent = (index + 1) + '.'
        const label = document.createElement('span')
        label.className = 'admin-item-label'
        label.textContent = title == null || title === '' ? 'New item' : String(title)
        control.legendText.replaceChildren(number, document.createTextNode(' '), label)
        control.legend.classList.add('admin-item-bar')
        control.legend.appendChild(control.itemButtons)
        control.legend.querySelector('.jedi-editor-legend-left').prepend(control.collapseToggle)
    }

    getErrorSummary() {
        const summary = document.createElement('ul')
        summary.className = 'errorlist jedminson-error-summary'
        summary.hidden = true
        summary.setAttribute('aria-live', 'polite')

        return summary
    }

    clearArrayItems(control) {
        control.childrenSlot.replaceChildren()
    }

    getArrayControl(config) {
        const control = super.getArrayControl({...config, arrayAdd: false, arrayFooterAdd: true, arrayFooterButtonsPosition: 'left', enableCollapseToggle: false})
        control.footerAddBtn.id = config.id + '-add'
        control.container.classList.add('admin-array', 'form-row')
        control.body.classList.add('admin-array-body')
        control.messages.classList.add('errorlist')
        control.body.querySelector('.jedi-description')?.classList.add('help')
        const footer = control.collapse.querySelector('.jedi-array-footer')

        if (footer) {
            control.body.appendChild(footer)
        }

        const layout = document.createElement('div')
        layout.className = 'admin-row'
        const field = document.createElement('div')
        field.className = 'admin-input'
        layout.append(control.legendText, field)
        field.appendChild(control.collapse)
        control.container.querySelector('fieldset').replaceChildren(layout)
        control.noticeAnchor = control.collapse

        return control
    }

    getArrayItem(config) {
        const control = super.getArrayItem(config)
        const index = document.createElement('span')
        index.className = 'admin-primitive-index'
        index.textContent = (config.index + 1) + '.'
        control.container.replaceChildren(index, control.body, control.actions)

        return control
    }

    getCheckboxesControl(config) {
        const control = super.getCheckboxesControl(config)
        control.legendText.style.marginRight = ''
        control.legendText.id = config.id + '-legend'
        control.fieldset.setAttribute('aria-labelledby', control.legendText.id)
        control.fieldset.style.marginBottom = ''
        control.container.classList.add('admin-checkbox-list', 'form-row')
        control.description.classList.add('help')
        control.messages.classList.add('errorlist')
        const row = document.createElement('div')
        row.className = 'admin-row'
        const field = document.createElement('div')
        field.className = 'admin-input'
        field.append(control.messages, control.description, control.fieldset)

        for (const [index, label] of control.labels.entries()) {
            label.classList.add('vCheckboxLabel')
            control.checkboxControls[index].classList.add('flex-container', 'checkbox-row')
        }

        row.append(control.legend, field)
        control.container.appendChild(row)

        return control
    }

    getArrayBtnAdd(config) {
        const button = super.getArrayBtnAdd(config)
        button.textContent = 'Add another'
        button.setAttribute('aria-label', 'Add another')
        button.classList.add('admin-add')

        return button
    }

    getDeleteItemBtn(config) {
        return this.action(super.getDeleteItemBtn(config), 'Delete item', deleteIconPath, 'delete')
    }

    getMoveUpItemBtn(config) {
        return this.action(super.getMoveUpItemBtn(config), 'Move up', moveUpIconPath, 'up')
    }

    getMoveDownItemBtn(config) {
        return this.action(super.getMoveDownItemBtn(config), 'Move down', moveDownIconPath, 'down')
    }

    action(button, label, pathData, kind) {
        const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
        svg.setAttribute('viewBox', '0 0 16 16')
        svg.setAttribute('aria-hidden', 'true')
        svg.setAttribute('focusable', 'false')
        const path = document.createElementNS('http://www.w3.org/2000/svg', 'path')
        path.setAttribute('fill', 'currentColor')
        path.setAttribute('d', pathData)
        svg.appendChild(path)
        button.replaceChildren(svg)
        button.setAttribute('aria-label', label)
        button.title = label
        button.classList.add('admin-icon', 'admin-' + kind)

        return button
    }

    getCollapseToggle(config) {
        const button = super.getCollapseToggle(config)
        button.textContent = ''
        button.setAttribute('aria-label', 'Toggle section')
        button.addEventListener('click', () => {
            button.setAttribute('aria-expanded', button.classList.contains('collapsed') ? 'false' : 'true')
        })

        return button
    }

    visuallyHidden(element) {
        element.classList.add('visually-hidden')
    }
}
