from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reg_number = db.Column(db.String(20), unique=True, nullable=False)
    first_name = db.Column(db.String(50), nullable=False)
    last_name = db.Column(db.String(50), nullable=False)
    date_of_birth = db.Column(db.String(20))
    gender = db.Column(db.String(10))
    national_id = db.Column(db.String(20), unique=True)
    phone = db.Column(db.String(15))
    email = db.Column(db.String(100))
    programme = db.Column(db.String(100))
    year_of_study = db.Column(db.Integer)
    admission_date = db.Column(db.String(20))
    status = db.Column(db.String(20), default='Active')

class Course(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_code = db.Column(db.String(20), unique=True, nullable=False)
    course_name = db.Column(db.String(100), nullable=False)
    programme = db.Column(db.String(100))
    year_of_study = db.Column(db.Integer)
    semester = db.Column(db.Integer)
    credits = db.Column(db.Integer)

class Enrollment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    academic_year = db.Column(db.String(10))
    semester = db.Column(db.Integer)
    student = db.relationship('Student', backref='enrollments')
    course = db.relationship('Course', backref='enrollments')

class Result(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey('enrollment.id'), nullable=False)
    cat1 = db.Column(db.Float, default=0)
    cat2 = db.Column(db.Float, default=0)
    assignment = db.Column(db.Float, default=0)
    exam = db.Column(db.Float, default=0)
    total = db.Column(db.Float, default=0)
    grade = db.Column(db.String(5))
    enrollment = db.relationship('Enrollment', backref='result')

    def compute_grade(self):
        self.total = self.cat1 + self.cat2 + self.assignment + self.exam
        if self.total >= 70:
            self.grade = 'A'
        elif self.total >= 60:
            self.grade = 'B'
        elif self.total >= 50:
            self.grade = 'C'
        elif self.total >= 40:
            self.grade = 'D'
        else:
            self.grade = 'E'

class FeePayment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    academic_year = db.Column(db.String(10), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    amount_paid = db.Column(db.Float, default=0)
    total_fee = db.Column(db.Float, default=0)
    payment_status = db.Column(db.String(20), default='Not Paid')
    payment_date = db.Column(db.String(20))
    notes = db.Column(db.String(200))
    student = db.relationship('Student', backref='fees')

class Timetable(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey('course.id'), nullable=False)
    day = db.Column(db.String(20), nullable=False)
    start_time = db.Column(db.String(10), nullable=False)
    end_time = db.Column(db.String(10), nullable=False)
    venue = db.Column(db.String(100))
    academic_year = db.Column(db.String(10))
    semester = db.Column(db.Integer)
    course = db.relationship('Course', backref='timetables')

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey('enrollment.id'), nullable=False)
    date = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(10), default='Present')
    enrollment = db.relationship('Enrollment', backref='attendance')

class Supplementary(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey('enrollment.id'), nullable=False)
    reason = db.Column(db.String(200))
    supp_date = db.Column(db.String(20))
    supp_score = db.Column(db.Float, default=0)
    status = db.Column(db.String(20), default='Pending')
    enrollment = db.relationship('Enrollment', backref='supplementary')

class Notice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    posted_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    posted_on = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref='notices')

class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    action = db.Column(db.String(200))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    user = db.relationship('User', backref='logs')

class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    category = db.Column(db.String(20), default='info')
    is_read = db.Column(db.Boolean, default=False)
    created_on = db.Column(db.DateTime, default=datetime.utcnow)
    student = db.relationship('Student', backref='notifications')

class PaymentRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'), nullable=False)
    academic_year = db.Column(db.String(10), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)
    reference_number = db.Column(db.String(100), nullable=False)
    submitted_on = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='Pending')
    admin_notes = db.Column(db.String(300))
    reviewed_on = db.Column(db.DateTime)
    student = db.relationship('Student', backref='payment_requests')