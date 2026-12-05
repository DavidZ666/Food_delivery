#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 ]]; then
    echo "Usage: $0 BASE_URL [--check-persisted|--check-reset]" >&2
    exit 2
fi

base_url=${1%/}
mode=${2:-}
case "$mode" in
    "") smoke_email=${SMOKE_CUSTOMER_EMAIL:-"smoke-$(date +%s)-$$@bytebites.example"} ;;
    --check-persisted|--check-reset) smoke_email=${SMOKE_CUSTOMER_EMAIL:?Set SMOKE_CUSTOMER_EMAIL to the registered smoke account} ;;
    *) echo "Unknown smoke test option: $mode" >&2; exit 2 ;;
esac
smoke_password=bytebites-smoke-only
credentials=$(jq -nc --arg email "$smoke_email" --arg password "$smoke_password" '{email: $email, password: $password}')

get() {
    curl -fsS --max-time 20 "$base_url$1"
}

post() {
    local route=$1 payload=$2 expected_status=$3 response status
    response=$(curl -sS --max-time 20 -H 'Content-Type: application/json' \
        --data "$payload" --write-out '\n%{http_code}' "$base_url$route")
    status=${response##*$'\n'}
    if [[ $status != "$expected_status" ]]; then
        echo "Expected HTTP $expected_status from $route, received $status" >&2
        return 1
    fi
    printf '%s\n' "${response%$'\n'*}"
}

assert_json() {
    local endpoint=$1 filter=$2 body=$3
    if ! jq -e "$filter" <<< "$body" > /dev/null; then
        echo "Unexpected response from $endpoint" >&2
        exit 1
    fi
}

check_login() {
    local email=$1 login_credentials=$2 body
    body=$(post /auth/login "$login_credentials" 200)
    assert_json /auth/login '.token_type == "bearer" and (.access_token | type == "string" and length > 0)' "$body"
    if [[ $(jq -r '.customer.email' <<< "$body") != "$email" ]]; then
        echo "The authenticated email does not match the requested account" >&2
        exit 1
    fi
}

# Seeded by scripts/seed_demo.py (#171); demo-only credentials published in README.
demo_password=bytebites-demo
demo_accounts=(
    customer@bytebites.demo customer2@bytebites.demo owner@bytebites.demo
    admin@bytebites.demo driver@bytebites.demo driver2@bytebites.demo
)

demo_credentials() {
    jq -nc --arg email "$1" --arg password "$demo_password" '{email: $email, password: $password}'
}

check_demo_data() {
    local email token counts
    for email in "${demo_accounts[@]}"; do
        check_login "$email" "$(demo_credentials "$email")"
    done
    token=$(post /auth/login "$(demo_credentials admin@bytebites.demo)" 200 | jq -r '.access_token')
    counts=$(curl -fsS --max-time 20 -H "Authorization: Bearer $token" "$base_url/reports/order-status-counts")
    assert_json /reports/order-status-counts \
        '(map(.count) | add) > 0 and any(.[]; .status == "delivered" and .count > 0)' "$counts"
}

check_redirect() {
    local route=$1 destination=$2 result
    result=$(curl -fsS --max-time 20 --head --output /dev/null \
        --write-out '%{http_code} %{redirect_url}' "$base_url$route")
    if [[ $result != "307 $base_url$destination" ]]; then
        echo "Unexpected redirect from $route: $result" >&2
        exit 1
    fi
}

curl -fsS --retry 5 --retry-connrefused --retry-delay 1 --max-time 5 \
    --output /dev/null "$base_url/health"

homepage=$(get /app/)
if [[ $homepage != *'<title>ByteBites</title>'* ]]; then
    echo "The ByteBites home page is missing from /app/" >&2
    exit 1
fi
docs_page=$(get /docs)
if [[ $docs_page != *'Swagger UI'* ]]; then
    echo "Swagger UI is missing from /docs" >&2
    exit 1
fi
assert_json /openapi.json '.paths["/restaurants"].get != null' "$(get /openapi.json)"
assert_json /restaurants 'type == "array" and length > 0' "$(get /restaurants)"
check_redirect /app /app/
check_redirect /restaurants/ /restaurants
check_demo_data

case "$mode" in
    --check-persisted)
        check_login "$smoke_email" "$credentials"
        echo "Smoke account survived the restart."
        ;;
    --check-reset)
        post /auth/login "$credentials" 401 > /dev/null
        echo "Fresh volume restored the catalog and removed the smoke account."
        ;;
    "")
        registration=$(jq -c '. + {
            name: "Release Smoke Test",
            phone: "250-555-0100",
            delivery_address: {address: "123 Test St", city: "Kelowna", province: "BC", postal_code: "V1V 1V1"}
        }' <<< "$credentials")
        body=$(post /customers "$registration" 201)
        assert_json /customers '.role == "customer" and .is_active and (.id | type == "number" and . > 0)' "$body"
        check_login "$smoke_email" "$credentials"
        echo "Release smoke test passed at $base_url."
        ;;
esac
