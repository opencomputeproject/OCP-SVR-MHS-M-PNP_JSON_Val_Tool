# SPDX-FileCopyrightText: 2026 Intel Corporation
# SPDX-License-Identifier: MIT

"""
JSON Validation and Navigation Tool

- validators: JSON validation, error handling, logging
- navigator: Tree building and connectivity analysis
- components: Component data models
- registry: Component registry and lookup

Usage:
    python main.py <data_file> <schema_file> [options]

Options:
    -t, --tree-to-file          Print the tree structure to tree.txt
    -v, --verbose               Increase verbosity of logging output
    -l, --log-file FILE         Path to the output file for logs
    -S, --validate-schema-only  Validate the JSON schema only
    -D, --validate-data-only    Validate the JSON data only
    -W, --ignore-warnings       Suppress warning messages
"""

import argparse
import logging
from pathlib import Path
from jsonschema import exceptions
from anytree import RenderTree

from src.validators import JSONValidator, JSONValidationError, Logger
from src.navigator import JSONNavigator


class ExcludeWarningsFilter(logging.Filter):
    """Filter that drops WARNING log records but keeps all other levels."""

    def filter(self, record):
        return record.levelno != logging.WARNING


def parse_arguments():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Validate JSON data against a JSON schema.")
    parser.add_argument('data_file', type=str, help='Path to the JSON data file.')
    parser.add_argument('schema_file', type=str, help='Path to the JSON schema file.')
    parser.add_argument('-t', '--tree-to-file', action='store_true', help='Print the tree structure to tree.txt.')
    parser.add_argument('-v', '--verbose', action='store_true', help='Increase verbosity of logging output.')
    parser.add_argument('-l', '--log-file', type=str, help='Path to the output file for logs.')
    parser.add_argument('-S', '--validate-schema-only', action='store_true', help='Validate the JSON schema only.')
    parser.add_argument('-D', '--validate-data-only', action='store_true', help='Validate the JSON data only.')
    parser.add_argument('-W', '--ignore-warnings', action='store_true', help='Suppress warning messages.')
    return parser.parse_args()


def main():
    """Main entry point for the JSON validation and navigation tool."""
    args = parse_arguments()
    errors = 0

    counting_handler = Logger.setup_logging(log_file=args.log_file)

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.ignore_warnings:
        warning_filter = ExcludeWarningsFilter()
        for handler in logging.getLogger().handlers:
            handler.addFilter(warning_filter)

    validator = JSONValidator(
        data_file=args.data_file,
        schema_file=args.schema_file
    )

    logging.info("Starting JSON Validation and Navigation Tool.")

    if not args.validate_data_only:
        try:
            logging.debug("Starting schema validation.")
            validator.validate_schema()
            logging.debug("Schema validation completed successfully.")
            logging.info("Schema is valid.")
        except exceptions.SchemaError as e:
            logging.error("Schema validation failed with errors:\n%s", e)
            return

    if not args.validate_schema_only:
        try:
            logging.debug("Starting data validation against schema.")
            validator.validate_instance()
            logging.debug("Data validation completed successfully.")
            logging.info("Data against the schema is valid.")
        except JSONValidationError as e:
            errors += e.count_errors()
            logging.error("Data against the schema validation failed with errors:\n%s", e)

        navigator = JSONNavigator(file_path=args.data_file)
        navigator.build_tree()

        if args.tree_to_file:
            try:
                tree_path = Path("tree.txt")
                tree_path.parent.mkdir(parents=True, exist_ok=True)
                tree_path.touch(exist_ok=True)
                with tree_path.open('w', encoding='utf-8') as f:
                    for pre, _, node in RenderTree(navigator.root):
                        f.write(f"{pre}{node.name}\n")
            except OSError as e:
                logging.error("[FILE] Failed to write tree output to tree.txt: %s", e)

        logging.debug("Validating remaining connections.")
        navigator.validate_rest()

    logging.info("Validation and navigation process completed.")
    logging.info(
        "Validation finished with %s ERROR(S) and %s WARNING(S).",
        counting_handler.error_count + errors,
        counting_handler.warning_count,
    )


if __name__ == '__main__':
    main()
