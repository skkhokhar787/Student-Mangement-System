from datetime import date

from extensions import db


class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    duration = db.Column(db.String(40), nullable=False)
    fee = db.Column(db.Integer, nullable=False)
    description = db.Column(db.Text, nullable=True)


class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


class Admin(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)


class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("course.id"), nullable=False)
    fee_amount = db.Column(db.Integer, nullable=False)
    fee_status = db.Column(db.String(20), default="Pending")
    enrolled_at = db.Column(db.Date, default=date.today)

    student = db.relationship("Student", backref="enrollments")
    course = db.relationship("Course", backref="enrollments")
