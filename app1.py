from flask import Flask, render_template, request, redirect, url_for, flash, session, send_file
from web3 import Web3
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import random
import time
from datetime import datetime
from io import BytesIO
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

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


def generate_certificate_pdf(donor_name, organ, blood_group, donation_date):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter

    c.setFont("Helvetica-Bold", 24)
    c.drawCentredString(width / 2, height - 100, "Certificate of Organ Donation")

    c.setFont("Helvetica", 16)
    c.drawCentredString(width / 2, height - 150, f"Presented to {donor_name}")

    c.setFont("Helvetica", 14)
    c.drawCentredString(width / 2, height - 190, f"For the generous donation of a {organ}")

    c.drawCentredString(width / 2, height - 220, f"Blood Group: {blood_group}")

    c.drawCentredString(width / 2, height - 250, f"Donation Date: {donation_date.strftime('%B %d, %Y')}")

    c.setFont("Helvetica-Oblique", 12)
    c.drawCentredString(width / 2, height - 300, "Thank you for your valuable contribution to saving lives.")
    c.drawCentredString(width / 2, height - 320, "Organ Donation System")

    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer


def send_certificate_email(to_email, donor_name, pdf_buffer):
    message = MIMEMultipart()
    message['Subject'] = 'Your Organ Donation Certificate'
    message['From'] = SENDER_EMAIL
    message['To'] = to_email

    body = f"Dear {donor_name},\n\nThank you for your organ donation. Please find your certificate attached.\n\nBest regards,\nOrgan Donation System"
    message.attach(MIMEText(body, 'plain'))

    # Attach PDF
    part = MIMEBase('application', "octet-stream")
    part.set_payload(pdf_buffer.read())
    encoders.encode_base64(part)
    part.add_header('Content-Disposition', 'attachment', filename='OrganDonationCertificate.pdf')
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
        username = request.form['username']

        if username not in donors:
            flash('Invalid username', 'danger')
            return redirect(url_for('donor_login'))

        otp = generate_otp()
        otp_store[username] = {'otp': otp, 'expires_at': time.time() + 300}  # valid 5 mins
        send_otp_email(donors[username]['contact'], otp)
        flash('OTP sent to your email', 'info')
        return redirect(url_for('donor_verify_otp', username=username))
    return render_template('donor_login.html')


@app.route('/donor/verify_otp/<username>', methods=['GET', 'POST'])
def donor_verify_otp(username):
    if request.method == 'POST':
        input_otp = request.form['otp']
        if username in otp_store:
            stored = otp_store[username]
            if time.time() > stored['expires_at']:
                flash('OTP expired. Please login again.', 'danger')
                otp_store.pop(username, None)
                return redirect(url_for('donor_login'))
            if input_otp == stored['otp']:
                session['user_type'] = 'donor'
                session['username'] = username
                otp_store.pop(username, None)
                send_login_email(donors[username]['contact'])
                flash('Logged in successfully!', 'success')
                return redirect(url_for('donor_dashboard'))
            else:
                flash('Invalid OTP', 'danger')
                return redirect(url_for('donor_verify_otp', username=username))
        else:
            flash('Please login first', 'warning')
            return redirect(url_for('donor_login'))
    return render_template('donor_verify_otp.html', username=username)


@app.route('/donor/dashboard')
def donor_dashboard():
    if 'user_type' not in session or session['user_type'] != 'donor':
        flash('Please login as donor', 'warning')
        return redirect(url_for('donor_login'))

    username = session['username']
    user_donations = donors[username].get('donations', [])
    return render_template('donor_dashboard.html', donations=user_donations)


@app.route('/donate_organ', methods=['GET', 'POST'])
def donate_organ():
    if 'user_type' not in session or session['user_type'] != 'donor':
        flash('Please login as donor', 'warning')
        return redirect(url_for('donor_login'))

    if request.method == 'POST':
        organ = request.form['organ']
        blood_group = request.form['blood_group']
        age = request.form['age']
        status = 'Pending'
        donor = session['username']

        donation_data = {
            'donor': donor,
            'organ': organ,
            'blood_group': blood_group,
            'age': age,
            'status': status
        }

        donations.append(donation_data)
        donors[donor]['donations'].append(donation_data)
        flash('Organ donation request submitted.', 'success')
        return redirect(url_for('donor_dashboard'))

    return render_template('donate_organ.html')


@app.route('/donor/certificate/<int:donation_index>')
def donor_certificate(donation_index):
    if 'user_type' not in session or session['user_type'] != 'donor':
        flash('Please login as donor', 'warning')
        return redirect(url_for('donor_login'))

    username = session['username']
    user_donations = donors[username].get('donations', [])

    if 0 <= donation_index < len(user_donations):
        donation = user_donations[donation_index]
        if donation['status'].lower() in ['completed', 'approved', 'allocated', 'accepted']:
            # Render a simple certificate page
            return render_template('certificate.html', donation=donation, donor=donors[username])
        else:
            flash('Certificate not available yet.', 'warning')
            return redirect(url_for('donor_dashboard'))
    else:
        flash('Invalid certificate index.', 'danger')
        return redirect(url_for('donor_dashboard'))


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['user_type'] = 'admin'
            session['username'] = username
            flash('Admin logged in successfully!', 'success')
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

    return render_template('admin_dashboard.html', organ_requests=organ_requests, donations=donations)


@app.route('/admin/approve_request/<int:index>', methods=['POST'])
def approve_request(index):
    if 'user_type' not in session or session['user_type'] != 'admin':
        flash('Please login as admin', 'warning')
        return redirect(url_for('admin_login'))

    if 0 <= index < len(organ_requests):
        organ_requests[index]['status'] = 'Approved'
        flash('Organ request approved.', 'success')
    else:
        flash('Invalid organ request index.', 'danger')

    return redirect(url_for('admin_dashboard'))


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

                req['status'] = 'Matched'
                req['donor'] = donation['donor']
                donation['status'] = 'Completed'  # mark completed after match
                matched = True

                # Update request status inside patient record
                patient_username = req['patient']
                for patient_req in patients[patient_username]['requests']:
                    if patient_req == req:
                        patient_req['status'] = 'Matched'
                        patient_req['donor'] = donation['donor']

                flash(f"Donation approved and matched with patient '{req['patient']}'", 'success')

                # Generate and send certificate email
                donor_user = donors.get(donation['donor'])
                if donor_user:
                    try:
                        pdf_buffer = generate_certificate_pdf(
                            donor_name=donor_user['name'],
                            organ=donation['organ'],
                            blood_group=donation['blood_group'],
                            donation_date=datetime.now()
                        )
                        send_certificate_email(
                            to_email=donor_user['contact'],
                            donor_name=donor_user['name'],
                            pdf_buffer=pdf_buffer
                        )
                        flash('Certificate emailed to donor.', 'info')
                    except Exception as e:
                        flash(f'Error sending certificate email: {str(e)}', 'danger')

                break

        if not matched:
            flash('Donation approved but no matching patient found yet.', 'info')
    else:
        flash('Invalid donation index.', 'danger')

    return redirect(url_for('admin_dashboard'))


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully.', 'info')
    return redirect(url_for('home'))


if __name__ == '__main__':
    app.run(debug=False)
