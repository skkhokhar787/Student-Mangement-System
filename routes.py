from functools import wraps

from email_validator import EmailNotValidError, validate_email
from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from extensions import db
from forms import AddCourse, AdminLoginFrom, RegisterationFrom, StudentLoginFrom
from models import Admin, Course, Enrollment, Student

bp = Blueprint("routes", __name__)  


def _api_error(message, status, code, fields=None):
    error = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    return jsonify(error=error), status


def _api_payload():
    if not request.is_json:
        return None, _api_error(
            "Content-Type must be application/json.",
            415,
            "unsupported_media_type",
        )
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return None, _api_error("A JSON object is required.", 400, "invalid_json")
    return payload, None


def _course_json(course):
    return {
        "id": course.id,
        "title": course.title,
        "duration": course.duration,
        "fee": course.fee,
        "description": course.description,
    }


def _student_json(student):
    return {"id": student.id, "name": student.name, "email": student.email}


def _enrollment_json(enrollment, include_student=False):
    result = {
        "id": enrollment.id,
        "student_id": enrollment.student_id,
        "course_id": enrollment.course_id,
        "fee_amount": enrollment.fee_amount,
        "fee_status": enrollment.fee_status,
        "enrolled_at": enrollment.enrolled_at.isoformat(),
        "course": _course_json(enrollment.course),
    }
    if include_student:
        result["student"] = _student_json(enrollment.student)
    return result


def api_student_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("student_id"):
            return _api_error("Student authentication is required.", 401, "unauthorized")
        return view(*args, **kwargs)
    return wrapped_view


def api_admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("admin_id"):
            return _api_error("Admin authentication is required.", 401, "unauthorized")
        return view(*args, **kwargs)
    return wrapped_view


@bp.get("/api/courses")
def api_courses():
    courses = db.session.scalars(db.select(Course).order_by(Course.id)).all()
    return jsonify(courses=[_course_json(course) for course in courses])


@bp.get("/api/courses/<int:course_id>")
def api_course(course_id):
    course = db.session.get(Course, course_id)
    if course is None:
        return _api_error("Course not found.", 404, "not_found")
    return jsonify(course=_course_json(course))


@bp.post("/api/student/register")
def api_student_register():
    payload, error = _api_payload()
    if error:
        return error

    errors = {}
    name = payload.get("name")
    email = payload.get("email")
    password = payload.get("password")
    confirm_password = payload.get("confirm_password")
    course_id = payload.get("course_id")

    if not isinstance(name, str) or not name.strip():
        errors["name"] = "Name is required."
    if not isinstance(email, str):
        errors["email"] = "A valid email is required."
    else:
        email = email.strip()
        try:
            email = validate_email(email, check_deliverability=False).normalized
        except EmailNotValidError:
            errors["email"] = "A valid email is required."
    if not isinstance(password, str) or len(password) < 6:
        errors["password"] = "Password must be at least 6 characters."
    if confirm_password != password:
        errors["confirm_password"] = "Passwords do not match."
    if isinstance(course_id, bool) or not isinstance(course_id, int):
        errors["course_id"] = "A valid course_id is required."
    if errors:
        return _api_error("Please correct the supplied fields.", 400, "validation_error", errors)

    course = db.session.get(Course, course_id)
    if course is None:
        return _api_error("Course not found.", 404, "not_found", {"course_id": "Select a valid course."})

    student = db.session.scalar(db.select(Student).where(Student.email == email))
    created_student = student is None
    if student and not check_password_hash(student.password_hash, password):
        return _api_error(
            "An account with this email already exists.",
            409,
            "email_exists",
            {"email": "Use the correct password for this account."},
        )
    if student is None:
        student = Student(
            name=name.strip(),
            email=email,
            password_hash=generate_password_hash(password),
        )
        db.session.add(student)
        db.session.flush()

    existing_enrollment = db.session.scalar(
        db.select(Enrollment).where(
            Enrollment.student_id == student.id,
            Enrollment.course_id == course.id,
        )
    )
    if existing_enrollment:
        if created_student:
            db.session.rollback()
        return _api_error("Already enrolled in this course.", 409, "already_enrolled")

    enrollment = Enrollment(
        student_id=student.id,
        course_id=course.id,
        fee_amount=course.fee,
    )
    db.session.add(enrollment)
    db.session.commit()
    session.clear()
    session["student_id"] = student.id
    return jsonify(
        message="Registration successful.",
        student=_student_json(student),
        enrollment=_enrollment_json(enrollment),
    ), 201


@bp.post("/api/student/login")
def api_student_login():
    payload, error = _api_payload()
    if error:
        return error
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return _api_error(
            "Email and password are required.",
            400,
            "validation_error",
            {"email": "Email is required.", "password": "Password is required."},
        )
    student = db.session.scalar(
        db.select(Student).where(Student.email == email.strip())
    )
    if student is None or not check_password_hash(student.password_hash, password):
        return _api_error("Invalid email or password.", 401, "invalid_credentials")
    session.clear()
    session["student_id"] = student.id
    return jsonify(message="Login successful.", student=_student_json(student))


@bp.post("/api/student/logout")
@api_student_required
def api_student_logout():
    session.clear()
    return jsonify(message="Logout successful.")


@bp.get("/api/student/dashboard")
@api_student_required
def api_student_dashboard():
    student = db.session.get(Student, session["student_id"])
    if student is None:
        session.pop("student_id", None)
        return _api_error("Student account not found.", 401, "unauthorized")
    enrollments = db.session.scalars(
        db.select(Enrollment)
        .where(Enrollment.student_id == student.id)
        .order_by(Enrollment.enrolled_at.desc())
    ).all()
    return jsonify(
        student=_student_json(student),
        enrollments=[_enrollment_json(enrollment) for enrollment in enrollments],
        total_fee=sum(enrollment.fee_amount for enrollment in enrollments),
        latest_enrollment=(
            _enrollment_json(enrollments[0]) if enrollments else None
        ),
    )


@bp.post("/api/admin/login")
def api_admin_login():
    payload, error = _api_payload()
    if error:
        return error
    email = payload.get("email")
    password = payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        return _api_error(
            "Email and password are required.",
            400,
            "validation_error",
            {"email": "Email is required.", "password": "Password is required."},
        )
    admin = db.session.scalar(db.select(Admin).where(Admin.email == email.strip()))
    if admin is None or not check_password_hash(admin.password_hash, password):
        return _api_error("Invalid email or password.", 401, "invalid_credentials")
    session.clear()
    session["admin_id"] = admin.id
    return jsonify(message="Login successful.", admin=_student_json(admin))


@bp.post("/api/admin/logout")
@api_admin_required
def api_admin_logout():
    session.clear()
    return jsonify(message="Logout successful.")


@bp.get("/api/admin/dashboard")
@api_admin_required
def api_admin_dashboard():
    courses = db.session.scalars(db.select(Course).order_by(Course.id)).all()
    enrollments = db.session.scalars(
        db.select(Enrollment).order_by(Enrollment.enrolled_at.desc())
    ).all()
    return jsonify(
        courses=[_course_json(course) for course in courses],
        enrollments=[
            _enrollment_json(enrollment, include_student=True)
            for enrollment in enrollments
        ],
        collected_fees=sum(
            enrollment.fee_amount
            for enrollment in enrollments
            if enrollment.fee_status == "Paid"
        ),
        pending_fees=sum(
            enrollment.fee_amount
            for enrollment in enrollments
            if enrollment.fee_status != "Paid"
        ),
    )


@bp.post("/api/admin/courses")
@api_admin_required
def api_create_course():
    payload, error = _api_payload()
    if error:
        return error
    title = payload.get("title")
    duration = payload.get("duration")
    fee = payload.get("fee")
    description = payload.get("description")
    errors = {}
    if not isinstance(title, str) or not 3 <= len(title.strip()) <= 100:
        errors["title"] = "Title must be between 3 and 100 characters."
    if not isinstance(duration, str) or not duration.strip():
        errors["duration"] = "Duration is required."
    if isinstance(fee, bool) or not isinstance(fee, int):
        errors["fee"] = "Fee must be an integer."
    if description is not None and not isinstance(description, str):
        errors["description"] = "Description must be a string or null."
    if errors:
        return _api_error("Please correct the supplied fields.", 400, "validation_error", errors)

    course = Course(
        title=title.strip(),
        duration=duration.strip(),
        fee=fee,
        description=description,
    )
    db.session.add(course)
    db.session.commit()
    return jsonify(message="Course created.", course=_course_json(course)), 201


@bp.route("/api/admin/courses/<int:course_id>", methods=["PUT", "PATCH"])
@api_admin_required
def api_update_course(course_id):
    payload, error = _api_payload()
    if error:
        return error
    course = db.session.get(Course, course_id)
    if course is None:
        return _api_error("Course not found.", 404, "not_found")

    fields = {
        "title": ("title", str),
        "duration": ("duration", str),
        "fee": ("fee", int),
        "description": ("description", str),
    }
    errors = {}
    if request.method == "PUT":
        for field in ("title", "duration", "fee"):
            if field not in payload:
                errors[field] = f"{field.capitalize()} is required."
    for field, (_, expected_type) in fields.items():
        if field not in payload:
            continue
        value = payload[field]
        if field == "description" and value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, expected_type):
            errors[field] = f"{field.capitalize()} has an invalid value."
        elif field == "title" and not 3 <= len(value.strip()) <= 100:
            errors[field] = "Title must be between 3 and 100 characters."
        elif field == "duration" and not value.strip():
            errors[field] = "Duration is required."
    if errors:
        return _api_error("Please correct the supplied fields.", 400, "validation_error", errors)

    if "title" in payload:
        course.title = payload["title"].strip()
    if "duration" in payload:
        course.duration = payload["duration"].strip()
    if "fee" in payload:
        course.fee = payload["fee"]
    if "description" in payload:
        course.description = payload["description"]
    db.session.commit()
    return jsonify(message="Course updated.", course=_course_json(course))


@bp.delete("/api/admin/courses/<int:course_id>")
@api_admin_required
def api_delete_course(course_id):
    course = db.session.get(Course, course_id)
    if course is None:
        return _api_error("Course not found.", 404, "not_found")
    db.session.query(Enrollment).filter_by(course_id=course.id).delete()
    db.session.delete(course)
    db.session.commit()
    return jsonify(message="Course deleted.", course_id=course_id)


@bp.delete("/api/admin/students/<int:student_id>")
@api_admin_required
def api_delete_student(student_id):
    student = db.session.get(Student, student_id)
    if student is None:
        return _api_error("Student not found.", 404, "not_found")
    db.session.query(Enrollment).filter_by(student_id=student.id).delete()
    db.session.delete(student)
    db.session.commit()
    return jsonify(message="Student deleted.", student_id=student_id)


@bp.patch("/api/admin/enrollments/<int:enrollment_id>/fee")
@api_admin_required
def api_update_enrollment_fee(enrollment_id):
    payload, error = _api_payload()
    if error:
        return error
    fee_status = payload.get("fee_status")
    if fee_status not in ("Paid", "Pending"):
        return _api_error(
            "fee_status must be 'Paid' or 'Pending'.",
            400,
            "validation_error",
            {"fee_status": "Choose Paid or Pending."},
        )
    enrollment = db.session.get(Enrollment, enrollment_id)
    if enrollment is None:
        return _api_error("Enrollment not found.", 404, "not_found")
    enrollment.fee_status = fee_status
    db.session.commit()
    return jsonify(
        message="Fee status updated.",
        enrollment=_enrollment_json(enrollment, include_student=True),
    )


@bp.post("/api/admin/enrollments/<int:enrollment_id>/toggle-fee")
@api_admin_required
def api_toggle_enrollment_fee(enrollment_id):
    enrollment = db.session.get(Enrollment, enrollment_id)
    if enrollment is None:
        return _api_error("Enrollment not found.", 404, "not_found")
    enrollment.fee_status = (
        "Paid" if enrollment.fee_status != "Paid" else "Pending"
    )
    db.session.commit()
    return jsonify(
        message="Fee status toggled.",
        enrollment=_enrollment_json(enrollment, include_student=True),
    )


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

