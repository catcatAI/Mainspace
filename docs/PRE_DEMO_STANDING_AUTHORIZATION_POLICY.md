# Pre-Demo Standing Authorization Policy

**Policy:** pre-demo-standing-authorization/1  
**Status:** ACCEPTED — user-directed project execution boundary  
**Date:** 2026-12-08  
**Scope end:** Acceptance of W7.10 Runnable Common-Application Demo, or an explicit user revision.

## 1. Decision

The user has granted standing authorization to continue all ordinary work packages registered in the master plan and scheduled before the first Runnable Common-Application Demo (W7.10), without asking for separate confirmation at every ordinary phase. A newly discovered ordinary prerequisite may be added to the master plan with evidence and dependency ordering when it is necessary for a scheduled pre-Demo deliverable, provided it remains inside the covered safe-operation boundaries below.

This is a project-scoped authorization, not blanket permission to perform arbitrary operations. The master plan remains the only authority for work order, dependencies, acceptance and the single NEXT item. A sub-plan or assistant preference cannot expand the scope beyond delivering the registered pre-Demo stages; any necessary new prerequisite must be evidence-backed, registered in the master plan and remain within the excluded-operation boundaries.

## 2. Covered work — proceed without repeated confirmation

Within the current repository and its approved reference material, standing authorization covers:
- read-only source/document inspection and static audits;
- public-source research, downloading and reading specifications, driver/firmware documentation, source references and dependency metadata, with provenance/hash/license records;
- architecture, design, contract, plan, documentation and research updates;
- ordinary repository source implementation for registered pre-Demo work packages;
- bounded pure-data, pure-function, in-process, in-memory, mock, fake, synthetic and replay implementations;
- compile, lint, static checks and explicitly enumerated focused tests within the project's established test boundaries;
- E0 software integration using mocks/synthetic/in-memory components;
- ordinary reversible repository file edits needed by the active work package, preserving unrelated and pre-existing changes.

No per-substep approval is required when the work is clearly inside these boundaries and the active master-plan work package. Record evidence, deviations and acceptance as usual.

## 3. Not covered — existing separate gates remain mandatory

This standing authorization does **not** authorize:
- executing tests/l5, unfiltered full-suite pytest, or any test family explicitly restricted by project policy;
- running translated Guest/Mainspace as a real process on the daily host;
- VM kernel/Guest integration, namespace/mount/Landlock/seccomp kernel integration, KVM, VFIO, process_vm or hardware passthrough;
- writing to, formatting, repartitioning, mounting for experiments, or otherwise modifying real disks, user data or physical storage devices;
- loading, unloading, installing or modifying kernel modules, drivers or firmware; flashing firmware; opening device nodes/ioctl; writing sysfs; or operating physical GPU/display/audio/input/network/sensor devices;
- dedicated hardware bring-up, boot/firmware/driver lifecycle or Early OS validation;
- destructive/irreversible operations, deleting user data, changing host configuration/security settings, or weakening safety controls;
- commit, push, reset, rebase, checkout-overwrite, clean, history rewrite, publication/release or external side effects;
- paid services, account changes, external AI submission of private project/user data, or actions with external-world consequences.

W7.4/W7.5 and W2.6/W2.15 disposable-VM or kernel/Guest work retain their separately explicit approval requirements. W6.14 dedicated hardware bring-up remains deferred until after W7.10 and then requires the W8 dedicated-device gate plus new explicit approval.

## 4. Hardware research versus hardware operation

Hardware research may occur before W7.10 when the master plan requires it: public specification/source/driver/firmware/dependency discovery and evidence dossier preparation are read-only research and do not imply that a device is usable or authorize any operation.

Physical hardware bring-up, real driver/firmware loading, boot-chain integration, real storage/display/input/audio backend work and Early OS lifecycle validation are after the first Runnable Demo, under W8 and its separate equipment/risk/approval gates.

Before the Demo, compatibility work may implement software ABI/HLE/translation contracts and fake/virtual device models. It must not silently become real kernel or physical-device integration. The first Demo may select a bounded NATIVE or ADAPTED path; it need not wait for every TRANSLATED or VM-GUEST path.

## 5. Stop and escalation rules

Stop and seek a new consolidated authorization only when:
- a necessary operation crosses one of the excluded boundaries above;
- a change is destructive, irreversible, externally consequential or materially broadens the approved target;
- a required environment/device/VM or evidence source is not authorized/available;
- an unresolved security, data-loss or safety risk makes the next action unsafe.

Ordinary defects, test failures, dependency issues and design gaps are recorded and triaged within the current phase; they do not trigger repeated approval requests unless they require an excluded operation or a scope change.

## 6. Execution discipline

For every work package:
1. Follow the single NEXT item in the master plan.
2. Inspect the actual source and required reference IDs before design/implementation.
3. Keep a precise file/test/operation allowlist for the stage.
4. Never broaden a test command implicitly; list exact test files.
5. Preserve existing uncommitted work; no commit/push or destructive Git operation.
6. Record evidence, confidence, scope, failures and accepted limitations.
7. At phase closure, consolidate duplicate issues by root cause and minimal dependency-cycle cut.
8. Keep PROJECT_STATUS as a short synchronized snapshot; detailed evidence goes in records.

This policy remains active through W7.10 acceptance. It does not automatically authorize W8 work; after W7.10, the next phase still follows the master plan and its explicit safety gates.

