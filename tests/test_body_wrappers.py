"""Regression tests for wrapped OpenAPI request bodies."""

from __future__ import annotations

import json
import unittest

from fastmcp.utilities.openapi.director import RequestDirector
from fastmcp.utilities.openapi.models import HTTPRoute, RequestBodyInfo
from jsonschema_path import SchemaPath

from ynab_mcp_server.body_wrappers import (
    NestedBodyRequestDirector,
    flatten_wrapped_body_parameters,
)


class BodyWrapperTests(unittest.TestCase):
    def test_flatten_wrapped_transaction_object(self) -> None:
        parameters = {
            "type": "object",
            "properties": {
                "plan_id": {"type": "string"},
                "transaction_id": {"type": "string"},
                "transaction": {"$ref": "#/$defs/ExistingTransaction"},
            },
            "required": ["plan_id", "transaction_id", "transaction"],
            "$defs": {
                "ExistingTransaction": {
                    "allOf": [
                        {"type": "object"},
                        {"$ref": "#/$defs/SaveTransactionWithOptionalFields"},
                    ]
                },
                "SaveTransactionWithOptionalFields": {
                    "type": "object",
                    "properties": {
                        "approved": {"type": "boolean"},
                        "memo": {"type": ["string", "null"]},
                    },
                    "required": ["approved"],
                },
            },
        }
        parameter_map = {
            "plan_id": {"location": "path", "openapi_name": "plan_id"},
            "transaction_id": {"location": "path", "openapi_name": "transaction_id"},
            "transaction": {"location": "body", "openapi_name": "transaction"},
        }

        flattened, flattened_map, changed = flatten_wrapped_body_parameters(
            parameters,
            parameter_map,
        )

        self.assertTrue(changed)
        self.assertNotIn("transaction", flattened["properties"])
        self.assertIn("approved", flattened["properties"])
        self.assertIn("memo", flattened["properties"])
        self.assertIn("approved", flattened["required"])
        self.assertEqual(
            flattened_map["approved"],
            {"location": "body", "openapi_name": "transaction.approved"},
        )

    def test_nested_director_rewraps_flattened_args(self) -> None:
        route = HTTPRoute(
            path="/plans/{plan_id}/transactions/{transaction_id}",
            method="PUT",
            operation_id="updateTransaction",
            parameter_map={
                "plan_id": {"location": "path", "openapi_name": "plan_id"},
                "transaction_id": {
                    "location": "path",
                    "openapi_name": "transaction_id",
                },
                "transaction": {"location": "body", "openapi_name": "transaction"},
            },
            request_body=RequestBodyInfo(
                required=True,
                content_schema={
                    "application/json": {
                        "type": "object",
                        "properties": {
                            "transaction": {
                                "type": "object",
                                "properties": {
                                    "approved": {"type": "boolean"},
                                    "memo": {"type": "string"},
                                },
                            }
                        },
                    }
                },
            ),
        )

        director = NestedBodyRequestDirector(
            RequestDirector(SchemaPath.from_dict({"openapi": "3.1.0"})), route
        )
        flattened_route = route.model_copy(
            update={
                "parameter_map": {
                    "plan_id": route.parameter_map["plan_id"],
                    "transaction_id": route.parameter_map["transaction_id"],
                    "approved": {
                        "location": "body",
                        "openapi_name": "transaction.approved",
                    },
                    "memo": {"location": "body", "openapi_name": "transaction.memo"},
                }
            }
        )
        request = director.build(
            flattened_route,
            {
                "plan_id": "plan-1",
                "transaction_id": "txn-1",
                "approved": True,
                "memo": "looks good",
            },
        )

        self.assertEqual(request.url.path, "/plans/plan-1/transactions/txn-1")
        self.assertEqual(
            json.loads(request.content),
            {"transaction": {"approved": True, "memo": "looks good"}},
        )


if __name__ == "__main__":
    unittest.main()
