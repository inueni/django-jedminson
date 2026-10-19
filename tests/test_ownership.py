import json
from copy import deepcopy

from django import forms
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from jedminson.display import DisplayCompiler
from jedminson.forms import JedminsonForm, JSONSchemaField, JSONSchemaWidget

from .test_forms import WidgetHTMLParser


class OwnershipTests(SimpleTestCase):
    def test_alternate_widgets_cannot_disable_field_schema_validation(self):
        for widget in (forms.TextInput(), forms.Textarea(), forms.HiddenInput(),
                       JSONSchemaWidget(schema={'type': 'array'})):
            with self.subTest(widget=type(widget).__name__):
                field = JSONSchemaField(schema={'type': 'object', 'required': ['name']}, widget=widget)

                with self.assertRaises(ValidationError) as error:
                    field.clean('{}')

                self.assertEqual(error.exception.code, 'schema_validation')
                self.assertEqual(field.schema_errors, [
                    {'path': ['name'], 'code': 'required', 'message': 'This field is required.'},
                ])

    def test_field_declarations_win_over_widget_rendering_configuration(self):
        schema = {'type': 'object', 'properties': {'name': {'type': 'string'}}}
        display = [{'path': '/name', 'label': 'Field label'}]

        class ConfigForm(JedminsonForm):
            config = JSONSchemaField(schema=schema, display=display, widget=JSONSchemaWidget(
                schema={'type': 'array', 'items': {'type': 'number'}}, display=[{'label': 'Widget label'}],
            ))

        form = ConfigForm(initial={'config': {'name': 'kept'}})
        widget = form.fields['config'].widget
        self.assertIs(widget.bound_field, form['config'])
        parsed = WidgetHTMLParser(str(form['config']))
        self.assertEqual(parsed.config['schema'], DisplayCompiler(schema).compile(display))
        self.assertEqual(widget.schema['type'], 'array')
        self.assertEqual(json.loads(dict(parsed.elements)['input']['value']), {'name': 'kept'})

    def test_declarations_are_lazy_and_resolve_again_without_rendering_caches(self):
        calls = []

        def schema(form):
            calls.append(('schema', form))

            return {'type': 'object', 'properties': {'name': {'type': 'string'}}}

        def display(form):
            calls.append(('display', form))

            return [{'path': 'name', 'label': form.initial['label']}]

        class ConfigForm(JedminsonForm):
            config = JSONSchemaField(schema=schema, display=display)

        form = ConfigForm(data={'config': '{}'}, initial={'label': 'First'})
        self.assertEqual(calls, [])
        self.assertTrue(form.is_valid(), form.errors)
        self.assertNotIn(('display', form), calls)
        parsed = WidgetHTMLParser(str(form['config']))
        self.assertEqual(parsed.config['schema']['properties']['name']['title'], 'First')
        form.initial['label'] = 'Second'
        parsed = WidgetHTMLParser(str(form['config']))
        self.assertEqual(parsed.config['schema']['properties']['name']['title'], 'Second')

    def test_cleaning_uses_a_private_working_copy_on_success_and_rejection(self):
        schema = {'type': 'object', 'properties': {'count': {'type': 'integer'},
                  'values': {'type': 'array', 'items': {'type': 'number'}}}}
        value = {'count': 3, 'values': [1.5]}
        original = deepcopy(value)
        field = JSONSchemaField(schema=schema)
        cleaned = field.clean(value)
        self.assertEqual(cleaned, {'count': 3, 'values': [1.5]})
        self.assertEqual(value, original)
        self.assertIsNot(cleaned['values'], value['values'])
        field.schema['required'] = ['missing']

        with self.assertRaises(ValidationError):
            field.clean(value)

        self.assertEqual(value, original)

    def test_forms_keep_declarations_bindings_and_errors_independent(self):
        class ConfigForm(JedminsonForm):
            config = JSONSchemaField(schema={'type': 'object', 'required': ['name'],
                                     'properties': {'name': {'type': 'string'}}}, display=[{'path': 'name'}])

        invalid = ConfigForm(data={'first-config': '{}'}, prefix='first')
        valid = ConfigForm(data={'second-config': '{"name":"valid"}'}, prefix='second')
        first = invalid.fields['config']
        second = valid.fields['config']
        self.assertFalse(invalid.is_valid())
        self.assertTrue(valid.is_valid(), valid.errors)
        self.assertTrue(first.schema_errors)
        self.assertEqual(second.schema_errors, [])
        self.assertEqual(ConfigForm.base_fields['config'].schema_errors, [])
        self.assertIs(first.widget.bound_field, invalid['config'])
        self.assertIs(second.widget.bound_field, valid['config'])
        self.assertIsNot(first.schema, second.schema)
        first.display[0]['label'] = 'Only first'
        self.assertNotIn('label', second.display[0])
        self.assertNotIn('label', ConfigForm.base_fields['config'].display[0])
        self.assertEqual(WidgetHTMLParser(str(invalid['config'])).config['errors'], first.schema_errors)
        self.assertEqual(WidgetHTMLParser(str(valid['config'])).config['errors'], [])
        copied = deepcopy(first)
        self.assertIsNone(copied.form)
        self.assertIsNone(copied.widget.bound_field)
        self.assertEqual(copied.schema_errors, [])

    def test_validation_messages_stay_plain_while_html_marker_and_field_id_remain(self):
        class ConfigForm(JedminsonForm):
            config = JSONSchemaField(schema={'type': 'object', 'required': ['name']})

        form = ConfigForm(data={'tools-0-config': '{}'}, prefix='tools-0')
        self.assertFalse(form.is_valid())
        error = form.errors.as_data()['config'][0]
        message = 'Please correct the errors in this JSON field.'
        self.assertEqual(error.messages, [message])
        self.assertEqual(error.params['schema_errors'], form.fields['config'].schema_errors)
        html = str(form['config'].errors)
        self.assertIn('<span class="jedminson-schema-error">' + message + '</span>', html)
        self.assertIn('id="id_tools-0-config_error"', html)
        self.assertNotIn('<span', form.errors['config'].as_text())
        self.assertEqual(form.errors['config'].get_json_data(), [{'message': message, 'code': 'schema_validation'}])
