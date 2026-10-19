import json
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from jsonschema import Draft7Validator

from jedminson.forms import JedminsonForm, JSONSchemaField

from .test_forms import WidgetHTMLParser


class JSONSchemaValidationTests(SimpleTestCase):
    def make_form(self, schema, value):
        class ConfigForm(JedminsonForm):
            config = JSONSchemaField(schema=schema, display=[])

        return ConfigForm(prefix='tools-0', data={'tools-0-config': json.dumps(value)})

    def test_boolean_schemas_preserve_acceptance_and_rejection(self):
        for schema in (True, False):
            with self.subTest(schema=schema):
                form = self.make_form(schema, {})
                self.assertEqual(form.is_valid(), schema)
                parsed = WidgetHTMLParser(str(form['config']))
                self.assertIs(parsed.config['schema'], schema)
                self.assertEqual(dict(parsed.elements)['input']['value'], '{}')

                if not schema:
                    self.assertEqual(parsed.config['errors'][0]['path'], [])
                    self.assertEqual(form.errors.as_data()['config'][0].code, 'schema_validation')

    def test_required_paths_preserve_literal_names_and_indices_without_parsing_messages(self):
        names = ['a/b', '0']
        schema = {
            'type': 'object',
            'properties': {
                'headers': {'type': 'array', 'items': {'type': 'object', 'required': names}},
            },
        }
        value = {'headers': [{name: 'present' for name in names}, {'unrendered': True}]}
        errors = list(Draft7Validator(schema).iter_errors(value))

        for error in errors:
            error.message = 'Message with no property name or quotes.'

        form = self.make_form(schema, value)

        with patch.object(Draft7Validator, 'iter_errors', return_value=errors):
            self.assertFalse(form.is_valid())

        parsed = WidgetHTMLParser(str(form['config']))
        self.assertEqual(parsed.config['errors'], [
            {'path': ['headers', 1, name], 'code': 'required', 'message': 'This field is required.'}
            for name in names
        ])
        self.assertEqual(json.loads(dict(parsed.elements)['input']['value']), value)
        summary = form.errors.as_data()['config']
        self.assertEqual(len(summary), 1)
        self.assertEqual(summary[0].code, 'schema_validation')
        self.assertEqual(summary[0].messages, ['Please correct the errors in this JSON field.'])

    def test_conditional_required_errors_are_deduplicated_at_the_missing_property(self):
        schema = {
            'type': 'object',
            'required': ['name'],
            'allOf': [
                {
                    'if': {'properties': {'mode': {'const': 'enum'}}},
                    'then': {'required': ['name', 'options']},
                },
            ],
        }
        form = self.make_form(schema, {'mode': 'enum'})
        self.assertFalse(form.is_valid())
        self.assertEqual(WidgetHTMLParser(str(form['config'])).config['errors'], [
            {'path': ['name'], 'code': 'required', 'message': 'This field is required.'},
            {'path': ['options'], 'code': 'required', 'message': 'This field is required.'},
        ])

    def test_multiple_constraints_at_the_same_path_are_preserved(self):
        schema = {
            'type': 'object',
            'properties': {'name': {'type': 'string', 'minLength': 4, 'pattern': '^[A-Z]+$'}},
        }
        form = self.make_form(schema, {'name': 'x'})
        self.assertFalse(form.is_valid())
        errors = WidgetHTMLParser(str(form['config'])).config['errors']
        self.assertEqual([(error['path'], error['code']) for error in errors], [
            (['name'], 'minLength'), (['name'], 'pattern'),
        ])

    def test_cleaning_clears_previous_schema_errors(self):
        field = JSONSchemaField(schema={'type': 'object', 'required': ['name']})

        with self.assertRaises(ValidationError):
            field.clean('{}')

        self.assertTrue(field.schema_errors)
        self.assertEqual(field.clean('{"name": "valid"}'), {'name': 'valid'})
        self.assertEqual(field.schema_errors, [])

        with self.assertRaises(ValidationError):
            field.clean('{}')

        with self.assertRaises(ValidationError) as error:
            field.clean('{invalid JSON')

        self.assertEqual(error.exception.code, 'invalid_json')
        self.assertEqual(field.schema_errors, [])

    def test_absent_input_is_distinct_from_a_submitted_json_document(self):
        field = JSONSchemaField(schema={'type': 'array', 'minItems': 1})

        with self.assertRaises(ValidationError) as error:
            field.clean('')

        self.assertEqual(error.exception.code, 'required')
        field.required = False
        self.assertIsNone(field.clean(''))

        with self.assertRaises(ValidationError) as error:
            field.clean('[]')

        self.assertEqual(error.exception.code, 'schema_validation')
        self.assertEqual(field.schema_errors[0]['code'], 'minItems')

    def test_empty_and_falsy_json_documents_reach_schema_validation(self):
        for value, schema_type in (([], 'array'), ({}, 'object'), (None, 'null'),
                                   ('', 'string'), (False, 'boolean'), (0, 'integer')):
            with self.subTest(value=value):
                field = JSONSchemaField(schema={'type': schema_type})
                cleaned = field.clean(json.dumps(value))
                self.assertEqual(cleaned, value)
                self.assertIs(type(cleaned), type(value))

    def test_custom_validators_receive_empty_json_documents(self):
        calls = []

        def validator(value):
            calls.append(value)
            raise ValidationError('Custom validation failed.', code='custom_rule')

        field = JSONSchemaField(required=False, validators=[validator])
        self.assertIsNone(field.clean(''))
        self.assertEqual(calls, [])

        with self.assertRaises(ValidationError) as error:
            field.clean('[]')

        self.assertEqual(calls, [[]])
        self.assertEqual(error.exception.error_list[0].code, 'custom_rule')
        self.assertEqual(field.schema_errors, [])

    def test_friendly_messages_use_constraints_without_echoing_values(self):
        for schema, value, message in (
            ({'type': 'array', 'minItems': 2}, [], 'Add at least 2 items.'),
            ({'type': 'string', 'minLength': 1}, '', 'Enter at least 1 character.'),
            ({'type': 'number', 'minimum': 3}, 2, 'Enter a value greater than or equal to 3.'),
            ({'type': ['string', 'null']}, False, 'Enter a valid text or null value.'),
            ({'enum': ['GET', 'POST']}, 'sensitive', 'Select a valid choice.'),
            ({'oneOf': [{'const': 'GET'}, {'const': 'POST'}]}, 'sensitive', 'Select a valid choice.'),
            ({'anyOf': [{'type': 'string'}, {'type': 'number'}]}, False,
             'This value does not meet the required constraints.'),
        ):
            with self.subTest(schema=schema):
                form = self.make_form(schema, value)
                self.assertFalse(form.is_valid())
                self.assertEqual([error['message'] for error in form.fields['config'].schema_errors], [message])

    def test_schema_message_overrides_receive_constraint_parameters(self):
        field = JSONSchemaField(
            schema={'type': 'object', 'required': ['missing'], 'properties': {'items': {'minItems': 2}}},
            error_messages={'required': 'Complete this field.', 'minItems': 'Provide %(limit)d entries.'},
        )

        with self.assertRaises(ValidationError):
            field.clean({'items': []})

        self.assertEqual(field.schema_errors, [
            {'path': ['missing'], 'code': 'required', 'message': 'Complete this field.'},
            {'path': ['items'], 'code': 'minItems', 'message': 'Provide 2 entries.'},
        ])

    def test_numeric_strings_are_not_coerced(self):
        field = JSONSchemaField(schema={'type': 'object', 'properties': {
            'count': {'type': 'integer'}, 'values': {'type': 'array', 'items': {'type': 'number'}},
        }})

        with self.assertRaises(ValidationError):
            field.clean('{"count": "3", "values": ["1.5"]}')

        self.assertEqual(field.schema_errors, [
            {'path': ['count'], 'code': 'type', 'message': 'Enter a valid whole number value.'},
            {'path': ['values', 0], 'code': 'type', 'message': 'Enter a valid number value.'},
        ])
