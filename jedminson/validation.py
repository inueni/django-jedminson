"""Schema validation and typed error extraction, independent of rendering."""

from jsonschema import Draft7Validator

SCHEMA_VALIDATION_CODE = 'schema_validation'


def collect_schema_errors(value, schema, format_error):
    errors = []

    for error in Draft7Validator(schema).iter_errors(value):
        path = list(error.absolute_path)
        paths = [path]
        message = format_error(error)

        if error.validator == 'required' and isinstance(error.instance, dict):
            paths = [path + [key] for key in error.validator_value if key not in error.instance]

        for error_path in paths:
            record = {'path': error_path, 'code': error.validator, 'message': message}

            if record not in errors:
                errors.append(record)

    return errors
