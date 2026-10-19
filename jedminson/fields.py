"""JSON document parsing and authoritative form-field validation."""

import json
from copy import deepcopy
from typing import ClassVar

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext_lazy

from .validation import SCHEMA_VALIDATION_CODE, collect_schema_errors
from .widgets import JSONSchemaWidget


class SubmittedJSON(str):
    """Submitted JSON text that must render without encoding it again."""


class JSONSchemaField(forms.Field):
    """A JSON form field with authoritative Python JSON Schema validation."""

    default_error_messages: ClassVar[dict] = {
        'invalid_json': _('Enter valid JSON.'),
        SCHEMA_VALIDATION_CODE: _('Please correct the errors in this JSON field.'),
        'schema_invalid': _('This value does not meet the required constraints.'),
        'type': _('Enter a valid %(type)s value.'),
        'enum': _('Select a valid choice.'),
        'pattern': _('Enter a valid value.'),
        'minItems': ngettext_lazy('Add at least %(limit)d item.', 'Add at least %(limit)d items.', 'limit'),
        'maxItems': ngettext_lazy('Keep at most %(limit)d item.', 'Keep at most %(limit)d items.', 'limit'),
        'minLength': ngettext_lazy('Enter at least %(limit)d character.', 'Enter at least %(limit)d characters.', 'limit'),
        'maxLength': ngettext_lazy('Enter at most %(limit)d character.', 'Enter at most %(limit)d characters.', 'limit'),
        'minimum': _('Enter a value greater than or equal to %(limit)s.'),
        'maximum': _('Enter a value less than or equal to %(limit)s.'),
        'exclusiveMinimum': _('Enter a value greater than %(limit)s.'),
        'exclusiveMaximum': _('Enter a value less than %(limit)s.'),
    }

    def __init__(self, schema=None, encoder=None, decoder=None, *, display=None, theme=None, **kwargs):
        self.schema = schema if schema is not None else {}
        self.display = display if display is not None else []
        self.form = None
        self.schema_errors = []
        self.encoder = encoder
        self.decoder = decoder

        if 'widget' not in kwargs:
            kwargs['widget'] = JSONSchemaWidget(schema=schema, encoder=encoder, display=display, theme=theme)

        super().__init__(**kwargs)

        if isinstance(self.widget, JSONSchemaWidget):
            if theme is not None:
                self.widget.theme = theme

            if encoder is not None:
                self.widget.encoder = encoder

    def __deepcopy__(self, memo):
        field = super().__deepcopy__(memo)
        field.schema = deepcopy(self.schema, memo)
        field.display = deepcopy(self.display, memo)
        field.form = None
        field.schema_errors = []

        return field

    def resolve_schema(self):
        if callable(self.schema):
            return self.schema(form=self.form)

        return self.schema

    def resolve_display(self):
        if callable(self.display):
            return self.display(form=self.form)

        return self.display

    def to_python(self, value):
        if self.disabled:
            return value

        if value is None or value == '':
            return None

        if isinstance(value, (dict, list)):
            return value

        try:
            return json.loads(value, cls=self.decoder)

        except json.JSONDecodeError as error:
            raise ValidationError(self.error_messages['invalid_json'], code='invalid_json') from error

    def bound_data(self, data, initial):
        if self.disabled:
            return initial

        if isinstance(data, str):
            return SubmittedJSON(data)

        return data

    def prepare_value(self, value):
        if value is None or isinstance(value, SubmittedJSON):
            return value

        return json.dumps(value, cls=self.encoder)

    def run_validators(self, value):
        # Django skips empty containers/null/strings; submitted JSON must not.
        errors = []

        for validator in self.validators:
            try:
                validator(value)

            except ValidationError as error:
                if hasattr(error, 'code') and error.code in self.error_messages:
                    error.message = self.error_messages[error.code]

                errors.extend(error.error_list)

        if errors:
            raise ValidationError(errors)

    def format_schema_error(self, error):
        message = self.error_messages.get(error.validator)
        params = {'limit': error.validator_value}

        if error.validator == 'type':
            labels = {
                'string': _('text'), 'number': _('number'), 'integer': _('whole number'),
                'boolean': _('true or false'), 'object': _('object'), 'array': _('list'), 'null': _('null'),
            }
            types = error.validator_value

            if isinstance(types, str):
                types = [types]

            params['type'] = _(' or ').join(str(labels[value]) for value in types)

        elif error.validator in ('oneOf', 'anyOf') and message is None:
            choices = error.validator_value

            if choices and all(
                isinstance(choice, dict) and 'const' in choice and
                set(choice).issubset({'const', 'title'}) for choice in choices
            ):
                message = self.error_messages['enum']

        if message is None:
            message = self.error_messages['schema_invalid']

        return str(message % params)

    def clean(self, value):
        self.schema_errors = []

        if value is None or (value == '' and not self.disabled):
            self.validate(value)

            return None

        if isinstance(value, (dict, list)):
            value = deepcopy(value)

        value = self.to_python(value)
        self.run_validators(value)
        schema = self.resolve_schema()

        if schema is not None:
            self.schema_errors = collect_schema_errors(value, schema, self.format_schema_error)

        if self.schema_errors:
            raise ValidationError(
                self.error_messages[SCHEMA_VALIDATION_CODE],
                code=SCHEMA_VALIDATION_CODE,
                params={'schema_errors': self.schema_errors},
            )

        return value
