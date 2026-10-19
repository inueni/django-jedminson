"""Django admin widget rendering and configuration serialization."""

from copy import deepcopy
from typing import ClassVar

from django import forms
from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.utils.html import json_script

from .display import DisplayCompiler


class JSONSchemaWidget(forms.Widget):
    """A Jedison editor using Django admin controls and fieldsets."""

    template_name = 'jedminson/widgets/fieldsets.html'

    def __init__(self, schema=None, encoder=None, attrs=None, *, display=None, theme=None):
        self.schema = schema if schema is not None else {}
        self.display = display if display is not None else []
        self.theme = theme
        self.encoder = encoder or DjangoJSONEncoder
        self.bound_field = None
        super().__init__(attrs)

    def __deepcopy__(self, memo):
        widget = super().__deepcopy__(memo)
        widget.schema = deepcopy(self.schema, memo)
        widget.display = deepcopy(self.display, memo)
        widget.bound_field = None

        return widget

    class Media:
        js: ClassVar[list[forms.Script]] = [forms.Script('jedminson/jedminson.js', defer=True)]
        css: ClassVar[dict[str, list[str]]] = {'all': ['jedminson/jedminson.css']}

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        input_id = context['widget']['attrs'].get('id', f'id_{name}')
        theme = self.theme if self.theme is not None else getattr(settings, 'JEDMINSON_THEME', 'django')

        if self.bound_field is None:
            schema = self.schema(form=None) if callable(self.schema) else self.schema
            display = self.display(form=None) if callable(self.display) else self.display
            errors = []
            bound = False

        else:
            field = self.bound_field.field
            schema = field.resolve_schema()
            display = field.resolve_display()
            errors = field.schema_errors
            bound = self.bound_field.form.is_bound

        if schema is None:
            schema = {}

        schema = DisplayCompiler(schema).compile(display)
        fieldsets = []

        if isinstance(schema, dict):
            wrapper = schema.get('x-jedminson-wrapper')
            fieldsets = [wrapper] if wrapper else schema.get('x-jedminson-groups', [])

        config = {
            'schema': schema,
            'theme': theme,
            'errors': errors,
            'bound': bound,
            'disabled': bool(context['widget']['attrs'].get('disabled', False)),
        }

        context['widget'].update({
            'input_id': input_id,
            'theme': theme,
            'loading_fieldsets': fieldsets or [{'title': ''}],
            'config_script': json_script(config, element_id=f'{input_id}_config', encoder=self.encoder),
        })

        return context

    def value_from_datadict(self, data, files, name):
        return data.get(name)
