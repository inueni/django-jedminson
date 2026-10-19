// Exercise Django's formset markup and the lifecycle events consumed by the widget.
const rows = document.getElementById('inline-forms')
const total = document.getElementById('id_tools-TOTAL_FORMS')

document.getElementById('add-row').addEventListener('click', () => {
    const row = document.getElementById('inline-empty').cloneNode(true)
    const index = total.value
    row.id = `inline-${index}`
    row.className = 'inline-form'

    for (const element of row.querySelectorAll('*')) {
        for (const attribute of ['id', 'name', 'for', 'aria-describedby', 'aria-labelledby']) {
            if (element.hasAttribute(attribute)) {
                element.setAttribute(attribute, element.getAttribute(attribute).replaceAll('__prefix__', index))
            }
        }
    }

    total.value = Number(index) + 1
    rows.appendChild(row)
    row.dispatchEvent(new CustomEvent('formset:added', {bubbles: true, detail: {formsetName: 'tools'}}))
})

rows.addEventListener('click', event => {
    if (!event.target.matches('[data-remove]')) {
        return
    }

    const row = event.target.closest('.inline-form')
    const deleted = row.querySelector('input[name$="-DELETE"]')
    deleted.checked = true
    deleted.hidden = true
    rows.after(deleted)
    row.remove()
    document.dispatchEvent(new CustomEvent('formset:removed', {detail: {formsetName: 'tools'}}))
})
