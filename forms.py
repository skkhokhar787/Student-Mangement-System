from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, TextAreaField, PasswordField, IntegerField, SelectField
from wtforms.validators import DataRequired, Email, Length, EqualTo, Optional

class RegisterationFrom(FlaskForm):
    name = StringField('Name', validators=[DataRequired()])
    email = StringField('Email', validators=[DataRequired(), Email(message= 'invalid email')])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    confirm_password = PasswordField('Confirm Password', validators=[DataRequired(), EqualTo('password', message = 'password is not matched')])
    course_id = SelectField('Select Course', coerce=int, validators=[DataRequired()])
    submit = SubmitField('Complete Enrollment')

class StudentLoginFrom(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email(message= 'invalid email')])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    submit = SubmitField('Login')

class AdminLoginFrom(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email(message= 'invalid email')])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=6)])
    submit = SubmitField('Login')

class AddCourse(FlaskForm):
    tittle = StringField('Course Title', validators=[DataRequired(), Length(min=3, max=100)])
    duration = StringField('Duration', validators=[DataRequired()])
    fee = IntegerField('Course Fee (RS)', validators=[DataRequired()])
    desc = TextAreaField('Course Description',validators=[Optional()])
    submit = SubmitField('Publish Course')