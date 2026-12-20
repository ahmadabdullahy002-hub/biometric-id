# CCUK Student Identity Registration and Verification System

- Included ccuk_logo.jpeg
- Included ccuk_building.jpeg

A Flask prototype for student applications, administrator review, QR-based ID cards and verification logs.

## Features
- Student application form with photo upload.
- Department choices: Pharmacy, Computer Science, Allied Health, Management and Social Science.
- Application status lookup using registration number and phone number.
- Administrator login and application approval/rejection.
- QR token and QR image generation after approval.
- Printable student ID card.
- Camera-based QR scanner in the browser.
- Valid, Invalid, Inactive and Expired verification outcomes.
- Verification audit log.

## Requirements
- Python 3.10 or newer
- Visual Studio Code
- Internet connection for the browser QR scanner library (or download/vendor the library locally for offline use)

## Windows 11 setup in VS Code

1. Extract this ZIP file.
2. Open the extracted `CCUK_ID_Verification_System` folder in VS Code.
3. Open Terminal > New Terminal.
4. Create a virtual environment:

   ```powershell
   py -m venv venv
   ```

5. Activate it:

   ```powershell
   .\venv\Scripts\Activate.ps1
   ```

   If PowerShell blocks activation, use Command Prompt terminal and run:

   ```cmd
   venv\Scripts\activate.bat
   ```

6. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

7. Run the website:

   ```powershell
   python app.py
   ```

8. Open `http://127.0.0.1:5000` in your browser.

## First administrator login (development only)
- Username: `admin`
- Password: `ChangeMe123!`

Change these immediately. You can set environment variables before running the app:

```powershell
$env:CCUK_ADMIN_USERNAME="your-admin-name"
$env:CCUK_ADMIN_PASSWORD="your-strong-password"
$env:CCUK_SECRET_KEY="a-long-random-secret"
python app.py
```

The first run creates the administrator account in `instance/ccuk.db`. If the default account was already created, changing environment variables will not change that existing account. For a fresh test database, stop the app and delete `instance/ccuk.db` before restarting. Do not delete a database containing real records.

## Important notes before real university use
- This is a student project prototype, not an officially deployed university service.
- The administrator must compare each application with official CCUK records before approval. The software does not independently prove enrolment.
- Use HTTPS for camera access on phones and computers outside localhost.
- Keep backups, protect the server, use a strong secret key and admin password, and restrict who can access uploaded photos and database files.
- Add CSRF protection, rate limiting, password reset, account management and stronger deployment configuration before production.
- The QR code stores a random token only; it does not encode the student's personal details.
- The current student status page uses registration number plus phone number as a simple prototype lookup. For production, use student accounts or a private one-time tracking code.
- The default Flask development server and `debug=True` are for local testing only. Do not expose this server to the public internet.

## Project structure
```text
CCUK_ID_Verification_System/
├── app.py
├── requirements.txt
├── instance/
├── static/
│   ├── css/style.css
│   ├── js/scanner.js
│   ├── images/ccuk_logo.jpeg
│   ├── images/ccuk_building.jpeg
│   ├── uploads/
│   └── qrcodes/
└── templates/
```

## Added functions
- Admin dashboard QR scanner shortcut.
- Entry/Exit selection and gate name at each successful QR scan.
- Attendance history at `/admin/access-logs`.
- Student SOS form at `/sos` and admin SOS desk at `/admin/sos`.
- Invalid QR scans do not create attendance records.
