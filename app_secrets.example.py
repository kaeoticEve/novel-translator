"""
Secrets configuration for Novel Translator Service.
Copy this file to 'app_secrets.py' and fill in your actual values.
DO NOT COMMIT 'app_secrets.py' TO VERSION CONTROL.
"""

# Pixiv Authentication
# Required for accessing R-18/R-18G novels or if Pixiv requires login
# Log in to Pixiv in your browser, open DevTools (F12), go to Application -> Cookies
# and copy the value of 'PHPSESSID'.
PIXIV_PHPSESSID = "YOUR_PHPSESSID_HERE"
