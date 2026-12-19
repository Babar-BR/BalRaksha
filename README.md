# BalRaksha 🛡️
### AI-Assisted Missing Child Identification System

**Bringing Hope. Reconnecting Families.**

BalRaksha is a Django-based web application designed to help manage missing-child records and public reports. It uses face detection and facial-feature matching to identify potential similarities between uploaded photographs and registered missing-child records, supporting further review by authorized officials.

> **Important:** A potential match is only a lead, not confirmation of identity. All results require appropriate human verification.

## ✨ Features

- **Missing Child Registration:** Register and manage missing-child records.
- **Public Reporting:** Submit reports about potentially missing children.
- **Face Detection:** Detect faces in uploaded photographs using OpenCV YuNet.
- **Face Matching:** Compare facial features using OpenCV SFace to identify potential matches.
- **Report Management:** View reports and their available matching results.
- **Official Review Workflow:** Present potential matches for authorized review.
- **Staff Authentication:** Protect staff-only management pages.
- **Django Database Integration:** Store and manage records using Django's ORM.
- **Responsive Web Interface:** Provides web pages for submitting and reviewing information.

## 🛠️ Technologies Used

| Technology | Purpose |
|---|---|
| Python | Application programming language |
| Django | Web framework |
| HTML5 | Page structure |
| CSS3 | Styling and layout |
| JavaScript | Frontend interactions |
| OpenCV | Face detection and facial-feature matching |
| YuNet | Face detection model |
| SFace | Face recognition embeddings |
| SQLite / MySQL | Database, depending on configuration |

## 📂 Project Structure

```text
BalRaksha/
├── manage.py
├── requirements.txt
├── MissingChild/
│   ├── settings.py
│   └── urls.py
├── MissingChildApp/
│   ├── models.py
│   ├── views.py
│   ├── face_matching.py
│   ├── urls.py
│   ├── templates/
│   └── migrations/
├── model/
│   ├── face_detection_yunet_2023mar.onnx
│   └── face_recognition_sface_2021dec.onnx
├── static/
├── DOCUMENT/
└── README.md
```

*The structure above is representative. Actual folders and files may differ in your local repository.*

## ⚙️ Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/YOUR_USERNAME/BalRaksha.git
cd BalRaksha
```

Replace `YOUR_USERNAME` with your GitHub username.

### 2. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure the application

- Review the Django settings and configure the database for your environment.
- Keep secret keys and database credentials in environment variables rather than committing them to GitHub.
- Ensure the required YuNet and SFace ONNX model files are available in the expected `model/` directory.
- Ensure the configured media and static-file directories are correct.

### 5. Apply database migrations

```bash
python manage.py migrate
```

### 6. Create a staff account

```bash
python manage.py createsuperuser
```

Follow the prompts to create an account. Use the project's existing authentication and authorization workflow.

### 7. Start the development server

```bash
python manage.py runserver
```

Open the local application at:

http://127.0.0.1:8000/

If your project uses a separate settings module for local testing, use the appropriate settings option for that environment.

## 🔍 How It Works

1. An authorized staff member registers a missing-child record with the available information and photograph.
2. A member of the public submits a report with relevant details and an image.
3. The application attempts to detect a face in the uploaded image.
4. When possible, the face-matching component compares facial features against registered records.
5. The application saves the report and presents the available matching result.
6. An authorized official reviews any potential match before making a determination.

If a face cannot be detected or a reliable match cannot be established, the application should not treat the result as a confirmed identification.

## 🧪 Testing

Run the available automated tests:

```bash
python manage.py test
```

Run Django's system check:

```bash
python manage.py check
```

Use the correct settings module for your configured testing environment when necessary.

Test scenarios should include:
- Uploading a clear face photograph.
- Uploading the same photograph used for a test registration.
- Uploading a different person's photograph.
- Uploading an image without a detectable face.
- Confirming that reports are saved and review messages display correctly.
- Checking authentication and staff-only access.

Passing these tests does not establish real-world face-matching accuracy. That requires evaluation against a representative, appropriately authorized dataset.

## 🔐 Privacy and Responsible Use

- Do not commit real children's photographs, private reports, database files, credentials, or personally identifiable information to a public repository.
- Restrict access to sensitive records and uploaded images.
- Use authorized images and datasets for testing.
- Treat automated matches as possible leads only.
- Require human verification before taking action based on a match.
- Follow applicable privacy, child-protection, and data-retention requirements.
- Do not deploy the application with Django debug mode enabled or development credentials.

## 🚧 Future Enhancements

Potential future improvements include:
- A more polished and responsive user interface.
- Improved accessibility and mobile usability.
- Additional report filtering and search capabilities.
- Notifications for authorized reviewers.
- Audit logs and stronger privacy controls.
- Evaluation and calibration of matching thresholds using an authorized, representative dataset.

These are proposed enhancements and may not be implemented in the current version.

## 👨‍💻 Developer

**Developed by Babar**

Project: **BalRaksha — AI-Assisted Missing Child Identification System**

*Bringing Hope. Reconnecting Families.*

## 📄 License

No license has been specified yet. Add an appropriate license before allowing others to reuse or distribute this project.
