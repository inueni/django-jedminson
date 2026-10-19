"""Form binding and the public Django form API."""

from django import forms
from django.forms.utils import ErrorList

from .fields import JSONSchemaField
from .validation import SCHEMA_VALIDATION_CODE
from .widgets import JSONSchemaWidget

__all__ = [
    'JSONSchemaField',
    'JSONSchemaWidget',
    'JedminsonForm',
    'JedminsonFormMixin',
    'JedminsonModelForm',
]


class _SchemaErrorList(ErrorList):
    template_name = 'jedminson/errors/list.html'
    template_name_ul = template_name

    def get_context(self):
        context = super().get_context()
        context['schema_validation_code'] = SCHEMA_VALIDATION_CODE

        return context


class JedminsonFormMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.error_class is ErrorList:
            self.error_class = _SchemaErrorList

        for name, field in self.fields.items():
            if isinstance(field, JSONSchemaField):
                field.form = self

                if isinstance(field.widget, JSONSchemaWidget):
                    field.widget.bound_field = self[name]


class JedminsonForm(JedminsonFormMixin, forms.Form):
    pass


class JedminsonModelForm(JedminsonFormMixin, forms.ModelForm):
    pass
