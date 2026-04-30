# SPDX-FileCopyrightText: 2026 Intel Corporation
# SPDX-License-Identifier: MIT

"""Validation and logging infrastructure."""

import json
import logging
from typing import Optional, Any

from jsonschema import Draft4Validator, exceptions


def load_json(file_path: str) -> Any:
    """Load and parse a JSON file."""
    logging.debug("[FILE] Loading JSON file: %s", file_path)
    try:
        with open(file_path, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logging.error("[FILE] Failed to load JSON from %s: %s", file_path, e)
        raise SystemExit(1)


def _looks_like_schema(document: Any) -> bool:
    """Heuristic check whether JSON document looks like a JSON Schema."""
    if not isinstance(document, dict):
        return False
    return any(key in document for key in ("$schema", "$id", "definitions", "properties"))


def _looks_like_data(document: Any) -> bool:
    """Heuristic check whether JSON document looks like component data."""
    return isinstance(document, dict) and "Component" in document


class JSONValidationError(Exception):
    """Custom exception for JSON schema validation errors."""

    def __init__(self, errors):
        self.errors = errors
        super().__init__(self._format_errors())

    def _format_errors(self):
        """Format validation errors into human-readable message."""
        formatted_errors = []
        for error in self.errors:
            path = " -> ".join(map(str, error.path)) or 'root'
            last_bracket_pos = max(error.message.rfind(']'), error.message.rfind('}'))

            if last_bracket_pos != -1:
                last_part = error.message[last_bracket_pos + 1:].strip()
            else:
                last_part = error.message.strip()

            if last_part == "":
                last_part = "Incorrect value."
            formatted_errors.append(f"Error at path: {path}\nMessage: {last_part}\n")
        return "\n".join(formatted_errors)

    def count_errors(self):
        """Return the number of validation errors."""
        return len(self.errors)


class JSONValidator:
    """Validates JSON data and schemas."""

    def __init__(self, data_file: str, schema_file: str):
        """Initialize validator with data and schema files."""
        self.data = load_json(data_file)
        logging.debug("JSON data loaded successfully.")
        self.schema = load_json(schema_file)
        logging.debug("JSON schema loaded successfully.")

        data_looks_like_schema = _looks_like_schema(self.data)
        data_looks_like_data = _looks_like_data(self.data)
        schema_looks_like_schema = _looks_like_schema(self.schema)
        schema_looks_like_data = _looks_like_data(self.schema)

        if data_looks_like_schema and schema_looks_like_data:
            logging.error(
                "[ARGS] It looks like input files were swapped. Expected: <data_file> <schema_file>."
            )
            raise SystemExit(1)

        if not data_looks_like_data:
            logging.error(
                "[DATA] Input data file does not look like component data (missing top-level 'Component')."
            )
            raise SystemExit(1)

        if not schema_looks_like_schema:
            logging.error(
                "[SCHEMA] Input schema file does not look like a JSON Schema (missing common schema keys)."
            )
            raise SystemExit(1)

    def validate_schema(self):
        """Validate that the schema is well-formed."""
        try:
            Draft4Validator.check_schema(self.schema)
            logging.debug("JSON schema is valid.")
        except exceptions.SchemaError as e:
            logging.error("Schema error: %s", e)
            raise

    def validate_instance(self):
        """Validate data against the schema."""
        validator = Draft4Validator(self.schema)
        errors = sorted(validator.iter_errors(self.data), key=lambda e: e.path)

        if not errors:
            logging.debug("JSON data is valid.")
        else:
            logging.error("JSON data is invalid. Raising JSONValidationError.")
            raise JSONValidationError(errors)


class CountingHandler(logging.Handler):
    """Logging handler that counts errors and warnings."""

    def __init__(self):
        super().__init__()
        self.error_count = 0
        self.warning_count = 0

    def emit(self, record):
        """Count log records by level."""
        if record.levelno == logging.ERROR:
            self.error_count += 1
        elif record.levelno == logging.WARNING:
            self.warning_count += 1


class Logger:
    """Logging configuration utility."""

    @staticmethod
    def setup_logging(log_file: Optional[str] = None) -> CountingHandler:
        """Configure logging with console and optional file output."""
        handlers = [logging.StreamHandler()]

        if log_file:
            handlers.append(logging.FileHandler(log_file, mode='w'))

        counting_handler = CountingHandler()
        handlers.append(counting_handler)

        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=handlers
        )

        return counting_handler
