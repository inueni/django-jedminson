"""Django admin display declarations and Jedison schema compilation."""

from abc import ABC, abstractmethod
from copy import deepcopy
from dataclasses import dataclass, field, replace
from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.utils.encoding import force_str
from django.utils.functional import Promise
from jsonschema import Draft7Validator
from jsonschema.exceptions import SchemaError

# These are schema-valued JSON Schema positions, not literal instance data.
_SCHEMA_MAPS = ('properties', 'patternProperties', 'definitions', '$defs', 'dependentSchemas')
_SCHEMA_VALUES = ('items', 'additionalItems', 'additionalProperties', 'contains', 'propertyNames',
                  'not', 'if', 'then', 'else', 'unevaluatedItems', 'unevaluatedProperties')
_SCHEMA_LISTS = ('allOf', 'anyOf', 'oneOf', 'prefixItems')


@dataclass(slots=True, frozen=True)
class CompilationContext:
    compiler: 'DisplayCompiler'
    scope: dict
    schema_location: tuple = ()
    location: str = 'display'
    in_items: bool = False
    alternatives: tuple = ()


@dataclass(slots=True, kw_only=True)
class BaseDisplay(ABC):
    """Shared options and validation for Django admin display declarations."""

    def __post_init__(self) -> None:
        self.validate()

    @staticmethod
    def validate_children(value: object, name: str) -> None:
        if not isinstance(value, list):
            raise ImproperlyConfigured(f'{name} must be a list.')

    @staticmethod
    def validate_text(value: object, name: str) -> None:
        if value is not None and not isinstance(value, (str, bytes, Promise)):
            raise ImproperlyConfigured(f'{name} must be text.')

    @abstractmethod
    def validate(self) -> None:
        """Validate the declaration's local options."""

    @abstractmethod
    def compile(self, context: CompilationContext) -> dict:
        """Compile the declaration within the current schema scope."""


@dataclass(slots=True, kw_only=True)
class Control(BaseDisplay):
    path: str = ''
    label: str | None = None
    widget: str | None = None
    sortable: bool | None = None
    items: list | None = None
    item_label_source: str | None = None
    notice: dict | None = None

    def validate(self) -> None:
        if not isinstance(self.path, str):
            raise ImproperlyConfigured('path must be a string.')

        self.validate_text(self.label, 'label')

        if self.widget not in (None, 'textarea'):
            raise ImproperlyConfigured('Unsupported widget; only textarea is currently supported.')

        if self.sortable is not None and type(self.sortable) is not bool:
            raise ImproperlyConfigured('sortable must be a boolean.')

        if self.items is not None:
            self.validate_children(self.items, 'items')

        if self.item_label_source is not None and not isinstance(self.item_label_source, str):
            raise ImproperlyConfigured('path must be a string.')

    def compile(self, context: CompilationContext) -> dict:
        self.validate()
        compiler = context.compiler
        selector, targets = compiler.resolve_path(self.path, context)
        types = [target.scope['type'] for target in targets if 'type' in target.scope]
        array_options = self.items is not None or self.sortable is not None or self.item_label_source is not None

        if self.widget == 'textarea' and (not types or any(value != 'string' for value in types)):
            raise ImproperlyConfigured('textarea requires a string schema in every branch.')

        if array_options and (not types or any(value != 'array' for value in types)):
            raise ImproperlyConfigured('items, sortable and item_label_source require an array schema in every branch.')

        notice = None

        if self.notice is not None:
            if not isinstance(self.notice, dict):
                raise ImproperlyConfigured('notice must be a dictionary.')

            options = self.notice.copy()
            placement = options.pop('placement', 'after')

            if placement not in ('before', 'after'):
                raise ImproperlyConfigured('Notice placement must be before or after.')

            notice = {**Notice(**options).render_options(), 'placement': placement}

        item_contexts = []

        for target in targets:
            node = target.scope

            if self.label is not None:
                node['title'] = self.label

            if self.widget == 'textarea':
                node['x-format'] = 'textarea'

            if self.sortable is not None:
                node['x-arrayMove'] = self.sortable

            if self.item_label_source is not None:
                node['x-jedminson-item-label'] = compiler.selector(self.item_label_source)

            if notice is not None:
                node['x-jedminson-notice'] = notice

            # Constraint-only overlays inherit the base item's compiled display.
            if self.items is not None and node.get('type') == 'array':
                item_schema = node.get('items')

                if not isinstance(item_schema, dict):
                    raise ImproperlyConfigured('Configured items require a single item schema object.')

                item_context = replace(target, scope=item_schema, schema_location=target.schema_location + ('items',),
                                       location=context.location + '.items', in_items=True, alternatives=())
                item_contexts.append(item_context)

        if item_contexts:
            item_context = replace(item_contexts[0], alternatives=tuple(item_contexts[1:]))
            compiler.compile_children(self.items, item_context)

        return {'selector': selector}


@dataclass(slots=True, kw_only=True)
class Notice(BaseDisplay):
    text: str
    title: str | None = None
    when: dict | bool | None = None
    variant: str = 'info'

    def validate(self) -> None:
        self.validate_text(self.title, 'title')
        self.validate_text(self.text, 'text')

        if not self.text:
            raise ImproperlyConfigured('Notice text is required.')

        if self.variant not in ('info', 'warning'):
            raise ImproperlyConfigured('Notice variant must be info or warning.')

        if self.when is not None:
            try:
                Draft7Validator.check_schema(self.when)

            except SchemaError as error:
                raise ImproperlyConfigured(f'Invalid notice condition: {error.message}') from error

    def compile(self, context: CompilationContext) -> dict:
        if context.scope.get('type') != 'object':
            raise ImproperlyConfigured('Notices require an object layout.')

        return {'notice': self.render_options()}

    def render_options(self) -> dict:
        return {
            'title': force_str(self.title or ''),
            'text': force_str(self.text),
            'when': deepcopy(self.when),
            'variant': self.variant,
        }


@dataclass(slots=True, kw_only=True)
class Fieldset(BaseDisplay):
    fields: list = field(default_factory=list)
    title: str | None = None
    classes: list = field(default_factory=list)
    collapsible: bool | str = False

    def validate(self) -> None:
        self.validate_children(self.fields, 'fields')
        self.validate_text(self.title, 'title')

        if not isinstance(self.classes, (list, tuple)) or not all(isinstance(item, str) for item in self.classes):
            raise ImproperlyConfigured('classes must be a list or tuple of CSS class names.')

        if 'collapse' in self.classes:
            raise ImproperlyConfigured('Use collapsible instead of the collapse CSS class.')

        if not (type(self.collapsible) is bool or isinstance(self.collapsible, str) and self.collapsible in ('open', 'closed')):
            raise ImproperlyConfigured('collapsible must be False, True, "open" or "closed".')

    def compile(self, context: CompilationContext) -> dict:
        self.validate()
        fields = []

        for index, value in enumerate(self.fields):
            child_context = replace(context, location=f'{context.location}.fields[{index}]')
            _, result = context.compiler.compile_node(value, child_context, allow_fieldset=False)
            fields.append(result)

        return {
            'title': self.title or '',
            'classes': list(self.classes),
            'enableCollapseToggle': self.collapsible is not False,
            'startCollapsed': self.collapsible is True or self.collapsible == 'closed',
            'fields': fields,
        }


class DisplayCompiler:
    """Own the prepared schema and control claims for one compilation at a time."""

    def __init__(self, schema: dict | bool) -> None:
        self.schema = schema
        self.prepared_schema = None
        self.selected = {}

    def compile(self, display: list | None = None) -> dict | bool:
        self.prepared_schema = self.prepare_schema(self.schema)
        self.selected = {}

        if isinstance(self.prepared_schema, bool) and display:
            raise ImproperlyConfigured('Boolean schemas require an empty display.')

        if display is not None:
            context = CompilationContext(self, self.prepared_schema)
            self.compile_children(display, context)

        return self.prepared_schema

    def property_targets(self, context: CompilationContext, name: str):
        node = context.scope

        if not isinstance(node, dict):
            return

        if name in node.get('properties', {}):
            yield replace(context, scope=node['properties'][name],
                          schema_location=context.schema_location + ('properties', name))

        for keyword in ('then', 'else'):
            if 'if' in node and isinstance(node.get(keyword), dict):
                branch = replace(context, scope=node[keyword], schema_location=context.schema_location + (keyword,))
                yield from self.property_targets(branch, name)

        for index, branch in enumerate(node.get('allOf', [])):
            if isinstance(branch, dict) and 'if' in branch:
                branch_context = replace(context, scope=branch, schema_location=context.schema_location + ('allOf', index))
                yield from self.property_targets(branch_context, name)

    def resolve_path(self, path: str, context: CompilationContext) -> tuple:
        selector = self.selector(path)

        if context.in_items and selector['document']:
            raise ImproperlyConfigured('A control inside items must belong to the current item; use a relative path.')

        targets = [replace(context, scope=self.prepared_schema, schema_location=())] if selector['document'] else [context, *context.alternatives]

        for token in selector['path']:
            targets = [child for target in targets for child in self.property_targets(target, token)]

            if not targets:
                raise ImproperlyConfigured(f'path {path!r} is missing from the current schema.')

        for target in targets:
            if not isinstance(target.scope, dict):
                raise ImproperlyConfigured('The selected schema must be an object that can be rendered.')

            if target.schema_location in self.selected:
                owner = self.selected[target.schema_location]
                raise ImproperlyConfigured(f'path {path!r} selects a control already owned by {owner}.')

            self.selected[target.schema_location] = context.location

        return selector, targets

    def compile_node(self, value: object, context: CompilationContext, *, allow_fieldset: bool) -> tuple:
        try:
            if isinstance(value, dict):
                options = dict(value)
                node_type = options.pop('type', 'control')

                if node_type == 'control':
                    value = Control(**options)

                elif node_type == 'fieldset':
                    value = Fieldset(**options)

                elif node_type == 'notice':
                    value = Notice(**options)

                else:
                    raise ImproperlyConfigured(f'Unsupported display type: {node_type!r}.')

            if not isinstance(value, (Control, Fieldset, Notice)):
                raise ImproperlyConfigured('Display children must be control, fieldset, or notice dictionaries or instances.')

            if isinstance(value, Fieldset) and not allow_fieldset:
                raise ImproperlyConfigured('Fieldsets are allowed only at the top level of display.')

            return value, value.compile(context)

        except (TypeError, ImproperlyConfigured) as error:
            raise ImproperlyConfigured(f'{context.location}: {error}') from error

    def compile_children(self, values: list, context: CompilationContext) -> None:
        if not isinstance(values, list):
            raise ImproperlyConfigured(f'{context.location} must be a list.')

        groups = []

        for index, value in enumerate(values):
            child_context = replace(context, location=f'{context.location}[{index}]')
            node, result = self.compile_node(value, child_context, allow_fieldset=not context.in_items)

            if isinstance(node, Fieldset):
                groups.append(result)

            elif isinstance(node, Control) and not result['selector']['path'] and not result['selector']['document']:
                if len(values) != 1:
                    raise ImproperlyConfigured(f'{child_context.location}: A whole-value control must be the only control in its scope.')

            else:
                if not groups or groups[-1].get('standalone') is not True:
                    groups.append({'title': '', 'classes': [], 'enableCollapseToggle': False,
                                   'startCollapsed': False, 'fields': [], 'standalone': True})

                groups[-1]['fields'].append(result)

        whole_value_groups = [group for group in groups if any(
            'selector' in item and not item['selector']['path'] and not item['selector']['document']
            for item in group['fields']
        )]

        if whole_value_groups:
            if context.in_items or len(groups) != 1 or len(groups[0]['fields']) != 1:
                raise ImproperlyConfigured(f'{context.location}: A whole-value fieldset control must be the only control in its scope.')

            for target in (context, *context.alternatives):
                target.scope['x-jedminson-wrapper'] = groups[0]

        elif groups:
            for target in (context, *context.alternatives):
                target.scope['x-jedminson-groups'] = groups

    def prepare_schema(self, schema: Any) -> Any:
        if not isinstance(schema, dict):
            return deepcopy(schema)

        copy = {}

        for key, value in schema.items():
            if key.startswith('x-'):
                continue

            if key in _SCHEMA_MAPS and isinstance(value, dict):
                copy[key] = {name: self.prepare_schema(child) for name, child in value.items()}

            elif key in _SCHEMA_VALUES + _SCHEMA_LISTS and isinstance(value, dict):
                copy[key] = self.prepare_schema(value)

            elif key in _SCHEMA_VALUES + _SCHEMA_LISTS and isinstance(value, list):
                copy[key] = [self.prepare_schema(child) for child in value]

            elif key == 'dependencies' and isinstance(value, dict):
                copy[key] = {name: self.prepare_schema(child) for name, child in value.items()}

            else:
                copy[key] = deepcopy(value)

        schema_type = copy.get('type')

        if isinstance(schema_type, str) and schema_type in ('string', 'number', 'integer'):
            copy['x-showErrors'] = 'input'

        if isinstance(schema_type, list) and len(schema_type) == 2 and 'null' in schema_type and \
                any(value in ('number', 'integer') for value in schema_type) and \
                not any(keyword in copy for keyword in ('enum', 'oneOf', 'anyOf')):
            copy['x-format'] = 'number-nullable'
            copy['x-showErrors'] = 'input'

        if schema_type == 'boolean':
            copy['x-format'] = 'checkbox'

        choices = copy.get('oneOf')

        if isinstance(choices, list) and choices and all(
            isinstance(choice, dict) and 'const' in choice and set(choice) <= {'const', 'title'} for choice in choices
        ):
            copy['enum'] = [choice['const'] for choice in choices]
            copy['x-enumTitles'] = [choice.get('title', choice['const']) for choice in choices]
            del copy['oneOf']

        if schema_type == 'array' and isinstance(copy.get('items'), dict):
            copy['x-jedminson-array'] = not (copy.get('uniqueItems') is True and 'enum' in copy['items'])

            if copy['items'].get('type') == 'object':
                copy['items']['x-enableCollapseToggle'] = True
                copy['items']['x-startCollapsed'] = True
                copy['items']['title'] = ''

        return copy

    @staticmethod
    def selector(path: str) -> dict:
        if not isinstance(path, str):
            raise ImproperlyConfigured('path must be a string.')

        tokens = path[1:].split('/') if path.startswith('/') else path.split('/') if path else []

        for token in tokens:
            remainder = token.replace('~0', '').replace('~1', '')

            if '~' in remainder:
                raise ImproperlyConfigured(f'Invalid JSON Pointer escape in {path!r}.')

        return {'document': path.startswith('/'), 'path': [token.replace('~1', '/').replace('~0', '~') for token in tokens]}
