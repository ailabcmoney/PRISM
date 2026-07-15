# Durable storage cutover runbook

Migrates the running instance's SQLite + local files to Postgres + S3 **before** the new
code goes live. Run manually from a workstation with AWS + SSH access.

## Order matters

The `main` deploy workflow does `terraform apply` → ship code → `docker compose up` in one
run. If you merge first, the app restarts on an empty Postgres/S3. So migrate first.

## Prerequisite: deploy-role IAM

The GitHub Actions deploy role (`infra/bootstrap`) is scoped per-bucket. Before the app-layer
`terraform apply` can create `prism-data-<account>`, the bootstrap policy must grant it — add
`arn:aws:s3:::prism-data-${account_id}` (and `/*`) to the `S3` statement in
`infra/bootstrap/main.tf`, then apply the **bootstrap** layer with an account that can manage
IAM (not the deploy role itself). Symptom if skipped: the deploy fails with
`AccessDenied … s3:CreateBucket on prism-data-<account>`, leaving the DB created but the bucket
missing.

## Steps

1. **Provision the new stores (no app change yet):**
   ```bash
   cd infra/app && terraform init && terraform apply   # Lightsail Postgres + prism-data bucket + IAM
   ```

2. **Capture the new connection details:**
   ```bash
   DB_EP=$(terraform output -raw db_endpoint)
   DB_USER=$(terraform output -raw db_master_username)
   DB_PW=$(terraform output -raw db_password)
   BUCKET=$(terraform output -raw app_data_bucket)
   AKID=$(terraform output -raw s3_reader_access_key_id)
   SECRET=$(terraform output -raw s3_reader_secret)
   IP=$(terraform output -raw instance_ip)
   terraform output -raw lightsail_private_key > /tmp/ssh_key && chmod 600 /tmp/ssh_key
   ```

3. **Ship the repo (incl. the migration script) to the instance** (it still runs the old app):
   ```bash
   rsync -az -e "ssh -o StrictHostKeyChecking=no -i /tmp/ssh_key" \
     --exclude .git --exclude .venv ./ ubuntu@"$IP":/opt/prism-migrate/
   ```

4. **Find the live data volume path** on the instance:
   ```bash
   ssh -i /tmp/ssh_key ubuntu@"$IP" 'sudo docker volume inspect prism-src_prism-data \
     --format "{{ .Mountpoint }}"'
   # e.g. /var/lib/docker/volumes/prism-src_prism-data/_data
   ```

5. **Dry-run the migration on the instance** (reads /data from the live docker volume):
   ```bash
   ssh -i /tmp/ssh_key ubuntu@"$IP" 'cd /opt/prism-migrate && \
     PRISM_DATABASE_URL="postgresql://'"$DB_USER"':'"$DB_PW"'@'"$DB_EP"':5432/prism" \
     PRISM_BLOB_BUCKET='"$BUCKET"' AWS_ACCESS_KEY_ID='"$AKID"' AWS_SECRET_ACCESS_KEY='"$SECRET"' \
     AWS_DEFAULT_REGION=us-east-1 \
     uv run python scripts/migrate/sqlite_to_pg.py \
       --sqlite <VOLUME>/prism.db --data-dir <VOLUME> --dry-run'
   ```
   Replace `<VOLUME>` with the mountpoint from step 4. Confirm the printed counts look right.

6. **Run for real** — drop `--dry-run`. Confirm `Done: {...}` counts match the dry run
   (and `missing` is 0, or explained).

7. **Verify:** a sample object in S3 and row counts in Postgres:
   ```bash
   aws s3 ls "s3://$BUCKET/renders/" | head
   aws s3 ls "s3://$BUCKET/sessions/" | head
   ```

8. **Cut over:** merge the `worktree-feat+durable-storage` branch to `main`. The deploy
   workflow re-applies Terraform (idempotent), ships the new code, writes the new `.env`
   (`PRISM_DATABASE_URL` + `PRISM_BLOB_BUCKET`), and restarts — now backed by the populated
   Postgres + S3.

9. **Smoke-test** the live app (via CloudFront `/api/health`, then a session fetch), then
   **keep the old `prism-data` docker volume** for a few days as a backup before deleting.

## Rollback

If the cutover misbehaves, revert the `main` merge and redeploy: the old code reads the
still-intact SQLite volume (untouched by the migration, which only reads it). The new
Postgres/S3 data can be discarded and the migration re-run (it is idempotent).
