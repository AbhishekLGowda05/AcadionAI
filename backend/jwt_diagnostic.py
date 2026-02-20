"""
JWT Diagnostic Tool
Decode and inspect your JWT to find the issue
"""
from jose import JWTError, jwt
import json

# Paste your JWT token here (just the token part, no "Bearer ")
TOKEN = """
eyJhbGciOiJFUzI1NiIsImtpZCI6ImJkOGMzMjkzLTY3OGUtNDI2MC1hMzZjLTFiOWY2NjNhMTk2MyIsInR5cCI6IkpXVCJ9.eyJhYWwiOiJhYWwxIiwiYW1yIjpbeyJtZXRob2QiOiJwYXNzd29yZCIsInRpbWVzdGFtcCI6MTc3MTUyNDE3N31dLCJhcHBfbWV0YWRhdGEiOnsicHJvdmlkZXIiOiJlbWFpbCIsInByb3ZpZGVycyI6WyJlbWFpbCJdLCJyb2xlIjoiYWRtaW4iLCJzY2hvb2xfaWQiOjF9LCJhdWQiOiJhdXRoZW50aWNhdGVkIiwiZW1haWwiOiIxbXMyM2FpMDAxQG1zcml0LmVkdSIsImV4cCI6MTc3MTUyNzc3NywiaWF0IjoxNzcxNTI0MTc3LCJpc19hbm9ueW1vdXMiOmZhbHNlLCJpc3MiOiJodHRwczovL2d1d2xyY2djeW5hbm14YnZja3lkLnN1cGFiYXNlLmNvL2F1dGgvdjEiLCJwaG9uZSI6IiIsInJvbGUiOiJhdXRoZW50aWNhdGVkIiwic2Vzc2lvbl9pZCI6ImNmMTM4MTM3LTlmMzUtNDE5Zi05MDU4LTEzMTY1OGNmZmQ5MyIsInN1YiI6IjRkN2EzMGI0LWY1MTQtNDFlOS05MTk0LWU4MDVhMTU4MzAzYyIsInVzZXJfbWV0YWRhdGEiOnsiZW1haWxfdmVyaWZpZWQiOnRydWV9fQ.svd-BTWaMISyG5JaFBVIcVercN7rgBZHtqtjSQPWgGENUja26tgJ7oYKunwAu0ZHmlmz-H4epJSYpKCmr1FMEw
"""

def diagnose_jwt(token):
    """Decode JWT and show its structure"""
    
    print("=" * 80)
    print("JWT DIAGNOSTIC TOOL")
    print("=" * 80)
    
    try:
        # Decode header (without verification)
        header = jwt.get_unverified_header(token.strip())
        print("\n📋 JWT HEADER:")
        print(json.dumps(header, indent=2))
        print(f"\n⚠️  Algorithm: {header.get('alg')}")
        
        # Decode payload (without verification)
        payload = jwt.decode(token.strip(), options={"verify_signature": False})
        print("\n📋 JWT PAYLOAD:")
        print(json.dumps(payload, indent=2))
        
        # Check critical fields
        print("\n🔍 CRITICAL CHECKS:")
        
        alg = header.get('alg')
        if alg == 'HS256':
            print("✅ Algorithm: HS256 (expected)")
        else:
            print(f"❌ Algorithm: {alg} (backend expects HS256!)")
            
        if 'app_metadata' in payload:
            app_meta = payload['app_metadata']
            print(f"✅ app_metadata found")
            
            if 'school_id' in app_meta:
                print(f"   ✅ school_id: {app_meta['school_id']}")
            else:
                print(f"   ❌ school_id: MISSING")
                
            if 'role' in app_meta:
                print(f"   ✅ role: {app_meta['role']}")
            else:
                print(f"   ❌ role: MISSING")
        else:
            print("❌ app_metadata: MISSING")
            
        if 'exp' in payload:
            import time
            exp = payload['exp']
            now = int(time.time())
            if exp > now:
                remaining = exp - now
                print(f"✅ Token expires in: {remaining} seconds ({remaining//60} minutes)")
            else:
                print(f"❌ Token EXPIRED {now - exp} seconds ago!")
        
        print("\n" + "=" * 80)
        print("DIAGNOSIS COMPLETE")
        print("=" * 80)
        
    except Exception as e:
        print(f"\n❌ Error decoding JWT: {e}")
        print("\nMake sure you pasted the token correctly (no Bearer prefix, no extra spaces)")


if __name__ == "__main__":
    if "PASTE_YOUR" in TOKEN:
        print("\n⚠️  Please paste your JWT token in the TOKEN variable above!")
        print("\nTo get your token:")
        print("1. Login via auth_portal.html")
        print("2. Copy the JWT token (just the eyJ... part, not 'Bearer')")
        print("3. Paste it in this script")
        print("4. Run: python jwt_diagnostic.py")
    else:
        diagnose_jwt(TOKEN)