from copy import deepcopy

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from jedminson.display import Control, DisplayCompiler, Fieldset


class DisplayTests(SimpleTestCase):
    def setUp(self):
        self.schema = {'type': 'object', 'properties': {
            'mode': {'type': 'string', 'enum': ['A', 'B'], 'default': 'A'},
            'note': {'type': 'string', 'default': ''},
            'rows': {'type': 'array', 'items': {'type': 'object', 'properties': {
                'name': {'type': 'string'}, 'values': {'type': 'array', 'items': {'type': 'number'}},
            }}},
        }}

    def test_dictionary_dataclass_and_mixed_inputs_share_output_without_mutation(self):
        dictionaries = [{'type': 'fieldset', 'title': 'Rows', 'classes': ['wide'], 'collapsible': True,
                         'fields': [{'path': '/rows', 'item_label_source': 'name', 'items': [
                             {'path': 'name'}, {'path': 'values', 'sortable': False},
                         ]}]}]
        mixed = [Fieldset(title='Rows', classes=['wide'], collapsible=True, fields=[
            Control(path='/rows', item_label_source='name', items=[Control(path='name'), {'path': 'values', 'sortable': False}]),
        ])]
        originals = deepcopy((self.schema, dictionaries, mixed))
        self.assertEqual(DisplayCompiler(self.schema).compile(dictionaries), DisplayCompiler(self.schema).compile(mixed))
        self.assertEqual((self.schema, dictionaries, mixed), originals)

    def test_mixed_standalone_and_fieldset_order_and_collapse_values(self):
        for value, toggle, closed in [(False, False, False), (True, True, True), ('open', True, False), ('closed', True, True)]:
            with self.subTest(value=value):
                result = DisplayCompiler(self.schema).compile([Control(path='mode'), Fieldset(
                    title='Note', collapsible=value, fields=[Control(path='note')],
                ), Control(path='rows')])
                groups = result['x-jedminson-groups']
                self.assertEqual([group['title'] for group in groups], ['', 'Note', ''])
                self.assertEqual(groups[1]['enableCollapseToggle'], toggle)
                self.assertEqual(groups[1]['startCollapsed'], closed)

    def test_defaults_compiled_and_native_options_generated_after_sanitization(self):
        schema = {'type': 'object', 'x-enforceRequired': True, 'x-jedminson-groups': ['injected'],
                  'properties': {'flag': {'type': 'boolean', 'default': False, 'x-format': 'hidden'},
                                 'number': {'type': ['number', 'null'], 'x-format': 'hidden'}}}
        result = DisplayCompiler(schema).compile()
        self.assertNotIn('x-enforceRequired', result)
        self.assertNotIn('x-jedminson-groups', result)
        self.assertEqual(result['properties']['flag']['default'], False)
        self.assertEqual(result['properties']['flag']['x-format'], 'checkbox')
        self.assertEqual(result['properties']['number']['x-format'], 'number-nullable')

    def test_schema_position_sanitization_preserves_keys_and_literal_data(self):
        literal = {'default': 'literal', 'x-format': 'literal', 'nested': {'x-enforceRequired': True}}
        schema = {'type': 'object', 'default': literal, 'const': literal, 'enum': [literal],
                  'properties': {'x-coordinate': {'type': 'number', 'x-format': 'hidden'}},
                  '$defs': {'x-definition': {'type': 'string', 'x-format': 'hidden'}},
                  'allOf': [{'if': {'x-enforceRequired': True}, 'then': {'properties': {
                      'x-property': {'type': 'string', 'x-format': 'hidden'}}}}],
                  'dependencies': {'x-coordinate': {'x-enforceRequired': True}},
                  'items': [{'type': 'string', 'x-format': 'hidden'}]}
        original = deepcopy(schema)
        result = DisplayCompiler(schema).compile()
        self.assertEqual(schema, original)
        self.assertEqual(result['default'], literal)
        self.assertEqual(result['const'], literal)
        self.assertEqual(result['enum'], [literal])
        self.assertIn('x-coordinate', result['properties'])
        self.assertNotIn('x-format', result['properties']['x-coordinate'])
        self.assertNotIn('x-format', result['$defs']['x-definition'])
        self.assertNotIn('x-enforceRequired', result['allOf'][0]['if'])
        self.assertNotIn('x-format', result['allOf'][0]['then']['properties']['x-property'])
        self.assertNotIn('x-enforceRequired', result['dependencies']['x-coordinate'])
        self.assertNotIn('x-format', result['items'][0])

    def test_titled_choices_adapt_only_renderer_copy(self):
        schema = {'type': 'integer', 'oneOf': [{'const': 0, 'title': 'Zero'}, {'const': 1, 'title': 'One'}]}
        result = DisplayCompiler(schema).compile()
        self.assertEqual(result['enum'], [0, 1])
        self.assertEqual(result['x-enumTitles'], ['Zero', 'One'])
        self.assertIn('oneOf', schema)

    def test_recursive_arrays_and_omitted_paths(self):
        for leaf, fields in [({'type': 'string'}, []),
                             ({'type': 'object', 'properties': {'name': {'type': 'string'}}}, [{'path': 'name'}])]:
            schema = {'type': 'array', 'items': {'type': 'array', 'items': {'type': 'array', 'items': leaf}}}
            display = [Control(items=[{'sortable': False, 'items': [Control(items=fields)]}])]
            result = DisplayCompiler(schema).compile(display)
            self.assertFalse(result['items']['x-arrayMove'])
            self.assertNotIn('x-jedminson-groups', result)
            self.assertEqual(result['items']['items']['items']['type'], leaf['type'])

    def test_escaped_paths_and_numeric_object_keys_are_distinct(self):
        schema = {'type': 'object', 'properties': {
            'a/b': {'type': 'string'}, '~1': {'type': 'string'}, '': {'type': 'string'}, '0': {'type': 'string'},
        }}
        result = DisplayCompiler(schema).compile([{'path': '/a~1b'}, {'path': '/~01'}, {'path': '/'}, {'path': '/0'}])
        self.assertEqual([entry['selector']['path'] for entry in result['x-jedminson-groups'][0]['fields']],
                         [['a/b'], ['~1'], [''], ['0']])

    def test_duplicate_control_ownership_rejected(self):
        with self.assertRaisesRegex(ImproperlyConfigured, r'display\[1\].*already owned'):
            DisplayCompiler(self.schema).compile([Control(path='note'), {'path': '/note'}])

        with self.assertRaisesRegex(ImproperlyConfigured, 'whole-value control'):
            DisplayCompiler(self.schema).compile([Control(), Control(path='note')])

        with self.assertRaisesRegex(ImproperlyConfigured, 'already owned'):
            DisplayCompiler(self.schema).compile([Control(path='rows', items=[Control(path='name'), {'path': 'name'}])])

    def test_invalid_nodes_options_and_schema_targets_report_locations(self):
        invalid = [
            [{'type': 'row'}], [{'field': 'note'}], [{'path': 'absent'}],
            [{'path': 'note', 'label': 1}], [{'path': 'rows', 'items': {}}],
            [{'type': 'fieldset', 'title': 1}], [{'type': 'fieldset', 'fields': {}}],
            [{'path': 'note', 'classes': ['wide']}], [{'path': 'note', 'items': []}],
            [{'path': 'note', 'layout': 'horizontal'}], [{'path': 'mode', 'widget': 'unknown'}],
            [{'path': 'rows', 'items': [{'type': 'fieldset', 'fields': []}]}],
            [{'path': 'rows', 'items': [{'path': '/note'}]}],
            [{'type': 'fieldset', 'fields': [{'type': 'fieldset', 'fields': []}]}],
            [{'type': 'fieldset', 'classes': ['collapse']}],
            [{'type': 'fieldset', 'collapsible': 1}], [{'path': '/a~2b'}],
        ]

        for display in invalid:
            with self.subTest(display=display), self.assertRaisesRegex(ImproperlyConfigured, r'display\[0\]'):
                DisplayCompiler(self.schema).compile(display)

        with self.assertRaisesRegex(ImproperlyConfigured, 'list'):
            DisplayCompiler(self.schema).compile({'fields': []})

    def test_branch_paths_include_nested_objects_and_conditional_allof_overlays(self):
        schema = {'type': 'object', 'properties': {'settings': {'type': 'object', 'properties': {
            'note': {'type': 'string'},
        }, 'allOf': [{'if': {'properties': {'enabled': {'const': True}}},
                     'then': {'properties': {'note': {'minLength': 1}}}}]}},
                  'if': {'properties': {'mode': {'const': 'A'}}},
                  'then': {'properties': {'settings': {'type': 'object', 'properties': {'extra': {'type': 'string'}}}}}}
        original = deepcopy(schema)
        result = DisplayCompiler(schema).compile([Control(path='/settings/note', widget='textarea'), Control(path='settings/extra')])
        settings = result['properties']['settings']
        self.assertEqual(settings['properties']['note']['x-format'], 'textarea')
        overlay = settings['allOf'][0]['then']['properties']['note']
        self.assertEqual(overlay['x-format'], 'textarea')
        self.assertEqual(overlay['minLength'], 1)
        self.assertNotIn('type', overlay)
        self.assertEqual(schema, original)

    def test_array_item_display_compiles_each_branch_scope(self):
        rows = {'type': 'array', 'items': {'type': 'object', 'properties': {
            'name': {'type': 'string'}, 'values': {'type': 'array', 'items': {'type': 'string'}},
        }}}
        schema = {'type': 'object', 'if': {'properties': {'mode': {'const': 'A'}}},
                  'then': {'properties': {'rows': deepcopy(rows)}}, 'else': {'properties': {'rows': deepcopy(rows)}}}
        schema['then']['properties']['rows']['items']['properties']['extra'] = {'type': 'string'}
        result = DisplayCompiler(schema).compile([Control(path='rows', sortable=False, items=[
            Control(path='name', label='Name'), Control(path='values', sortable=False), Control(path='extra', label='Extra'),
        ])])

        for branch in ('then', 'else'):
            array = result[branch]['properties']['rows']
            self.assertFalse(array['x-arrayMove'])
            self.assertEqual(array['items']['properties']['name']['title'], 'Name')
            self.assertFalse(array['items']['properties']['values']['x-arrayMove'])

        self.assertEqual(result['then']['properties']['rows']['items']['properties']['extra']['title'], 'Extra')
        self.assertNotIn('extra', result['else']['properties']['rows']['items']['properties'])
        self.assertEqual(result['then']['properties']['rows']['items']['x-jedminson-groups'],
                         result['else']['properties']['rows']['items']['x-jedminson-groups'])

        with self.assertRaisesRegex(ImproperlyConfigured, 'relative path'):
            DisplayCompiler(schema).compile([Control(path='rows', items=[Control(path='/rows')])])

    def test_shared_schema_objects_have_independent_locations_and_item_scopes(self):
        item = {'type': 'object', 'properties': {'name': {'type': 'string'}}}
        array = {'type': 'array', 'items': {'type': 'array', 'items': item}}
        schema = {'type': 'object', 'properties': {'left': array, 'right': array}}
        display = [Control(path=side, items=[Control(items=[Control(path='name', label=side)])])
                   for side in ('left', 'right')]
        original = deepcopy((schema, display))
        result = DisplayCompiler(schema).compile(display)
        left = result['properties']['left']['items']['items']['properties']['name']
        right = result['properties']['right']['items']['items']['properties']['name']
        self.assertEqual(left['title'], 'left')
        self.assertEqual(right['title'], 'right')
        self.assertEqual((schema, display), original)

        display[0].items[0].items.append(Control(path='name'))

        with self.assertRaisesRegex(ImproperlyConfigured, r'display\[0\].items\[0\].items\[1\].*already owned'):
            DisplayCompiler(schema).compile(display)
