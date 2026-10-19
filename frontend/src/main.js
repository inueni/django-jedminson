import { initJedisonWidgets, removeDetachedJedisonWidgets } from './jedminson/widget.js'


if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initJedisonWidgets)
}

else {
    initJedisonWidgets()
}

document.addEventListener('formset:added', initJedisonWidgets)
document.addEventListener('formset:removed', removeDetachedJedisonWidgets)
