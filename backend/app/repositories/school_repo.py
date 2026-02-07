"""
School Repository

Queries for:
- School master record lookup
- School config (modules, features, quotas) loading for cache rebuild
- Module enablement status
- Feature flag resolution (global + school override)
- School settings update (admin operations)

Primary consumer: SchoolConfigService (for cache hydration)
"""
