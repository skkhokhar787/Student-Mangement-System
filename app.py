import os
import secrets

from flask import Flask
from werkzeug.security import generate_password_hash
from extensions import db
from models import Admin
from routes import bp as routes_bp


app = Flask(__name__)
app.register_blueprint(routes_bp)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///students.db"
db.init_app(app)


with app.app_context():
    db.create_all()
    admin = db.session.scalar(db.select(Admin).where(Admin.email == "admin@gmail.com"))
    if admin is None:
        db.session.add(
            Admin(
                name="admin",
                email="admin@gmail.com",
                password_hash=generate_password_hash(
                    os.environ.get("ADMIN_PASSWORD", "admin123")
                ),
            )
        )
        db.session.commit()


if __name__ == "__main__":
    app.run(debug=True)
