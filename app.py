from flask import Flask, render_template, redirect, url_for, request, flash, make_response
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_mail import Mail, Message
from werkzeug.security import generate_password_hash, check_password_hash
from models import db, User, Student, Course, Enrollment, Result, FeePayment, Timetable, Attendance, Supplementary, Notice, AuditLog, PaymentRequest, Notification
from datetime import datetime
import csv, io, json, os

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'csrms-secret-key-2024')

database_url = os.environ.get('DATABASE_URL', 'sqlite:///csrms.db')
if database_url.startswith('postgres://'):
    database_url = database_url.replace('postgres://', 'postgresql://', 1)
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

app.config['MAIL_SERVER'] = os.environ.get('MAIL_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.environ.get('MAIL_PORT', 587))
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.environ.get('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.environ.get('MAIL_PASSWORD')
app.config['MAIL_DEFAULT_SENDER'] = os.environ.get('MAIL_USERNAME', 'noreply@macmillan.ac.ke')

mail = Mail(app)

db.init_app(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

def log_action(action):
    if current_user.is_authenticated:
        log = AuditLog(user_id=current_user.id, action=action)
        db.session.add(log)
        db.session.commit()

def notify_student(student, title, message, category='info'):
    notif = Notification(
        student_id=student.id,
        title=title,
        message=message,
        category=category
    )
    db.session.add(notif)
    db.session.commit()
    if student.email and app.config.get('MAIL_USERNAME'):
        try:
            msg = Message(
                subject='[Macmillan University] ' + title,
                recipients=[student.email],
                html=render_template('email_notification.html',
                    student=student,
                    title=title,
                    message=message,
                    category=category,
                    now=datetime.now().strftime('%d %B %Y %H:%M')
                )
            )
            mail.send(msg)
        except Exception:
            pass

@app.context_processor
def inject_notifications():
    count = 0
    if current_user.is_authenticated and current_user.role == 'student':
        student = Student.query.filter_by(reg_number=current_user.username).first()
        if student:
            count = Notification.query.filter_by(student_id=student.id, is_read=False).count()
    return dict(unread_notif_count=count)

with app.app_context():
    db.create_all()
    if not User.query.filter_by(username='admin').first():
        admin = User(
            username='admin',
            password=generate_password_hash('admin123'),
            role='admin'
        )
        db.session.add(admin)
        db.session.commit()

# ── AUTH ──────────────────────────────────────────────────────────────────────
@app.route('/')
def index():
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            flash('Welcome back, ' + user.username + '!', 'success')
            if user.role == 'student':
                return redirect(url_for('student_portal'))
            return redirect(url_for('dashboard'))
        flash('Invalid username or password.', 'danger')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

# ── DASHBOARD ─────────────────────────────────────────────────────────────────
@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'student':
        return redirect(url_for('student_portal'))
    total_students = Student.query.count()
    total_courses = Course.query.count()
    total_enrollments = Enrollment.query.count()
    active_students = Student.query.filter_by(status='Active').count()
    graduated = Student.query.filter_by(status='Graduated').count()
    deferred = Student.query.filter_by(status='Deferred').count()
    recent_logs = AuditLog.query.order_by(AuditLog.timestamp.desc()).limit(5).all()
    fee_cleared = FeePayment.query.filter_by(payment_status='Paid').count()
    notices = Notice.query.order_by(Notice.posted_on.desc()).limit(3).all()
    # Chart data
    programmes = db.session.query(Student.programme,
        db.func.count(Student.id)).group_by(Student.programme).all()
    prog_labels = [p[0] or 'Unknown' for p in programmes]
    prog_data = [p[1] for p in programmes]
    grade_counts = db.session.query(Result.grade,
        db.func.count(Result.id)).group_by(Result.grade).all()
    grade_labels = [g[0] or 'N/A' for g in grade_counts]
    grade_data = [g[1] for g in grade_counts]
    return render_template('dashboard.html',
        total_students=total_students,
        total_courses=total_courses,
        total_enrollments=total_enrollments,
        active_students=active_students,
        graduated=graduated,
        deferred=deferred,
        recent_logs=recent_logs,
        fee_cleared=fee_cleared,
        notices=notices,
        prog_labels=json.dumps(prog_labels),
        prog_data=json.dumps(prog_data),
        grade_labels=json.dumps(grade_labels),
        grade_data=json.dumps(grade_data))

# ── STUDENTS ──────────────────────────────────────────────────────────────────
@app.route('/students')
@login_required
def students():
    search = request.args.get('search', '')
    programme = request.args.get('programme', '')
    query = Student.query
    if search:
        query = query.filter(
            (Student.first_name.contains(search)) |
            (Student.last_name.contains(search)) |
            (Student.reg_number.contains(search)))
    if programme:
        query = query.filter(Student.programme == programme)
    all_students = query.all()
    programmes = db.session.query(Student.programme).distinct().all()
    programmes = [p[0] for p in programmes if p[0]]
    return render_template('students.html',
        students=all_students, search=search,
        programme=programme, programmes=programmes)

@app.route('/students/add', methods=['GET', 'POST'])
@login_required
def add_student():
    if request.method == 'POST':
        reg = request.form['reg_number']
        if Student.query.filter_by(reg_number=reg).first():
            flash('Registration number already exists!', 'danger')
            return render_template('add_student.html')
        student = Student(
            reg_number=reg,
            first_name=request.form['first_name'],
            last_name=request.form['last_name'],
            date_of_birth=request.form['date_of_birth'],
            gender=request.form['gender'],
            national_id=request.form['national_id'],
            phone=request.form['phone'],
            email=request.form['email'],
            programme=request.form['programme'],
            year_of_study=request.form['year_of_study'],
            admission_date=request.form['admission_date'],
            status=request.form['status']
        )
        db.session.add(student)
        db.session.commit()
        log_action('Added student: ' + reg)
        flash('Student registered successfully!', 'success')
        return redirect(url_for('students'))
    return render_template('add_student.html')

@app.route('/students/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_student(id):
    student = Student.query.get_or_404(id)
    if request.method == 'POST':
        student.first_name = request.form['first_name']
        student.last_name = request.form['last_name']
        student.phone = request.form['phone']
        student.email = request.form['email']
        student.status = request.form['status']
        student.year_of_study = request.form['year_of_study']
        db.session.commit()
        log_action('Edited student: ' + student.reg_number)
        flash('Student updated successfully!', 'success')
        return redirect(url_for('students'))
    return render_template('edit_student.html', student=student)

@app.route('/students/delete/<int:id>')
@login_required
def delete_student(id):
    student = Student.query.get_or_404(id)
    db.session.delete(student)
    db.session.commit()
    log_action('Deleted student: ' + student.reg_number)
    flash('Student deleted.', 'warning')
    return redirect(url_for('students'))

@app.route('/students/idcard/<int:id>')
@login_required
def id_card(id):
    student = Student.query.get_or_404(id)
    return render_template('id_card.html', student=student,
        now=datetime.now().strftime('%Y'))

@app.route('/students/bulk', methods=['GET', 'POST'])
@login_required
def bulk_import():
    if request.method == 'POST':
        file = request.files.get('csv_file')
        if not file or file.filename == '':
            flash('Please select a CSV file.', 'danger')
            return redirect(url_for('bulk_import'))
        stream = io.StringIO(file.stream.read().decode('utf-8'))
        reader = csv.DictReader(stream)
        added = 0
        skipped = 0
        for row in reader:
            reg = row.get('reg_number', '').strip()
            if not reg:
                continue
            if Student.query.filter_by(reg_number=reg).first():
                skipped += 1
                continue
            student = Student(
                reg_number=reg,
                first_name=row.get('first_name', '').strip(),
                last_name=row.get('last_name', '').strip(),
                gender=row.get('gender', '').strip(),
                phone=row.get('phone', '').strip(),
                email=row.get('email', '').strip(),
                programme=row.get('programme', '').strip(),
                year_of_study=int(row.get('year_of_study', 1)),
                status=row.get('status', 'Active').strip()
            )
            db.session.add(student)
            added += 1
        db.session.commit()
        log_action(f'Bulk imported {added} students')
        flash(f'Done! {added} added, {skipped} skipped.', 'success')
        return redirect(url_for('students'))
    return render_template('bulk_import.html')

# ── GRADUATION LIST ───────────────────────────────────────────────────────────
@app.route('/graduation')
@login_required
def graduation():
    graduates = Student.query.filter_by(status='Graduated').all()
    eligible = []
    for s in Student.query.filter_by(status='Active').all():
        enrollments = Enrollment.query.filter_by(student_id=s.id).all()
        if not enrollments:
            continue
        all_passed = all(
            e.result and e.result[0].grade in ['A','B','C']
            for e in enrollments
        )
        fee = FeePayment.query.filter_by(
            student_id=s.id).order_by(FeePayment.id.desc()).first()
        fee_ok = fee and fee.payment_status == 'Paid'
        if all_passed and fee_ok:
            eligible.append(s)
    return render_template('graduation.html',
        graduates=graduates, eligible=eligible)

# ── COURSES ───────────────────────────────────────────────────────────────────
@app.route('/courses')
@login_required
def courses():
    all_courses = Course.query.all()
    return render_template('courses.html', courses=all_courses)

@app.route('/courses/add', methods=['GET', 'POST'])
@login_required
def add_course():
    if request.method == 'POST':
        course = Course(
            course_code=request.form['course_code'],
            course_name=request.form['course_name'],
            programme=request.form['programme'],
            year_of_study=request.form['year_of_study'],
            semester=request.form['semester'],
            credits=request.form['credits']
        )
        db.session.add(course)
        db.session.commit()
        flash('Course added successfully!', 'success')
        return redirect(url_for('courses'))
    return render_template('add_course.html')

@app.route('/courses/delete/<int:id>')
@login_required
def delete_course(id):
    course = Course.query.get_or_404(id)
    db.session.delete(course)
    db.session.commit()
    flash('Course deleted.', 'warning')
    return redirect(url_for('courses'))

@app.route('/courses/classlist/<int:course_id>')
@login_required
def class_list(course_id):
    course = Course.query.get_or_404(course_id)
    enrollments = Enrollment.query.filter_by(course_id=course_id).all()
    return render_template('class_list.html', course=course,
        enrollments=enrollments,
        now=datetime.now().strftime('%d %B %Y'))

# ── ENROLLMENT ────────────────────────────────────────────────────────────────
@app.route('/enrollment', methods=['GET', 'POST'])
@login_required
def enrollment():
    students = Student.query.filter_by(status='Active').all()
    courses = Course.query.all()
    if request.method == 'POST':
        student_id = request.form['student_id']
        course_id = request.form['course_id']
        academic_year = request.form['academic_year']
        semester = request.form['semester']
        exists = Enrollment.query.filter_by(
            student_id=student_id, course_id=course_id,
            academic_year=academic_year, semester=semester).first()
        if exists:
            flash('Student already enrolled in this course!', 'danger')
        else:
            enroll = Enrollment(student_id=student_id,
                course_id=course_id,
                academic_year=academic_year, semester=semester)
            db.session.add(enroll)
            db.session.commit()
            flash('Student enrolled successfully!', 'success')
        return redirect(url_for('enrollment'))
    enrollments = Enrollment.query.all()
    return render_template('enrollment.html',
        students=students, courses=courses, enrollments=enrollments)

@app.route('/enrollment/cancel/<int:id>')
@login_required
def cancel_enrollment(id):
    enroll = Enrollment.query.get_or_404(id)
    db.session.delete(enroll)
    db.session.commit()
    flash('Enrollment cancelled.', 'warning')
    return redirect(url_for('enrollment'))

# ── TIMETABLE ─────────────────────────────────────────────────────────────────
@app.route('/timetable', methods=['GET', 'POST'])
@login_required
def timetable():
    courses = Course.query.all()
    if request.method == 'POST':
        t = Timetable(
            course_id=request.form['course_id'],
            day=request.form['day'],
            start_time=request.form['start_time'],
            end_time=request.form['end_time'],
            venue=request.form['venue'],
            academic_year=request.form['academic_year'],
            semester=request.form['semester']
        )
        db.session.add(t)
        db.session.commit()
        flash('Timetable entry added!', 'success')
        return redirect(url_for('timetable'))
    entries = Timetable.query.order_by(Timetable.day, Timetable.start_time).all()
    days = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday']
    return render_template('timetable.html',
        courses=courses, entries=entries, days=days)

@app.route('/timetable/delete/<int:id>')
@login_required
def delete_timetable(id):
    t = Timetable.query.get_or_404(id)
    db.session.delete(t)
    db.session.commit()
    flash('Timetable entry deleted.', 'warning')
    return redirect(url_for('timetable'))

# ── ATTENDANCE ────────────────────────────────────────────────────────────────
@app.route('/attendance', methods=['GET', 'POST'])
@login_required
def attendance():
    courses = Course.query.all()
    selected_course = None
    enrollments = []
    if request.method == 'POST' and 'save_attendance' not in request.form:
        selected_course = Course.query.get(request.form['course_id'])
        enrollments = Enrollment.query.filter_by(
            course_id=selected_course.id).all()
    if request.method == 'POST' and 'save_attendance' in request.form:
        selected_course = Course.query.get(request.form['course_id'])
        date = request.form['date']
        enrollments = Enrollment.query.filter_by(
            course_id=selected_course.id).all()
        for e in enrollments:
            status = request.form.get(f'status_{e.id}', 'Absent')
            att = Attendance(enrollment_id=e.id,
                date=date, status=status)
            db.session.add(att)
        db.session.commit()
        log_action(f'Recorded attendance for {selected_course.course_code}')
        flash('Attendance saved!', 'success')
        return redirect(url_for('attendance'))
    return render_template('attendance.html',
        courses=courses,
        selected_course=selected_course,
        enrollments=enrollments)

@app.route('/attendance/report/<int:course_id>')
@login_required
def attendance_report(course_id):
    course = Course.query.get_or_404(course_id)
    enrollments = Enrollment.query.filter_by(course_id=course_id).all()
    report = []
    for e in enrollments:
        total = len(e.attendance)
        present = sum(1 for a in e.attendance if a.status == 'Present')
        percent = round((present/total*100) if total > 0 else 0, 1)
        report.append({
            'student': e.student,
            'total': total,
            'present': present,
            'absent': total - present,
            'percent': percent
        })
    return render_template('attendance_report.html',
        course=course, report=report)

# ── SUPPLEMENTARY ─────────────────────────────────────────────────────────────
@app.route('/supplementary')
@login_required
def supplementary():
    results = Result.query.filter_by(grade='D').all()
    supp_list = []
    for r in results:
        supp = r.enrollment.supplementary
        supp_list.append({
            'result': r,
            'enrollment': r.enrollment,
            'student': r.enrollment.student,
            'course': r.enrollment.course,
            'supp': supp[0] if supp else None
        })
    return render_template('supplementary.html', supp_list=supp_list)

@app.route('/supplementary/update/<int:enrollment_id>', methods=['POST'])
@login_required
def update_supplementary(enrollment_id):
    supp = Supplementary.query.filter_by(
        enrollment_id=enrollment_id).first()
    if not supp:
        supp = Supplementary(enrollment_id=enrollment_id)
    supp.supp_date = request.form['supp_date']
    supp.supp_score = float(request.form['supp_score'])
    supp.reason = request.form['reason']
    if supp.supp_score >= 50:
        supp.status = 'Passed'
    else:
        supp.status = 'Failed'
    db.session.add(supp)
    db.session.commit()
    flash('Supplementary record updated!', 'success')
    return redirect(url_for('supplementary'))

# ── NOTICE BOARD ──────────────────────────────────────────────────────────────
@app.route('/notices', methods=['GET', 'POST'])
@login_required
def notices():
    if request.method == 'POST':
        notice = Notice(
            title=request.form['title'],
            content=request.form['content'],
            posted_by=current_user.id
        )
        db.session.add(notice)
        db.session.commit()
        flash('Notice posted!', 'success')
        return redirect(url_for('notices'))
    all_notices = Notice.query.order_by(Notice.posted_on.desc()).all()
    return render_template('notices.html', notices=all_notices)

@app.route('/notices/delete/<int:id>')
@login_required
def delete_notice(id):
    notice = Notice.query.get_or_404(id)
    db.session.delete(notice)
    db.session.commit()
    flash('Notice deleted.', 'warning')
    return redirect(url_for('notices'))

# ── PROGRESS REPORT ───────────────────────────────────────────────────────────
@app.route('/progress/<int:student_id>')
@login_required
def progress_report(student_id):
    student = Student.query.get_or_404(student_id)
    enrollments = Enrollment.query.filter_by(student_id=student_id).all()
    passed = sum(1 for e in enrollments
        if e.result and e.result[0].grade in ['A','B','C'])
    failed = sum(1 for e in enrollments
        if e.result and e.result[0].grade == 'E')
    supp = sum(1 for e in enrollments
        if e.result and e.result[0].grade == 'D')
    pending = sum(1 for e in enrollments if not e.result)
    return render_template('progress_report.html',
        student=student,
        enrollments=enrollments,
        passed=passed, failed=failed,
        supp=supp, pending=pending,
        now=datetime.now().strftime('%d %B %Y'))

# ── MARKS ─────────────────────────────────────────────────────────────────────
@app.route('/marks', methods=['GET', 'POST'])
@login_required
def marks():
    courses = Course.query.all()
    selected_course = None
    enrollments = []
    if request.method == 'POST' and 'save_marks' not in request.form:
        selected_course = Course.query.get(request.form['course_id'])
        enrollments = Enrollment.query.filter_by(
            course_id=selected_course.id).all()
        for e in enrollments:
            if not e.result:
                r = Result(enrollment_id=e.id)
                db.session.add(r)
        db.session.commit()
        enrollments = Enrollment.query.filter_by(
            course_id=selected_course.id).all()
    if request.method == 'POST' and 'save_marks' in request.form:
        selected_course = Course.query.get(request.form['course_id'])
        enrollments = Enrollment.query.filter_by(
            course_id=selected_course.id).all()
        for e in enrollments:
            r = e.result[0] if e.result else Result(enrollment_id=e.id)
            r.cat1 = float(request.form.get(f'cat1_{e.id}', 0))
            r.cat2 = float(request.form.get(f'cat2_{e.id}', 0))
            r.assignment = float(request.form.get(f'assignment_{e.id}', 0))
            r.exam = float(request.form.get(f'exam_{e.id}', 0))
            r.compute_grade()
            db.session.add(r)
        db.session.commit()
        log_action('Saved marks for: ' + selected_course.course_code)
        flash('Marks saved successfully!', 'success')
        return redirect(url_for('marks'))
    return render_template('marks.html', courses=courses,
        selected_course=selected_course, enrollments=enrollments)

# ── FEE PAYMENT ───────────────────────────────────────────────────────────────
@app.route('/fees')
@login_required
def fees():
    all_students = Student.query.filter_by(status='Active').all()
    return render_template('fees.html', students=all_students)

@app.route('/fees/update/<int:student_id>', methods=['GET', 'POST'])
@login_required
def update_fee(student_id):
    student = Student.query.get_or_404(student_id)
    if request.method == 'POST':
        academic_year = request.form['academic_year']
        semester = request.form['semester']
        fee = FeePayment.query.filter_by(
            student_id=student_id,
            academic_year=academic_year,
            semester=semester).first()
        if not fee:
            fee = FeePayment(student_id=student_id,
                academic_year=academic_year,
                semester=int(semester))
        fee.total_fee = float(request.form['total_fee'])
        fee.amount_paid = float(request.form['amount_paid'])
        fee.payment_date = request.form['payment_date']
        fee.notes = request.form['notes']
        if fee.amount_paid >= fee.total_fee:
            fee.payment_status = 'Paid'
        elif fee.amount_paid > 0:
            fee.payment_status = 'Partial'
        else:
            fee.payment_status = 'Not Paid'
        db.session.add(fee)
        db.session.commit()
        log_action('Updated fee for: ' + student.reg_number)
        flash('Fee record updated!', 'success')
        return redirect(url_for('fees'))
    existing = FeePayment.query.filter_by(student_id=student_id).all()
    return render_template('update_fee.html',
        student=student, fees=existing)

@app.route('/fees/receipt/<int:student_id>')
@login_required
def fee_receipt(student_id):
    student = Student.query.get_or_404(student_id)
    fees = FeePayment.query.filter_by(
        student_id=student_id).order_by(FeePayment.id.desc()).all()
    now = datetime.now().strftime('%d %B %Y')
    return render_template('fee_receipt.html',
        student=student, fees=fees, now=now)

# ── ELIGIBILITY ───────────────────────────────────────────────────────────────
@app.route('/eligibility')
@login_required
def eligibility():
    all_students = Student.query.filter_by(status='Active').all()
    results = []
    for s in all_students:
        latest_fee = FeePayment.query.filter_by(
            student_id=s.id).order_by(FeePayment.id.desc()).first()
        eligible = latest_fee and latest_fee.payment_status == 'Paid'
        results.append({
            'student': s,
            'fee': latest_fee,
            'eligible': eligible
        })
    return render_template('eligibility.html', results=results)

# ── REPORTS ───────────────────────────────────────────────────────────────────
@app.route('/reports')
@login_required
def reports():
    students = Student.query.all()
    return render_template('reports.html', students=students)

@app.route('/reports/transcript/<int:student_id>')
@login_required
def transcript(student_id):
    student = Student.query.get_or_404(student_id)
    enrollments = Enrollment.query.filter_by(student_id=student_id).all()
    fee_records = FeePayment.query.filter_by(student_id=student_id).all()
    now = datetime.now().strftime('%d %B %Y')
    return render_template('transcript.html',
        student=student, enrollments=enrollments,
        fee_records=fee_records, now=now)

# ── BACKUP ────────────────────────────────────────────────────────────────────
@app.route('/backup')
@login_required
def backup():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    import shutil, os
    src = os.path.join(app.root_path, 'csrms.db')
    backup_name = f"csrms_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.db"
    dst = os.path.join(app.root_path, backup_name)
    shutil.copy2(src, dst)
    log_action(f'Database backed up as {backup_name}')
    flash(f'Backup created: {backup_name}', 'success')
    return redirect(url_for('dashboard'))

# ── CHANGE PASSWORD ───────────────────────────────────────────────────────────
@app.route('/change_password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        old_password = request.form['old_password']
        new_password = request.form['new_password']
        confirm = request.form['confirm_password']
        if not check_password_hash(current_user.password, old_password):
            flash('Current password is incorrect.', 'danger')
        elif new_password != confirm:
            flash('New passwords do not match.', 'danger')
        elif len(new_password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
        else:
            current_user.password = generate_password_hash(new_password)
            db.session.commit()
            log_action('Changed password for: ' + current_user.username)
            flash('Password changed successfully!', 'success')
            return redirect(url_for('dashboard'))
    return render_template('change_password.html')

# ── PAYMENT REQUESTS (student-submitted) ──────────────────────────────────────
@app.route('/portal/pay', methods=['GET', 'POST'])
@login_required
def submit_payment():
    if current_user.role != 'student':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    student = Student.query.filter_by(reg_number=current_user.username).first()
    if not student:
        flash('No student record linked to your account.', 'danger')
        return redirect(url_for('login'))
    if request.method == 'POST':
        pr = PaymentRequest(
            student_id=student.id,
            academic_year=request.form['academic_year'],
            semester=int(request.form['semester']),
            amount=float(request.form['amount']),
            payment_method=request.form['payment_method'],
            reference_number=request.form['reference_number']
        )
        db.session.add(pr)
        db.session.commit()
        flash('Payment submitted! The finance office will verify and update your record.', 'success')
        return redirect(url_for('student_portal'))
    fees = FeePayment.query.filter_by(student_id=student.id).all()
    requests_list = PaymentRequest.query.filter_by(student_id=student.id).order_by(PaymentRequest.submitted_on.desc()).all()
    return render_template('submit_payment.html', student=student, fees=fees, payment_requests=requests_list)

@app.route('/portal/fee-statement')
@login_required
def fee_statement():
    if current_user.role != 'student':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    student = Student.query.filter_by(reg_number=current_user.username).first()
    if not student:
        flash('No student record linked to your account.', 'danger')
        return redirect(url_for('login'))
    fees = FeePayment.query.filter_by(student_id=student.id).order_by(FeePayment.academic_year, FeePayment.semester).all()
    requests_list = PaymentRequest.query.filter_by(student_id=student.id).order_by(PaymentRequest.submitted_on.desc()).all()
    now = datetime.now().strftime('%d %B %Y %H:%M')
    return render_template('fee_statement.html', student=student, fees=fees, payment_requests=requests_list, now=now)

@app.route('/admin/payments')
@login_required
def admin_payments():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    pending = PaymentRequest.query.filter_by(status='Pending').order_by(PaymentRequest.submitted_on.desc()).all()
    reviewed = PaymentRequest.query.filter(PaymentRequest.status != 'Pending').order_by(PaymentRequest.reviewed_on.desc()).limit(50).all()
    return render_template('admin_payments.html', pending=pending, reviewed=reviewed)

@app.route('/admin/payments/<int:req_id>/approve', methods=['POST'])
@login_required
def approve_payment(req_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    pr = PaymentRequest.query.get_or_404(req_id)
    action = request.form.get('action')
    admin_notes = request.form.get('admin_notes', '')
    pr.admin_notes = admin_notes
    pr.reviewed_on = datetime.utcnow()
    if action == 'approve':
        pr.status = 'Approved'
        fee = FeePayment.query.filter_by(
            student_id=pr.student_id,
            academic_year=pr.academic_year,
            semester=pr.semester).first()
        if not fee:
            fee = FeePayment(
                student_id=pr.student_id,
                academic_year=pr.academic_year,
                semester=pr.semester,
                total_fee=pr.amount
            )
            db.session.add(fee)
        fee.amount_paid = (fee.amount_paid or 0) + pr.amount
        if fee.amount_paid >= fee.total_fee and fee.total_fee > 0:
            fee.payment_status = 'Paid'
        elif fee.amount_paid > 0:
            fee.payment_status = 'Partial'
        fee.payment_date = datetime.now().strftime('%Y-%m-%d')
        if fee.notes:
            fee.notes = fee.notes + '; ' + pr.reference_number
        else:
            fee.notes = pr.reference_number
        db.session.commit()
        log_action('Approved payment request #' + str(pr.id) + ' for student ' + pr.student.reg_number)
        notify_student(
            pr.student,
            'Payment Approved — KES {:,.0f}'.format(pr.amount),
            'Your payment of KES {:,.0f} via {} (Ref: {}) for {} Semester {} has been approved and your fee record updated.{}'.format(
                pr.amount, pr.payment_method, pr.reference_number,
                pr.academic_year, pr.semester,
                ' Note: ' + admin_notes if admin_notes else ''
            ),
            category='success'
        )
        flash('Payment approved and fee record updated.', 'success')
    elif action == 'reject':
        pr.status = 'Rejected'
        db.session.commit()
        log_action('Rejected payment request #' + str(pr.id) + ' for student ' + pr.student.reg_number)
        notify_student(
            pr.student,
            'Payment Not Verified — KES {:,.0f}'.format(pr.amount),
            'Your payment submission of KES {:,.0f} via {} (Ref: {}) for {} Semester {} could not be verified.{} Please visit the finance office or resubmit with correct details.'.format(
                pr.amount, pr.payment_method, pr.reference_number,
                pr.academic_year, pr.semester,
                ' Reason: ' + admin_notes if admin_notes else ''
            ),
            category='danger'
        )
        flash('Payment request rejected.', 'warning')
    return redirect(url_for('admin_payments'))

@app.route('/portal/notifications')
@login_required
def notifications():
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    student = Student.query.filter_by(reg_number=current_user.username).first()
    if not student:
        return redirect(url_for('login'))
    notifs = Notification.query.filter_by(
        student_id=student.id).order_by(Notification.created_on.desc()).all()
    unread = [n for n in notifs if not n.is_read]
    for n in unread:
        n.is_read = True
    db.session.commit()
    return render_template('notifications.html', notifications=notifs, unread_count=len(unread))

@app.route('/portal/notifications/mark-read', methods=['POST'])
@login_required
def mark_notifications_read():
    if current_user.role != 'student':
        return redirect(url_for('dashboard'))
    student = Student.query.filter_by(reg_number=current_user.username).first()
    if student:
        Notification.query.filter_by(student_id=student.id, is_read=False).update({'is_read': True})
        db.session.commit()
    return redirect(url_for('student_portal'))

# ── STUDENT PORTAL ────────────────────────────────────────────────────────────
@app.route('/portal')
@login_required
def student_portal():
    student = Student.query.filter_by(
        reg_number=current_user.username).first()
    if not student:
        flash('No student record linked to your account.', 'danger')
        return redirect(url_for('login'))
    enrollments = Enrollment.query.filter_by(student_id=student.id).all()
    fees = FeePayment.query.filter_by(student_id=student.id).all()
    notices = Notice.query.order_by(Notice.posted_on.desc()).limit(5).all()
    now = datetime.now().strftime('%d %B %Y')
    unread_count = Notification.query.filter_by(student_id=student.id, is_read=False).count()
    return render_template('student_portal.html',
        student=student, enrollments=enrollments,
        fees=fees, notices=notices, now=now, unread_count=unread_count)

# ── ADMIN ─────────────────────────────────────────────────────────────────────
@app.route('/admin/users/bulk-create', methods=['GET', 'POST'])
@login_required
def bulk_create_users():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    all_students = Student.query.filter_by(status='Active').order_by(Student.reg_number).all()
    existing_usernames = {u.username for u in User.query.all()}
    students_without_accounts = [s for s in all_students if s.reg_number not in existing_usernames]
    if request.method == 'POST':
        selected_ids = request.form.getlist('student_ids')
        default_password = request.form.get('default_password', 'student123').strip() or 'student123'
        created, skipped = 0, 0
        for sid in selected_ids:
            student = Student.query.get(int(sid))
            if not student:
                continue
            if student.reg_number in existing_usernames:
                skipped += 1
                continue
            user = User(
                username=student.reg_number,
                password=generate_password_hash(default_password),
                role='student'
            )
            db.session.add(user)
            existing_usernames.add(student.reg_number)
            created += 1
        db.session.commit()
        log_action('Bulk created {} student accounts'.format(created))
        if created:
            flash('{} student account{} created successfully.{}'.format(
                created,
                's' if created != 1 else '',
                ' {} already had accounts (skipped).'.format(skipped) if skipped else ''
            ), 'success')
        else:
            flash('No new accounts created. All selected students already have accounts.', 'warning')
        return redirect(url_for('manage_users'))
    return render_template('bulk_create_users.html',
        students=students_without_accounts,
        total_students=len(all_students),
        already_have_accounts=len(all_students) - len(students_without_accounts))

@app.route('/admin/users')
@login_required
def manage_users():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    users = User.query.all()
    return render_template('users.html', users=users)

@app.route('/admin/users/add', methods=['GET', 'POST'])
@login_required
def add_user():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        if User.query.filter_by(username=request.form['username']).first():
            flash('Username already exists!', 'danger')
            return render_template('add_user.html')
        user = User(
            username=request.form['username'],
            password=generate_password_hash(request.form['password']),
            role=request.form['role']
        )
        db.session.add(user)
        db.session.commit()
        flash('User added successfully!', 'success')
        return redirect(url_for('manage_users'))
    return render_template('add_user.html')

@app.route('/admin/users/reset/<int:user_id>', methods=['GET', 'POST'])
@login_required
def reset_password(user_id):
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    user = User.query.get_or_404(user_id)
    if request.method == 'POST':
        new_password = request.form['new_password']
        if len(new_password) < 6:
            flash('Password must be at least 6 characters.', 'danger')
        else:
            user.password = generate_password_hash(new_password)
            db.session.commit()
            log_action('Reset password for: ' + user.username)
            flash('Password reset for ' + user.username, 'success')
            return redirect(url_for('manage_users'))
    return render_template('reset_password.html', user=user)

@app.route('/admin/audit')
@login_required
def audit_log():
    if current_user.role != 'admin':
        flash('Access denied.', 'danger')
        return redirect(url_for('dashboard'))
    logs = AuditLog.query.order_by(AuditLog.timestamp.desc()).all()
    return render_template('audit.html', logs=logs)

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') != 'production'
    app.run(host='0.0.0.0', port=port, debug=debug)