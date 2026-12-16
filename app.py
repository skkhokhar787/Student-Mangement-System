import os
import secrets

from flask import Flask, jsonify, request
from werkzeug.security import generate_password_hash
from werkzeug.exceptions import HTTPException, InternalServerError
from extensions import db
from models import Admin
from routes import bp as routes_bp


app = Flask(__name__)
app.register_blueprint(routes_bp)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///students.db"
db.init_app(app)


@app.errorhandler(HTTPException)
def handle_http_exception(error):
    if request.path.startswith("/api/"):
        return jsonify(
            error={
                "code": error.name.lower().replace(" ", "_"),
                "message": error.description,
            }
        ), error.code
    return error


@app.errorhandler(InternalServerError)
def handle_internal_server_error(error):
    if request.path.startswith("/api/"):
        return jsonify(
            error={
                "code": "internal_server_error",
                "message": "An internal server error occurred.",
            }
        ), 500
    return error


admin_name = os.environ.get("ADMIN_NAME")
admin_email = os.environ.get("ADMIN_EMAIL")
admin_password = os.environ.get("ADMIN_PASSWORD")

if not all((admin_name, admin_email, admin_password)):
    raise RuntimeError(
        "ADMIN_NAME, ADMIN_EMAIL, and ADMIN_PASSWORD must be configured"
    )

with app.app_context():
    db.create_all()
    admin = db.session.scalar(db.select(Admin).where(Admin.email == admin_email))
    if admin is None:
        db.session.add(
            Admin(
                name=admin_name,
                email=admin_email,
                password_hash=generate_password_hash(admin_password),
            )
        )
        db.session.commit()


if __name__ == "__main__":
    app.run(debug=True)
