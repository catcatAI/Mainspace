# W7.10-D2.2.0 — Graph Production Importer Inventory Reconciliation

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — explicit compatibility inventory update required by the new composition root  
**File:** tests/test_graph_importer_compatibility.py

## 1. Trigger

D2.2's first selected run passed all Demo/host/workspace tests but failed the existing W1.13-B1 production importer inventory. The new composition root intentionally constructs the existing Graph application supervisor, ApplicationRegistry, CASStore and Runtime Supervisor. The old inventory did not list this new production composition root.

The old UI directly imported runtime Supervisor and CLI and reconstructed them per request. The new UI imports MainspaceDemoHost and no longer imports those old request-scoped dependencies.

## 2. Exact inventory changes

Added runtime/demo_host.py as a production importer for:
- runtime.graph.application_supervisor;
- runtime.graph.registry;
- runtime.cas;
- runtime.supervisor.

Removed ui/server.py from the production importer sets for:
- runtime.supervisor;
- runtime.cli.

No Graph implementation, public export, legacy facade, owner or lifecycle semantics changed. This is an explicit wiring inventory update, not a bypass of the import boundary.

## 3. Validation

- tests/test_graph_importer_compatibility.py included in the exact selected test run.
- The final combined selected suite passed.
- No Graph implementation file changed.

## 4. Next

D2.2 UI adapter acceptance includes this importer inventory record and test update as a prerequisite.
