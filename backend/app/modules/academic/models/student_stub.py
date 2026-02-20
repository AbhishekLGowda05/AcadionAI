from sqlalchemy import Column, Integer
from app.db.base import Base

class Student(Base):
    __tablename__ = "students"

    student_id = Column(Integer, primary_key=True)