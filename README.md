# CS 4347 Library Web App

## Requirements

- Python 3.9 or later
- MySQL 8.0.18 or later

## Install Python dependencies

A virtual environment is recommended, but not required. It keeps this project's packages separate from other Python projects. Clone the repository in VS Code. In VS Code, open **Terminal > New Terminal** at the repository folder. The following commands use PowerShell, the usual Windows default:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

In VS Code, select the `.venv` interpreter with **Python: Select Interpreter**. If you choose not to use a virtual environment, skip the first two commands and install the requirements into the Python environment you intend to run the app with. For Command Prompt, bash, or zsh, use that terminal's equivalent activation and environment-variable syntax.

## Create and load the database

Use a dedicated local MySQL database. **`schema.sql` drops and recreates `library_db`**, so do not run it against a database containing data you need.

1. Connect to MySQL with an account that can create databases and triggers, then execute `schema.sql`.
2. Select `library_db` and, in the same MySQL session, run:

   ```sql
   SET SESSION cte_max_recursion_depth = 1000000;
   ```

3. Execute `load_data.sql` in that session. The loader populates the sample catalog and activity data.

## Configure and run the app

The app reads its MySQL settings from environment variables. Set them in the terminal where Flask will run, using your own local MySQL credentials. For PowerShell:

```powershell
$env:MYSQL_DATABASE_HOST = "localhost"
$env:MYSQL_DATABASE_PORT = "3306"
$env:MYSQL_DATABASE_USER = "your_mysql_user"
$env:MYSQL_DATABASE_PASSWORD = "your_mysql_password"
$env:MYSQL_DATABASE_DB = "library_db"
$env:LIBRARY_APP_SECRET = "a-local-development-secret"
python -m flask --app test run
```

Open <http://127.0.0.1:5000/> in your browser. Keep the environment variables set in that terminal while using the app. The MySQL account used by Flask needs access to `library_db`.

## Try the app

### Register and log in as a patron

1. Open <http://127.0.0.1:5000/> and choose **Register**, or go directly to <http://127.0.0.1:5000/patronregistration.html>.
2. Complete the form. Email must be unique; enter the phone number using digits only, without dashes; choose Standard, Premium, or Student membership.
3. After successful registration, the app signs you in and opens your patron dashboard. To sign in later, open <http://127.0.0.1:5000/patronlogin.html> and use the same email and password.

### Log in for staff features

Open <http://127.0.0.1:5000/stafflogin.html> to sign in.

`load_data.sql` seeds this staff account:

- **Email:** `Smith.James@university.edu`
- **Password:** `test-password`

