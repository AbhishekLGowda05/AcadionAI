"""
Nightly AI Report Generation Worker

Runs nightly (configurable time per school).

For each school with AI reports enabled:
1. Check module enablement: school.modules["ai_reports"].enabled
2. Check quota availability: sufficient credits remaining
3. Gather data for report generation
4. Call AI service (with full quota protection)
5. Store generated report
6. Log to audit trail

Gracefully skips schools that:
- Don't have ai_reports feature enabled
- Have exhausted their monthly AI credits
- Are suspended or inactive
"""
