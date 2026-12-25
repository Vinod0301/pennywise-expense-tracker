"""Receipt-first and inline-account browser smoke test. Creates a fictional test user."""
from datetime import date
from tempfile import TemporaryDirectory
from pathlib import Path
import os,uuid
from PIL import Image,ImageDraw,ImageFont
from playwright.sync_api import sync_playwright

with TemporaryDirectory() as temp:
    receipt=Path(temp)/"upi-receipt.png"
    img=Image.new("RGB",(1200,720),"white")
    draw=ImageDraw.Draw(img);font=ImageFont.load_default(size=44)
    for i,line in enumerate(["PAYMENT SUCCESSFUL","Paid to: Zomato","Amount paid: INR 650.50","Date: "+date.today().isoformat(),"Paid from: HDFC Bank XX1234","Purpose: Lunch","Payment method: UPI"]):
        draw.text((50,40+i*90),line,fill="black",font=font)
    img.save(receipt)
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"),headless=True)
        page=browser.new_page(viewport={"width":1440,"height":1000})
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(os.getenv("PENNYWISE_URL","http://127.0.0.1:5173/"))
        page.get_by_role("button",name="Create an account").click()
        page.get_by_label("Full name").fill("Receipt Tester")
        page.get_by_label("Email address").fill("receipt-"+uuid.uuid4().hex[:8]+"@example.test")
        page.get_by_label("Password",exact=True).fill("Testing!Pass9845")
        page.get_by_role("button",name="Create account",exact=True).click()
        page.get_by_text("Good to see you, Receipt!").wait_for(timeout=15000)
        page.get_by_role("button",name="Transactions",exact=True).click()
        page.get_by_role("button",name="Add transaction",exact=True).click()
        dialog=page.get_by_role("dialog")
        dialog.get_by_label("Upload receipts").set_input_files(str(receipt))
        dialog.get_by_text("1 of 1 receipts read",exact=False).wait_for(timeout=40000)
        print("OCR:",dialog.locator(".scan-result").inner_text())
        assert dialog.get_by_label("Amount (INR) · detected").input_value()=="650.50"
        assert dialog.get_by_label("Payee / merchant (optional) · detected").input_value()=="Zomato"
        assert dialog.get_by_label("Title (optional) · detected").input_value()=="Lunch"
        account=dialog.get_by_role("combobox",name="Account / payment source (optional) · detected",exact=True)
        assert account.input_value()=="HDFC Bank •••• 1234"
        assert dialog.get_by_label("New account type",exact=True).input_value()=="Bank"
        dialog.get_by_text("New account will be added when you save.",exact=True).wait_for()
        # Correct the OCR-suggested label to the user's nickname before confirming.
        account.fill("HDFC Personal 1234")
        dialog.get_by_role("option",name="Use new account HDFC Personal 1234").click()
        dialog.get_by_role("button",name="Add transaction",exact=True).click()
        page.get_by_text("Transaction added.").wait_for()
        page.locator("tr").filter(has_text="Lunch").get_by_text("HDFC Personal 1234",exact=True).wait_for()
        page.get_by_role("button",name="Add transaction",exact=True).click()
        dialog=page.get_by_role("dialog")
        dialog.get_by_label("Title",exact=True).fill("Bus fare")
        dialog.get_by_label("Amount (INR)",exact=True).fill("150")
        dialog.get_by_label("Category",exact=True).select_option(label="Transport")
        source=dialog.get_by_role("combobox",name="Account / payment source",exact=True)
        source.fill("Personal Wallet")
        dialog.get_by_label("New account type",exact=True).select_option("Wallet")
        dialog.get_by_role("button",name="Add transaction",exact=True).click()
        page.get_by_text("Transaction added.").wait_for()
        page.locator("tr").filter(has_text="Bus fare").get_by_text("Personal Wallet",exact=True).wait_for()
        page.locator("tr").filter(has_text="Bus fare").get_by_role("button",name="Edit transaction").click()
        dialog=page.get_by_role("dialog")
        source=dialog.get_by_role("combobox",name="Account / payment source",exact=True)
        source.fill("HDFC")
        dialog.get_by_role("option",name="HDFC Personal 1234 Bank").click()
        assert source.input_value()=="HDFC Personal 1234"
        dialog.get_by_role("button",name="Save changes",exact=True).click()
        page.get_by_text("Transaction updated.").wait_for()
        page.locator("tr").filter(has_text="Bus fare").get_by_text("HDFC Personal 1234",exact=True).wait_for()
        page.get_by_role("button",name="Accounts",exact=True).click()
        page.get_by_role("heading",name="HDFC Personal 1234").wait_for()
        page.get_by_role("heading",name="Personal Wallet").wait_for()
        assert not errors,errors
        print("OCR amount/payee/purpose/account suggestion, custom account creation, saved-account selection and change all passed. Browser errors:",errors)
        browser.close()
