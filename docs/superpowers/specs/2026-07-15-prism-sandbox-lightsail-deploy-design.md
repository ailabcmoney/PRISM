# PRISM Sandbox Deployment Study — Design

**Date:** 2026-07-15
**Branch:** `worktree-feat+deploy-aws-iac`
**Status:** Design (awaiting review)

## 1. Goal

A **learning study**: stand up the full PRISM app end-to-end in the AWS Workshop
Studio sandbox using **Terraform (IaC)** and **GitHub Actions (CI/CD)**, so we learn
the complete `code → CI → AWS → running` loop and hit the real gotchas. The sandbox
is temporary and gets reaped — success is *the flow working and reproducible*, not a
production-grade result.

**Explicit requirement:** both frontend and backend are deployed **and the frontend can
call the backend** with no integration friction (so future feature work wiring the two
together "just works"). This is guaranteed by serving both behind one CloudFront domain
(§4) → same-origin, HTTPS, no CORS.

Non-goals (YAGNI for this study): portability to the real CMoney account, `ap-east-2`
(Taipei) region, multi-environment, autoscaling, custom domain, private subnets,
long-lived monitoring. These are explicitly out of scope.

## 2. Environment & Constraints (the crux)

Account `519286399668`, role `WSParticipantRole` (carries `AdministratorAccess` **but**
a customer-managed `ws-default-policy` adds explicit denies that override it), region
**`us-east-1`** (`ap-east-2` is not opted-in). Verified via `iam simulate-principal-policy`:

| Capability | State | Consequence |
|---|---|---|
| Lightsail (instances, disks, LB, container svc, distribution, bucket, static IP) | ✅ allowed | **Primary compute path** |
| S3 (CreateBucket, PutObject, PutBucketWebsite/Policy) | ✅ allowed | Frontend hosting + TF state |
| CloudFront (CreateDistribution) | ✅ allowed | Frontend CDN/HTTPS |
| IAM (OIDC provider, Role, Policy, User, AccessKey, PassRole) | ✅ allowed | CI auth + VM S3 "service account" |
| Route53, CloudWatch Alarm | ✅ allowed | (unused this study) |
| ECS/Fargate, ECR, ELB (classic/ALB) | ❌ explicitDeny | **Fargate route impossible** |
| Lambda, EC2 `RunInstances`, Beanstalk, Amplify, App Runner | ❌ deny | No general compute except Lightsail |
| DynamoDB `CreateTable` | ❌ explicitDeny | **No DynamoDB TF state lock** → use S3-native lockfile |
| CloudFormation `CreateStack` | ❌ explicitDeny | **CDK / SAM impossible** → Terraform validated |
| SSM, Secrets Manager, SNS/SQS, StepFunctions, EventBridge, CloudWatch Logs | ❌ deny | Config via env/user_data; logs on-box; in-process job model |

**Residual risk:** the simulator does not fully evaluate SCPs. App Runner showed
`implicitDeny` in the simulator yet is *also* SCP-blocked in reality. Lightsail appears in
no deny we observed, but runtime SCP enforcement is unconfirmed → **Milestone 0 spike**
(below) must prove it before building the full stack.

## 3. Existing account state (relevant)

- Default VPC `vpc-05bb2e868cf0f5fe8` (172.31.0.0/16), 6 public subnets — *not used*; Lightsail runs in its own managed network.
- S3 bucket **`hackathon-519286399668-us-east-1-an`** holds the input dataset: two ~4GB source videos + log CSVs, keyed `3654414` and `6910008`. **Delete-protected — treat as read-only.** This is what the render pipeline consumes.
- No OIDC provider, no CloudFormation stacks, no compute, no databases — greenfield.

## 4. Architecture

```
GitHub repo (ailabcmoney/PRISM)  ──push──▶  GitHub Actions
                                              │  OIDC → assume GitHubActionsDeployRole (keyless)
                                              ├─ terraform apply  (backend: S3 + use_lockfile)
                                              │    ├─ Lightsail instance (Ubuntu 22.04, 8GB/2vCPU)
                                              │    │    · static IP + open ports
                                              │    │    · attached block disk (render scratch)
                                              │    │    · user_data: install docker+compose, inject config
                                              │    ├─ Lightsail LB (HTTP) — stable DNS origin → instance:8000
                                              │    ├─ IAM user  prism-s3-reader  (+access key, read-only s3:GetObject)
                                              │    ├─ S3 site bucket (private)  ← Vite frontend
                                              │    └─ CloudFront (single HTTPS entry, default domain):
                                              │          · default behavior → S3 site bucket (OAC)
                                              │          · /api/* behavior   → Lightsail LB (HTTP origin)
                                              ├─ SSH deploy: git pull && docker compose up -d --build   (backend code)
                                              └─ web: npm ci && npm run build → s3 sync → CloudFront invalidate
```

**One domain, same-origin.** A single CloudFront distribution (its default
`*.cloudfront.net` domain, HTTPS built-in) fronts everything: the default behavior serves
the Vite frontend from the private S3 bucket (via OAC); the `/api/*` behavior forwards to
the Lightsail LB (HTTP origin) → FastAPI on the instance. Because frontend and API share
the CloudFront origin, the frontend calls the backend with **relative `/api/...` paths** —
**no CORS, and the frontend can always reach the backend.** No custom domain (Route53 + ACM
is a later, out-of-scope option). The LB is HTTP-only here — it exists to give CloudFront a
stable DNS origin + health checks; **HTTPS is terminated by CloudFront**, sidestepping the
Lightsail-cert-requires-a-custom-domain limitation.

**Runtime data flow:** browser → CloudFront → (default) S3 frontend, or (`/api/*`) Lightsail
LB → FastAPI on the instance → render worker (ffmpeg) reads source videos from the S3 data
bucket using the read-only `prism-s3-reader` key, writes rendered output to the instance's
attached disk; `GET /api/video/...` streams the result from local disk. (Render is async —
`POST /api/render` returns a job; long ffmpeg work happens off the request path, so
CloudFront's origin timeout is not hit. Pushing outputs to S3 + presigned URL is an
out-of-scope extension.)

## 5. Components (each: purpose / interface / dependencies)

### 5.1 `infra/bootstrap` (Terraform, run once, locally, with sandbox admin creds)
- **Purpose:** create the things CI needs before CI can run.
- **Creates:** (a) S3 **state bucket** for the app layer; (b) **GitHub OIDC provider**
  (`token.actions.githubusercontent.com`, audience `sts.amazonaws.com`); (c)
  **`GitHubActionsDeployRole`** — trust policy scoped to `repo:ailabcmoney/PRISM:*`,
  permissions limited to the Lightsail/S3/CloudFront/IAM-user actions the app layer needs.
- **State:** local backend (it cannot store state in a bucket it is creating). State file gitignored.
- **Depends on:** valid sandbox admin creds in `~/.zshrc` (see §7).

### 5.2 `infra/app` (Terraform, run by GitHub Actions via OIDC)
- **Purpose:** provision the running environment.
- **Backend:** S3 (bucket from bootstrap) with `use_lockfile = true` (S3-native locking; no DynamoDB).
- **Creates:** Lightsail instance + static IP + firewall + attached disk (render scratch +
  output storage); Lightsail LB (**HTTP**, CloudFront's `/api/*` origin); `prism-s3-reader`
  IAM user + access key + inline policy (**read-only** `s3:GetObject` on the data bucket);
  private S3 site bucket; **one** CloudFront distribution (default→S3 via OAC, `/api/*`→LB).
- **Outputs:** CloudFront domain (the single frontend + API base URL), LB DNS, instance IP.
- **Interface to CI:** `terraform output` consumed by the SSH-deploy and frontend-sync steps.

### 5.3 Instance provisioning (`user_data` + SSH deploy)
- **user_data (first boot):** install Docker + Compose plugin, git; write `/opt/prism/.env`
  (S3 reader key, bucket name, app config); clone PRISM at the deployed ref; `docker compose up -d --build`.
- **Redeploy (subsequent pushes):** CI SSHes in (Lightsail key), `git fetch && checkout <sha> && docker compose up -d --build`.
- **Rationale:** ECR is denied, so no image registry; the VM builds from source. Keeps the
  repo's existing `docker-compose` workflow intact.

### 5.4 GitHub Actions workflow (`.github/workflows/deploy.yml`)
- **Trigger:** manual `workflow_dispatch` first; then `push` to the deploy branch once stable.
- **Steps:** OIDC auth → `terraform -chdir=infra/app apply` → capture outputs → SSH backend
  deploy → build & sync frontend → CloudFront invalidation → print URLs.
- **Permissions:** `id-token: write`, `contents: read`.

### 5.5 Frontend hosting & backend integration
- Vite build → private S3 bucket, served only through CloudFront (Origin Access Control).
- HTTPS via the CloudFront default domain (no custom domain/Route53).
- The frontend calls the backend via **relative `/api/...` paths** (same CloudFront domain) —
  no `VITE_API_URL` juggling, no CORS. This is the mechanism that satisfies the §1 "frontend
  can call the backend" requirement.

## 6. CI authentication (answering "GitHub Actions service account")
AWS has no GCP-style service account. We use **IAM OIDC role assumption** (keyless): the
OIDC provider trusts GitHub's token issuer; `GitHubActionsDeployRole`'s trust policy is
scoped to this repo; `aws-actions/configure-aws-credentials` exchanges the workflow's OIDC
token for short-lived role credentials. No static keys in GitHub. (The separate
`prism-s3-reader` **is** a static-key "service account" — but only for the VM to read S3,
least-privilege scoped, acceptable in an ephemeral sandbox; its key lands in TF state and
user_data, a noted trade-off.)

## 7. Credentials & operational notes
- Sandbox creds live as `AWS_*` exports in `~/.zshrc` and **expire (~12h)**; re-login and
  re-export when they lapse. The helper `scratchpad/aws-creds.sh` re-reads them so tooling
  (and workflow subagents) override the stale env vars Claude Code inherited.
- Everything is reproducible Terraform so the reaper wiping resources is recoverable by re-apply.

## 8. Verification (acceptance)
1. **M0 spike:** `aws lightsail create-instances` one `nano` box → confirm SCP truly permits
   Lightsail at runtime (not just simulator). Confirm `iam:CreateUser`/`CreateAccessKey` at runtime. Tear down. **Gate for everything else.**
2. Frontend URL (CloudFront) loads the Vite app over HTTPS.
3. API reachable at `https://<cloudfront-domain>/api/health` (same domain as the frontend) → 200.
4. **Full-PRISM proof:** `POST /api/render` with S3 video id `3654414` (or `6910008`) runs the
   ffmpeg pipeline on the instance and `GET /api/video/...` returns the rendered output.
5. A second `git push` redeploys backend + frontend through GitHub Actions with no manual AWS steps.

## 9. Risks
- **SCP blocks Lightsail at runtime** → mitigated by M0 spike first.
- **Instance too small for 4GB ffmpeg** → start at 8GB/2vCPU + attached disk; scale plan tier up if needed.
- **Sandbox reaped mid-study** → re-apply Terraform; keep footprint minimal and cost-aware (no Budget guardrail exists).
- **Secret in TF state** (`prism-s3-reader` key) → accepted for sandbox; state bucket is private.

## 10. Milestones (feeds the implementation plan)
- **M0** Spike: prove Lightsail + IAM-user creation at runtime (read-only sim already passed).
- **M1** `infra/bootstrap`: state bucket + OIDC provider + deploy role.
- **M2** `infra/app`: Lightsail instance + LB + S3-reader user (backend running, SSH-deployed).
- **M3** Frontend: S3 + CloudFront.
- **M4** `deploy.yml`: full GitHub Actions pipeline (OIDC → apply → deploy → sync).
- **M5** End-to-end render proof + redeploy-on-push.
