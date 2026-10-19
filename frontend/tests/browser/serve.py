"""Database-free Django forms served to the Playwright browser tests."""

import sys
from pathlib import Path
from typing import ClassVar

import django
from django.conf import settings

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
settings.configure(
    SECRET_KEY='jedminson-browser-tests',
    DEBUG=True,
    ALLOWED_HOSTS=['127.0.0.1', 'localhost'],
    ROOT_URLCONF=__name__,
    USE_I18N=False,
    INSTALLED_APPS=['django.contrib.staticfiles', 'jedminson'],
    MIDDLEWARE=['django.middleware.csrf.CsrfViewMiddleware'],
    STATIC_URL='/static/',
    STATICFILES_DIRS=[Path(django.__file__).parent / 'contrib/admin/static'],
    TEMPLATES=[{
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [Path(__file__).parent],
        'APP_DIRS': True,
    }],
)
django.setup()

from django.forms import formset_factory
from django.shortcuts import render
from django.urls import path
from django.views.static import serve

from jedminson.forms import JedminsonForm, JSONSchemaField

ITEM_SCHEMA = {
    'type': 'object', 'required': ['name'], 'properties': {
        'name': {'type': 'string', 'title': 'Item name', 'default': 'New', 'minLength': 1},
        'tags': {'type': 'array', 'title': 'Tags', 'items': {'type': 'string'}, 'default': []},
    },
}
ITEM_DISPLAY = {'item_label_source': 'name', 'items': [{'path': 'name'}, {'path': 'tags'}]}
BRANCH_SCHEMA = {
    'type': 'object', 'properties': {
        'enabled': {'type': 'boolean', 'title': 'Enabled'},
        'items': {'type': 'array', 'title': 'Items', 'items': ITEM_SCHEMA},
    },
    'if': {'required': ['enabled'], 'properties': {'enabled': {'const': True}}},
    'then': {'required': ['items']},
}


class EditorForm(JedminsonForm):
    config = JSONSchemaField(schema={
        'type': 'object', 'required': ['name', 'internal'], 'minProperties': 2, 'properties': {
            'name': {'type': 'string', 'title': 'Name', 'default': 'New', 'minLength': 1},
            'notes': {'type': 'string', 'title': 'Notes'},
            'count': {'type': 'number', 'title': 'Count', 'default': 1},
            'active': {'type': 'boolean', 'title': 'Active', 'default': False},
            'choice': {'type': 'string', 'title': 'Choice', 'enum': ['one', 'two'], 'default': 'one'},
            'triggers': {'type': 'array', 'title': 'Triggers', 'uniqueItems': True, 'default': [],
                         'items': {'type': 'string', 'enum': ['start', 'end']}},
            'limit': {'type': ['number', 'null'], 'title': 'Limit'},
            'internal': {'type': 'string', 'default': 'ok', 'minLength': 1},
        },
    }, display=[{
        'type': 'fieldset', 'title': 'General', 'collapsible': 'closed', 'fields': [
            {'path': 'name'}, {'path': 'notes', 'widget': 'textarea'}, {'path': 'count'},
            {'path': 'active'}, {'path': 'choice'}, {'path': 'triggers'}, {'path': 'limit'},
        ],
    }])
    initial_value: ClassVar[dict] = {
        'name': 'Original', 'notes': '', 'count': 0, 'active': False, 'choice': 'stored',
        'triggers': ['start'], 'limit': None, 'internal': 'ok', 'extra': {'keep': True},
    }


class MixedForm(JedminsonForm):
    config = JSONSchemaField(schema=EditorForm.base_fields['config'].schema, display=[
        {'path': 'name'},
        {'type': 'fieldset', 'title': 'Fixed fieldset', 'classes': ['wide'], 'fields': [{'path': 'count'}]},
        {'path': 'choice'},
        {'type': 'fieldset', 'title': 'Open fieldset', 'collapsible': 'open', 'fields': [
            {'path': 'notes', 'widget': 'textarea'}, {'path': 'active'},
        ]},
        {'path': 'limit'},
        {'type': 'fieldset', 'title': 'Closed fieldset', 'collapsible': 'closed', 'fields': [{'path': 'triggers'}]},
        {'path': 'internal'},
    ])

    initial_value = EditorForm.initial_value


class ArraysForm(JedminsonForm):
    config = JSONSchemaField(schema={
        'type': 'object', 'properties': {
            'left': BRANCH_SCHEMA, 'right': BRANCH_SCHEMA,
            'matrix': {'type': 'array', 'title': 'Matrix', 'items': {'type': 'array', 'items': {'type': 'string'}}},
            'limited': {'type': 'array', 'title': 'Limited', 'minItems': 1, 'items': {'type': 'string'}},
        },
    }, display=[{
        'type': 'fieldset', 'title': side.title(), 'collapsible': 'open',
        'fields': [{'path': f'{side}/enabled'}, {'path': f'{side}/items', **ITEM_DISPLAY}],
    } for side in ('left', 'right')] + [{
        'type': 'fieldset', 'title': 'Other arrays', 'fields': [
            {'path': 'matrix', 'items': [{}]}, {'path': 'limited', 'sortable': False},
        ],
    }])
    initial_value: ClassVar[dict] = {
        'left': {'enabled': True, 'items': [{'name': 'First', 'tags': ['one'], 'extra': False}, {'name': 'Second', 'tags': []}]},
        'right': {'enabled': True, 'items': [{'name': 'Other', 'tags': []}]},
        'matrix': [['left'], ['right']], 'limited': ['locked'],
        'extra': {'keep': True},
    }


class ConditionalForm(JedminsonForm):
    config = JSONSchemaField(schema={
        'type': 'object', 'required': ['mode'], 'properties': {
            'mode': {'type': 'string', 'title': 'Mode', 'enum': ['simple', 'advanced'], 'default': 'simple'},
            'note': {'type': 'string', 'title': 'Note'},
            'rows': {'type': 'array', 'title': 'Rows', 'items': {
                'type': 'object', 'required': ['name', 'kind'], 'properties': {
                    'name': {'type': 'string', 'title': 'Row name', 'default': 'New', 'minLength': 1},
                    'kind': {'type': 'string', 'title': 'Kind', 'enum': ['text', 'choice'], 'default': 'text'},
                },
                'if': {'required': ['kind'], 'properties': {'kind': {'const': 'choice'}}},
                'then': {'properties': {'options': {
                    'type': 'array', 'title': 'Options', 'minItems': 1, 'default': ['native'], 'items': {'type': 'string'},
                }}},
                'else': {'properties': {'text': {'type': 'string', 'title': 'Text'}}},
            }},
        },
        'if': {'required': ['mode'], 'properties': {'mode': {'const': 'advanced'}}},
        'then': {'required': ['detail', 'note', 'rows'], 'properties': {'detail': {
            'type': 'string', 'title': 'Detail', 'default': 'auto', 'minLength': 1,
        }}},
        'else': {'properties': {'threshold': {'type': 'number', 'title': 'Threshold', 'default': 0.5}}},
    }, display=[{
        'type': 'fieldset', 'title': 'Conditions', 'collapsible': 'open', 'fields': [
            {'path': 'mode'}, {'path': 'note'}, {'path': 'detail'}, {'path': 'threshold'},
            {'path': 'rows', 'item_label_source': 'name', 'items': [
                {'path': 'name'}, {'path': 'kind'}, {'path': 'options'}, {'path': 'text'},
            ]},
        ],
    }])
    initial_value: ClassVar[dict] = {
        'mode': 'simple', 'threshold': 0, 'note': 'kept',
        'rows': [{'name': 'First', 'kind': 'choice', 'options': ['one', 'two'], 'extra': 7},
                 {'name': 'Second', 'kind': 'text', 'text': 'kept'}],
        'extra': {'keep': False},
    }


def editor(request, form_class):
    value = form_class.initial_value
    variant = request.GET.get('initial')

    if variant == 'empty':
        value = {}

    form = form_class(request.POST if request.method == 'POST' else None, initial={'config': value}, prefix='settings')
    cleaned = None

    if request.GET.get('disabled') == '1':
        form.fields['config'].disabled = True

    if request.method == 'POST' and form.is_valid():
        cleaned = form.cleaned_data

    return render(request, 'form.html', {
        'form': form, 'cleaned': cleaned, 'submitted': request.method == 'POST', 'theme': request.GET.get('theme', 'light'),
    })


def inlines(request, form_class, initial):
    FormSet = formset_factory(form_class, extra=0, can_delete=True)
    formset = FormSet(request.POST if request.method == 'POST' else None, prefix='tools', initial=initial)
    cleaned = None

    if request.method == 'POST' and formset.is_valid():
        cleaned = [data['config'] for data in formset.cleaned_data if not data.get('DELETE')]

    return render(request, 'form.html', {
        'formset': formset, 'cleaned': cleaned, 'submitted': request.method == 'POST', 'theme': request.GET.get('theme', 'light'),
    })


urlpatterns = [
    path('inline.js', serve, {'path': 'inline.js', 'document_root': Path(__file__).parent}),
    path('editor/', editor, {'form_class': EditorForm}),
    path('mixed/', editor, {'form_class': MixedForm}),
    path('arrays/', editor, {'form_class': ArraysForm}),
    path('conditional/', editor, {'form_class': ConditionalForm}),
    path('inlines/', inlines, {'form_class': EditorForm, 'initial': [
        {'config': {**EditorForm.initial_value, 'name': 'First', 'choice': 'one'}},
        {'config': {**EditorForm.initial_value, 'name': 'Second', 'choice': 'one'}},
    ]}),
]


if __name__ == '__main__':
    from django.core.management import call_command

    call_command('runserver', '127.0.0.1:8770', use_reloader=False)
