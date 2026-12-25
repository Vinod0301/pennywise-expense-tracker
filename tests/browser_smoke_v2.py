"""Optional smoke test (creates fictional demo records and a test account; requires local OCR)."""
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw,ImageFont
from datetime import date
from tempfile import TemporaryDirectory
from pathlib import Path
import uuid,os
title='Receipt smoke '+uuid.uuid4().hex[:6]
work=TemporaryDirectory()
paths=[str(Path(work.name)/name) for name in ('receipt-front.png','receipt-back.png')]
for filename in paths:
    img=Image.new('RGB',(1200,640),'white')
    d=ImageDraw.Draw(img);font=ImageFont.load_default(size=44)
    for i,line in enumerate(["PAYMENT SUCCESSFUL","Paid to: Zomato","Amount paid: INR 1250.50","Date: "+date.today().isoformat(),"Purpose: "+title,"Payment method: UPI"]): d.text((50,45+i*88),line,font=font,fill='black')
    img.save(filename)
with sync_playwright() as p:
 b=p.chromium.launch(executable_path=os.getenv('CHROMIUM_EXECUTABLE'),headless=True)
 page=b.new_page(viewport={'width':1440,'height':1000});errors=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto(os.getenv('PENNYWISE_URL','http://127.0.0.1:5173/'))
 page.get_by_label('Email address').fill('demo@pennywise.test')
 page.get_by_label('Password',exact=True).fill('DemoPass!2026')
 page.get_by_role('button',name='Sign in',exact=True).click()
 page.get_by_text('Good to see you, Demo!').wait_for(timeout=15000)
 page.get_by_role('button',name='Toggle theme').click()
 assert page.locator('html').get_attribute('data-theme')=='dark'
 page.locator('.donut-wrap .recharts-pie-sector path').first.wait_for()
 # Move to a point definitely *inside* the annular sector via SVG path geometry.
 path=page.locator('.donut-wrap .recharts-pie-sector path').first
 box=path.bounding_box()
 hover_point=path.evaluate('''el=>{const r=el.getBoundingClientRect(), m=el.getScreenCTM().inverse(); for (let y=0;y<r.height;y+=4)for(let x=0;x<r.width;x+=4){let q=new DOMPoint(r.x+x,r.y+y).matrixTransform(m);if(el.isPointInFill(q))return {x:r.x+x,y:r.y+y}}}''')
 page.mouse.move(hover_point['x'],hover_point['y'])
 page.locator('.finance-tooltip').wait_for(state='visible')
 print('Hover tooltip:',page.locator('.finance-tooltip').inner_text())
 fg=page.locator('.finance-tooltip').evaluate("e=>getComputedStyle(e).color"); bg=page.locator('.finance-tooltip').evaluate("e=>getComputedStyle(e).backgroundColor")
 assert fg=='rgb(255, 255, 255)' and bg=='rgb(36, 52, 77)',(fg,bg)
 page.get_by_role('button',name='Profile menu').click()
 page.get_by_role('menuitem',name='Profile',exact=True).click()
 page.get_by_role('heading',name='My profile').wait_for()
 assert page.get_by_label('Email address').input_value()=='demo@pennywise.test'
 assert page.get_by_label('Current password').is_visible()
 page.get_by_role('button',name='Transactions',exact=True).click()
 page.get_by_role('button',name='Add transaction').click()
 dialog=page.get_by_role('dialog')
 dialog.get_by_label('Upload receipts').set_input_files(paths)
 dialog.get_by_text('2 of 2 receipts read',exact=False).wait_for(timeout=40000)
 print('Receipt scan result:',dialog.locator('.scan-result').inner_text())
 assert dialog.get_by_label('Amount (INR) · detected').input_value()=='1250.50'
 assert dialog.get_by_label('Payee / merchant (optional) · detected').input_value()=='Zomato'
 assert dialog.get_by_label('Category (optional) · detected').locator('option:checked').inner_text()=='Food'
 assert dialog.get_by_role('combobox',name='Account / payment source (optional)',exact=True).input_value()==''
 dialog.get_by_label('Title (optional) · detected').fill(title)
 dialog.get_by_role('button',name='Add transaction',exact=True).click()
 page.get_by_text('Transaction added.').wait_for()
 row=page.locator('tr').filter(has_text=title)
 row.wait_for(timeout=10000)
 row.get_by_role('button',name='View receipts').click()
 gallery=page.get_by_role('dialog',name='Transaction receipts')
 gallery.get_by_text('receipt-front.png').wait_for()
 assert gallery.get_by_text('receipt-back.png').is_visible()
 with page.expect_download() as dl:
     gallery.get_by_role('button',name='Download').first.click()
 assert dl.value.suggested_filename=='receipt-front.png'
 gallery.get_by_role('button',name='Close').click()
 # Verify profile dropdown stays usable on small devices and logout works.
 page.set_viewport_size({'width':390,'height':844})
 page.get_by_role('button',name='Profile menu').click()
 page.get_by_role('menuitem',name='Logout').click()
 page.get_by_role('heading',name='Welcome back').wait_for()
 # Register a separate test user to check change-password end to end without altering the demo login.
 page.get_by_role('button',name='Create an account').click()
 new_email='smoke-'+uuid.uuid4().hex[:8]+'@example.test'; old='Initial!Pass8290'; new='Changed!Pass9307'
 page.get_by_label('Full name').fill('Smoke Test')
 page.get_by_label('Email address').fill(new_email)
 page.get_by_label('Password',exact=True).fill(old)
 page.get_by_role('button',name='Create account',exact=True).click()
 page.get_by_text('Good to see you, Smoke!').wait_for(timeout=15000)
 page.get_by_role('button',name='Profile menu').click()
 page.get_by_role('menuitem',name='Profile',exact=True).click()
 page.get_by_label('Current password').fill(old)
 page.get_by_label('New password',exact=True).fill(new)
 page.get_by_label('Confirm new password').fill(new)
 page.get_by_role('button',name='Change password',exact=True).click()
 page.get_by_text('Password changed successfully. Sign in with your new password.').wait_for()
 page.get_by_label('Email address').fill(new_email)
 page.get_by_label('Password',exact=True).fill(new)
 page.get_by_role('button',name='Sign in',exact=True).click()
 page.get_by_text('Good to see you, Smoke!').wait_for()
 print('Profile, local OCR multi-attachment save/download, dark hover, logout, password change and re-login passed; errors:',errors)
 assert not errors,errors
 b.close()
work.cleanup()
