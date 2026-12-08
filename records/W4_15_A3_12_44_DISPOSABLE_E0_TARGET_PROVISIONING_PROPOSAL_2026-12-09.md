# W4.15-A3.12.44 — Disposable E0 Target Provisioning Proposal and Explicit Authorization Package

**Date:** 2026-12-09  
**Disposition:** ACCEPTED — documentation-only proposal; no provider/account verified; no provisioning authorized  
**Primary document:** docs/DISPOSABLE_E0_TARGET_PROVISIONING_PROPOSAL_AND_AUTHORIZATION_PACKAGE.md

## 1. Proposal

Conditional preferred design: one-shot Amazon EC2 Linux VM in AWS Asia Pacific (Taipei) ap-east-2, controlled and terminated by an external controller. The design uses a private subnet, no public IP, no inbound rules, no general internet route, narrow S3 VPC endpoint access, immutable source bundle, least-privilege workload role and bounded artifacts. Controller credentials never enter the VM. No instance type or resource quota is selected.

Secondary candidate: AWS CodeBuild on-demand VPC build environment in a supported nearby region. AWS documents that on-demand machines are destroyed after a build. However CodeBuild endpoint availability was not listed for Taipei ap-east-2, and the environment is a Docker build environment rather than a directly administered guest VM. Cross-region source/artifact residency and cgroup/kernel observability need approval.

GitHub-hosted standard runners are a useful CI baseline: hosted jobs use fresh VMs, and current private Linux runner docs list 2 vCPU/8 GB/14 GB. They do not satisfy the current E0 default-deny network requirement without additional supported networking. Larger-runner private networking eligibility depends on organization/enterprise plan. Persistent self-hosted runners are rejected.

## 2. Regional/service findings

- AWS Taipei Region ap-east-2 is opt-in; account enablement is required.
- EC2 instance families are listed for Taipei.
- Systems Manager has a regional ssm.ap-east-2 endpoint.
- AWS CodeBuild's official endpoint list includes Hong Kong and Singapore but not Taipei.
- CodeBuild on-demand machines destroy machines after a build; VPC endpoint/private-network configuration is documented.
- No account, billing plan, permission, quota or spend limit was verified.

## 3. Authorization boundary

Proposal approval is not provisioning approval. P0 is read-only account/quota/cost preflight. P1 infrastructure provisioning and P2 no-op teardown each require separate explicit approval. No region enablement, IAM/VPC/network changes, resource creation, instance launch, source upload, no-op process or spend occurred.

## 4. Verification

Documentation-only:
- git diff --check PASS.
- New relative Markdown links checked.
- Master Plan and PROJECT_STATUS each retain exactly one NEXT.
- No Runtime/tests/build files changed or executed.
- No commit/push.

## 5. Next dependency

A3.12.45 is read-only owner-supplied provider/account/quota/cost preflight and exact IaC-plan review. If account evidence is unavailable, pause for owner decision; do not silently switch providers. E0 remains NOT READY.
