"""Single-process composition root for the local Mainspace software Demo.

This module wires existing owners. It is not itself an application registry,
lifecycle owner, filesystem owner, process manager, or security sandbox.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import errno
import os
from pathlib import Path
import stat
import threading
from typing import Any, Callable

from runtime.cas import CASStore
from runtime.demo_contracts import (
    DEMO_APP_DESCRIPTOR_SCHEMA, DEMO_WORKSPACE_REF_SCHEMA,
    DemoAppCapability, DemoAppDescriptor, DemoFactoryKey,
    DemoWorkspacePath, DemoWorkspaceRef,
)
from runtime.demo_workspace import DemoWorkspace
from runtime.graph.application_supervisor import GraphApplicationSupervisor
from runtime.graph.catalog import CASGraphCatalog
from runtime.graph.registry import ApplicationRegistry, ApplicationRegistryError
from runtime.supervisor import Supervisor


class DemoHostError(RuntimeError):
    pass


class DemoHostStartupError(DemoHostError):
    pass


class DemoHostNotReadyError(DemoHostError):
    pass


class DemoHostState(str, Enum):
    NEW = "new"
    STARTING = "starting"
    READY = "ready"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class DemoHostPaths:
    root: Path
    runtime_root: Path
    application_store_root: Path
    registry_pointer: Path
    workspace_root: Path


@dataclass(frozen=True, slots=True)
class DemoAppGraphBuild:
    graph: Any
    root_node_id: str
    entry_node_id: str
    artifact_digest: str
    factory_data: Any

    def __post_init__(self) -> None:
        if self.graph is None:
            raise ValueError("bundled Graph build must include an ApplicationGraph")
        if not isinstance(self.root_node_id, str) or not self.root_node_id:
            raise ValueError("root_node_id must be non-empty")
        if not isinstance(self.entry_node_id, str) or not self.entry_node_id:
            raise ValueError("entry_node_id must be non-empty")
        if (not isinstance(self.artifact_digest, str) or len(self.artifact_digest) != 64
                or any(ch not in "0123456789abcdef" for ch in self.artifact_digest)):
            raise ValueError("artifact_digest must be lowercase SHA-256 hex")


@dataclass(frozen=True, slots=True)
class DemoAppBundleDefinition:
    application_id: str
    version: str
    factory_key: DemoFactoryKey
    entry_interface: str
    capabilities: tuple[DemoAppCapability, ...]
    workspace_namespace: str
    data_schema_version: str
    title_key: str
    icon_key: str
    category: str
    graph_builder: Callable[[Any], DemoAppGraphBuild]
    factory: Callable[[Any, Any, Any, Any, DemoAppGraphBuild], Any]
    dispatcher: Callable[..., Any]

    def __post_init__(self) -> None:
        for name in (
            "application_id", "version", "entry_interface", "workspace_namespace",
            "data_schema_version", "title_key", "icon_key", "category",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value or value != value.strip():
                raise ValueError(f"{name} must be a non-empty normalized string")
        if not isinstance(self.factory_key, DemoFactoryKey):
            raise ValueError("factory_key must be a closed DemoFactoryKey")
        if not isinstance(self.capabilities, tuple):
            raise ValueError("capabilities must be an immutable tuple")
        if any(not isinstance(item, DemoAppCapability) for item in self.capabilities):
            raise ValueError("unknown Demo app capability")
        values = tuple(item.value for item in self.capabilities)
        if values != tuple(sorted(set(values))):
            raise ValueError("capabilities must be sorted and unique")
        if not callable(self.graph_builder) or not callable(self.factory) or not callable(self.dispatcher):
            raise ValueError("bundle graph builder, factory and dispatcher must be callable")


@dataclass(frozen=True, slots=True)
class DemoAppContext:
    descriptor: DemoAppDescriptor
    workspace: "DemoAppWorkspaceView | None"


class DemoAppWorkspaceView:
    """Per-app capability facade; never exposes the underlying root or FD."""

    def __init__(
        self,
        owner: DemoWorkspace,
        workspace_ref: DemoWorkspaceRef,
        capabilities: tuple[DemoAppCapability, ...],
    ) -> None:
        self._owner = owner
        self._workspace_ref = workspace_ref
        self._capabilities = frozenset(capabilities)

    def _require(self, capability: DemoAppCapability) -> None:
        if capability not in self._capabilities:
            raise DemoHostError(f"application lacks capability: {capability.value}")

    def _validate_path(self, path: DemoWorkspacePath) -> None:
        if not isinstance(path, DemoWorkspacePath) or path.workspace != self._workspace_ref:
            raise DemoHostError("workspace path reference mismatch")

    def path(self, components: tuple[str, ...]) -> DemoWorkspacePath:
        if not isinstance(components, tuple):
            raise DemoHostError("workspace path components must be an immutable tuple")
        return DemoWorkspacePath(self._workspace_ref, components)

    def list_directory(self, path: DemoWorkspacePath):
        self._require(DemoAppCapability.WORKSPACE_LIST)
        self._validate_path(path)
        return self._owner.list_directory(path)

    def stat(self, path: DemoWorkspacePath):
        self._require(DemoAppCapability.WORKSPACE_READ)
        self._validate_path(path)
        return self._owner.stat(path)

    def read_file(self, path: DemoWorkspacePath) -> bytes:
        self._require(DemoAppCapability.WORKSPACE_READ)
        self._validate_path(path)
        return self._owner.read_file(path)

    def create_file(self, path: DemoWorkspacePath):
        self._require(DemoAppCapability.WORKSPACE_CREATE)
        self._validate_path(path)
        return self._owner.create_file(path)

    def create_directory(self, path: DemoWorkspacePath):
        self._require(DemoAppCapability.WORKSPACE_CREATE)
        self._validate_path(path)
        return self._owner.create_directory(path)

    def write_file(self, path: DemoWorkspacePath, payload: bytes):
        self._require(DemoAppCapability.WORKSPACE_WRITE)
        self._validate_path(path)
        return self._owner.write_file(path, payload)

    def rename(self, source: DemoWorkspacePath, target: DemoWorkspacePath):
        self._require(DemoAppCapability.WORKSPACE_RENAME)
        self._validate_path(source)
        self._validate_path(target)
        return self._owner.rename(source, target)

    def delete(self, path: DemoWorkspacePath) -> None:
        self._require(DemoAppCapability.WORKSPACE_DELETE)
        self._validate_path(path)
        self._owner.delete(path)


@dataclass(frozen=True, slots=True)
class DemoHostShutdownResult:
    clean: bool
    final_state: DemoHostState
    errors: tuple[str, ...]


RuntimeFactory = Callable[[Path], Any]
GraphSupervisorFactory = Callable[..., Any]
CASStoreFactory = Callable[[Path], Any]
RegistryFactory = Callable[[Any, Path], Any]
WorkspaceFactory = Callable[[Path, DemoWorkspaceRef], Any]


def _ensure_private_root(root: Path) -> None:
    """Create/verify one private root by walking from / without following links."""
    path = Path(root).absolute()
    if len(path.parts) < 2 or not path.name:
        raise DemoHostError("Demo data root cannot be the filesystem root")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    current = os.open(path.anchor, flags)
    try:
        for index, component in enumerate(path.parts[1:]):
            final = index == len(path.parts[1:]) - 1
            try:
                next_fd = os.open(component, flags, dir_fd=current)
            except FileNotFoundError:
                try:
                    os.mkdir(component, 0o700, dir_fd=current)
                except FileExistsError:
                    pass
                next_fd = os.open(component, flags, dir_fd=current)
            except OSError as exc:
                if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                    raise DemoHostError("Demo data root contains a symlink or non-directory component") from exc
                raise
            info = os.fstat(next_fd)
            if not stat.S_ISDIR(info.st_mode):
                os.close(next_fd)
                raise DemoHostError("Demo data root component is not a directory")
            if final:
                if info.st_uid != os.geteuid():
                    os.close(next_fd)
                    raise DemoHostError("Demo data root must be owned by the current user")
                if info.st_mode & 0o077:
                    os.close(next_fd)
                    raise DemoHostError("Demo data root must have private permissions (0700)")
            os.close(current)
            current = next_fd
    finally:
        os.close(current)


class MainspaceDemoHost:
    """One process-lifetime owner that composes existing Mainspace subsystems."""

    def __init__(
        self,
        root: Path | str,
        *,
        workspace_namespace: str = "user",
        workspace_generation: int = 1,
        profile_id: str | None = None,
        profile_generation: int | None = None,
        max_active_apps: int = 3,
        runtime_factory: RuntimeFactory = Supervisor,
        graph_supervisor_factory: GraphSupervisorFactory = GraphApplicationSupervisor,
        cas_store_factory: CASStoreFactory = CASStore,
        registry_factory: RegistryFactory | None = None,
        workspace_factory: WorkspaceFactory = DemoWorkspace,
        bundled_apps: tuple[DemoAppBundleDefinition, ...] = (),
    ) -> None:
        if isinstance(max_active_apps, bool) or not isinstance(max_active_apps, int) or not 1 <= max_active_apps <= 3:
            raise ValueError("max_active_apps must be between 1 and 3 for the first Demo")
        if profile_id is not None:
            if (not isinstance(profile_id, str)
                    or not __import__("re").fullmatch(r"profile_[A-Za-z0-9_-]{1,64}", profile_id)):
                raise ValueError("profile_id must be an owner-issued profile identifier")
            if isinstance(profile_generation, bool) or not isinstance(profile_generation, int) or profile_generation <= 0:
                raise ValueError("profile_generation must be a positive integer")
            workspace_generation = profile_generation
        elif profile_generation is not None:
            raise ValueError("profile_generation requires profile_id")
        if not isinstance(workspace_namespace, str) or not workspace_namespace:
            raise ValueError("workspace_namespace must be non-empty")
        if isinstance(workspace_generation, bool) or not isinstance(workspace_generation, int) or workspace_generation <= 0:
            raise ValueError("workspace_generation must be a positive integer")
        if not isinstance(bundled_apps, tuple) or any(not isinstance(x, DemoAppBundleDefinition) for x in bundled_apps):
            raise ValueError("bundled_apps must be an immutable tuple of DemoAppBundleDefinition")
        identities = [(item.application_id, item.version) for item in bundled_apps]
        if len(set(identities)) != len(identities):
            raise ValueError("duplicate bundled application identity")
        factory_keys = [item.factory_key for item in bundled_apps]
        if len(set(factory_keys)) != len(factory_keys):
            raise ValueError("duplicate bundled factory key")

        root_path = Path(root).absolute()
        self.paths = DemoHostPaths(
            root=root_path,
            runtime_root=root_path / "runtime",
            application_store_root=root_path / "application-store",
            registry_pointer=root_path / "application-store" / "applications.json",
            workspace_root=(
                root_path / "profiles" / profile_id / str(workspace_generation) / "workspace"
                if profile_id is not None else root_path / "workspace"
            ),
        )
        self.profile_id = profile_id
        self.profile_generation = profile_generation
        owner_id = (
            "mainspace-" + profile_id
            if profile_id is not None else "mainspace-demo-host"
        )
        self.workspace_ref = DemoWorkspaceRef(
            DEMO_WORKSPACE_REF_SCHEMA, owner_id,
            workspace_namespace, workspace_generation,
        )
        self.max_active_apps = max_active_apps
        self._runtime_factory = runtime_factory
        self._graph_supervisor_factory = graph_supervisor_factory
        self._cas_store_factory = cas_store_factory
        self._registry_factory = registry_factory or (
            lambda store, pointer: ApplicationRegistry(store, pointer_path=pointer)
        )
        self._workspace_factory = workspace_factory
        self._bundled_apps = bundled_apps
        self._bundle_records: dict[tuple[str, str], tuple[DemoAppBundleDefinition, DemoAppGraphBuild, DemoAppDescriptor]] = {}
        self._descriptors: tuple[DemoAppDescriptor, ...] = ()

        self._state = DemoHostState.NEW
        self._owner_thread_id: int | None = None
        self._startup_failure: str | None = None
        self._runtime_start_attempted = False
        self._runtime: Any | None = None
        self._runtime_started = False
        self._graph_supervisor: Any | None = None
        self._cas_store: Any | None = None
        self._registry: Any | None = None
        self._workspace: Any | None = None
        self._shutdown_errors: list[str] = []

    @property
    def state(self) -> DemoHostState:
        return self._state

    @property
    def runtime_supervisor(self) -> Any:
        return self._runtime

    @property
    def graph_application_supervisor(self) -> Any:
        return self._graph_supervisor

    @property
    def application_registry(self) -> Any:
        return self._registry

    @property
    def workspace_owner(self) -> Any:
        return self._workspace

    @property
    def bundled_descriptors(self) -> tuple[DemoAppDescriptor, ...]:
        return self._descriptors

    def _assert_owner_thread(self) -> None:
        if (self._owner_thread_id is not None
                and threading.get_ident() != self._owner_thread_id):
            raise DemoHostError("Demo host commands must run on its single owner thread")

    def _require_ready(self) -> None:
        self._assert_owner_thread()
        if self._state is not DemoHostState.READY:
            raise DemoHostNotReadyError(f"Demo host is {self._state.value}")

    def start(self) -> dict[str, Any]:
        if self._state is DemoHostState.READY:
            self._assert_owner_thread()
            return self.status()
        if self._state is not DemoHostState.NEW:
            raise DemoHostError(f"Demo host cannot start from {self._state.value}")
        self._owner_thread_id = threading.get_ident()
        self._state = DemoHostState.STARTING
        try:
            _ensure_private_root(self.paths.root)
            self._runtime = self._runtime_factory(self.paths.runtime_root)
            self._runtime_start_attempted = True
            result = self._runtime.start(mode="software")
            if not isinstance(result, dict) or not result.get("ok"):
                raise DemoHostStartupError("Runtime Supervisor did not start successfully")
            self._runtime_started = True
            runtime_state = getattr(getattr(self._runtime, "state", None), "value",
                                    getattr(self._runtime, "state", None))
            if runtime_state != "READY":
                raise DemoHostStartupError(
                    f"Runtime Supervisor state {runtime_state!r} is not READY"
                )

            self._cas_store = self._cas_store_factory(self.paths.application_store_root)
            self._registry = self._registry_factory(
                self._cas_store, self.paths.registry_pointer
            )
            if self.profile_id is not None:
                _ensure_private_root(self.paths.workspace_root.parent)
            self._workspace = self._workspace_factory(
                self.paths.workspace_root, self.workspace_ref
            )
            self._graph_supervisor = self._graph_supervisor_factory(
                max_instances=self.max_active_apps,
                owner_id=("mainspace-" + self.profile_id if self.profile_id else "mainspace-demo-apps"),
                owner_generation=(self.profile_generation if self.profile_generation is not None else 1),
            )
            descriptors = []
            for bundle in self._bundled_apps:
                descriptor, build = self._publish_bundle(bundle)
                self._bundle_records[(descriptor.application_id, descriptor.version)] = (
                    bundle, build, descriptor
                )
                descriptors.append(descriptor)
            self._descriptors = tuple(sorted(
                descriptors, key=lambda item: (item.application_id, item.version)
            ))
            self._state = DemoHostState.READY
            return self.status()
        except Exception as exc:
            cleanup_errors = self._cleanup_partial()
            self._startup_failure = f"{type(exc).__name__}: {exc}"
            self._shutdown_errors.extend(cleanup_errors)
            self._state = DemoHostState.FAILED
            detail = self._startup_failure
            if cleanup_errors:
                detail += "; cleanup: " + "; ".join(cleanup_errors)
            raise DemoHostStartupError(detail) from exc

    def _publish_bundle(
        self, bundle: DemoAppBundleDefinition
    ) -> tuple[DemoAppDescriptor, DemoAppGraphBuild]:
        build = bundle.graph_builder(self._cas_store)
        if not isinstance(build, DemoAppGraphBuild):
            raise DemoHostError("bundled graph builder returned an invalid build record")
        root_node = build.graph.nodes.get(build.root_node_id)
        if root_node is None or root_node.content_hash != build.artifact_digest:
            raise DemoHostError("Graph root does not bind the declared artifact manifest digest")
        if dict(root_node.metadata).get("artifact_digest") != build.artifact_digest:
            raise DemoHostError("Graph root artifact manifest metadata mismatch")
        catalog = CASGraphCatalog.publish(build.graph, self._cas_store)
        publication_lease_open = True
        try:
            plan = catalog.resolve(build.root_node_id)
            if plan.root_id != build.root_node_id:
                raise DemoHostError("built Graph plan root does not match bundle root")
            if build.entry_node_id not in plan.node_index:
                raise DemoHostError("bundle entry node is not active in the application plan")
            entry = plan.node(build.entry_node_id)
            if dict(entry.metadata).get("interface") != bundle.entry_interface:
                raise DemoHostError("bundle entry node interface does not match static definition")
            if bundle.capabilities and bundle.workspace_namespace != self.workspace_ref.namespace_id:
                raise DemoHostError("bundle workspace namespace is not provided by this Demo host")

            definition = self._registry.register_version(
                bundle.application_id, bundle.version,
                catalog.catalog_hash, build.root_node_id,
            )
            descriptor = DemoAppDescriptor(
                schema_version=DEMO_APP_DESCRIPTOR_SCHEMA,
                application_id=bundle.application_id,
                version=bundle.version,
                catalog_hash=catalog.catalog_hash,
                root_node_id=build.root_node_id,
                entry_node_id=build.entry_node_id,
                plan_hash=plan.plan_hash,
                artifact_digest=build.artifact_digest,
                entry_interface=bundle.entry_interface,
                factory_key=bundle.factory_key,
                capabilities=bundle.capabilities,
                workspace_namespace=bundle.workspace_namespace,
                data_schema_version=bundle.data_schema_version,
                title_key=bundle.title_key,
                icon_key=bundle.icon_key,
                category=bundle.category,
            )
            if definition.get("plan_hash") != descriptor.plan_hash:
                raise DemoHostError("Registry plan hash differs from the published Graph plan")
            # Registry pin is now durable; only now release the temporary publisher lease.
            catalog.close()
            publication_lease_open = False
            self._verify_descriptor(descriptor, bundle)
            return descriptor, build
        finally:
            if publication_lease_open:
                catalog.close()

    def _verify_descriptor(
        self,
        descriptor: DemoAppDescriptor,
        bundle: DemoAppBundleDefinition,
    ) -> None:
        definition = self._registry.get(descriptor.application_id, descriptor.version)
        for field, expected in (
            ("catalog_hash", descriptor.catalog_hash),
            ("root_node_id", descriptor.root_node_id),
            ("plan_hash", descriptor.plan_hash),
        ):
            if definition.get(field) != expected:
                raise DemoHostError(f"Registry {field} does not match bundled descriptor")
        catalog, plan = self._registry.resolve(descriptor.application_id, descriptor.version)
        try:
            if catalog.catalog_hash != descriptor.catalog_hash:
                raise DemoHostError("resolved catalog hash does not match bundled descriptor")
            if plan.root_id != descriptor.root_node_id or plan.plan_hash != descriptor.plan_hash:
                raise DemoHostError("resolved plan identity does not match bundled descriptor")
            if descriptor.entry_node_id not in plan.node_index:
                raise DemoHostError("resolved plan does not contain the descriptor entry node")
            if dict(plan.node(descriptor.entry_node_id).metadata).get("interface") != bundle.entry_interface:
                raise DemoHostError("resolved entry interface differs from descriptor")
        finally:
            close = getattr(catalog, "close", None)
            if callable(close):
                close()

    def list_applications(self) -> tuple[DemoAppDescriptor, ...]:
        self._require_ready()
        return self._descriptors

    def launch_app(self, application_id: str, version: str | None = None) -> str:
        self._require_ready()
        try:
            selected = self._registry.get(application_id, version)
        except ApplicationRegistryError as exc:
            raise DemoHostError("application/version is not registered") from exc
        selected_version = selected.get("selected_version") or selected.get("active_version")
        record = self._bundle_records.get((application_id, selected_version))
        if record is None:
            raise DemoHostError("application/version is not in the bundled Demo allowlist")
        bundle, build, descriptor = record
        self._verify_descriptor(descriptor, bundle)
        workspace_view = None
        if any(cap.value.startswith("workspace.") for cap in descriptor.capabilities):
            if self._workspace is None or descriptor.workspace_namespace != self.workspace_ref.namespace_id:
                raise DemoHostError("application workspace namespace is unavailable")
            workspace_view = DemoAppWorkspaceView(
                self._workspace, self.workspace_ref, descriptor.capabilities
            )
        context = DemoAppContext(descriptor, workspace_view)

        def factory(catalog, plan):
            return bundle.factory(context, catalog, plan, self._cas_store, build)

        instance_id = self._graph_supervisor.start_registered(
            self._registry, application_id, factory, bundle.dispatcher,
            version=selected_version,
        )
        try:
            self._graph_supervisor.invoke(instance_id, "start", {})
        except Exception as exc:
            raise DemoHostError("bundled application start operation failed") from exc
        return instance_id

    def invoke_app(self, instance_id: str, operation: str, *args: Any, **kwargs: Any) -> Any:
        self._require_ready()
        if not isinstance(instance_id, str) or not instance_id:
            raise ValueError("instance_id must be non-empty")
        if not isinstance(operation, str) or not operation:
            raise ValueError("operation must be non-empty")
        return self._graph_supervisor.invoke(instance_id, operation, *args, **kwargs)

    def stop_app(self, instance_id: str) -> None:
        self._require_ready()
        if not isinstance(instance_id, str) or not instance_id:
            raise ValueError("instance_id must be non-empty")
        self._graph_supervisor.stop(instance_id)

    def status(self) -> dict[str, Any]:
        self._assert_owner_thread()
        runtime_state = None
        if self._runtime is not None:
            state = getattr(self._runtime, "state", None)
            runtime_state = getattr(state, "value", state)
        graph = None
        if self._graph_supervisor is not None:
            graph = self._graph_supervisor.snapshot()
        registry_revision = None
        if self._registry is not None:
            registry_revision = self._registry.list().get("revision")
        return {
            "host_state": self._state.value,
            "runtime_state": runtime_state,
            "registry_revision": registry_revision,
            "application_count": len(self._descriptors),
            "application_runtime": graph,
            "workspace_namespace": self.workspace_ref.namespace_id,
            "workspace_generation": self.workspace_ref.generation,
        }

    def _cleanup_partial(self) -> list[str]:
        errors: list[str] = []
        if self._graph_supervisor is not None:
            try:
                self._graph_supervisor.close_all()
            except Exception as exc:
                errors.append(f"GraphApplicationSupervisor.close_all: {type(exc).__name__}: {exc}")
            self._graph_supervisor = None
        if self._workspace is not None:
            try:
                self._workspace.close()
            except Exception as exc:
                errors.append(f"DemoWorkspace.close: {type(exc).__name__}: {exc}")
            self._workspace = None
        if self._runtime is not None and (self._runtime_started or self._runtime_start_attempted):
            state = getattr(getattr(self._runtime, "state", None), "value",
                            getattr(self._runtime, "state", None))
            stoppable = state in {"READY", "DEGRADED", "DRAINING", "STOPPED_UNCLEAN"}
            if self._runtime_started or stoppable:
                try:
                    result = self._runtime.stop(mode="drain", reason="demo-host-cleanup")
                    if not isinstance(result, dict) or not result.get("clean"):
                        errors.append("Runtime Supervisor did not report a clean drain")
                    else:
                        self._runtime_started = False
                        self._runtime_start_attempted = False
                except Exception as exc:
                    errors.append(f"Runtime Supervisor.stop: {type(exc).__name__}: {exc}")
            elif state not in {"OFFLINE", "STOPPED"}:
                errors.append(
                    f"Runtime Supervisor remained in {state!r}; no public boot-abort API; "
                    "host must not claim cleanup or manually unlink its runtime lock"
                )
        self._registry = None
        self._cas_store = None
        return errors

    def close(self) -> DemoHostShutdownResult:
        self._assert_owner_thread()
        if self._state is DemoHostState.STOPPED:
            return DemoHostShutdownResult(True, self._state, ())
        if self._state is DemoHostState.FAILED:
            errors = tuple(self._shutdown_errors)
            if self._startup_failure:
                errors = (self._startup_failure, *errors)
            return DemoHostShutdownResult(False, self._state, errors)
        if self._state is DemoHostState.NEW:
            self._state = DemoHostState.STOPPED
            return DemoHostShutdownResult(True, self._state, ())
        self._state = DemoHostState.STOPPING
        errors = self._cleanup_partial()
        self._shutdown_errors.extend(errors)
        if errors:
            self._state = DemoHostState.FAILED
        else:
            self._state = DemoHostState.STOPPED
        return DemoHostShutdownResult(not errors, self._state, tuple(errors))

    def __enter__(self) -> "MainspaceDemoHost":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()


__all__ = [
    "DemoHostError", "DemoHostStartupError", "DemoHostNotReadyError",
    "DemoHostState", "DemoHostPaths", "DemoAppGraphBuild",
    "DemoAppBundleDefinition", "DemoAppContext", "DemoAppWorkspaceView",
    "DemoHostShutdownResult", "MainspaceDemoHost",
]
