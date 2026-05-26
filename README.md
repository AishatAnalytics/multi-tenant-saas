# Multi-Tenant SaaS Platform

Production-grade multi-tenant SaaS architecture with JWT authentication, tier-based limits and complete data isolation.

## What it does
- Registers multiple tenants with isolated data partitions
- JWT authentication for secure tenant identification
- Tier-based limits: Free, Pro and Enterprise
- Enforces project and API call limits per tier
- Complete data isolation — tenants never see each other's data
- Sends platform report via AWS SES

## Tiers
| Tier | Projects | Users | API Calls |
|------|----------|-------|-----------|
| Free | 3 | 5 | 1,000 |
| Pro | 50 | 25 | 50,000 |
| Enterprise | 999 | 999 | 999,999 |

## AWS Services Used
- DynamoDB for tenant and project storage
- SES for platform reports
- boto3

## Part of my 30 cloud projects series
Follow along: https://www.linkedin.com/in/aishatolatunji/
