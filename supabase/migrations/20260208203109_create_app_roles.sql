-- Create application roles (idempotent)

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_super_admin') THEN
    CREATE ROLE app_super_admin NOLOGIN;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_admin') THEN
    CREATE ROLE app_admin NOLOGIN;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_teacher') THEN
    CREATE ROLE app_teacher NOLOGIN;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_parent') THEN
    CREATE ROLE app_parent NOLOGIN;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_student') THEN
    CREATE ROLE app_student NOLOGIN;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_front_office') THEN
    CREATE ROLE app_front_office NOLOGIN;
  END IF;

  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_accountant') THEN
    CREATE ROLE app_accountant NOLOGIN;
  END IF;
END $$;

-- VERIFICATION
DO $$
DECLARE
  v_count INTEGER;
BEGIN
  SELECT COUNT(*) INTO v_count
  FROM pg_roles
  WHERE rolname IN ('app_super_admin','app_admin','app_teacher','app_parent','app_student','app_front_office','app_accountant');

  RAISE NOTICE '===== VERIFY: 20260208203109_create_app_roles.sql =====';
  RAISE NOTICE 'Application roles created: % (expected 7)', v_count;
  RAISE NOTICE 'Verification complete.';
END $$;
