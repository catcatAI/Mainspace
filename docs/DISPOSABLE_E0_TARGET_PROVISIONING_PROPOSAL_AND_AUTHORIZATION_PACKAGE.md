# Disposable E0 Target Provisioning Proposal and Explicit Authorization Package

**Work package:** W4.15-A3.12.44  
**Date:** 2026-12-09  
**Disposition:** ACCEPTED — documentation-only proposal; no provider/account is verified, no provisioning is authorized  
**Inputs:** A3.12.38 target admission prerequisites; A3.12.43 target availability review

## 1. Executive decision

The recommended architecture for the first E0 measurement target is a **single-use, externally controlled Amazon EC2 Linux VM in AWS Asia Pacific (Taipei), ap-east-2**, subject to confirmation that an AWS account, permissions, quota and budget are available.

This is a proposal, not a claim that AWS is configured or that the user has an AWS account. The Taipei Region is opt-in for AWS accounts; the account must enable it before use. EC2 instance families are listed as available in ap-east-2, and the Systems Manager regional endpoint exists there. The AWS CodeBuild regional endpoint list does not include ap-east-2, so CodeBuild is not a Taipei-region candidate at the time of this review. See the official links in section 10.

The EC2 choice is preferred over GitHub-hosted runners for the initial E0 gate because it allows a full guest OS, an external controller, a dedicated VPC/subnet, explicit instance lifecycle, and no inbound access. Its complexity is higher and it requires an independently controlled cloud account. The instance must have no public IP, no inbound rules, no general internet route, no credentials from the development workstation, and no control-plane credentials inside the workload.

If an AWS account/permission/cost preflight fails, do not silently fall back to the daily development host or a persistent self-hosted runner. Reassess the CodeBuild or GitHub-hosted alternatives under their stated limitations and return for approval.

## 2. Concrete candidate comparison

### Candidate A — AWS EC2 disposable VM, Taipei Region (recommended, conditional)

**Shape**
- Region: ap-east-2 (Taipei), subject to explicit account opt-in and current service/quota confirmation.
- One fresh Linux x86_64 VM per measurement run; use an available EC2 family only after the workload envelope and cost are reviewed. No instance size is selected in A3.12.44.
- Dedicated VPC/private subnet, no public IP, no inbound security-group rules, no NAT or internet gateway route from the target subnet.
- Remove the default security-group egress-all rule. Allow only the minimum required private artifact/control path. AWS security groups are allow-rule based; no egress rules means no outbound traffic. A narrow S3 VPC endpoint path may be permitted for input/output, with bucket/prefix restrictions. The target receives no general internet access.
- Source bundle is prepared by the external controller from an exact local source revision and uploaded to a versioned, immutable S3 object. The target does not clone GitHub or receive a GitHub token.
- The VM has no SSH key, no developer SSH agent, no workstation credentials, no user home mount and no shared writable project path.
- Instance role, if required for S3 transfer, is limited to the one run's input object and unique output prefix; it cannot create/modify infrastructure, terminate instances, list unrelated buckets, read secrets or access other runs.
- Require IMDSv2, minimize metadata hop limit, disable instance tag exposure, and verify the effective metadata options. Never put controller credentials or repository secrets in user data or instance metadata.
- A controller outside the VM owns run identity, launch, timeout, artifact validation and termination. The workload process cannot cancel, extend or replace the controller.
- On timeout/hang, the controller terminates the entire VM independently. Termination is an experiment failure/incomplete run, not a callback-completion receipt.
- Preserve only bounded artifacts after validating run ID, source/image hashes, manifest and checksums. Delete the instance and temporary volumes; artifact retention is separately bounded.

**Strengths**
- Full guest OS and direct visibility of kernel, cgroup, process, allocator and RSS measurements.
- Target lifetime is explicit and controlled outside the workload.
- Taiwan Region exists; EC2 instance types and Systems Manager endpoints are listed for ap-east-2.
- Network and data path can be designed without public internet. S3 can be used through a VPC endpoint with restricted bucket/prefix access.
- A hung workload does not need to cooperate with shutdown; the external controller can terminate the VM.

**Costs and risks**
- Requires an AWS account with ap-east-2 enabled, EC2/VPC/IAM/S3 permissions and sufficient quota.
- Cost includes instance runtime, EBS, S3 requests/storage, VPC endpoints and any logging/monitoring. No cost estimate is valid until instance size, runtime, endpoint topology and artifact retention are approved.
- A VM is not automatically safe: incorrect IAM, metadata access, security-group aggregation, route tables, VPC endpoints or shared storage can defeat the boundary.
- Controller and workload trust domains must be separated. The target must never receive the controller's terminate/create permissions.
- A VPC endpoint is still a network path. The target may use only explicitly allowed endpoint services; “no general internet” must not be described as “no network at all.”

### Candidate B — AWS CodeBuild on-demand VPC build environment, Hong Kong or Singapore (secondary)

**Shape**
- CodeBuild on-demand fleet; AWS states the machines are destroyed when the build finishes.
- Run in private VPC subnets, no NAT/internet gateway, no inbound rules; use only required VPC endpoints.
- Provide source as a versioned S3 input object rather than allowing the build to clone the private GitHub repository directly. Export bounded artifacts to a unique S3 prefix.
- Keep privileged mode disabled; no nested Docker daemon, no Docker socket or host access.
- Pin the build image by immutable digest or retain the exact managed image release/SBOM and all runtime/toolchain hashes.
- Set a project/build timeout, concurrency quota and artifact retention policy. The timeout is a control-plane stop request; independently verify build state and artifact completeness.

**Strengths**
- Managed on-demand environment; no customer-owned VM lifecycle to maintain.
- CodeBuild documentation states on-demand machines are destroyed when a build finishes.
- VPC security groups and VPC endpoints can constrain the build's network. AWS documents PrivateLink/VPC endpoints as a path without internet gateways, NAT devices or public internet access.
- Compute types expose documented vCPU, memory and disk classes; exact choice must follow the measurement envelope and cost review.

**Limitations**
- CodeBuild environments are Docker-image build environments, not a directly administered guest VM. This may be adequate for pure Python process/cgroup profiling but must be checked against the exact kernel/cgroup/allocator observability required by the probe.
- The official CodeBuild endpoint list reviewed for this proposal includes Hong Kong (ap-east-1) and Singapore (ap-southeast-1) but not Taipei (ap-east-2). This means build/source/artifact processing would be outside Taiwan if those regions are used.
- If source or artifacts must remain in Taiwan, this option is not acceptable without an explicitly approved data-location exception.
- The CodeBuild VPC guidance says public resources such as GitHub require NAT or equivalent access. Therefore use S3 as the source and output path and do not add general internet egress.
- On-demand machine destruction is provider-managed; customer evidence is build/instance lifecycle evidence, not direct inspection of the underlying host's physical teardown.

**Disposition:** Technically promising managed alternative, but not selected for this proposal because Taiwan CodeBuild endpoint availability was not found and guest-VM equivalence is not established.

### Candidate C — GitHub-hosted standard runner (baseline only; not admitted as E0)

**Shape**
- A GitHub-hosted standard runner is a fresh VM for each job (except single-CPU slim container runner variants).
- For private repositories, the current documented standard Linux x64 runner is 2 vCPU, 8 GB RAM and 14 GB SSD. Private-repository usage draws from included compute usage and may incur per-minute charges.
- A workflow can pin a runner label, source SHA, action revisions, permissions and artifact retention.

**Strengths**
- Lowest operational setup burden if GitHub Actions is enabled for the private repository.
- GitHub documents clean ephemeral isolated VMs for hosted runners, which reduces cross-job persistence risk.
- Direct integration with the private GitHub repository and immutable commit SHA.

**Limitations**
- No repository workflow or run evidence exists for the inspected HEAD; Actions enablement, account plan, included minutes and billing status remain unknown.
- Standard hosted runners do not provide the VPC-level no-egress boundary required by the current E0 checklist. GitHub's documentation warns that hosted-runner outbound IP ranges are broad/multi-cloud and not a safe narrow allowlist.
- Larger runners with Azure VNET/private networking are limited to organization/enterprise plans; availability and account eligibility are unknown. Private networking does not mean zero network: GitHub control-plane endpoints remain required.
- A normal hosted job's timeout/cancel operation is provider control-plane behavior; a separate external teardown proof still needs to be captured.
- Runner image updates and exact runtime versions must be pinned/recorded; ubuntu-latest alone is not a reproducible image identity.

**Disposition:** Suitable for ordinary CI after separate workflow authorization; **not admitted for E0** unless an approved network-control configuration and full target evidence satisfy the existing checklist.

### Candidate D — persistent self-hosted runner (rejected)

A persistent runner sharing the developer's home/project directory or credentials is rejected. GitHub warns that self-hosted runners do not have the same clean ephemeral-VM guarantees and can be persistently compromised by untrusted workflow code. An ephemeral self-hosted runner can be considered only if the external controller creates a clean VM per job and destroys it independently; at that point it is operationally equivalent to Candidate A, not a persistent runner.

## 3. Recommended target architecture

Use Candidate A only after explicit approval and account preflight.

External Controller (credentials never copied into target):
- freezes source SHA + file hashes + workload manifest;
- creates versioned source bundle in dedicated S3 input prefix;
- creates run ID and target manifest;
- launches one EC2 VM in private subnet;
- target has no public IP / no inbound, finite approved quotas, no general internet route, S3 endpoint only for exact input/output prefixes, and runs workload without controller credentials;
- controller observes target state and hard wall-time deadline;
- controller validates bounded artifacts and evidence hashes;
- controller terminates VM and temporary volumes independently;
- controller verifies terminated state and no surviving target resources.

The controller may run on an independently trusted control-plane service or a separate administrative machine. It must not run inside the workload VM. Its cloud credentials must not be available to the workload process. If the development workstation is used only to initiate a controller API call, the actual target and teardown authority must still remain outside the VM and must not depend on a callback process.

### 3.1 Network and artifact path

- No public IP and no default route to an Internet Gateway/NAT Gateway.
- No inbound rules.
- Remove default egress-all rules; security-group rules are additive across attached groups, so audit every attached group.
- Prefer a dedicated S3 gateway endpoint and endpoint policy restricted to one input object and one unique output prefix.
- If management/logging endpoints are later required, list each endpoint and service explicitly; do not enable general internet access as a convenience.
- The workload must not be able to alter the endpoint policy, security group, route table, IAM role or instance lifecycle.
- Source bundle is read-only and content-addressed; output prefix is unique per run, bounded by lifecycle policy and not writable by other runs.
- The controller separately stores target manifest, launch/termination API results and artifact hashes so the workload cannot rewrite control-plane evidence.

### 3.2 Resource controls

The target must enforce and expose, both inside and outside the VM:
- vCPU quota and CPU accounting;
- memory limit and OOM events;
- process/thread/PID ceiling;
- file descriptor ceiling;
- scratch and EBS volume size/IOPS constraints;
- wall-clock deadline;
- maximum artifact bytes and object count;
- maximum number of concurrently existing targets;
- maximum run count and cost guardrail.

**No numeric values are selected in A3.12.44.** They must be derived from workload requirements, provider availability and a separate cost/authorization review. The chosen VM must provide enough headroom that the imposed limit does not silently truncate the very resource peak being measured. The measurement envelope and safety ceiling are distinct values and both must be documented.

### 3.3 Target identity and immutable evidence

Each run must preserve:
- unique run_id, owner, start/end timestamps and controller request ID;
- AWS account alias/ID (redacted where appropriate), region, instance ID, AMI ID and AMI creation/hash manifest;
- instance type, vCPU/memory/disk configuration and effective cgroup/OS limits;
- kernel, architecture, libc, Python implementation/version/build/SOABI, allocator and compiler/toolchain versions;
- source commit SHA and source bundle object version/checksum;
- Runtime, tests, neutral contract, probe and workload corpus hashes;
- environment variables that affect runtime/allocator behavior (secrets redacted);
- exact scenario list, repetitions, concurrency envelope and cold/warm state;
- raw allocation events, process RSS/peak, native allocation observations, cgroup counters and known blind spots;
- run exit status, OOM/quota events, controller termination reason and artifact hashes.

A different AMI, kernel, instance family, interpreter, allocator, source revision, probe or workload corpus requires a new profile identity.

## 4. Provisioning and no-op plan — gated, not executed

Provisioning is split into separate approvals.

### Gate P0 — account/provider preflight (read-only)

Before any resource is created, verify:
1. An AWS account exists and an accountable owner authorizes its use.
2. ap-east-2 is enabled or can be enabled by an authorized account owner.
3. EC2 instance family/type, AMI, EBS, S3, VPC endpoint and Systems Manager services/quotas are available in that account/region.
4. Required IAM permissions can be narrowly separated between controller and workload roles.
5. Budget alert/cost ceiling and resource tags are agreed.
6. Source-code/data residency and artifact retention are explicitly approved.
7. The controller can terminate a target even if the workload is hung or compromised.
8. No organization policy, SCP, quota or account restriction blocks the design.

No account or quota access was available in A3.12.44; all eight items remain unverified.

### Gate P1 — infrastructure provisioning (requires separate explicit approval)

Only after P0 is accepted, prepare an infrastructure-as-code change and review it before apply. It must create only the dedicated E0 VPC/subnet/route table/security group/S3 endpoint/IAM roles/artifact bucket policy/instance profile/launch template/controller resources. No default VPC or unrelated shared infrastructure changes. No SSH ingress, no public IP, no NAT and no broad egress.

The exact infrastructure plan and resource inventory must be reviewed before apply. Rollback and cost stop conditions must be included.

### Gate P2 — no-op target-control test (requires separate explicit approval)

After P1 provisioning is reviewed and accepted:
1. Launch a target with a unique run ID and verify the exact AMI/instance/region and effective quotas.
2. Verify from inside and outside that no public IP, inbound path or general internet egress exists.
3. Verify only the expected S3 input/output endpoint is reachable and unrelated destinations are not.
4. Run a minimal no-op process that writes a tiny bounded marker to the run output prefix.
5. Verify the controller can collect and hash the marker without exposing controller credentials to the target.
6. Invoke termination from the external controller while the target is still in its disposable test state; do not rely on a target-side shutdown script.
7. Verify the instance reaches terminated state, temporary EBS volumes are deleted as configured, no process/instance remains, and no unexpected resource survives.
8. Verify the development workstation and unrelated cloud resources are unchanged.
9. Preserve raw API responses, effective quota snapshots, network tests, marker hash, termination timestamps and post-teardown inventory.
10. Independent review accepts or rejects the target.

This is a control-plane no-op test only. It must not run Graph, native probe, stress, memory pressure, callback hang, or benchmark workloads.

### Gate P3 — Graph measurement workload (not part of this proposal)

Only after P2 acceptance, callback rollback/termination/resource-handoff contracts and Graph receipt implementation are accepted, a separate plan may authorize the exact Graph measurement matrix. E0 target admission does not itself authorize workload execution.

## 5. Cost, ownership and data handling

No provider account, billing plan, instance type, run duration, artifact size or retention period is verified. Therefore no numerical cost estimate is published.

Before P1:
- use the official AWS Pricing Calculator for the chosen EC2, EBS, S3, VPC endpoint, logs and data-transfer design;
- include idle/orphan resource worst case and a controller-side cost stop;
- decide whether the Taiwan Region's opt-in requirement and available EC2 types fit the account;
- record who owns the cloud account, who can approve spend and who receives billing alerts;
- retain only source/evidence necessary for the project; no user data, personal credentials or production secrets;
- define artifact expiry and deletion verification.

CodeBuild is billed by compute type and build duration; its official pricing page should be used if Candidate B is reconsidered. GitHub-hosted private runner use depends on the account plan's included compute usage and per-minute billing; account plan and current billing must be checked in GitHub settings before enabling a workflow.

## 6. Candidate decision matrix

| Requirement | EC2 Taipei disposable VM | CodeBuild on-demand VPC | GitHub-hosted standard runner |
|---|---|---|---|
| Taiwan region | Yes, opt-in; EC2 availability listed | No CodeBuild endpoint listed for Taipei | Provider region placement not selected by user |
| Full guest VM visibility | Yes | No; Docker build environment | Yes for standard multi-CPU runner |
| Provider-managed per-run destruction | No; external controller must terminate | Yes; on-demand machines destroyed after build | Fresh hosted VM per job |
| Network egress restriction | Strongly configurable with VPC routes/SG/endpoints | Strongly configurable in private VPC | Not VPC-isolated on standard runner |
| External kill independent of workload | Yes, EC2 control plane | Build stop/control plane, validate lifecycle | GitHub Actions control plane, validate lifecycle |
| Private repo source without target egress | S3 source bundle | S3 source bundle | Native checkout, but network is available |
| Kernel/cgroup observability | Highest | Must validate container visibility | Must validate runner visibility |
| Operational complexity | High | Medium | Low |
| Account/plan availability | AWS account/region/quotas unknown | AWS account/region/quotas unknown | GitHub Actions plan/permissions unknown |
| Current disposition | **Preferred conditional design** | Secondary; region and VM equivalence limitations | Baseline CI only; not admitted as E0 |
| Provisioned/tested | No | No | No |

## 7. Explicit authorization request

A3.12.44 does **not** authorize any cloud or host operation. Before provisioning, the project owner must explicitly approve all of the following as one bounded operation:

- provider and account to use (recommended proposal: AWS EC2 in ap-east-2);
- maximum spend/cost stop and billing owner;
- region enablement if required;
- exact resource inventory and infrastructure-as-code diff;
- network policy and allowed VPC endpoints;
- controller/workload IAM policies;
- source bundle and artifact data location/retention;
- no-op target-control test scope and teardown procedure;
- authority to terminate the created disposable resources.

Approval of the proposal document alone is not permission to create resources. If the owner does not have or does not want to use an AWS account, stop and prepare a revised candidate comparison; do not infer permission to use another provider or account.

## 8. Current blockers and phase-closure classification

### Confirmed
- No CI workflow or E0 target manifest exists in the inspected Mainspace worktree.
- The connected development host is not an admissible E0 target.
- GitHub-hosted standard runners are ephemeral but do not satisfy the current network-default-deny requirement without additional supported network controls.
- AWS EC2 types are listed in Taipei ap-east-2; the region is opt-in.
- AWS Systems Manager has a regional endpoint in ap-east-2.
- AWS CodeBuild endpoint list reviewed for this proposal does not list ap-east-2; CodeBuild is not a Taipei-region option in this proposal.
- AWS CodeBuild on-demand machines are destroyed after builds; VPC endpoint/network isolation is supported.
- No AWS account, permissions, quota, budget or provider access was verified.

### Unverified
- User has an AWS account, billing permission or authority to enable ap-east-2.
- EC2 quota and selected AMI/instance availability for the account.
- S3 gateway endpoint and required service endpoints can be created under account policy.
- Cost acceptability.
- GitHub Actions enablement, plan, included minutes and larger-runner eligibility.
- Whether CodeBuild's container/cgroup environment satisfies all E0 probe visibility needs.

### Accepted limitations
- No numeric CPU/memory/PID/disk/time quota is selected.
- No provider is provisioned or admitted.
- No no-op process was run.
- No Graph workload, stress, benchmark, native build or callback-hang test is authorized.
- EC2 termination is destructive/irreversible; only a separately approved disposable instance and explicitly bounded artifact policy may be used.
- E0 target remains NOT READY until the P0–P2 gates pass.

## 9. Next work

A3.12.44 is ACCEPTED as a proposal and explicit authorization package only.

Next: **W4.15-A3.12.45 — E0 Provider Account / Quota / Cost Preflight and Provisioning Authorization Review (PROPOSED; read-only, owner-supplied evidence).** It must verify whether the owner has an AWS account and permission to use ap-east-2, inspect account quotas/allowed instance and service policies, produce a concrete cost estimate, and review the exact infrastructure-as-code plan. It must not enable a region, create resources, alter IAM/VPC/network policy, launch an instance, upload source, run a no-op process or spend money. If account evidence is unavailable, pause for owner decision rather than switching providers.

Graph Runtime and E0 workload remain blocked until a separately authorized P1/P2 and the existing Graph callback/resource prerequisites are accepted.

## 10. Official references consulted (reviewed 2026-12-09)

1. GitHub-hosted runner reference — ephemeral VM model, private-repository runner specifications and network behavior: https://docs.github.com/en/actions/reference/runners/github-hosted-runners
2. GitHub secure use — hosted runners' clean ephemeral VMs and self-hosted runner persistence risks: https://docs.github.com/en/actions/reference/security/secure-use
3. GitHub self-hosted runners — ephemeral runner recommendation and one-job assignment: https://docs.github.com/en/actions/reference/runners/self-hosted-runners
4. GitHub larger runners — Azure VNET/private networking and organization/enterprise access: https://docs.github.com/en/actions/reference/runners/larger-runners
5. AWS EC2 instance types by Region — Taipei ap-east-2 instance-family availability: https://docs.aws.amazon.com/ec2/latest/instancetypes/ec2-instance-regions.html
6. AWS Region opt-in — Taipei Region must be enabled in the account: https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-regions.html
7. AWS Systems Manager endpoints — ssm.ap-east-2.amazonaws.com: https://docs.aws.amazon.com/general/latest/gr/ssm.html
8. AWS VPC security group rules — default egress, allow-only behavior and no-egress when no egress rules exist: https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html
9. AWS EC2 instance metadata options — require IMDSv2, disable metadata endpoint, and restrict metadata exposure: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-options.html
10. AWS EC2 termination — termination is permanent/irreversible and instance/volume deletion behavior: https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/terminating-instances.html
11. AWS CodeBuild endpoints — regional endpoint list; Taipei ap-east-2 not listed, Hong Kong and Singapore listed: https://docs.aws.amazon.com/general/latest/gr/codebuild.html
12. AWS CodeBuild create project — on-demand fleet machines are destroyed when a build finishes: https://docs.aws.amazon.com/codebuild/latest/userguide/create-project.html
13. AWS CodeBuild VPC support — private subnets, no inbound rules, NAT requirement for public resources: https://docs.aws.amazon.com/codebuild/latest/userguide/vpc-support.html
14. AWS CodeBuild VPC endpoints — PrivateLink access without internet gateway/NAT: https://docs.aws.amazon.com/codebuild/latest/userguide/use-vpc-endpoints-with-codebuild.html
15. AWS CodeBuild compute types — documented compute resources and disk options: https://docs.aws.amazon.com/codebuild/latest/userguide/build-env-ref-compute-types.html
16. AWS CodeBuild pricing — compute type and build duration billing: https://aws.amazon.com/codebuild/pricing/

No Runtime/test/build changes, tests, py_compile, package installation, provider account access, infrastructure provisioning, region enablement, IAM/VPC/network changes, instance launch, source upload, no-op process, stress/benchmark/hung-callback experiment, numeric quota selection, commit or push occurred.
