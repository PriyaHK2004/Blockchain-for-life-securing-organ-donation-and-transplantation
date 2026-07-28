from flask import Flask, render_template, request, redirect, url_for, flash, session
from web3 import Web3
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import random
import time
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your_secret_key'

# In-memory databases
patients = {}
donors = {}
organ_requests = []
donations = []

# Admin credentials
ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = 'admin123'

# Connect to Ganache
ganache_url = "http://127.0.0.1:7545"
web3 = Web3(Web3.HTTPProvider(ganache_url))

# Load smart contract ABI
with open("OrganChainABI.json") as f:
    contract_abi = json.load(f)

contract_address = web3.to_checksum_address("0x1123d7A28C953D86E3e2b919B1D80bD69108D5cC")
contract = web3.eth.contract(address=contract_address, abi=contract_abi)

# Use Ganache default account
default_account = web3.eth.accounts[0]

# OTP store (username: {'otp': ..., 'expires_at': ...})
otp_store = {}

# Email credentials
SENDER_EMAIL = 'sathyakumar17112022@gmail.com'
EMAIL_PASSWORD = 'ncfplwzacztjnxyp'  # Gmail app password

# Helper functions for OTP and email sending
def generate_otp():
    return str(random.randint(100000, 999999))

def send_otp_email(to_email, otp):
    message = MIMEMultipart("alternative")
    message["Subject"] = "Your OTP for Donor Login"
    message["From"] = SENDER_EMAIL
    message["To"] = to_email

    text = f"""\

Hello,

Your OTP for login is: {otp}

This OTP is valid for 5 minutes.

If you did not request this, please ignore this email.

Thanks,
Organ Donation System
"""
    part = MIMEText(text, "plain")
    message.attach(part)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(SENDER_EMAIL, EMAIL_PASSWORD)
            server.sendmail(SENDER_EMAIL, to_email, message.as_string())
    except Exception as e:
        print(f"Error sending OTP email: {e}")

def send_login_email(to_email):
    message = MIMEMultipart("alternative")
    message["Subject"] = "Donor Login Notification"
    message["From"] = SENDER_EMAIL
    message["To"] = to_email

    text = """\
Hello,

You have successfully logged into the Donor portal.

Thank you,
Organ Donation System
"""
    part = MIMEText(text, "plain")
    message.attach(part)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(SENDER_EMAIL, EMAIL_PASSWORD)
            server.sendmail(SENDER_EMAIL, to_email, message.as_string())
    except Exception as e:
        print(f"Error sending email: {e}")

# New email function: notify donor certificate is available
def send_certificate_email(to_email, donor_name):
    message = MIMEMultipart("alternative")
    message["Subject"] = "Your Organ Donation Certificate is Available"
    message["From"] = SENDER_EMAIL
    message["To"] = to_email

    text = f"""\
Hello {donor_name},

Thank you for your organ donation. Your donation has been accepted and your certificate is now available in your donor dashboard.

Please log in to view and download your certificate.

Thanks,
Organ Donation System
"""
    part = MIMEText(text, "plain")
    message.attach(part)

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(SENDER_EMAIL, EMAIL_PASSWORD)
            server.sendmail(SENDER_EMAIL, to_email, message.as_string())
    except Exception as e:
        print(f"Error sending certificate email: {e}")

# Routes

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/patient/signup', methods=['GET', 'POST'])
def patient_signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        name = request.form['name']
        age = request.form['age']
        blood_group = request.form['blood_group']
        contact = request.form['contact']

        if username in patients:
            flash('Username already exists!', 'danger')
            return redirect(url_for('patient_signup'))

        patients[username] = {
            'password': password,
            'name': name,
            'age': age,
            'blood_group': blood_group,
            'contact': contact,
            'requests': []
        }
        flash('Patient registered successfully! Please login.', 'success')
        return redirect(url_for('patient_login'))

    return render_template('patient_signup.html')

@app.route('/patient/login', methods=['GET', 'POST'])
def patient_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        user = patients.get(username)
        if user and user['password'] == password:
            session['user_type'] = 'patient'
            session['username'] = username
            flash('Logged in successfully!', 'success')
            return redirect(url_for('make_organ_request'))
        else:
            flash('Invalid credentials', 'danger')
            return redirect(url_for('patient_login'))
    return render_template('patient_login.html')

@app.route('/patient/request', methods=['GET', 'POST'])
def make_organ_request():
    if 'user_type' not in session or session['user_type'] != 'patient':
        flash('Please login as patient', 'warning')
        return redirect(url_for('patient_login'))

    if request.method == 'POST':
        organ = request.form['organ']
        urgency = request.form['urgency']
        blood_group = request.form['blood_group']
        status = 'Pending'
        patient = session['username']

        request_data = {
            'patient': patient,
            'organ': organ,
            'urgency': urgency,
            'blood_group': blood_group,
            'status': status,
            'donor': None  # will be set when organ allocated
        }

        # Save to in-memory list
        organ_requests.append(request_data)
        patients[patient]['requests'].append(request_data)

        # Send to blockchain
        try:
            tx_hash = contract.functions.addRequest(
                patient,
                organ,
                urgency,
                blood_group
            ).transact({'from': default_account, 'gas': 300000})
            receipt = web3.eth.wait_for_transaction_receipt(tx_hash)
            flash("Organ request submitted and recorded on blockchain!", "success")
        except Exception as e:
            flash(f"Blockchain error: {str(e)}", "danger")

        return redirect(url_for('patient_dashboard'))

    return render_template('organ_request.html')

@app.route('/patient/dashboard')
def patient_dashboard():
    if 'user_type' not in session or session['user_type'] != 'patient':
        flash('Please login as patient', 'warning')
        return redirect(url_for('patient_login'))

    user_requests = patients[session['username']].get('requests', [])
    return render_template('patient_dashboard.html', requests=user_requests)

@app.route('/donor/signup', methods=['GET', 'POST'])
def donor_signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        name = request.form['name']
        age = request.form['age']
        blood_group = request.form['blood_group']
        contact = request.form['contact']

        if username in donors:
            flash('Username already exists!', 'danger')
            return redirect(url_for('donor_signup'))

        donors[username] = {
            'password': password,
            'name': name,
            'age': age,
            'blood_group': blood_group,
            'contact': contact,
            'donations': []
        }
        flash('Donor registered successfully! Please login.', 'success')
        return redirect(url_for('donor_login'))

    return render_template('donor_signup.html')

@app.route('/donor/login', methods=['GET', 'POST'])
def donor_login():
    if request.method == 'POST':
        step = request.form.get('step', '1')
        username = request.form.get('username')

        user = donors.get(username)
        if not user:
            flash('Invalid credentials', 'danger')
            return redirect(url_for('donor_login'))

        if step == '1':
            # Step 1: Check password and send OTP
            password = request.form.get('password')
            if user['password'] == password:
                # Generate OTP and save with expiry 5 mins from now
                otp = generate_otp()
                expires_at = time.time() + 300  # 5 minutes expiry
                otp_store[username] = {'otp': otp, 'expires_at': expires_at}

                # Send OTP email
                send_otp_email(user['contact'], otp)

                flash('OTP sent to your registered email. Please enter OTP.', 'info')
                return render_template('donor_otp.html', username=username)
            else:
                flash('Invalid credentials', 'danger')
                return redirect(url_for('donor_login'))

        elif step == '2':
            # Step 2: Verify OTP
            otp_input = request.form.get('otp')
            if username in otp_store:
                stored_otp_info = otp_store[username]
                if time.time() > stored_otp_info['expires_at']:
                    flash('OTP expired. Please login again.', 'danger')
                    otp_store.pop(username, None)
                    return redirect(url_for('donor_login'))

                if otp_input == stored_otp_info['otp']:
                    # OTP correct, login successful
                    session['user_type'] = 'donor'
                    session['username'] = username
                    otp_store.pop(username, None)  # remove OTP after use

                    # Optional: Send login confirmation email
                    send_login_email(user['contact'])

                    flash('Logged in successfully!', 'success')
                    return redirect(url_for('donor_dashboard'))
                else:
                    flash('Invalid OTP. Please try again.', 'danger')
                    return render_template('donor_otp.html', username=username)
            else:
                flash('No OTP found for this session. Please login again.', 'danger')
                return redirect(url_for('donor_login'))

    return render_template('donor_login.html')

@app.route('/donor/dashboard')
def donor_dashboard():
    if 'user_type' not in session or session['user_type'] != 'donor':
        flash('Please login as donor', 'warning')
        return redirect(url_for('donor_login'))

    user_donations = donors[session['username']]['donations']
    return render_template('donor_dashboard.html', donations=user_donations)

@app.route('/donor/donate', methods=['GET', 'POST'])
def donate_organ():
    if 'user_type' not in session or session['user_type'] != 'donor':
        flash('Please login as donor', 'warning')
        return redirect(url_for('donor_login'))

    if request.method == 'POST':
        organ = request.form['organ']
        blood_group = request.form['blood_group']
        age = request.form['age']

        donation_data = {
            'donor': session['username'],
            'organ': organ,
            'blood_group': blood_group,
            'age': age,
            'status': 'Pending'  # Initially pending admin approval
        }

        donors[session['username']]['donations'].append(donation_data)
        donations.append(donation_data)

        flash('Donation submitted and awaiting admin approval.', 'success')
        return redirect(url_for('donor_dashboard'))

    return render_template('donate_organ.html')

@app.route('/donor/certificate')
def donor_certificate():
    if 'user_type' not in session or session['user_type'] != 'donor':
        flash('Please login as donor', 'warning')
        return redirect(url_for('donor_login'))

    user_donations = donors[session['username']]['donations']
    completed_donations = [d for d in user_donations if d['status'] == 'Completed']

    if not completed_donations:
        flash('No completed donations found. Certificate not available.', 'info')
        return redirect(url_for('donor_dashboard'))

    donation = completed_donations[-1]
    return render_template('certificate.html', donation=donation, donor=donors[session['username']], now=datetime.now())

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['user_type'] = 'admin'
            session['username'] = username
            flash('Admin logged in successfully', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid admin credentials', 'danger')
            return redirect(url_for('admin_login'))
    return render_template('admin_login.html')

@app.route('/admin/dashboard')
def admin_dashboard():
    if 'user_type' not in session or session['user_type'] != 'admin':
        flash('Please login as admin', 'warning')
        return redirect(url_for('admin_login'))

    # Show all organ requests and donations for overview
    return render_template('admin_dashboard.html', organ_requests=organ_requests, donations=donations)

@app.route('/admin/approve_donation/<int:index>', methods=['POST'])
def approve_donation(index):
    if 'user_type' not in session or session['user_type'] != 'admin':
        flash('Please login as admin', 'warning')
        return redirect(url_for('admin_login'))

    if 0 <= index < len(donations):
        donation = donations[index]
        donation['status'] = 'Accepted'

        # Automatically match with a patient request
        matched = False
        for req in organ_requests:
            if req['status'] == 'Pending' and \
               req['organ'].lower() == donation['organ'].lower() and \
               req['blood_group'].upper() == donation['blood_group'].upper():

                # Update status and link donor
                req['status'] = 'Matched'
                req['donor'] = donation['donor']
                donation['status'] = 'Completed'
                matched = True

                # Update request status inside patient record
                patient_username = req['patient']
                for patient_req in patients[patient_username]['requests']:
                    if patient_req == req:
                        patient_req['status'] = 'Matched'
                        patient_req['donor'] = donation['donor']

                flash(f"Donation approved and matched with patient '{req['patient']}'", 'success')
                break

        if not matched:
            flash('Donation approved but no matching patient found yet.', 'info')

        # Send certificate availability email to donor
        donor_username = donation['donor']
        donor_info = donors.get(donor_username)
        if donor_info:
            send_certificate_email(donor_info['contact'], donor_info['name'])

    else:
        flash('Invalid donation index.', 'danger')

    return redirect(url_for('admin_dashboard'))

@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('home'))

# Run the app
if __name__ == '__main__':
    app.run(debug=False)
