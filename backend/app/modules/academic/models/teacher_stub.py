from sqlalchemy import Column, Integer
from app.db.base import Base

class Teacher(Base):
    __tablename__ = "teachers"

    teacher_id = Column(Integer, primary_key=True)