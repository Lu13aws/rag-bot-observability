#!/usr/bin/env bash
# S3.1.1: least-privilege IAM user for the local Superset (Athena access).
# - Inline policy (infra/iam/superset-athena-policy.template.json): queries
#   only in the project workgroup, read the Glue catalog of the project
#   database, read processed/ and reference/, write only athena-results/.
# - Tagged with the project tag; no console access.
# - Access key: created only if the local AWS profile does not exist yet.
#   It is written straight into ~/.aws/credentials (profile SUPERSET_PROFILE)
#   and never printed; Superset reads it through a read-only mount.
# Usage: bash infra/14_superset_iam.sh   (DRY_RUN=1: print commands only)
source "$(dirname "$0")/lib.sh"

SUPERSET_USER="superset-${PROJECT}"
SUPERSET_PROFILE="${SUPERSET_PROFILE:-rag-bot-obs-superset}"

if aws iam get-user --user-name "$SUPERSET_USER" >/dev/null 2>&1; then
  echo "User $SUPERSET_USER already exists - creation skipped."
else
  run aws iam create-user --user-name "$SUPERSET_USER" \
    --tags "Key=Project,Value=$PROJECT" --query User.UserName --output text
fi

render infra/iam/superset-athena-policy.template.json "$RENDER_DIR/superset-athena-policy.json"
run aws iam put-user-policy --user-name "$SUPERSET_USER" \
  --policy-name "Athena-read-${PROJECT}" \
  --policy-document "file://$RENDER_DIR/superset-athena-policy.json"

if aws configure get aws_access_key_id --profile "$SUPERSET_PROFILE" >/dev/null 2>&1; then
  echo "Profile $SUPERSET_PROFILE already exists - no new access key created."
  exit 0
fi

echo "+ aws iam create-access-key --user-name $SUPERSET_USER  (secret is not printed)" >&2
[[ "$DRY_RUN" == "1" ]] && exit 0
read -r KEY_ID SECRET < <(aws iam create-access-key --user-name "$SUPERSET_USER" \
  --query 'AccessKey.[AccessKeyId,SecretAccessKey]' --output text | tr -d '\r')
aws configure set aws_access_key_id "$KEY_ID" --profile "$SUPERSET_PROFILE"
aws configure set aws_secret_access_key "$SECRET" --profile "$SUPERSET_PROFILE"
aws configure set region "$AWS_REGION" --profile "$SUPERSET_PROFILE"
unset SECRET
echo "Access key ${KEY_ID:0:4}**** stored in local profile $SUPERSET_PROFILE (~/.aws/credentials)."
