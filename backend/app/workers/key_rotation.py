"""
Key Rotation Worker

Runs weekly (checks if rotation due).

Responsibilities:
- Check service_api_keys table for keys past rotation_due_date
- For each key due for rotation:
  1. Generate new key
  2. Move current active_key → previous_key
  3. Set new key as active_key
  4. Update rotation timestamp
- 24-hour overlap: verification accepts either key
- Log rotation to audit trail
- Alert if rotation fails

Scope: Internal service tokens and agent signing secrets only.
Does NOT rotate: Supabase JWT keys, school Razorpay keys, OpenRouter key.
"""
