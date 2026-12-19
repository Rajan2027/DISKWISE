# Forgotten passwords

DiskWise has no email reset, because the desktop app has no mail server. Instead, when you create an account it shows 10 one-time **recovery codes**. Save them (copy, or download the text file). On the sign-in page choose **Forgot password?**, enter your email, one code and a new password. Each code works once, and a reset signs every session out.

- Accounts created before this feature have no codes. While signed in, open **Settings > Password > Recovery codes** and make a set.
- Making a new set replaces the old one.
- Five wrong codes lock the account for 15 minutes, the same as wrong passwords.
- If you have no codes and are locked out, the person who runs the installation can set a new password. In PowerShell, from the project folder with the virtual environment active:

  ```powershell
  $env:DISKWISE_DATABASE_URL = "sqlite:///$($env:APPDATA.Replace('\','/'))/DiskWise/diskwise.db"
  python -m backend.app.reset_password you@example.org
  ```

  Close DiskWise first. The tool asks for the new password twice (nothing is shown), signs the account out everywhere and writes a security-log entry.
