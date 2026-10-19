import { test, expect } from '@playwright/test'


async function ready(page, url) {
    await page.goto(url)
    await expect(page.locator('.jedminson-editor').first()).toHaveAttribute('data-initialized', 'true')
}

function list(page, path) {
    return page.locator(`.admin-array[data-path="${path}"]`)
}

async function documentValue(page, name = 'settings-config') {
    return JSON.parse(await page.locator(`input[name="${name}"]`).inputValue())
}

async function save(page) {
    await page.getByRole('button', {name: 'Save', exact: true}).click()
    await expect(page.locator('#form-status')).toHaveText('Saved')

    return JSON.parse(await page.locator('#cleaned-data').textContent())
}

async function add(array) {
    await array.getByRole('button', {name: 'Add another', exact: true}).last().click()
}

async function expand(array, index) {
    const toggle = array.locator('.admin-item-bar').nth(index).getByRole('button', {name: 'Toggle section', exact: true})

    if (await toggle.getAttribute('aria-expanded') !== 'true') {
        await toggle.click()
    }
}

test('typed edits submit before blur and preserve stored values', async ({page}) => {
    await ready(page, '/editor/')
    await page.locator('summary').press('Enter')
    await expect(page.getByLabel('Choice', {exact: true})).toHaveValue('stored')
    await page.getByLabel('Name', {exact: true}).fill('<b>Edited</b>')
    await page.getByLabel('Count', {exact: true}).fill('2.5')
    await page.getByLabel('Active', {exact: true}).check()
    await page.getByLabel('Choice', {exact: true}).selectOption('two')
    await page.getByLabel('end', {exact: true}).check()
    await page.getByLabel('start', {exact: true}).uncheck()
    await page.getByLabel('Limit', {exact: true}).fill('0')
    expect((await documentValue(page)).limit).toBe(0)
    await page.getByLabel('Limit', {exact: true}).fill('')
    await page.getByLabel('Notes', {exact: true}).fill('  line one\nline two  ')
    await expect(page.getByLabel('Notes', {exact: true})).toBeFocused()
    expect(await save(page)).toEqual({config: {
        name: '<b>Edited</b>', notes: '  line one\nline two  ', count: 2.5,
        active: true, choice: 'two', triggers: ['end'], limit: null, internal: 'ok', extra: {keep: true},
    }})

    await ready(page, '/conditional/?disabled=1')
    const initial = await documentValue(page)

    for (const name of ['Mode', 'Note', 'Threshold']) {
        await expect(page.getByLabel(name, {exact: true})).toBeDisabled()
    }

    await page.locator('input[name="settings-config"]').evaluate(input => { input.value = '{"name":"tampered"}' })
    expect(await save(page)).toEqual({config: initial})
})

test('nested array actions stay within their owning containers', async ({page}) => {
    await ready(page, '/arrays/')
    const expected = await documentValue(page)
    const left = list(page, '#/left/items')
    await expand(left, 0)
    const tags = list(page, '#/left/items/0/tags')
    await add(tags)
    await tags.locator('input:not([type=hidden])').last().fill('nested')
    expected.left.items[0].tags.push('nested')
    const move = left.locator('.admin-item-bar').first().getByRole('button', {name: 'Move down', exact: true})
    await move.press('Enter')
    await expect(move).toBeFocused()
    expected.left.items.reverse()
    await add(left)
    await left.getByLabel('Item name', {exact: true}).last().fill('Added')
    expected.left.items.push({name: 'Added', tags: []})
    await left.locator('.admin-item-bar').first().getByRole('button', {name: 'Delete item', exact: true}).click()
    expected.left.items.shift()
    await add(list(page, '#/matrix/0'))
    await list(page, '#/matrix/0').locator('input:not([type=hidden])').last().fill('matrix item')
    expected.matrix[0].push('matrix item')
    expect(await save(page)).toEqual({config: expected})

    await ready(page, '/arrays/?initial=empty')
    await add(list(page, '#/left/items'))
    expect(await save(page)).toEqual({config: {left: {enabled: false, items: [{name: 'New', tags: []}]}}})

    await ready(page, '/arrays/?disabled=1')
    const disabled = list(page, '#/left/items')
    await expect(disabled.getByRole('button', {name: 'Add another', exact: true}).last()).toBeDisabled()
    const actions = disabled.locator('.admin-item-bar').first()
    await expect(actions.getByRole('button', {name: 'Delete item', exact: true})).toBeDisabled()
    await expect(actions.getByRole('button', {name: 'Move down', exact: true})).toBeDisabled()
    await expect(disabled.getByLabel('Item name', {exact: true}).first()).toBeDisabled()
})

test('conditional branches and new array items retain independent controls and values', async ({page}) => {
    await ready(page, '/conditional/')
    const initial = await documentValue(page)
    const modeLabel = page.locator('label').filter({hasText: /^Mode$/})
    const noteLabel = page.locator('label').filter({hasText: /^Note$/})
    const rowsLabel = page.getByText('Rows', {exact: true})
    await expect(modeLabel).toHaveClass(/\brequired\b/)
    await expect(noteLabel).not.toHaveClass(/\brequired\b/)
    await expect(rowsLabel).not.toHaveClass(/\brequired\b/)

    for (const mode of ['advanced', 'simple', 'advanced']) {
        await page.getByLabel('Mode', {exact: true}).selectOption(mode)
        await expect(modeLabel).toHaveClass(/\brequired\b/)

        if (mode === 'advanced') {
            await expect(noteLabel).toHaveClass(/\brequired\b/)
            await expect(rowsLabel).toHaveClass(/\brequired\b/)
        }

        else {
            await expect(noteLabel).not.toHaveClass(/\brequired\b/)
            await expect(rowsLabel).not.toHaveClass(/\brequired\b/)
        }

        await expect(page.getByLabel('Note', {exact: true})).toHaveValue(initial.note)
        expect((await documentValue(page)).rows).toEqual(initial.rows)
    }

    await expand(list(page, '#/rows'), 0)
    await expect(page.locator('label').filter({hasText: /^Row name$/}).first()).toHaveClass(/\brequired\b/)
    await expect(page.getByLabel('Threshold', {exact: true})).toHaveCount(0)
    await expect(page.getByLabel('Detail', {exact: true})).toHaveValue('auto')
    const rows = list(page, '#/rows')

    for (const name of ['Third', 'Fourth']) {
        await add(rows)
        await rows.getByLabel('Row name', {exact: true}).last().fill(name)
        await rows.getByLabel('Kind', {exact: true}).last().selectOption('choice')
    }

    await expand(rows, 3)
    await add(list(page, '#/rows/3/options'))
    await list(page, '#/rows/3/options').locator('input:not([type=hidden])').last().fill('fourth option')
    await rows.locator('.admin-item-bar').last().getByRole('button', {name: 'Move up', exact: true}).click()
    await expand(rows, 2)
    await rows.getByLabel('Kind', {exact: true}).nth(2).selectOption('text')
    await expect(list(page, '#/rows/2/options')).toHaveCount(0)
    await expand(rows, 2)
    await rows.getByLabel('Kind', {exact: true}).nth(2).selectOption('choice')
    await expand(rows, 2)
    await expect(list(page, '#/rows/2/options').getByRole('button', {name: 'Delete item', exact: true})).toBeVisible()
    const value = await documentValue(page)
    expect(value.rows).toEqual([
        {name: 'First', kind: 'choice', options: ['one', 'two'], extra: 7},
        {name: 'Second', kind: 'text', text: 'kept'},
        {name: 'Fourth', kind: 'choice', options: ['native']},
        {name: 'Third', kind: 'choice', options: ['native']},
    ])
    expect(await save(page)).toEqual({config: value})
})

test('Python errors reveal affected controls and clear as values are repaired', async ({page}) => {
    await ready(page, '/conditional/')
    await page.getByLabel('Mode', {exact: true}).selectOption('advanced')
    await page.getByLabel('Detail', {exact: true}).fill('')
    await expand(list(page, '#/rows'), 0)
    await page.getByLabel('Row name', {exact: true}).first().fill('')
    await page.locator('summary').click()
    await page.getByRole('button', {name: 'Save', exact: true}).click()
    await expect(page.locator('#form-status')).toHaveText('Rejected')
    await expect(page.getByLabel('Detail', {exact: true})).toBeVisible()
    await expect(page.getByLabel('Detail', {exact: true})).toHaveAttribute('aria-invalid', 'true')
    await page.getByLabel('Detail', {exact: true}).fill('Fixed')
    await expect(page.getByLabel('Detail', {exact: true})).not.toHaveAttribute('aria-invalid', 'true')
    await expect(page.getByLabel('Row name', {exact: true}).first()).toHaveAttribute('aria-invalid', 'true')
    await page.getByLabel('Row name', {exact: true}).first().fill('Fixed')
    await expect(page.getByLabel('Row name', {exact: true}).first()).not.toHaveAttribute('aria-invalid', 'true')
    expect(await save(page)).toEqual({config: await documentValue(page)})

    await ready(page, '/arrays/')
    const limited = list(page, '#/limited')
    await limited.getByRole('button', {name: 'Delete item', exact: true}).click()
    expect((await documentValue(page)).limited).toEqual([])
    await page.getByRole('button', {name: 'Save', exact: true}).click()
    await expect(limited.getByText('Add at least 1 item.', {exact: true})).toBeVisible()
    await add(limited)
    await limited.locator('input:not([type=hidden])').fill('Recovered')
    await expect(limited.getByText('Add at least 1 item.', {exact: true})).not.toBeVisible()
    expect((await save(page)).config.limited).toEqual(['Recovered'])
})

test('loading shells are replaced and formset clones remain independent', async ({page}) => {
    let release
    const held = new Promise(resolve => { release = resolve })
    await page.route('**/jedminson/jedminson.js', async route => {
        await held
        await route.continue()
    })
    await page.goto('/mixed/', {waitUntil: 'commit'})
    const editor = page.locator('.jedminson-editor')
    let value

    try {
        await expect(editor).toHaveAttribute('aria-busy', 'true')
        await expect(editor.getByRole('status')).toHaveText('Loading editor…')
        const shells = editor.locator('.jedminson-loading [inert]')
        await expect(shells).toHaveAttribute('aria-hidden', 'true')
        await expect(shells.locator('input, select, textarea, button')).toHaveCount(0)
        await expect(shells.locator('.jedminson-loading-message')).toHaveCount(6)

        for (const message of await shells.locator('.jedminson-loading-message').all()) {
            await expect(message).toBeVisible()
        }

        await expect(shells.locator('summary > .jedminson-loading-label')).toHaveText('Loading editor…')
        value = await documentValue(page)
    }

    finally {
        release()
    }

    await expect(editor).toHaveAttribute('data-initialized', 'true')
    await expect(editor).not.toHaveAttribute('aria-busy')
    await expect(editor.locator('.jedminson-loading, .jedminson-loading-label')).toHaveCount(0)
    expect(await documentValue(page)).toEqual(value)
    await page.unroute('**/jedminson/jedminson.js')

    await ready(page, '/inlines/')
    await expect(page.locator('#inline-empty .jedminson-editor')).not.toHaveAttribute('data-initialized', 'true')
    await page.getByRole('button', {name: 'Add row', exact: true}).click()
    const added = page.locator('#inline-2')
    await expect(added.locator('.jedminson-editor')).toHaveAttribute('data-initialized', 'true')
    await added.locator('summary').click()
    await added.getByLabel('Name', {exact: true}).fill('Third')
    await page.locator('#inline-0').getByRole('button', {name: 'Remove row', exact: true}).click()
    const survivor = page.locator('#inline-1')
    await survivor.locator('summary').click()
    await survivor.getByLabel('Name', {exact: true}).fill('Survivor')
    expect((await documentValue(page, 'tools-2-config')).name).toBe('Third')
    const ids = await page.locator('.inline-form .jedminson-editor [id]').evaluateAll(elements => elements.map(element => element.id))
    expect(new Set(ids).size).toBe(ids.length)
    const expected = [await documentValue(page, 'tools-1-config'), await documentValue(page, 'tools-2-config')]
    expect(await save(page)).toEqual(expected)
})
