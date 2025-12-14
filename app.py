"""
Private Hospital Clinic Web App
Main Flask application with SQLAlchemy ORM
"""

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hospital_clinic.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ============================================================================
# DATABASE MODELS
# ============================================================================

class Branch(db.Model):
    """Hospital branch/department"""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    description = db.Column(db.Text)
    location = db.Column(db.String(255))
    phone = db.Column(db.String(20))
    email = db.Column(db.String(120))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    doctors = db.relationship('Doctor', backref='branch', lazy=True, cascade='all, delete-orphan')


class User(db.Model):
    """User model for patients, doctors, and admins"""
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(20), default='patient')  # patient, doctor, admin1, admin2
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    is_active = db.Column(db.Boolean, default=True)
    
    # Relationships
    patients = db.relationship('Patient', backref='user', lazy=True, cascade='all, delete-orphan')
    doctors = db.relationship('Doctor', backref='user', lazy=True, cascade='all, delete-orphan')
    tokens = db.relationship('Token', backref='assigned_to', lazy=True, cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Doctor(db.Model):
    """Doctor profile"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    branch_id = db.Column(db.Integer, db.ForeignKey('branch.id'), nullable=False)
    specialization = db.Column(db.String(120), nullable=False)
    license_number = db.Column(db.String(80), unique=True, nullable=False)
    availability = db.Column(db.String(200))  # e.g., "Monday-Friday 9AM-5PM"
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    patients = db.relationship('Patient', secondary='doctor_patient', backref='doctors')


class Patient(db.Model):
    """Patient profile"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    age = db.Column(db.Integer)
    gender = db.Column(db.String(20))  # Male, Female, Other
    address = db.Column(db.String(255))
    medical_history = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    tokens = db.relationship('Token', backref='patient', lazy=True, cascade='all, delete-orphan')


class Token(db.Model):
    """Appointment token for patients"""
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    assigned_to_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)  # admin2
    appointment_date = db.Column(db.String(20), nullable=False)  # e.g., "2025-12-15"
    appointment_time = db.Column(db.String(10), nullable=False)  # e.g., "10:30"
    token_number = db.Column(db.String(20), unique=True, nullable=False)
    status = db.Column(db.String(20), default='issued')  # issued, used, cancelled
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    payment = db.relationship('Payment', backref='token', lazy=True, cascade='all, delete-orphan', uselist=False)


class Payment(db.Model):
    """Payment record for appointments"""
    id = db.Column(db.Integer, primary_key=True)
    token_id = db.Column(db.Integer, db.ForeignKey('token.id'), nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    amount = db.Column(db.Float, nullable=False)
    payment_method = db.Column(db.String(50), nullable=False)  # cash, card, upi, online
    payment_date = db.Column(db.DateTime, default=datetime.utcnow)
    status = db.Column(db.String(20), default='pending')  # pending, completed, failed
    transaction_id = db.Column(db.String(50), unique=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# Association table for Doctor-Patient relationship
doctor_patient = db.Table('doctor_patient',
    db.Column('doctor_id', db.Integer, db.ForeignKey('doctor.id')),
    db.Column('patient_id', db.Integer, db.ForeignKey('patient.id'))
)


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def login_required(f):
    """Decorator to check if user is logged in"""
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in first.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function


def role_required(*roles):
    """Decorator to check user role"""
    from functools import wraps
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if 'user_id' not in session:
                flash('Please log in first.', 'warning')
                return redirect(url_for('login'))
            user = User.query.get(session['user_id'])
            if user.role not in roles:
                flash('Access denied. Insufficient permissions.', 'danger')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def seed_database():
    """Seed database with default accounts if empty"""
    if User.query.count() == 0:
        # Create default branches
        cardiology = Branch(
            name='Cardiology',
            description='Heart and cardiovascular diseases',
            location='Building A, 2nd Floor',
            phone='555-1100',
            email='cardiology@hospital.com'
        )
        db.session.add(cardiology)
        
        neurology = Branch(
            name='Neurology',
            description='Brain and nervous system disorders',
            location='Building B, 3rd Floor',
            phone='555-1200',
            email='neurology@hospital.com'
        )
        db.session.add(neurology)
        
        orthopedic = Branch(
            name='Orthopedic',
            description='Bones, joints and related injuries',
            location='Building C, 1st Floor',
            phone='555-1300',
            email='orthopedic@hospital.com'
        )
        db.session.add(orthopedic)
        
        db.session.commit()
        
        # Admin1
        admin1 = User(
            username='admin1',
            email='admin1@clinic.com',
            full_name='Admin One (Doctors Manager)',
            role='admin1',
            phone='555-0001'
        )
        admin1.set_password('admin1pass')
        db.session.add(admin1)
        
        # Admin2
        admin2 = User(
            username='admin2',
            email='admin2@clinic.com',
            full_name='Admin Two (Patients & Tokens)',
            role='admin2',
            phone='555-0002'
        )
        admin2.set_password('admin2pass')
        db.session.add(admin2)
        
        # Sample Patient
        patient = User(
            username='patient1',
            email='patient1@example.com',
            full_name='John Doe',
            role='patient',
            phone='555-1001'
        )
        patient.set_password('patientpass')
        db.session.add(patient)
        
        # Sample Doctor
        doctor_user = User(
            username='doctor1',
            email='doctor1@clinic.com',
            full_name='Dr. Jane Smith',
            role='doctor',
            phone='555-2001'
        )
        doctor_user.set_password('doctorpass')
        db.session.add(doctor_user)
        
        db.session.commit()
        
        # Add doctor profile with branch
        doctor = Doctor(
            user_id=doctor_user.id,
            branch_id=cardiology.id,
            specialization='Cardiologist',
            license_number='MED-2025-001',
            availability='Monday-Friday 9AM-5PM'
        )
        db.session.add(doctor)
        
        # Add patient profile
        pat = Patient(
            user_id=patient.id,
            age=30,
            gender='Male',
            address='123 Main St, City',
            medical_history='None'
        )
        db.session.add(pat)
        
        db.session.commit()


# ============================================================================
# ROUTES - PUBLIC
# ============================================================================

@app.route('/')
def index():
    """Interactive landing page"""
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    """User registration"""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        full_name = request.form.get('full_name', '').strip()
        phone = request.form.get('phone', '').strip()
        
        if not all([username, email, password, full_name]):
            flash('All fields are required.', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already exists.', 'danger')
            return redirect(url_for('register'))
        
        user = User(
            username=username,
            email=email,
            full_name=full_name,
            phone=phone,
            role='patient'  # Default role
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        # Note: Patient profile is created only after payment is completed
        
        flash('Registration successful! Please log in to book an appointment.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login"""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        user = User.query.filter_by(username=username).first()
        if not user or not user.check_password(password):
            flash('Invalid username or password.', 'danger')
            return redirect(url_for('login'))
        
        if not user.is_active:
            flash('Account is inactive.', 'danger')
            return redirect(url_for('login'))
        
        session['user_id'] = user.id
        session['username'] = user.username
        session['role'] = user.role
        
        flash(f'Welcome {user.full_name}!', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('login.html')


@app.route('/logout')
def logout():
    """User logout"""
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('index'))


# ============================================================================
# ROUTES - AUTHENTICATED
# ============================================================================

@app.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard (role-based)"""
    user = User.query.get(session['user_id'])
    return render_template('dashboard.html', user=user)


# ============================================================================
# ROUTES - ADMIN1 (Doctor Manager)
# ============================================================================

@app.route('/admin1/branches', methods=['GET', 'POST'])
@role_required('admin1')
def manage_branches():
    """Admin1: Add and view branches"""
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        description = request.form.get('description', '').strip()
        location = request.form.get('location', '').strip()
        phone = request.form.get('phone', '').strip()
        email = request.form.get('email', '').strip()
        
        if not name:
            flash('Branch name is required.', 'danger')
            return redirect(url_for('manage_branches'))
        
        if Branch.query.filter_by(name=name).first():
            flash('Branch already exists.', 'danger')
            return redirect(url_for('manage_branches'))
        
        branch = Branch(
            name=name,
            description=description,
            location=location,
            phone=phone,
            email=email
        )
        db.session.add(branch)
        db.session.commit()
        
        flash(f'Branch {name} added successfully!', 'success')
        return redirect(url_for('manage_branches'))
    
    branches = Branch.query.all()
    return render_template('admin1_branches.html', branches=branches)


@app.route('/admin1/branches/<int:branch_id>/delete', methods=['POST'])
@role_required('admin1')
def delete_branch(branch_id):
    """Admin1: Delete a branch"""
    branch = Branch.query.get_or_404(branch_id)
    
    # Check if branch has doctors
    if branch.doctors:
        flash('Cannot delete branch with assigned doctors.', 'danger')
        return redirect(url_for('manage_branches'))
    
    db.session.delete(branch)
    db.session.commit()
    flash('Branch deleted.', 'success')
    return redirect(url_for('manage_branches'))


@app.route('/admin1/doctors', methods=['GET', 'POST'])
@role_required('admin1')
def manage_doctors():
    """Admin1: Add and view doctors"""
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        phone = request.form.get('phone', '').strip()
        branch_id = request.form.get('branch_id', '').strip()
        specialization = request.form.get('specialization', '').strip()
        license_number = request.form.get('license_number', '').strip()
        availability = request.form.get('availability', '').strip()
        
        if not all([full_name, email, password, branch_id, specialization, license_number]):
            flash('Missing required fields.', 'danger')
            return redirect(url_for('manage_doctors'))
        
        # Verify branch exists
        branch = Branch.query.get_or_404(int(branch_id))
        
        # Create user account
        username = email.split('@')[0]
        if User.query.filter_by(username=username).first():
            username = f"dr_{email.split('@')[0]}"
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('manage_doctors'))
        
        user = User(
            username=username,
            email=email,
            full_name=full_name,
            phone=phone,
            role='doctor'
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        # Create doctor profile
        doctor = Doctor(
            user_id=user.id,
            branch_id=int(branch_id),
            specialization=specialization,
            license_number=license_number,
            availability=availability
        )
        db.session.add(doctor)
        db.session.commit()
        
        flash(f'Doctor {full_name} added successfully!', 'success')
        return redirect(url_for('manage_doctors'))
    
    doctors = Doctor.query.all()
    branches = Branch.query.all()
    return render_template('admin1_doctors.html', doctors=doctors, branches=branches)


@app.route('/admin1/doctors/<int:doctor_id>/delete', methods=['POST'])
@role_required('admin1')
def delete_doctor(doctor_id):
    """Admin1: Delete a doctor"""
    doctor = Doctor.query.get_or_404(doctor_id)
    user = doctor.user
    db.session.delete(doctor)
    db.session.delete(user)
    db.session.commit()
    flash(f'Doctor deleted.', 'success')
    return redirect(url_for('manage_doctors'))


@app.route('/admin2/patients/<int:patient_id>/delete', methods=['POST'])
@role_required('admin2')
def delete_patient(patient_id):
    """Admin2: Delete a patient"""
    patient = Patient.query.get_or_404(patient_id)
    user = patient.user
    # Delete all tokens associated with this patient
    Token.query.filter_by(patient_id=patient.id).delete()
    db.session.delete(patient)
    db.session.delete(user)
    db.session.commit()
    flash(f'Patient deleted.', 'success')
    return redirect(url_for('manage_patients'))


@app.route('/admin2/patients/bulk-delete', methods=['POST'])
@role_required('admin2')
def bulk_delete_patients():
    """Admin2: Delete multiple patients at once"""
    import json
    
    try:
        data = request.get_json()
        patient_ids = data.get('patient_ids', [])
        
        if not patient_ids:
            return jsonify({'success': False, 'message': 'No patients selected'}), 400
        
        deleted_count = 0
        for patient_id in patient_ids:
            try:
                patient = Patient.query.get(int(patient_id))
                if patient:
                    user = patient.user
                    # Delete all tokens associated with this patient
                    Token.query.filter_by(patient_id=patient.id).delete()
                    db.session.delete(patient)
                    db.session.delete(user)
                    deleted_count += 1
            except Exception as e:
                continue
        
        db.session.commit()
        
        flash(f'{deleted_count} patient(s) deleted successfully.', 'success')
        return jsonify({'success': True, 'message': f'{deleted_count} patients deleted'}), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'success': False, 'message': str(e)}), 500


# ============================================================================
# ROUTES - ADMIN2 (Patient & Token Manager)
# ============================================================================

@app.route('/admin2/patients', methods=['GET', 'POST'])
@role_required('admin2')
def manage_patients():
    """Admin2: Add and view patients"""
    if request.method == 'POST':
        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        phone = request.form.get('phone', '').strip()
        age = request.form.get('age', '').strip()
        gender = request.form.get('gender', '')
        address = request.form.get('address', '').strip()
        medical_history = request.form.get('medical_history', '').strip()
        doctor_id = request.form.get('doctor_id', '').strip()
        payment_method = request.form.get('payment_method', '').strip()
        consultation_fee = request.form.get('consultation_fee', '').strip()
        payment_status = request.form.get('payment_status', 'pending').strip()
        transaction_id = request.form.get('transaction_id', '').strip()
        payment_notes = request.form.get('payment_notes', '').strip()
        
        if not all([full_name, email, password]):
            flash('Missing required fields.', 'danger')
            return redirect(url_for('manage_patients'))
        
        # Validate payment fields if provided
        if payment_method and not consultation_fee:
            flash('Consultation fee is required when payment method is selected.', 'danger')
            return redirect(url_for('manage_patients'))
        
        if consultation_fee:
            try:
                consultation_fee = float(consultation_fee)
                if consultation_fee < 0:
                    raise ValueError("Fee cannot be negative")
            except ValueError:
                flash('Invalid consultation fee. Please enter a valid number.', 'danger')
                return redirect(url_for('manage_patients'))
        
        # Create user account
        username = email.split('@')[0]
        if User.query.filter_by(username=username).first():
            username = f"pat_{email.split('@')[0]}"
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists.', 'danger')
            return redirect(url_for('manage_patients'))
        
        user = User(
            username=username,
            email=email,
            full_name=full_name,
            phone=phone,
            role='patient'
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        # Create patient profile
        patient = Patient(
            user_id=user.id,
            age=int(age) if age else None,
            gender=gender,
            address=address,
            medical_history=medical_history
        )
        db.session.add(patient)
        db.session.commit()
        
        # Assign doctor if selected
        if doctor_id:
            doctor = Doctor.query.get_or_404(int(doctor_id))
            if patient not in doctor.patients:
                doctor.patients.append(patient)
            
            # Auto-generate token for patient with assigned doctor
            token_count = Token.query.count() + 1
            token_number = f"AUTO-{token_count:04d}"
            
            # Create notes with payment method if provided
            notes = 'Auto-generated token on patient creation'
            if payment_method:
                notes += f' | Payment Method: {payment_method.title()}'
            
            token = Token(
                patient_id=patient.id,
                assigned_to_user_id=doctor.user_id,
                appointment_date='',
                appointment_time='',
                token_number=token_number,
                status='issued',
                notes=notes
            )
            db.session.add(token)
            db.session.commit()
            
            # Create payment record if payment method and fee provided
            if payment_method and consultation_fee:
                import uuid
                txn_id = transaction_id if transaction_id else f"TXN-{uuid.uuid4().hex[:12].upper()}"
                
                payment = Payment(
                    token_id=token.id,
                    patient_id=patient.id,
                    amount=consultation_fee,
                    payment_method=payment_method,
                    transaction_id=txn_id,
                    status=payment_status
                )
                db.session.add(payment)
                db.session.commit()
                
                flash(f'Patient {full_name} added with token {token_number} and payment recorded!', 'success')
            else:
                flash(f'Patient {full_name} added successfully with token {token_number}!', 'success')
        else:
            flash(f'Patient {full_name} added successfully!', 'success')
        
        return redirect(url_for('manage_patients'))
    
    # Show only patients who have completed at least one payment
    patients = db.session.query(Patient).join(Payment).distinct(Patient.id).all()
    doctors = Doctor.query.all()
    return render_template('admin2_patients.html', patients=patients, doctors=doctors)


@app.route('/admin2/tokens', methods=['GET', 'POST'])
@role_required('admin2')
def manage_tokens():
    """Admin2: Mark patient arrival"""
    tokens = Token.query.all()
    return render_template('admin2_tokens.html', tokens=tokens)


@app.route('/admin2/token/<int:token_id>/mark-arrival', methods=['POST'])
@role_required('admin2')
def mark_patient_arrival(token_id):
    """Admin2: Mark patient as arrived"""
    token = Token.query.get_or_404(token_id)
    
    # Change status to indicate patient has arrived
    token.status = 'used'
    db.session.commit()
    
    flash(f'Patient marked as arrived for token {token.token_number}!', 'success')
    return redirect(url_for('manage_tokens'))


@app.route('/admin2/token/<int:token_id>/delete', methods=['POST'])
@role_required('admin2')
def delete_token(token_id):
    """Admin2: Delete a token (typically after patient has been attended)"""
    token = Token.query.get_or_404(token_id)
    token_number = token.token_number
    
    # Delete the token
    db.session.delete(token)
    db.session.commit()
    
    flash(f'Token {token_number} has been deleted.', 'success')
    return redirect(url_for('manage_tokens'))


# ============================================================================
# ROUTES - PATIENT
# ============================================================================

@app.route('/patient/tokens')
@role_required('patient')
def view_tokens():
    """Patient: View assigned appointment tokens"""
    user = User.query.get(session['user_id'])
    patient = Patient.query.filter_by(user_id=user.id).first()
    tokens = Token.query.filter_by(patient_id=patient.id).all() if patient else []
    return render_template('patient_tokens.html', tokens=tokens)


@app.route('/patient/book-appointment', methods=['GET', 'POST'])
@role_required('patient')
def book_appointment():
    """Patient: Book appointment with doctor"""
    user = User.query.get(session['user_id'])
    patient = Patient.query.filter_by(user_id=user.id).first()
    
    # Create patient profile if not exists (created on first booking attempt)
    if not patient:
        patient = Patient(user_id=user.id)
        db.session.add(patient)
        db.session.commit()
    
    if request.method == 'POST':
        branch_id = request.form.get('branch_id', '').strip()
        doctor_id = request.form.get('doctor_id', '').strip()
        appointment_date = request.form.get('appointment_date', '').strip()
        appointment_time = request.form.get('appointment_time', '').strip()
        reason = request.form.get('reason', '').strip()
        
        if not all([branch_id, doctor_id, appointment_date, appointment_time]):
            flash('Please fill in all required fields.', 'danger')
            return redirect(url_for('book_appointment'))
        
        doctor = Doctor.query.get_or_404(int(doctor_id))
        
        # Add patient to doctor if not already assigned
        if patient not in doctor.patients:
            doctor.patients.append(patient)
        
        # Generate token number
        token_count = Token.query.count() + 1
        token_number = f"BOOK-{token_count:04d}"
        
        # Create token
        token = Token(
            patient_id=patient.id,
            assigned_to_user_id=doctor.user_id,
            appointment_date=appointment_date,
            appointment_time=appointment_time,
            token_number=token_number,
            notes=reason,
            status='issued'
        )
        db.session.add(token)
        db.session.commit()
        
        # Store token details in session for display
        session['booking_success'] = {
            'token_number': token_number,
            'doctor_name': doctor.user.full_name,
            'doctor_spec': doctor.specialization,
            'appointment_date': appointment_date,
            'appointment_time': appointment_time,
            'token_id': token.id
        }
        return redirect(url_for('booking_confirmation'))
    
    branches = Branch.query.all()
    return render_template('patient_book_appointment.html', branches=branches, patient=patient)


@app.route('/patient/payment/<int:token_id>', methods=['GET', 'POST'])
@role_required('patient')
def make_payment(token_id):
    """Patient: Make payment for appointment"""
    token = Token.query.get_or_404(token_id)
    user = User.query.get(session['user_id'])
    patient = Patient.query.filter_by(user_id=user.id).first()
    
    # Check if payment already exists
    existing_payment = Payment.query.filter_by(token_id=token_id).first()
    if existing_payment:
        flash('Payment already processed for this appointment.', 'info')
        return redirect(url_for('view_tokens'))
    
    if request.method == 'POST':
        amount = request.form.get('amount', '').strip()
        payment_method = request.form.get('payment_method', '').strip()
        
        if not all([amount, payment_method]):
            flash('Please fill in all fields.', 'danger')
            return redirect(url_for('make_payment', token_id=token_id))
        
        try:
            amount = float(amount)
            if amount <= 0:
                raise ValueError("Amount must be positive")
        except ValueError:
            flash('Invalid amount. Please enter a valid number.', 'danger')
            return redirect(url_for('make_payment', token_id=token_id))
        
        # Generate transaction ID
        import uuid
        transaction_id = f"TXN-{uuid.uuid4().hex[:12].upper()}"
        
        # Create patient profile if not exists (created on first payment)
        patient = Patient.query.filter_by(user_id=user.id).first()
        if not patient:
            patient = Patient(user_id=user.id)
            db.session.add(patient)
            db.session.commit()
        
        # Create payment record
        payment = Payment(
            token_id=token_id,
            patient_id=patient.id,
            amount=amount,
            payment_method=payment_method,
            transaction_id=transaction_id,
            status='completed'
        )
        db.session.add(payment)
        db.session.commit()
        
        # Store payment details in session for slip display
        session['payment_success'] = {
            'payment_id': payment.id,
            'token_number': token.token_number,
            'doctor_name': token.assigned_to.full_name,
            'appointment_date': token.appointment_date,
            'appointment_time': token.appointment_time,
            'amount': amount,
            'payment_method': payment_method,
            'transaction_id': transaction_id,
            'payment_date': payment.payment_date.strftime('%Y-%m-%d %H:%M:%S')
        }
        return redirect(url_for('payment_slip'))
    
    return render_template('payment.html', token=token)


@app.route('/payment-slip')
@login_required
def payment_slip():
    """Display payment slip"""
    if 'payment_success' not in session:
        flash('No payment slip available.', 'warning')
        return redirect(url_for('view_tokens'))
    
    payment_data = session.pop('payment_success')
    return render_template('payment_slip.html', payment=payment_data)


# ============================================================================
# ROUTES - DOCTOR
# ============================================================================

@app.route('/booking-confirmation')
@login_required
def booking_confirmation():
    """Display booking confirmation with token number"""
    if 'booking_success' not in session:
        flash('No booking confirmation available.', 'warning')
        return redirect(url_for('view_tokens'))
    
    booking_data = session.pop('booking_success')
    return render_template('booking_confirmation.html', booking=booking_data)


@app.route('/doctor/patients')
@role_required('doctor')
def view_doctor_patients():
    """Doctor: View assigned patients"""
    user = User.query.get(session['user_id'])
    doctor = Doctor.query.filter_by(user_id=user.id).first()
    patients = doctor.patients if doctor else []
    return render_template('doctor_patients.html', patients=patients)


# ============================================================================
# ERROR HANDLERS
# ============================================================================

@app.errorhandler(404)
def not_found(e):
    return render_template('404.html'), 404


@app.errorhandler(500)
def internal_error(e):
    db.session.rollback()
    return render_template('500.html'), 500


# ============================================================================
# MAIN
# ============================================================================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
        seed_database()
    app.run(debug=True, host='0.0.0.0', port=5000)
