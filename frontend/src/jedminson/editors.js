import Jedison from 'jedison'


function pathOf(instance) {
    const path = []

    for (let child = instance; child.parent; child = child.parent) {
        path.unshift(child.parent.schema.type === 'array' ? Number(child.getKey()) : child.getKey())
    }

    return path
}


const read = (value, path) => path.reduce((current, key) =>
    current != null && Object.hasOwn(current, key) ? current[key] : undefined, value)

function documentInstance(instance) {
    while (instance.parent) {
        instance = instance.parent
    }

    return instance
}

function noticeMatches(definition, editor, value) {
    return definition.when === null || editor.validator.getErrors(value, definition.when).length === 0
}

class FieldsetObject extends Jedison.EditorObject {
    displayInstance(selector) {
        const start = selector.document ? documentInstance(this.instance) : this.instance

        return selector.path.reduce((parent, key) => {
            while (parent?.activeInstance) {
                parent = parent.activeInstance
            }

            if (!Object.hasOwn(parent?.schema.properties || {}, key)) {
                return undefined
            }

            return parent.children.find(child => child.getKey() === String(key))
        }, start)
    }

    refreshEditors() {
        const definitions = this.instance.schema['x-jedminson-groups'] || [{
            title: '', classes: [], enableCollapseToggle: false, startCollapsed: false,
            fields: this.instance.children.map(child => ({selector: {document: false, path: [child.getKey()]}})),
        }]
        this.groups ||= definitions.map((definition, index) => {
            const control = this.theme.getFieldsetControl({
                ...definition, root: !this.instance.parent,
                id: this.getIdFromPath(this.instance.path) + '-fieldset-' + index,
            })
            this.control.childrenSlot.appendChild(control.container)

            return control
        })
        this.theme.setObjectLayout(this.control, !this.instance.parent || Boolean(this.instance.schema['x-jedminson-groups']))

        definitions.forEach((definition, index) => {
            const host = this.groups[index].childrenSlot
            const containers = []

            for (const field of definition.fields) {
                if (field.notice) {
                    this.notices ??= new Map()

                    if (!this.notices.has(field.notice)) {
                        this.notices.set(field.notice, this.theme.getNotice(field.notice))
                    }

                    containers.push(this.notices.get(field.notice))
                    continue
                }

                const instance = this.displayInstance(field.selector)

                if (!instance?.ui || instance === this.instance) {
                    continue
                }

                const owner = instance.ui.presentationOwner

                // A nested refresh must not reclaim controls flattened by an ancestor.
                if (owner?.path && this.instance.path.startsWith(owner.path + '/')) {
                    continue
                }

                const control = instance.ui.control
                instance.ui.presentationOwner = this.instance
                instance.ui.presentationGroup = this.groups[index]
                containers.push(control.container)
                const parent = instance.parent
                const key = instance.getKey()
                const required = parent?.isRequired?.(key) || parent?.originalSchema.required?.includes(key)
                this.theme.setRequired(control, Boolean(required))

                if (this.disabled || this.instance.isReadOnly()) {
                    instance.ui.disable()
                }

                else {
                    instance.ui.enable()
                }
            }

            for (const child of [...host.children]) {
                if (!containers.includes(child)) {
                    child.remove()
                }
            }

            containers.forEach((container, position) => {
                if (host.children[position] !== container) {
                    host.insertBefore(container, host.children[position] || null)
                }
            })
        })
    }

    refreshNotices(value) {
        for (const [definition, notice] of this.notices) {
            notice.hidden = !noticeMatches(definition, this.instance.jedison, value)
        }
    }
}

function isPresent(instance) {
    for (let current = instance; current; current = current.parent) {
        if (!current.isActive) {
            return false
        }
    }

    return true
}

function refreshInput(editor, refresh) {
    refresh()

    if (!isPresent(editor.instance)) {
        editor.theme.clearInput(editor.control)
    }
}

function refreshSelect(editor, refresh) {
    editor.theme.prepareStoredChoice(editor.control, {
        value: editor.instance.getValue(), active: isPresent(editor.instance),
    })
    refreshInput(editor, refresh)
}

class FieldsetStringInput extends Jedison.EditorStringInput {
    refreshUI() {
        refreshInput(this, () => super.refreshUI())
    }
}

class FieldsetStringTextarea extends Jedison.EditorStringTextarea {
    refreshUI() {
        refreshInput(this, () => super.refreshUI())
    }
}

class FieldsetStringSelect extends Jedison.EditorStringSelect {
    refreshUI() {
        refreshSelect(this, () => super.refreshUI())
    }
}

class FieldsetNumberSelect extends Jedison.EditorNumberSelect {
    refreshUI() {
        refreshSelect(this, () => super.refreshUI())
    }
}

function itemInstance(instance) {
    while (instance.schema.type === 'object' && instance.activeInstance) {
        instance = instance.activeInstance
    }

    return instance
}

class FieldsetArray extends Jedison.EditorArray {
    static resolves(schema) {
        return schema['x-jedminson-array'] === true
    }

    getButtons(index) {
        const buttons = super.getButtons(index)
        const id = this.getIdFromPath(this.instance.path) + '-item-' + index
        this.theme.setArrayItemActions(itemInstance(this.instance.children[index]).ui.control, buttons, id)

        return buttons
    }

    getRenderedInstances() {
        return isPresent(this.instance) ? super.getRenderedInstances().map(itemInstance) : []
    }

    refreshUI() {
        super.refreshUI()

        if (!isPresent(this.instance)) {
            this.theme.clearArrayItems(this.control)

            return
        }

        this.instance.children.forEach((child, index) => {
            if (child.schema.type === 'object') {
                const selector = this.instance.schema['x-jedminson-item-label']
                const title = selector ? read((selector.document ? documentInstance(this.instance) : child).getValueRaw(), selector.path) : undefined
                this.theme.setArrayItemHeader(itemInstance(child).ui.control, {index, title})
            }
        })
    }
}

export class JedminsonEditor extends Jedison.Create {
    createInstance(config) {
        // Native conditional instances mutate the schema shared by array items.
        if (config.parent?.schema.type === 'array') {
            config = {...config, schema: structuredClone(config.schema)}
        }

        return super.createInstance(config)
    }
}


export const customEditors = [
    FieldsetObject, FieldsetStringSelect, FieldsetNumberSelect, FieldsetArray,
    FieldsetStringTextarea, FieldsetStringInput,
]


// Branch wrappers can own inputs (nullable numbers); their selected branches
// can own other controls at the same path. Detached alternatives are excluded.
export function* mountedInstances(instance) {
    if (instance.ui?.control.container.isConnected) {
        yield instance
    }

    const children = instance.activeInstance ? [instance.activeInstance] : instance.children

    for (const child of children) {
        yield* mountedInstances(child)
    }
}


export class EditorInteractions {
    constructor(editor, errors) {
        this.editor = editor
        this.errors = errors
        this.bindings = new Map()
        this.onChange = () => this.install()
        editor.on('change', this.onChange)
    }

    install() {
        const instances = new Set(mountedInstances(this.editor.root))
        let value

        for (const instance of this.bindings.keys()) {
            if (!instances.has(instance)) {
                this.detach(instance)
            }
        }

        for (const instance of instances) {
            const ui = instance.ui

            if (ui.notices) {
                value ??= this.editor.getValue()
                ui.refreshNotices(value)
            }

            const definition = instance.schema['x-jedminson-notice']
            const active = instance.activeInstance
            const displaysInBranch = active?.schema['x-jedminson-notice'] && active.ui?.control.container.isConnected

            // A mounted branch carries the layout options of its wrapper.
            if (definition && !displaysInBranch) {
                ui.attachedNotice ??= this.editor.theme.attachNotice(ui.control, definition, ui.getIdFromPath(instance.path))
                const visible = noticeMatches(definition, this.editor, value ??= this.editor.getValue())
                this.editor.theme.setNoticeVisible(ui.attachedNotice, visible)
            }

            if (this.bindings.has(instance)) {
                continue
            }

            const binding = {listeners: [], operations: []}
            this.bindings.set(instance, binding)
            const input = instance.ui.control.input

            if (input) {
                const event = input.tagName === 'SELECT' || input.type === 'checkbox' ? 'change' : 'input'
                this.listen(binding, input, event, () => {
                    this.activateAncestors(instance, input)
                    this.errors.clearScalar(pathOf(instance))
                }, true)
            }

            if (instance.ui.control.checkboxes) {
                this.listen(binding, instance.ui.control.fieldset, 'change', event => {
                    this.activateAncestors(instance, event.target)
                    this.errors.clearScalar(pathOf(instance))
                }, true)
            }

            if (instance.schema.type !== 'array' || !instance.ui.control.footerAddBtn) {
                continue
            }

            for (const operation of ['move', 'addItem', 'deleteItem']) {
                const native = instance[operation]
                const own = Object.hasOwn(instance, operation)
                const wrapped = (...args) => this.performOperation(instance, operation, native, args)
                binding.operations.push({operation, native, own, wrapped})
                instance[operation] = wrapped
            }
        }
    }

    activateAncestors(instance, input) {
        const ancestors = []

        for (let parent = instance; parent; parent = parent.parent) {
            // Conditional branch parent links skip their owning property wrapper.
            parent = parent.parent?.children.find(child => child.path === parent.path) || parent

            if (parent.schema.type === 'object' || parent.schema.type === 'array') {
                ancestors.unshift(parent)
            }
        }

        if (ancestors.every(parent => parent.isActive)) {
            return
        }

        const value = input?.type === 'checkbox' ? input.checked : input?.value

        for (const parent of ancestors) {
            if (!parent.isActive) {
                parent.setValue(parent.schema.type === 'array' ? [] : {}, false)
            }
        }

        // Native refreshes reset controls; preserve the edit its handler will read.
        if (input) {
            if (input.type === 'checkbox') {
                input.checked = value
            }

            else {
                input.value = value
            }
        }
    }

    listen(binding, element, event, listener, capture = false) {
        element.addEventListener(event, listener, capture)
        binding.listeners.push({element, event, listener, capture})
    }

    detach(instance) {
        const binding = this.bindings.get(instance)

        for (const {element, event, listener, capture} of binding.listeners) {
            element.removeEventListener(event, listener, capture)
        }

        for (const {operation, native, own, wrapped} of binding.operations) {
            if (instance[operation] !== wrapped) {
                continue
            }

            if (own) {
                instance[operation] = native
            }

            else {
                delete instance[operation]
            }
        }

        this.bindings.delete(instance)
    }

    performOperation(instance, operation, native, args) {
        this.activateAncestors(instance)

        // Native array operations may replace item instances. Keep only view
        // state here; native operations remain the sole owner of array data.
        const expanded = instance.children.map(child => this.editor.theme.isExpanded(itemInstance(child).ui.control))

        if (operation === 'move') {
            expanded.splice(args[1], 0, expanded.splice(args[0], 1)[0])
        }

        else if (operation === 'deleteItem') {
            expanded.splice(args[0], 1)
        }

        else {
            expanded.push(true)
        }

        this.errors.clearStructure(pathOf(instance))
        native.call(instance, ...args)

        instance.children.forEach((child, index) => {
            this.editor.theme.setExpanded(itemInstance(child).ui.control, expanded[index])
        })
    }

    destroy() {
        this.editor?.off('change', this.onChange)

        for (const instance of this.bindings.keys()) {
            this.detach(instance)
        }

        this.editor = null
        this.errors = null
        this.onChange = null
    }
}
