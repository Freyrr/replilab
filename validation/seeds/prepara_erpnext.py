"""Prepara ERPNext per la validazione: dati dimostrativi inclusi e utente di vendita."""

import os
import sys

import frappe

frappe.init(site="prova")
frappe.connect()
if sys.argv[1] == "setup":
    from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

    frappe.set_user("Administrator")
    setup_complete(
        {
            "language": "English",
            # Le regole fiscali italiane rifiutano le fatture dimostrative.
            "country": "Ireland",
            "timezone": "Europe/Dublin",
            "currency": "EUR",
            "company_name": "Falegnameria di prova",
            "company_abbr": "FP",
            "chart_of_accounts": "Standard",
            "fy_start_date": f"{frappe.utils.now_datetime().year}-01-01",
            "fy_end_date": f"{frappe.utils.now_datetime().year}-12-31",
            "setup_demo": 1,
        }
    )
    if not frappe.db.count("Sales Order"):
        from erpnext.setup.demo import setup_demo_data

        setup_demo_data()
    print("Ordini dimostrativi:", frappe.db.count("Sales Order"))
else:
    user = frappe.get_doc(
        {
            "doctype": "User",
            "email": os.environ["SEED_EMAIL"],
            "first_name": "Cliente di prova",
            "send_welcome_email": 0,
            "new_password": os.environ["SEED_PASSWORD"],
            "roles": [{"role": role} for role in ("Sales User", "Accounts User", "Stock User")],
        }
    )
    user.flags.no_welcome_mail = True
    user.insert(ignore_permissions=True)
frappe.db.commit()
