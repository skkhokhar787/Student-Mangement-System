from functools import wraps

from flask import Blueprint, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from extensions import db
from forms import AddCourse, AdminLoginFrom, RegisterationFrom, StudentLoginFrom
from models import Admin, Course, Enrollment, Student

bp = Blueprint("routes", __name__)


def student_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get('student_id'):
            return redirect(url_for('routes.student_login'))
        return view(*args, **kwargs)
    return wrapped_view


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get('admin_id'):
            return redirect(url_for('routes.admin_login'))
        return view(*args, **kwargs)
    return wrapped_view


@bp.route('/')
def home():
    courses = db.session.scalars(db.select(Course).order_by(Course.id)).all()
    return render_template('home.html', courses=courses)

@bp.route('/student-dashboard')
@student_required
def dashboard() :
    student_id = session.get('student_id')
    if not student_id:
        return redirect(url_for('routes.student_login'))

    student = db.session.get(Student, student_id)
    if student is None:
        session.pop('student_id', None)
        return redirect(url_for('routes.student_login'))

    enrollments = db.session.scalars(
        db.select(Enrollment)
        .where(Enrollment.student_id == student.id)
        .order_by(Enrollment.enrolled_at.desc())
    ).all()
    total_fee = sum(enrollment.fee_amount for enrollment in enrollments)
    latest_enrollment = enrollments[0] if enrollments else None
    return render_template(
        'student/index.html',
        student=student,
        enrollments=enrollments,
        total_fee=total_fee,
        latest_enrollment=latest_enrollment,
    )

@bp.route('/admin-dashboard')
@admin_required
def admin() :
    courses = db.session.scalars(db.select(Course).order_by(Course.id)).all()
    enrollments = db.session.scalars(
        db.select(Enrollment).order_by(Enrollment.enrolled_at.desc())
    ).all()
    collected_fees = sum(
        enrollment.fee_amount
        for enrollment in enrollments
        if enrollment.fee_status == 'Paid'
    )
    pending_fees = sum(
        enrollment.fee_amount
        for enrollment in enrollments
        if enrollment.fee_status != 'Paid'
    )
    return render_template(
        'admin/index.html',
        courses=courses,
        enrollments=enrollments,
        collected_fees=collected_fees,
        pending_fees=pending_fees,
    )

@bp.route('/admin/enrollments/<int:enrollment_id>/toggle-fee', methods=['POST'])
@admin_required
def toggle_enrollment_fee(enrollment_id):
    enrollment = db.session.get(Enrollment, enrollment_id)
    if enrollment is None:
        return redirect(url_for('routes.admin'))

    enrollment.fee_status = 'Paid' if enrollment.fee_status != 'Paid' else 'Pending'
    db.session.commit()
    return redirect(url_for('routes.admin'))

@bp.route('/admin/students/<int:student_id>/delete', methods=['POST'])
@admin_required
def delete_student(student_id):
    student = db.session.get(Student, student_id)
    if student is None:
        return redirect(url_for('routes.admin'))

    db.session.query(Enrollment).filter_by(student_id=student.id).delete()
    db.session.delete(student)
    db.session.commit()
    return redirect(url_for('routes.admin'))


@bp.route('/admin/courses/<int:course_id>/delete', methods=['POST'])
@admin_required
def delete_course(course_id):
    course = db.session.get(Course, course_id)
    if course is None:
        return redirect(url_for('routes.admin'))

    db.session.query(Enrollment).filter_by(course_id=course.id).delete()
    db.session.delete(course)
    db.session.commit()
    return redirect(url_for('routes.admin'))


@bp.route('/admin/courses/<int:course_id>/edit', methods=['GET', 'POST'])
@admin_required
def edit_course(course_id):
    course = db.session.get(Course, course_id)
    if course is None:
        return redirect(url_for('routes.admin'))

    form = AddCourse(obj=course, data={'tittle': course.title, 'desc': course.description})
    form.submit.label.text = 'Save Changes'
    if form.validate_on_submit():
        course.title = form.tittle.data
        course.duration = form.duration.data
        course.fee = form.fee.data
        course.description = form.desc.data
        db.session.commit()
        return redirect(url_for('routes.admin'))

    return render_template('admin/edit_course.html', form=form, course=course)


@bp.route('/student-login', methods=['GET', 'POST'])
def student_login() :
    form = StudentLoginFrom()
    if form.validate_on_submit():
        student = db.session.scalar(
            db.select(Student).where(Student.email == form.email.data)
        )
        if student and check_password_hash(student.password_hash, form.password.data):
            session.clear()
            session['student_id'] = student.id
            return redirect(url_for('routes.dashboard'))
        form.password.errors.append('Invalid email or password.')
    return render_template('student/auth/login.html', form = form)

@bp.route('/student-logout', methods=['POST'])
@student_required
def student_logout():
    session.clear()
    return redirect(url_for('routes.student_login'))


@bp.route('/admin-login', methods=['GET', 'POST'])
def admin_login():
    if session.get('admin_id'):
        return redirect(url_for('routes.admin'))

    form = AdminLoginFrom()
    if form.validate_on_submit():
        admin = db.session.scalar(
            db.select(Admin).where(Admin.email == form.email.data)
        )
        if admin and check_password_hash(admin.password_hash, form.password.data):
            session.clear()
            session['admin_id'] = admin.id
            return redirect(url_for('routes.admin'))
        form.password.errors.append('Invalid email or password.')

    return render_template('admin/login.html', form=form)


@bp.route('/admin-logout', methods=['POST'])
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for('routes.admin_login'))


@bp.route('/student-register', methods=['GET', 'POST'])
def student_register():
    form = RegisterationFrom()
    courses = db.session.scalars(db.select(Course).order_by(Course.id)).all()
    form.course_id.choices = [
        (course.id, f"{course.title} — Rs {course.fee:,.0f} ({course.duration})")
        for course in courses
    ]

    if request_course_id := request.args.get('course_id', type=int):
        form.course_id.data = request_course_id

    if form.validate_on_submit():
        existing_student = db.session.scalar(
            db.select(Student).where(Student.email == form.email.data)
        )
        if existing_student:
            if not check_password_hash(existing_student.password_hash, form.password.data):
                form.password.errors.append('An account with this email already exists. Use the correct password.')
                existing_student = None
            else:
                student = existing_student
        else:
            student = Student(
                name=form.name.data,
                email=form.email.data,
                password_hash=generate_password_hash(form.password.data),
            )
            db.session.add(student)
            db.session.flush()

        if existing_student is not None or 'student' in locals():
            course = db.session.get(Course, form.course_id.data)
            if course is None:
                form.course_id.errors.append('Please select a valid course.')
            else:
                existing_enrollment = db.session.scalar(
                    db.select(Enrollment).where(
                        Enrollment.student_id == student.id,
                        Enrollment.course_id == course.id,
                    )
                )
                if existing_enrollment:
                    form.course_id.errors.append('You are already enrolled in this course.')
                else:
                    db.session.add(
                        Enrollment(
                            student_id=student.id,
                            course_id=course.id,
                            fee_amount=course.fee,
                        )
                    )
                    db.session.commit()
                    session.clear()
                    session['student_id'] = student.id
                    return redirect(url_for('routes.dashboard'))

    return render_template('student/auth/register.html', form=form)

@bp.route('/add-course', methods=['GET', 'POST'])
@admin_required
def add_course () :
    form = AddCourse()
    if form.validate_on_submit() :
        new_course = Course(
            title = form.tittle.data,
            duration = form.duration.data,
            fee = form.fee.data,
            description = form.desc.data,
        )  
        db.session.add(new_course)
        db.session.commit()
        return redirect(url_for('routes.admin'))
    return render_template('/admin/add_course.html', form = form)

