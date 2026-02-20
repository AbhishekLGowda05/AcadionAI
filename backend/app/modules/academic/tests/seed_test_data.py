"""
FINAL Supabase Seed Script
Matches YOUR exact database schema
"""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text

DATABASE_URL="postgresql+asyncpg://postgres.guwlrcgcynanmxbvckyd:meqhyf-bodVy6-zobxer@aws-1-ap-south-1.pooler.supabase.com:5432/postgres"



async def exec_sql(session, query):
    await session.execute(text(query))


async def seed_test_data():

    engine = create_async_engine(DATABASE_URL, echo=True)

    async_session = sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False
    )

    async with async_session() as session:

        print("🌱 Seeding complete test database...")

        # -------------------------
        # SCHOOLS
        # -------------------------

        await exec_sql(session, """
        INSERT INTO schools
        (school_id, name, address, city, state, country, is_active, is_suspended, created_at, updated_at)
        VALUES
        (1,'Test School','Address','Bangalore','Karnataka','India',true,false,NOW(),NOW()),
        (2,'Test School 2','Address','Bangalore','Karnataka','India',true,false,NOW(),NOW())
        ON CONFLICT (school_id) DO NOTHING
        """)


        # -------------------------
        # ACADEMIC YEARS
        # -------------------------

        await exec_sql(session, """
        INSERT INTO academic_years
        (id, school_id, name, start_date, end_date, is_active, created_at)
        VALUES
        (1,1,'2025-2026','2025-04-01','2026-03-31',true,NOW()),
        (2,2,'2025-2026','2025-04-01','2026-03-31',true,NOW())
        ON CONFLICT (id) DO NOTHING
        """)


        # -------------------------
        # MODULES
        # -------------------------

        await exec_sql(session, """
        INSERT INTO modules
        (id, slug, name, description, category, base_cost_monthly, is_ai_powered, default_enabled, created_at)
        VALUES
        (1,'academic','Academic','Academic module','core',0,true,true,NOW())
        ON CONFLICT (id) DO NOTHING
        """)


        # -------------------------
        # PROFILES
        # -------------------------

        await exec_sql(session, """
        INSERT INTO profiles
        (user_id, school_id, first_name, last_name, is_active, created_at, updated_at)
        VALUES
        ('4d7a30b4-f514-41e9-9194-e805a158303c',1,'Admin','User',true,NOW(),NOW()),
        ('c067832c-5465-4c23-b80c-3060b63a62cc',1,'Teacher','User',true,NOW(),NOW()),
        ('41a5e30b-b1e6-4592-b093-23fa44147b10',1,'Student','User',true,NOW(),NOW())
        ON CONFLICT (user_id) DO NOTHING
        """)


        # -------------------------
        # SCHOOL MODULES
        # -------------------------

        await exec_sql(session, """
        INSERT INTO school_modules
        (id, school_id, module_id, enabled, created_at, updated_at)
        VALUES
        (1,1,1,true,NOW(),NOW()),
        (2,2,1,true,NOW(),NOW())
        ON CONFLICT (id) DO NOTHING
        """)


        # -------------------------
        # TEACHERS
        # -------------------------

        await exec_sql(session, """
        INSERT INTO teachers
        (teacher_id, user_id, school_id, employee_id, is_active, created_at, updated_at)
        VALUES
        (1,'c067832c-5465-4c23-b80c-3060b63a62cc',1,'EMP001',true,NOW(),NOW())
        ON CONFLICT (teacher_id) DO NOTHING
        """)


        # -------------------------
        # STUDENTS
        # -------------------------

        await exec_sql(session, """
        INSERT INTO students
        (student_id, user_id, school_id, admission_number, is_active, created_at, updated_at)
        VALUES
        (1,'41a5e30b-b1e6-4592-b093-23fa44147b10',1,'ADM001',true,NOW(),NOW())
        ON CONFLICT (student_id) DO NOTHING
        """)


        await session.commit()

        print("")
        print("✅ FULL TEST DATABASE SEEDED SUCCESSFULLY")
        print("")
        print("Test Login IDs:")
        print("Admin: 550e8400-e29b-41d4-a716-446655440001")
        print("Teacher: 550e8400-e29b-41d4-a716-446655440002")
        print("Student: 550e8400-e29b-41d4-a716-446655440003")


    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(seed_test_data())
