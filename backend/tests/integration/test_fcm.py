import os
import firebase_admin
from firebase_admin import credentials

# Use absolute path to avoid current working directory issues
cred_path = "/Users/abhisheklgowda/Desktop/ACADIONAI/backend/app/infrastructure/secrets/acadionai-2026-firebase-adminsdk-fbsvc-8ea68f1bd1.json"
cred = credentials.Certificate(cred_path)
firebase_admin.initialize_app(cred)

print("Firebase initialized successfully")