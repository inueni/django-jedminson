import { mountedInstances } from './editors.js'


function pointerFor(path) {
    return '#' + path.map(segment => '/' + String(segment).replaceAll('~', '~0').replaceAll('/', '~1')).join('')
}


export class WidgetErrors {
    constructor(editor, container, errors) {
        this.editor = editor
        this.errors = errors
        this.summary = editor.theme.getErrorSummary()
        container.prepend(this.summary)
        this.onChange = () => this.display()
        editor.on('change', this.onChange)
    }

    display() {
        const instances = [...mountedInstances(this.editor.root)]
        const atControls = new Map()
        this.summary.replaceChildren()

        for (const error of this.errors) {
            const pointer = pointerFor(error.path)
            const instance = instances.findLast(instance => instance.path === pointer)

            for (let ancestor = instance; ancestor; ancestor = ancestor.parent) {
                for (const control of [ancestor.ui?.presentationGroup, ancestor.ui?.control]) {
                    if (control && !control.container.closest('[hidden]')) {
                        this.editor.theme.setExpanded(control, true)
                    }
                }
            }

            const control = instance?.ui?.control

            if (error.path.length && control?.messages && control.container.isConnected &&
                !control.container.closest('[hidden]')) {
                if (!atControls.has(instance)) {
                    atControls.set(instance, [])
                }

                atControls.get(instance).push({ path: pointer, constraint: error.code, type: 'error', messages: [error.message] })
            }

            else {
                const item = document.createElement('li')
                item.textContent = error.message
                this.summary.appendChild(item)
            }
        }

        for (const instance of instances) {
            instance.ui.showValidationErrors(atControls.get(instance) || [], true)
        }

        this.summary.hidden = !this.summary.children.length
    }

    clearScalar(path) {
        this.errors = this.errors.filter(error => error.path.length !== path.length ||
            error.path.some((segment, index) => !Object.is(segment, path[index])))
        this.display()
    }

    clearStructure(path) {
        this.errors = this.errors.filter(error => path.length > error.path.length ||
            path.some((segment, index) => !Object.is(segment, error.path[index])))
    }

    destroy() {
        this.editor?.off('change', this.onChange)
        this.summary?.remove()
        this.editor = null
        this.errors = []
        this.summary = null
        this.onChange = null
    }
}
