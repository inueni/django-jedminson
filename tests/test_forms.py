import json
from html.parser import HTMLParser

from django.core.serializers.json import DjangoJSONEncoder
from django.db import models
from django.test import SimpleTestCase
from django.test.utils import isolate_apps

from jedminson.display import DisplayCompiler
from jedminson.forms import (
    JedminsonForm,
    JedminsonModelForm,
    JSONSchemaField,
    JSONSchemaWidget,
)


class WidgetHTMLParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.config = None
        self.script_data = ''
        self.in_script = False
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))

        if tag == 'script':
            self.in_script = True

    def handle_endtag(self, tag):
        if tag == 'script':
            self.config = json.loads(self.script_data)
            self.in_script = False

    def handle_data(self, data):
        if self.in_script:
            self.script_data += data


class JSONSchemaDisplayTests(SimpleTestCase):
    def test_callables_receive_the_form_and_prefixed_widgets_share_ids(self):
        class ConfigForm(JedminsonForm):
            config = JSONSchemaField(
                schema=lambda form: {
                    'type': 'object',
                    'properties': {'method': {'type': 'string', 'default': form.initial['method']}},
                },
                display=lambda form: [{'type': 'fieldset', 'title': form.initial['title'], 'fields': [{'path': 'method'}]}],
            )

        form = ConfigForm(
            prefix='tools-0',
            initial={'method': 'POST', 'title': 'Request', 'config': {'unrendered': True}},
        )
        parsed = WidgetHTMLParser(str(form['config']))
        elements = dict(parsed.elements)
        input_id = 'id_tools-0-config'
        self.assertEqual(elements['input']['id'], input_id)
        self.assertEqual(elements['input']['name'], 'tools-0-config')
        self.assertEqual(json.loads(elements['input']['value']), {'unrendered': True})
        self.assertEqual(parsed.config, {
            'schema': DisplayCompiler(
                {'type': 'object', 'properties': {'method': {'type': 'string', 'default': 'POST'}}},
            ).compile([{'type': 'fieldset', 'title': 'Request', 'fields': [{'path': 'method'}]}]),
            'theme': 'django',
            'errors': [],
            'bound': False,
            'disabled': False,
        })

    @isolate_apps()
    def test_new_model_root_array_renders_and_accepts_an_empty_document(self):
        class ContactList(models.Model):
            numbers = models.JSONField(blank=True)

            class Meta:
                app_label = 'tests'

        class ContactListForm(JedminsonModelForm):
            numbers = JSONSchemaField(schema={'type': 'array', 'items': {'type': 'string'}})

            class Meta:
                model = ContactList
                fields = ('numbers',)

        parsed = WidgetHTMLParser(str(ContactListForm()['numbers']))
        self.assertEqual(dict(parsed.elements)['input']['value'], '')
        form = ContactListForm(data={'numbers': '[]'})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['numbers'], [])
        self.assertEqual(form.instance.numbers, [])

    def test_payload_and_hidden_value_escape_html_and_respect_custom_ids(self):
        text = '</script><script>alert("x")</script>&<b>Label</b>'
        value = {'body_template': text}
        input_id = 'custom-"config'
        widget = JSONSchemaWidget(
            schema={'type': 'object', 'description': text, 'properties': {'body_template': {'type': 'string'}}},
            display=[{'type': 'fieldset', 'title': text, 'fields': [{'path': 'body_template'}]}],
            attrs={'id': input_id},
        )
        html = widget.render('tools-2-config', json.dumps(value))
        parsed = WidgetHTMLParser(html)
        elements = dict(parsed.elements)
        self.assertEqual([tag for tag, attrs in parsed.elements if tag == 'script'], ['script'])
        self.assertEqual(elements['script']['type'], 'application/json')
        self.assertEqual(elements['script']['id'], f'{input_id}_config')
        self.assertEqual(elements['input']['id'], input_id)
        self.assertEqual(json.loads(elements['input']['value']), value)
        self.assertEqual(parsed.config['schema']['description'], text)
        self.assertEqual(parsed.config['schema']['x-jedminson-groups'][0]['title'], text)
        self.assertNotIn('<script>alert', html)

    def test_custom_encoder_is_used_for_configuration_and_value(self):
        class BytesEncoder(DjangoJSONEncoder):
            def default(self, value):
                if isinstance(value, bytes):
                    return value.decode()

                return super().default(value)

        class ConfigForm(JedminsonForm):
            config = JSONSchemaField(
                schema={'type': 'object', 'description': b'Schema', 'properties': {'method': {'type': 'string'}}},
                display=[{'type': 'fieldset', 'title': b'Title', 'fields': [{'path': 'method'}]}],
                encoder=BytesEncoder,
            )

        form = ConfigForm(initial={'config': {'method': b'GET'}})
        parsed = WidgetHTMLParser(str(form['config']))
        self.assertEqual(parsed.config['schema']['description'], 'Schema')
        self.assertEqual(parsed.config['schema']['x-jedminson-groups'][0]['title'], 'Title')
        self.assertEqual(json.loads(dict(parsed.elements)['input']['value']), {'method': 'GET'})


class SerializationTests(SimpleTestCase):
    def test_initial_values_are_encoded_as_python_documents(self):
        class ConfigForm(JedminsonForm):
            config = JSONSchemaField()

        for value in ('false', '', False, 0, {}, []):
            with self.subTest(value=value):
                form = ConfigForm(initial={'config': value})
                parsed = WidgetHTMLParser(str(form['config']))
                text = dict(parsed.elements)['input']['value']
                self.assertEqual(text, json.dumps(value))
                self.assertEqual(json.loads(text), value)
                self.assertIs(type(json.loads(text)), type(value))

    def test_submitted_documents_preserve_exact_text_bound_state_and_error_codes(self):
        for schema_type, text, code in (
            ('string', '  "hello"  \n', None),
            ('string', 'false', 'schema_validation'),
            ('array', '[]', None),
            ('string', '{invalid JSON </script>&', 'invalid_json'),
            ('string', '', 'required'),
        ):
            with self.subTest(schema_type=schema_type, text=text):
                class ConfigForm(JedminsonForm):
                    config = JSONSchemaField(schema={'type': schema_type})

                initial = ['initial'] if schema_type == 'array' else 'initial'
                form = ConfigForm(prefix='tools-1', data={'tools-1-config': text}, initial={'config': initial})
                self.assertEqual(form.is_valid(), code is None, form.errors)
                parsed = WidgetHTMLParser(str(form['config']))
                hidden = dict(parsed.elements)['input']
                self.assertEqual(hidden['value'], text)
                self.assertEqual(hidden['id'], 'id_tools-1-config')
                self.assertEqual(hidden['name'], 'tools-1-config')
                self.assertEqual(form.data['tools-1-config'], text)
                self.assertTrue(parsed.config['bound'])

                if code is None:
                    self.assertEqual(form.cleaned_data['config'], json.loads(text))

                else:
                    self.assertEqual(form.errors.as_data()['config'][0].code, code)

    def test_disabled_field_validates_and_renders_initial_document_instead_of_submission(self):
        calls = []

        class ConfigForm(JedminsonForm):
            config = JSONSchemaField(disabled=True, validators=[calls.append])

        for value in (False, 0, 3.5, 'hello', 'false', '123', '', [], {}):
            with self.subTest(value=value):
                form = ConfigForm(data={'config': 'not JSON'}, initial={'config': value})
                form.fields['config'].schema = {'const': value}
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data['config'], value)
                self.assertIs(type(form.cleaned_data['config']), type(value))
                self.assertEqual(calls[-1], value)
                parsed = WidgetHTMLParser(str(form['config']))
                self.assertEqual(dict(parsed.elements)['input']['value'], json.dumps(value))
                self.assertTrue(parsed.config['disabled'])

        form = ConfigForm(data={'config': '{}'}, initial={'config': 'initial'})
        form.fields['config'].schema = False
        self.assertFalse(form.is_valid())
        self.assertEqual(form.errors.as_data()['config'][0].code, 'schema_validation')


class ThemeSelectionTests(SimpleTestCase):
    def test_theme_configuration_precedence(self):
        with self.settings(JEDMINSON_THEME='project-theme'):
            widget = JSONSchemaWidget()
            self.assertEqual(WidgetHTMLParser(widget.render('config', '{}')).config['theme'], 'project-theme')
            field = JSONSchemaField(theme='field-theme', widget=JSONSchemaWidget(theme='widget-theme'))
            self.assertEqual(WidgetHTMLParser(field.widget.render('config', '{}')).config['theme'], 'field-theme')
