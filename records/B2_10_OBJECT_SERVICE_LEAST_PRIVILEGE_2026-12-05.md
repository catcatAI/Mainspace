# B2.10 — ObjectService Least-Privilege OPEN

**Status:** First implementation and tests present in working tree; not committed.

## Contract

- Legacy METHOD_OPEN remains ABI-compatible but grants RIGHT_READ only.
- New METHOD_OPEN_WITH_RIGHTS is an explicit versioned method (method ID 3) with requested rights in args[2].
- Rights are checked against an ObjectType-specific ceiling.
- RIGHT_GRANT, RIGHT_ADMIN and RIGHT_PIN are always forbidden through ObjectService OPEN.
- RIGHT_EXEC and unknown bits are rejected because no object type ceiling includes them.
- Invalid object type/namespace values return MS_E_NOTSUP; invalid/privileged rights return MS_E_RIGHTS.
- Object names use UUIDs so concurrent OPEN does not depend on len(ms.objects) and does not collide in the namespace index.
- Handle grant failure discards the unreferenced object and returns MS_E_POLICY.
- Existing Gate IDs, legacy OPEN method ID, close/lookup method IDs, rights bit values and Gate wire layout are unchanged.

## Object type ceilings

- FILE / DIR / DEVICE: READ | WRITE
- SOCKET: SEND | WAIT
- EVENT: WAIT | SIGNAL
- SURFACE: READ | WRITE | MAP
- GPU_CONTEXT: MAP only (software object; no hardware execution right)
- SHM: READ | WRITE | MAP
- TOKEN: READ
- SERVICE: SEND | WAIT

## Tests

- Legacy OPEN grants READ only.
- Versioned OPEN accepts a valid least-privilege request.
- Zero, privileged and unknown rights are rejected without creating an object.
- Invalid type/namespace do not fall back to defaults.
- 64 concurrent OPEN operations produce unique object names and index entries.
- ObjectService rights suite: **5 passed**.

## Remaining work

- Add golden ABI tests for old/new method encoding and result compatibility (B2.8 K01-K05).
- Device/GPU object types remain software descriptors; this does not grant physical device access.
- Policy rules remain baseline in-process decisions, not an external approval broker.
