# W4.13-A3.2.1.1 — Target Owner/Object Generation Projection

**Status:** ACCEPTED  
**Runtime:** runtime/input_adapter_contracts.py  
**Tests:** tests/test_input_adapter_contracts.py  
**A2.1 InputRouter:** unchanged

## 1. Two different identity domains

There are two target structures with different semantics.

### Spatial/input/2 target

runtime.spatial_contracts.InteractionTargetRef contains:

- owner_id;
- target_id;
- generation — target-object generation;
- kind — WINDOW, SHELL_SURFACE or COMPOSER_REGION.

For a Window target, this generation is the exact WindowRef generation. It identifies which incarnation of the target object was hit.

### Legacy A2.1 target

runtime.input_router.InteractionTargetRef contains:

- owner_id;
- target_id;
- owner_generation.

Its third field identifies the target owner generation. It is not the target object's generation.

The target owner's monotonic revision is carried separately in InputRoutingDecision.source_revision. The InputRouter freshness ledger stores this revision under the target owner identity.

### OwnerRevisionStamp

OwnerRevisionStamp(owner_id, generation, revision) is the exact owner identity/generation/revision. It must not be compared to InteractionTargetRef.generation as though both generations shared one domain.

## 2. Exact source stamp by target kind

The compatibility projection validates the target-owner stamp against the authority that owns the target:

| Spatial target kind | Exact target-owner stamp |
|---|---|
| WINDOW | InputDecisionProvenance.window_manager |
| SHELL_SURFACE | Shell owner ID/generation plus ShellCompositionSnapshot.composition_revision |
| COMPOSER_REGION | Shell owner ID/generation plus ShellCompositionSnapshot.composition_revision |

The first InteractionSceneOwner reference implementation treats Composer regions as Shell-owned child surfaces. They do not become independent Composer-owner targets.

The generic target owner ID must equal target_owner.owner_id. The complete target_owner stamp must equal the exact expected owner stamp for its kind. Target-object generation is not used to validate or synthesize owner generation.

## 3. Projection rules

For an accepted v2 decision:

1. Keep the original InteractionTargetRef unchanged in InputRouterCompatibilityProjection.decision.
2. Validate target owner identity and exact owner generation/revision as described above.
3. Build the legacy A2.1 target using the original owner_id and target_id, but set legacy owner_generation from target_owner.generation.
4. Set legacy source_revision from target_owner.revision.
5. Keep the original target-object generation and typed kind in the immutable v2 projection sidecar.

The decision-authority revision remains in InputDecisionProvenance.decision and is never copied to source_revision merely because it is available.

For a non-accepted decision, no target or target-owner stamp is projected and legacy source_revision remains zero.

## 4. Deliberately different generations

The regression suite uses deliberately different values:

- WINDOW: WindowRef/InteractionTargetRef target-object generation 7; WindowManager owner generation 3; WindowManager source revision 8. The legacy A2.1 target receives owner_generation 3 and source_revision 8, while the v2 sidecar retains object generation 7.
- COMPOSER_REGION: target-object generation 17; Shell owner generation 2; Shell composition revision 1. The legacy target receives owner_generation 2 and source_revision 1, while the v2 sidecar retains object generation 17 and COMPOSER_REGION kind.

Negative tests reject a mismatched owner ID, owner generation or owner revision.

## 5. Preserved boundaries

This correction changes only the compatibility projection and its tests. It does not change:

- runtime/input_router.py or the legacy A2.1 target constructor;
- runtime/input_contracts.py or runtime/spatial_contracts.py;
- the input/1 or input/2 event ABI;
- SeatInputStateOwner, InteractionSceneOwner, FocusPolicy, Shell, WindowManager or DisplayMapping.

The v2 evidence sidecar remains the authoritative place for the complete typed spatial target. A2.1 receives only the fields its accepted legacy contract can represent.
