import boto3
import json
import os
import jwt
import uuid
import hashlib
from datetime import datetime, timedelta
from dotenv import load_dotenv

load_dotenv()

dynamodb = boto3.resource('dynamodb', region_name='us-east-1')
ses = boto3.client('ses', region_name='us-east-1')

EMAIL = os.getenv('YOUR_EMAIL', 'writewithaisha@gmail.com')
JWT_SECRET = os.getenv('JWT_SECRET', 'super-secret-key-change-in-production')

# ─── TIER LIMITS ──────────────────────────────────────────────────────────────
TIER_LIMITS = {
    'free':       {'projects': 3,   'users': 5,   'storage_gb': 1,  'api_calls': 1000},
    'pro':        {'projects': 50,  'users': 25,  'storage_gb': 50, 'api_calls': 50000},
    'enterprise': {'projects': 999, 'users': 999, 'storage_gb': 999,'api_calls': 999999},
}

# ─── SAMPLE TENANTS ───────────────────────────────────────────────────────────
SAMPLE_TENANTS = [
    {"name": "Aisha Analytics",     "email": "aisha@example.com",   "tier": "pro"},
    {"name": "CloudFirst Inc",       "email": "cloud@example.com",   "tier": "enterprise"},
    {"name": "StartupXYZ",           "email": "startup@example.com", "tier": "free"},
    {"name": "TechCorp Solutions",   "email": "tech@example.com",    "tier": "pro"},
]

# ─── DynamoDB SETUP ───────────────────────────────────────────────────────────
def get_or_create_table(name, pk, sk=None):
    try:
        table = dynamodb.Table(name)
        table.load()
        return table
    except Exception:
        key_schema = [{'AttributeName': pk, 'KeyType': 'HASH'}]
        attr_defs  = [{'AttributeName': pk, 'AttributeType': 'S'}]
        if sk:
            key_schema.append({'AttributeName': sk, 'KeyType': 'RANGE'})
            attr_defs.append({'AttributeName': sk, 'AttributeType': 'S'})
        table = dynamodb.create_table(
            TableName=name,
            KeySchema=key_schema,
            AttributeDefinitions=attr_defs,
            BillingMode='PAY_PER_REQUEST'
        )
        table.wait_until_exists()
        return table

def setup_tables():
    print("Setting up DynamoDB tables...")
    tenants_table  = get_or_create_table('saas-tenants',  'tenant_id')
    projects_table = get_or_create_table('saas-projects', 'tenant_id', 'project_id')
    print("Tables ready!")
    print()
    return tenants_table, projects_table

# ─── TENANT MANAGEMENT ────────────────────────────────────────────────────────
def register_tenant(tenants_table, name, email, tier='free'):
    tenant_id  = f"tenant_{str(uuid.uuid4())[:8]}"
    api_key    = hashlib.sha256(f"{tenant_id}{email}".encode()).hexdigest()[:32]
    token      = jwt.encode(
        {'tenant_id': tenant_id, 'tier': tier,
         'exp': datetime.utcnow() + timedelta(days=30)},
        JWT_SECRET, algorithm='HS256'
    )

    tenant = {
        'tenant_id':  tenant_id,
        'name':       name,
        'email':      email,
        'tier':       tier,
        'api_key':    api_key,
        'jwt_token':  token,
        'limits':     json.dumps(TIER_LIMITS[tier]),
        'usage':      json.dumps({'projects': 0, 'api_calls': 0}),
        'created_at': datetime.now().isoformat(),
        'status':     'active'
    }

    tenants_table.put_item(Item=tenant)
    return tenant

def verify_token(token):
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
        return payload
    except jwt.ExpiredSignatureError:
        return None
    except jwt.InvalidTokenError:
        return None

# ─── PROJECT MANAGEMENT ───────────────────────────────────────────────────────
def create_project(projects_table, tenants_table, token, project_name):
    payload = verify_token(token)
    if not payload:
        return {"error": "Invalid or expired token"}

    tenant_id = payload['tenant_id']
    tier      = payload['tier']
    limits    = TIER_LIMITS[tier]

    # Check tenant's project count
    response  = projects_table.query(
        KeyConditionExpression='tenant_id = :tid',
        ExpressionAttributeValues={':tid': tenant_id}
    )
    current_count = len(response['Items'])

    if current_count >= limits['projects']:
        return {
            "error": f"Project limit reached for {tier} tier",
            "limit": limits['projects'],
            "current": current_count,
            "upgrade": "Please upgrade to create more projects"
        }

    project_id = f"proj_{str(uuid.uuid4())[:8]}"
    project = {
        'tenant_id':   tenant_id,
        'project_id':  project_id,
        'name':        project_name,
        'tier':        tier,
        'created_at':  datetime.now().isoformat(),
        'status':      'active'
    }

    projects_table.put_item(Item=project)
    return {"success": True, "project": project}

def get_tenant_projects(projects_table, token):
    payload = verify_token(token)
    if not payload:
        return {"error": "Invalid or expired token"}

    tenant_id = payload['tenant_id']
    response  = projects_table.query(
        KeyConditionExpression='tenant_id = :tid',
        ExpressionAttributeValues={':tid': tenant_id}
    )
    return {
        "tenant_id": tenant_id,
        "projects":  response['Items'],
        "count":     len(response['Items'])
    }

# ─── SEND REPORT ──────────────────────────────────────────────────────────────
def send_report(tenants, results):
    print("Sending report...")

    report = f"""
MULTI-TENANT SAAS PLATFORM REPORT
====================================
Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
Total tenants registered: {len(tenants)}

TENANT SUMMARY:
"""
    for t in tenants:
        limits = TIER_LIMITS[t['tier']]
        report += f"""
Tenant: {t['name']}
  Tier:      {t['tier'].upper()}
  Tenant ID: {t['tenant_id']}
  Limits:    {limits['projects']} projects / {limits['users']} users / {limits['api_calls']} API calls
  Status:    {t['status']}
"""

    report += f"""
ISOLATION TEST RESULTS:
"""
    for r in results:
        report += f"  {r}\n"

    report += "\nMulti-Tenant SaaS Platform — Powered by AWS DynamoDB and JWT"

    ses.send_email(
        Source=EMAIL,
        Destination={'ToAddresses': [EMAIL]},
        Message={
            'Subject': {'Data': f'Multi-Tenant SaaS Report — {datetime.now().strftime("%Y-%m-%d")}'},
            'Body':    {'Text': {'Data': report}}
        }
    )
    print(f"Report sent to {EMAIL}")

# ─── CLEANUP ──────────────────────────────────────────────────────────────────
def cleanup():
    print()
    print("Cleaning up...")
    for table_name in ['saas-tenants', 'saas-projects']:
        try:
            dynamodb.Table(table_name).delete()
            print(f"Deleted: {table_name}")
        except Exception as e:
            print(f"Note: {e}")

# ─── MAIN ─────────────────────────────────────────────────────────────────────
def run():
    print("=" * 60)
    print("MULTI-TENANT SAAS PLATFORM")
    print("=" * 60)
    print(f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    tenants_table, projects_table = setup_tables()

    # Step 1 — Register tenants
    print("Step 1: Registering tenants...")
    registered = []
    for t in SAMPLE_TENANTS:
        tenant = register_tenant(tenants_table, t['name'], t['email'], t['tier'])
        registered.append(tenant)
        limits = TIER_LIMITS[t['tier']]
        print(f"Registered: {tenant['name']}")
        print(f"  Tier:      {tenant['tier'].upper()}")
        print(f"  Tenant ID: {tenant['tenant_id']}")
        print(f"  Limits:    {limits['projects']} projects / {limits['users']} users / {limits['api_calls']} API calls")
        print(f"  JWT Token: {tenant['jwt_token'][:40]}...")
        print()

    # Step 2 — Create projects per tenant
    print("Step 2: Creating projects per tenant...")
    for tenant in registered:
        token = tenant['jwt_token']
        result = create_project(projects_table, tenants_table, token, f"{tenant['name']} - Main Project")
        if result.get('success'):
            print(f"Project created for {tenant['name']}: {result['project']['project_id']}")
        else:
            print(f"Error for {tenant['name']}: {result.get('error')}")
    print()

    # Step 3 — Test data isolation
    print("Step 3: Testing tenant data isolation...")
    isolation_results = []
    for tenant in registered:
        token   = tenant['jwt_token']
        projects = get_tenant_projects(projects_table, token)
        result  = f"{tenant['name']} ({tenant['tier'].upper()}) sees {projects['count']} project(s) — isolated to tenant {projects['tenant_id']}"
        isolation_results.append(result)
        print(f"  {result}")
    print()

    # Step 4 — Test tier limits
    print("Step 4: Testing tier limit enforcement...")
    free_tenant = next(t for t in registered if t['tier'] == 'free')
    token = free_tenant['jwt_token']
    print(f"Free tier limit: {TIER_LIMITS['free']['projects']} projects")
    for i in range(4):
        result = create_project(projects_table, tenants_table, token, f"Project {i+2}")
        if result.get('error'):
            print(f"Limit enforced: {result['error']}")
            isolation_results.append(f"TIER LIMIT: {result['error']}")
            break
        else:
            print(f"Created project {i+2} for free tenant")
    print()

    # Step 5 — Final report
    print("=" * 60)
    print("PLATFORM REPORT")
    print("=" * 60)
    print(f"Tenants registered: {len(registered)}")
    print()
    for t in registered:
        limits = TIER_LIMITS[t['tier']]
        print(f"{t['name']} — {t['tier'].upper()}")
        print(f"  Projects allowed: {limits['projects']}")
        print(f"  Users allowed:    {limits['users']}")
        print(f"  API calls:        {limits['api_calls']}")
        print()

    print("ISOLATION RESULTS:")
    for r in isolation_results:
        print(f"  {r}")

    send_report(registered, isolation_results)
    cleanup()
    print()
    print("Multi-Tenant SaaS Platform complete!")

if __name__ == "__main__":
    run()