import { customEditors, EditorInteractions, JedminsonEditor } from './editors.js'
import { WidgetErrors } from './errors.js'
import { DjangoAdminTheme } from './themes/django/theme.js'
import './themes/django/theme.css'


class JedminsonWidget {
    constructor(container) {
        this.container = container
        // Adjacent elements stay together when Django rewrites inline IDs.
        this.configScript = container.nextElementSibling
        this.hiddenInput = this.configScript?.nextElementSibling
        this.rawValue = this.hiddenInput?.value
        this.config = null
        this.editor = null
        this.errors = null
        this.interactions = null
    }

    initialize() {
        try {
            this.config = JSON.parse(this.configScript.textContent)

            if (this.config.theme !== 'django') {
                throw new Error(`Unsupported JSON editor theme: ${this.config.theme}. Its submitted value has been preserved.`)
            }

            const theme = new DjangoAdminTheme()
            this.container.dataset.jedminsonTheme = this.config.theme
            const value = !this.config.bound && this.rawValue === '' ? undefined : JSON.parse(this.rawValue)

            if (value !== undefined &&
                ((this.config.schema.type === 'object' && (value === null || typeof value !== 'object' || Array.isArray(value))) ||
                (this.config.schema.type === 'array' && !Array.isArray(value)))) {
                throw new Error('The stored value cannot be displayed by this editor. Its submitted value has been preserved.')
            }

            this.editor = new JedminsonEditor({
                id: this.hiddenInput.id,
                container: this.container,
                theme,
                schema: this.config.schema,
                customEditors,
                data: value,
                showErrors: 'never',
                useConstraintAttributes: false,
                enforceEnum: false,
                enforceRequired: false,
                enforceAdditionalProperties: false,
                enforceMinItems: false,
                enforceMaxItems: false,
                objectAdd: false,
                arrayDeleteConfirm: false,
                purifyData: false,
            })
            this.editor.hiddenInput.remove()

            if (this.config.disabled) {
                this.editor.disable()
            }

            this.wrapRootFieldset()
            this.errors = new WidgetErrors(this.editor, this.container, this.config.errors)
            this.interactions = new EditorInteractions(this.editor, this.errors)
            this.interactions.install()
            this.editor.on('change', () => this.synchronize())
            this.synchronize()

            if (this.config.errors.length) {
                this.errors.display()
            }

            this.container.querySelector('.jedminson-loading')?.remove()
            this.container.dataset.initialized = 'true'

            return true
        }

        catch (error) {
            this.destroy()

            if (this.hiddenInput) {
                this.hiddenInput.value = this.rawValue
            }

            const message = document.createElement('p')
            message.className = 'errornote'
            message.textContent = `JSON editor could not load: ${error.message}`
            this.container.replaceChildren(message)

            return false
        }

        finally {
            this.container.removeAttribute('aria-busy')
        }
    }

    wrapRootFieldset() {
        const definition = this.config.schema['x-jedminson-wrapper']

        if (definition) {
            const instance = this.editor.getInstance('#')
            const group = this.editor.theme.getFieldsetControl({
                ...definition, root: true,
                id: this.hiddenInput.id + '-root-fieldset',
            })
            instance.ui.control.container.before(group.container)
            group.childrenSlot.appendChild(instance.ui.control.container)
            instance.ui.presentationGroup = group
        }
    }

    synchronize() {
        this.hiddenInput.value = JSON.stringify(this.editor.getValue())
        this.container.querySelectorAll('[name]').forEach(element => element.removeAttribute('name'))
    }

    destroy() {
        this.interactions?.destroy()
        this.errors?.destroy()
        this.editor?.destroy()
        this.editor = null
        this.errors = null
        this.interactions = null
        delete this.container.dataset.initialized
    }
}


const widgets = new Map()

export async function initJedisonWidgets() {
    // Let the server-rendered status paint before synchronous construction.
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))

    for (const container of document.querySelectorAll('.jedminson-editor')) {
        if (widgets.has(container) || container.closest('.empty-form') || container.id.includes('__prefix__')) {
            continue
        }

        const widget = new JedminsonWidget(container)

        if (widget.initialize()) {
            widgets.set(container, widget)
        }
    }
}

export function removeDetachedJedisonWidgets() {
    for (const [container, widget] of widgets) {
        if (!container.isConnected) {
            widget.destroy()
            widgets.delete(container)
        }
    }
}
