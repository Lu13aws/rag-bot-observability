#!/usr/bin/env bash
# S5.2.1: remove all project resources after testing (NFR-03).
#
# Default is a DRY RUN: the script lists the project resources and prints the
# delete commands, but changes nothing. Deletion needs --execute, and every
# single resource must then be confirmed by typing its name.
#
#   1. List all resources tagged Project=<PROJECT> (Resource Groups Tagging
#      API, project region and us-east-1). Read-only.
#   2. Delete the known project resources, in this order:
#      Athena workgroup -> Glue job -> Glue database (incl. tables and views)
#      -> S3 bucket (all objects, then the bucket) -> IAM role -> IAM user
#      of the local Superset (access keys, inline policy) -> budget.
#      Resources that do not exist are skipped.
#   3. Tagged resources not covered by step 2 are only listed, never deleted.
#
# Not covered here: the local Superset (no AWS cost; remove it with
# "docker compose -f superset/docker-compose.yml down -v" and delete the
# local AWS profile rag-bot-obs-superset); the cost allocation tag;
# the shared CloudWatch log groups /aws-glue/* (shared with other workloads).
# The account ID is masked in all output.
#
# Usage: bash infra/13_teardown.sh             (dry run)
#        bash infra/13_teardown.sh --execute   (delete, with confirmation)
source "$(dirname "$0")/lib.sh"
: "${GLUE_DATABASE:?}"

if [[ "${1:-}" == "--execute" ]]; then
  DRY_RUN=0
else
  DRY_RUN=1  # overrides any DRY_RUN from the environment: dry run by default
fi

ACCOUNT_ID="$(account_id)"
BUDGET_NAME="${PROJECT}-monthly"
SUPERSET_USER="superset-${PROJECT}"
mask() { sed "s/${ACCOUNT_ID}/<account-id>/g"; }

# confirm <resource name>: in execute mode, the user must type the name.
confirm() {
  [[ "$DRY_RUN" == "1" ]] && return 0
  local answer
  read -r -p "  Delete '$1'? Type the name to confirm, anything else skips: " answer < /dev/tty
  if [[ "$answer" == "$1" ]]; then return 0; fi
  echo "  Skipped."
  return 1
}

# exists <command...>: true if the read-only command succeeds.
exists() { "$@" > /dev/null 2>&1; }

echo "Mode: $([[ "$DRY_RUN" == "1" ]] && echo 'DRY RUN (nothing is deleted)' || echo 'EXECUTE (each delete is confirmed)')"

echo
echo "== 1. Resources tagged Project=$PROJECT"
for r in "$AWS_REGION" us-east-1; do
  echo "-- $r"
  aws resourcegroupstaggingapi get-resources --region "$r" \
    --tag-filters "Key=Project,Values=$PROJECT" \
    --query 'ResourceTagMappingList[].ResourceARN' --output text \
    | tr '\t' '\n' | sed '/^$/d; s/^/  /' | mask
done
echo "-- IAM role (global, not listed by the tagging API)"
if exists aws iam get-role --role-name "$GLUE_ROLE"; then echo "  $GLUE_ROLE"; fi
echo "-- IAM user (global, not listed by the tagging API)"
if exists aws iam get-user --user-name "$SUPERSET_USER"; then echo "  $SUPERSET_USER"; fi

echo
echo "== 2. Delete project resources"

echo "-- Athena workgroup $ATHENA_WG (incl. saved queries and query history)"
if exists aws athena get-work-group --work-group "$ATHENA_WG"; then
  if confirm "$ATHENA_WG"; then
    run aws athena delete-work-group --work-group "$ATHENA_WG" --recursive-delete-option
  fi
else echo "  not found, skipped"; fi

echo "-- Glue job $GLUE_JOB"
if exists aws glue get-job --job-name "$GLUE_JOB"; then
  if confirm "$GLUE_JOB"; then
    run aws glue delete-job --job-name "$GLUE_JOB"
  fi
else echo "  not found, skipped"; fi

echo "-- Glue database $GLUE_DATABASE (incl. all tables and views)"
if exists aws glue get-database --name "$GLUE_DATABASE"; then
  if confirm "$GLUE_DATABASE"; then
    run aws glue delete-database --name "$GLUE_DATABASE"
  fi
else echo "  not found, skipped"; fi

echo "-- S3 bucket (all objects, then the bucket)"
if exists aws s3api head-bucket --bucket "$BUCKET"; then
  versioning="$(aws s3api get-bucket-versioning --bucket "$BUCKET" --query Status --output text)"
  if [[ "$versioning" == "Enabled" || "$versioning" == "Suspended" ]]; then
    echo "  Versioning is $versioning: old object versions would remain. Not handled by this script, skipped." >&2
  elif confirm "$BUCKET"; then
    run aws s3 rm "s3://$BUCKET" --recursive --only-show-errors
    run aws s3api delete-bucket --bucket "$BUCKET"
  fi
else echo "  not found, skipped"; fi

echo "-- IAM role $GLUE_ROLE (detach managed policies, delete inline policies)"
if exists aws iam get-role --role-name "$GLUE_ROLE"; then
  if confirm "$GLUE_ROLE"; then
    for arn in $(aws iam list-attached-role-policies --role-name "$GLUE_ROLE" \
                   --query 'AttachedPolicies[].PolicyArn' --output text | tr -d '\r'); do
      run aws iam detach-role-policy --role-name "$GLUE_ROLE" --policy-arn "$arn"
    done
    for name in $(aws iam list-role-policies --role-name "$GLUE_ROLE" \
                    --query 'PolicyNames[]' --output text | tr -d '\r'); do
      run aws iam delete-role-policy --role-name "$GLUE_ROLE" --policy-name "$name"
    done
    run aws iam delete-role --role-name "$GLUE_ROLE"
  fi
else echo "  not found, skipped"; fi

echo "-- IAM user $SUPERSET_USER (delete access keys and inline policies first)"
if exists aws iam get-user --user-name "$SUPERSET_USER"; then
  if confirm "$SUPERSET_USER"; then
    for key in $(aws iam list-access-keys --user-name "$SUPERSET_USER" \
                   --query 'AccessKeyMetadata[].AccessKeyId' --output text | tr -d '\r'); do
      # the printed command shows the access key ID masked
      run aws iam delete-access-key --user-name "$SUPERSET_USER" --access-key-id "$key" \
        2> >(sed -E 's/(AKIA|ASIA)[A-Z0-9]{12}/\1************/g' >&2)
    done
    for name in $(aws iam list-user-policies --user-name "$SUPERSET_USER" \
                    --query 'PolicyNames[]' --output text | tr -d '\r'); do
      run aws iam delete-user-policy --user-name "$SUPERSET_USER" --policy-name "$name"
    done
    run aws iam delete-user --user-name "$SUPERSET_USER"
  fi
else echo "  not found, skipped"; fi

echo "-- Budget $BUDGET_NAME"
echo "  Recommendation: keep the budget until the last invoice of the project is final."
if exists aws budgets describe-budget --account-id "$ACCOUNT_ID" --budget-name "$BUDGET_NAME"; then
  if confirm "$BUDGET_NAME"; then
    run aws budgets delete-budget --account-id "$ACCOUNT_ID" --budget-name "$BUDGET_NAME" 2>&1 | mask
  fi
else echo "  not found, skipped"; fi

echo
echo "== 3. Tagged resources still present (not deleted by this script; check manually)"
if [[ "$DRY_RUN" == "1" ]]; then
  echo "  Dry run: see step 1."
else
  for r in "$AWS_REGION" us-east-1; do
    aws resourcegroupstaggingapi get-resources --region "$r" \
      --tag-filters "Key=Project,Values=$PROJECT" \
      --query 'ResourceTagMappingList[].ResourceARN' --output text \
      | tr '\t' '\n' | sed '/^$/d; s/^/  /' | mask
  done
  echo "  Note: the tagging API can show deleted resources for a while."
fi
