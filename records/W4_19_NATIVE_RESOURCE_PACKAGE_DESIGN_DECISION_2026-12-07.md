# W4.19 — Native Resource Package and dual resource-resolution paths

**Date:** 2026-12-07  
**Plan version:** 0.6  
**Status:** DESIGN DECISION / NOT IMPLEMENTED  
**Scope:** W4.19 plan and architecture documentation only; no runtime, storage, resolver, package format or extension implementation.

## Decision

The Ratio-Native Drawing System must support both traditional interchange/save formats and a first-class Native Resource Package format. A package represents a complete logical delivery unit—such as a System UI, Theme, icon set, component appearance set, state variants, fonts and their dependencies—so users do not need to save and manually manage many unrelated image files to preserve or install one coherent UI design.

A package is one logical resource entry and delivery unit, not a requirement that every payload be physically concatenated into one blob. Internal assets retain independent stable identity, revision, content hash, provenance, licensing and reuse. A package contains a manifest, resource/asset index, dependency graph, named entries/compositions, compatibility metadata and integrity/trust evidence.

System components and applications must be able to reference/load a package directly through a stable PackageRef (package identity + pinned version/hash + entry selector). Callers must not be required to unpack the package into loose filesystem paths and manually enumerate each image. The resolver may use lazy reads, cache or controlled temporary extraction internally, without changing the caller-facing package identity.

## Two resource paths and their responsibilities

1. **Traditional Path** remains available for filesystem paths/directories, legacy assets, external interchange, bootstrap, recovery/safe mode and minimal fallback. It is the compatibility and bootability path: the OS must still start and remain diagnosable if package services/resolvers are unavailable or a package is missing/corrupt. It must not be abruptly removed.
2. **Package Path** is the preferred modern path for coherent UI/Theme/resource collections. It addresses loose-file fragmentation, duplicated assets, version drift, opaque dependencies and cumbersome installation/update. It treats a package as a first-class resource that the OS can call directly.
3. The paths are not competing authorities. An explicit PackageRef resolves against its pinned package version/hash and entry; it must not silently fall through to a same-named path asset. Traditional lookup is used only when explicitly requested or by a declared legacy/fallback policy, and resolution must report its actual source and fallback reason.

## Safety and lifecycle constraints

- Validate manifest/schema, dependency constraints, hashes, licensing and trust policy before publishing or using a package as a trusted system resource.
- Publish package versions atomically; no partially updated package may become visible to running UI.
- Running UI pins a package version/hash; updates switch at an explicit transaction/reload boundary and preserve rollback.
- Missing/corrupt/incompatible package or unavailable resolver falls back to program-defined minimal traditional resources. Package content is visual/resource data, never the authority for OS trust markers, permissions or security policy.
- Preserve lazy dependency semantics: a reference alone does not activate unrelated backends; only explicit required/used/loaded relations participate in resolution according to the existing graph dependency model.
- Do not invent a parallel package catalog or storage lifecycle. Align with existing Graph/CAS/Registry, CAS leases/GC, W4.17 Theme Packs/Asset Pipeline and Storage Fabric after source/contract inventory.

## Deferred decisions

The file extension, physical single-file/container layout, compression, signing format, package schema, resolver API, storage location and publication mechanism are deliberately undecided. They require W4.19.0/W4.19.7 design and compatibility review against existing Graph/CAS/Registry, W4.17 Asset Pipeline/Theme Packs, W4.9 asset contracts and Storage Fabric.

## Plan integration

`plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md` advances to v0.5. W4.19.7 now includes native resource-package persistence, manifest/index/dependency graph, PackageRef, atomic publication and rollback. W4.19.9a consumes packages directly for System UI visual assets while retaining code-defined bootstrap/fallback. W4.19 remains future work and does not alter the unique global NEXT.


## Follow-up decision: package versions, parameters and complete desktop profiles

A package version identifies a meaningful design solution and its compatibility contract, not each minor visual adjustment. Colors, accent colors, dimensions, spacing, radii, stroke widths, opacity, shadows, typography scale and similar bounded visual controls should normally be typed parameters/Theme tokens or user overrides. They do not create a new package version merely because a value changes.

A redraw of one icon or component updates that asset's own revision/hash and ChangeSet/provenance. It does not automatically require a whole-package version bump unless it represents a new coherent design release or changes package compatibility/dependency contracts. Package design version, system compatibility range, package release/build revision, individual asset revision and user parameter overrides are separate axes. Exact version numbering policy remains deferred.

One Native Resource Package may provide a complete desktop/System UI appearance suite with named entries for Desktop Shell, Application Controls, Window Decoration, Icons, Pointer, Typography, Backgrounds, component states and parameter profiles. A user can apply a complete validated profile or customize/replace individual entries without unpacking or copying the package. Profiles are named combinations of entries and parameter values, not duplicate packages. User overrides remain outside the immutable source package and can be compared/reset/exported/rolled back.

Linux Mint Cinnamon is a reference for the user-facing concept, not an exact existing package model: its Themes UI exposes separate selectors for Applications (formerly Controls), Icons, Mouse Pointer and Desktop; Desktop refers to Cinnamon shell appearance, and available theme downloads do not necessarily bundle every category. Mainspace's package can deliberately unify those separately selectable resource families into one complete, directly callable package while preserving independent entry selection. See Linux Mint theme component explanation: https://forums.linuxmint.com/viewtopic.php?t=306094 and current Cinnamon theme overview: https://sekin.in/linux-mint-how-to-customize-your-theme/.

Parameter schemas must define stable key, type, default, legal range/enum, unit or ratio basis, applicability, dependencies and override policy. Validated combinations must preserve contrast/readability, accessibility, hit-target minima and layout constraints. A profile application pins package version/hash, profile identity and resolved parameter snapshot for reproducibility.

The plan advances to v0.6. This remains documentation/design only and does not change the global execution NEXT.


## Boot and resource activation lifecycle

The agreed normal loading path is a two-stage bootstrap-to-package transition:

Hardware/Firmware/Bootloader → Traditional Bootstrap UI → Core Software Services → Native Resource Package resolver and validation → candidate System UI package → atomic post-boot resource switch → package-backed normal UI.

Early firmware/bootloader/kernel/early userspace must not depend on the package resolver, Theme service or drawing editor. The minimum UI uses traditional path resources and code-defined primitives. Only after storage/filesystem, core services, renderer and package resolver are ready may the system resolve and validate the pinned PackageRef, compatibility range, manifest/index, dependency graph, required entries, assets and profile parameters. The complete candidate visual resource view is prepared off to the side and switched at a defined transaction/reload boundary; no partial mixture is published.

The switch changes the visual resource provider only. Canonical code/owners continue to control behavior, hit regions, accessibility semantics, focus, input, permissions and window management. The actual PackageRef/hash/profile/resolved parameter snapshot and fallback state are recorded. Traditional resources remain available after boot for recovery, safe mode, resolver/package failure and rollback; they are not deleted or made inaccessible after the normal UI switches to the package. If validation or activation fails, keep the prior valid package/profile or return atomically to the traditional bootstrap UI.

This lifecycle is now specified in section 7.3 of plans/MAINSPACE_RATIO_NATIVE_DRAWING_PLAN.md. It clarifies the existing dual-path decision without changing the global execution priority.
